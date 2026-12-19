"""Serve the existing administrator app and a loopback-only YOLO controller.
Run with the research Python environment. No public HTTP API or CORS.
"""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from urllib import request, error
import time
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import webbrowser

from accuracy_report import FILE as REPORT_FILE
from admin_vision_contract import PROFILES, PROJECT_URL, map_facility, validate_ids, validate_layout, validate_profile
from pedestrian_flow import gate_settings, daily_history
from admin_camera_preview import CameraManager, validate_camera
from drive_video_playback import Playback, PREFIX as VIDEO_PREFIX, send_video

VISION = Path(__file__).resolve().parent
ROOT = VISION.parent
HOST = "127.0.0.1"
PORT = 8765
ORIGIN = f"http://{HOST}:{PORT}"
TOKEN = secrets.token_urlsafe(32)
AUTH_CACHE = {}

def verify_operator(token):
    if not isinstance(token,str) or len(token)>8192 or not token:
        return False
    now=time.monotonic()
    if AUTH_CACHE.get(token,0)>now:
        return True
    match=re.search(r'publishableKey:\s*"([^"]+)"',(ROOT/"sync-config.js").read_text(encoding="utf-8"))
    if not match:
        return False
    req=request.Request(PROJECT_URL+"/rest/v1/rpc/parking_admin_authorized",data=b"{}",headers={"apikey":match.group(1),"Authorization":"Bearer "+token,"Content-Type":"application/json"},method="POST")
    try:
        with request.urlopen(req,timeout=8) as response:
            ok=json.load(response) is True
    except (OSError,ValueError):
        return False
    if ok:
        AUTH_CACHE.clear()
        AUTH_CACHE[token]=now+15
    return ok

def write_job_token(directory, token):
    current=directory/"access.token"
    if not current.exists() or current.read_text(encoding="utf-8")!=token:
        temp=directory/"access.tmp"
        temp.write_text(token,encoding="utf-8")
        os.replace(temp,current)
    (directory/"heartbeat").touch()
LOCK = threading.RLock()
LOG = deque(maxlen=100)
WORK = Path(tempfile.mkdtemp(prefix="parking-admin-"))
CAMERAS = CameraManager(WORK)
PLAYBACK = Playback()
JOB = {"process": None, "mode": "", "profile": "", "exit": None, "directory": None}

def read_config(profile):
    filename, facility = PROFILES[profile]
    path = VISION / filename
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("facility_id") != facility:
        raise ValueError("設定ファイルの施設IDが不一致です")
    return path, data

def register(profile, data):
    ids = validate_ids(data.get("ids"))
    filename, facility = PROFILES[profile]
    path = VISION / filename
    if path.exists():
        _, config = read_config(profile)
    else:
        base = VISION / "config.json"
        config = json.loads((base if base.exists() else VISION / "config.example.json").read_text(encoding="utf-8-sig"))
        if profile == "nikko_video":
            from nikko_video_config import make_config
            config = make_config(config, ids)
        else:
            config.update(facility_id=facility, camera_id={"usb":"home-camera-01","camo":"home-camo-01","home_video":"home-video-camera-01"}[profile],
                          source=-1, space_zones={}, entry_zone=[], exit_zone=[])
            for key in ("map_alignment", "calibration_capture", "initial_empty_verified_at"):
                config.pop(key, None)
            config.pop("pedestrian_gate",None)
            config.pop("detection_area",None)
            config.update(initially_confirmed_empty_uids=[], camera_verified_external=False,
                          camera_snapshots_enabled=False, public_snapshots_enabled=False)
    if config.get("publishable_key", "").startswith("ここに"):
        key = re.search(r'publishableKey:\s*"([^"]+)"', (ROOT / "sync-config.js").read_text(encoding="utf-8"))
        if not key:
            raise ValueError("公開用キーが見つかりません")
        config["publishable_key"] = key.group(1)
    if profile in ("usb", "camo"):
        camera = data.get("camera")
        if type(camera) is not int or not 0 <= camera <= 99 or data.get("external") is not True:
            raise ValueError("外付けカメラ番号を確認してください")
        kind = "camo" if profile == "camo" else "usb"
        backend = data.get("backend", config.get("camera_backend", "auto"))
        validate_camera(camera, backend)
        if (config.get("source") != camera or config.get("camera_kind") != kind
                or config.get("camera_backend", "auto") != backend):
            config.update(space_zones={}, entry_zone=[], exit_zone=[], safety_monitor_zone=[], pedestrian_gate={}, detection_area=[])
            for key in ("calibration_capture", "map_alignment", "initial_empty_verified_at"):
                config.pop(key, None)
            config["initially_confirmed_empty_uids"] = []
        config.update(source=camera, camera_kind=kind, camera_backend=backend, camera_verified_external=True)
    else:
        config.update(source=-1, camera_verified_external=False, camera_snapshots_enabled=False,
                      public_snapshots_enabled=False, video_demo_only=True)
    if "gate" in data:
        gate = data["gate"]
        gate_settings(gate)  # validation, not a guessed gate
        config["pedestrian_gate"] = gate if gate.get("enabled") is True else {}
    if isinstance(data.get("operations"),dict):
        config["pedestrian_operations"] = data["operations"]
    config["space_uids"] = ids
    labels = data.get("labels", config.get("space_labels", {}))
    if not isinstance(labels, dict):
        raise ValueError("区画表示番号が不正です")
    config["space_labels"] = {uid: labels[uid] for uid in ids if isinstance(labels.get(uid), str) and re.fullmatch(r"[A-Za-z0-9_-]{1,48}", labels[uid])}
    config["space_zones"] = {uid: zone for uid, zone in config.get("space_zones", {}).items() if uid in ids}
    config["initially_confirmed_empty_uids"] = [uid for uid in config.get("initially_confirmed_empty_uids", []) if uid in config["space_zones"]]
    config["allow_unverified_initial_empty"] = False
    if path.exists():
        from datetime import datetime
        shutil.copy2(path, VISION / ("config_backup_admin_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".json"))
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)

def media_path(value, extensions):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("研究PC内のファイルの絶対パスを入力してください")
    path = Path(value)
    if not path.is_absolute() or path.suffix.lower() not in extensions or not path.is_file():
        raise ValueError("指定形式のファイルが研究PC内に見つかりません")
    return str(path.resolve())

IMAGES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
VIDEOS = {".mp4", ".mov", ".avi", ".mkv", ".webm"}

def calibration_summary(cfg):
    zones = cfg.get("space_zones") or {}
    ids = cfg.get("space_uids") or list(zones)
    labels = cfg.get("space_labels") or {}
    return {"targetCount":len(ids),"targetIds":ids,
            "missingZones":[labels.get(uid,uid) for uid in ids if uid not in zones]}


def build_command(data, directory):
    profile, mode = data["profile"], data["mode"]
    path, cfg = read_config(profile)
    if data.get("facility") != map_facility(cfg["facility_id"]):
        raise ValueError("管理マップで対象施設を選択してください")
    ids = validate_ids(data.get("ids"))
    if mode == "calibrate":
        command = ["calibrate.py", "--config", str(path)]
        if data.get("detectionAreaOnly") is True:
            command += ["--detection-area-only"]
        if profile in ("home_video", "nikko_video"):
            command += ["--source", media_path(data.get("media"), VIDEOS)]
        elif type(cfg.get("source")) is not int or cfg["source"] < 0 or cfg.get("camera_verified_external") is not True:
            raise ValueError("先に外付けカメラを登録してください")
        if set(cfg.get("space_uids", [])) != set(ids):
            raise ValueError("先に現在のマップの区画を登録してください")
        return command, None
    validate_profile(cfg, profile, mode)
    validate_layout(cfg, ids)
    if mode == "image":
        if data.get("publish"):
            raise ValueError("静止画は公開できません")
        return ["admin_image.py", "--config", str(path), "--image",
                media_path(data.get("media"), IMAGES), "--output", str(directory)], None
    if mode not in ("video", "live"):
        raise ValueError("判定モードが不正です")
    command = ["monitor.py", "--config", str(path), "--admin-control-dir", str(directory), "--tracker", "tracktrack"]
    if data.get("recordPeople") is True:
        if mode != "live" or not gate_settings(cfg.get("pedestrian_gate")):
            raise ValueError("営業集計の保存にはライブと出入口登録が必要です")
        if not (cfg.get("pedestrian_operations") or {}).get("weeklyHours"):
            raise ValueError("施設の営業時間を登録し、出入口と営業時間を再登録してください")
        command += ["--record-pedestrian-flow"]
    if mode == "video":
        command += ["--video", media_path(data.get("media"), VIDEOS)]
        if data.get("loop") is True:
            command += ["--loop-video"]
        if profile=="nikko_video" and data.get("verifiedEmpty"):
            verified=validate_ids(data["verifiedEmpty"])
            if not set(verified)<=set(cfg.get("space_zones",{})):
                raise ValueError("空き確認済みの区画は校正済みの区画から指定してください")
            command += ["--verified-empty",",".join(verified)]
    if data.get("publish") is True:
        access = data.get("_access")
        if not access:
            raise ValueError("管理者ログインが必要です")
        write_job_token(directory,access)
        command += ["--admin-browser-auth"]
        if mode == "video":
            command += ["--demo-publish"]
        return command, None
    return command + ["--dry-run"], None

def running():
    process = JOB["process"]
    return process is not None and process.poll() is None

def finished_report():
    directory = JOB["directory"]
    if not directory or running() or JOB["mode"] not in ("live","video","image"):
        return None
    path = directory / REPORT_FILE
    return path if path.is_file() and not path.is_symlink() else None


def launch(data):
    if running():
        raise ValueError("別の判定・校正が実行中です")
    if CAMERAS.status()["scanning"]:
        raise ValueError("カメラ検索が完了するまでお待ちください")
    CAMERAS.stop()
    PLAYBACK.clear()
    directory = Path(tempfile.mkdtemp(dir=WORK))
    try:
        command, auth = build_command(data, directory)
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        process = subprocess.Popen([sys.executable, "-u", *command], cwd=VISION, env=env,
            stdin=subprocess.PIPE if auth is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    except Exception:
        shutil.rmtree(directory, ignore_errors=True)
        raise
    old = JOB["directory"]
    if old:
        shutil.rmtree(old, ignore_errors=True)
    LOG.clear()
    JOB.update(process=process, mode=data["mode"], profile=data["profile"], exit=None, directory=directory, publish=data.get("publish") is True)
    if auth is not None:
        try:
            process.stdin.write(auth + "\n")
            process.stdin.close()
        except (BrokenPipeError, OSError):
            LOG.append("認証情報の受け渡しに失敗しました")
    def collect():
        for line in process.stdout:
            with LOCK:
                if JOB["process"] is process:
                    LOG.append(line.rstrip()[:1500])
        result = process.wait()
        with LOCK:
            if JOB["process"] is process:
                JOB["exit"] = result
                (directory/"access.token").unlink(missing_ok=True)
    threading.Thread(target=collect, daemon=True).start()

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def send_bytes(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(body)
    def json(self, data, status=200, cookie=None):
        if cookie is None:
            return self.send_bytes(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store")
        self.send_header("Cross-Origin-Resource-Policy","same-origin")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Set-Cookie",cookie)
        self.end_headers()
        self.wfile.write(body)
    def host_ok(self):
        return self.headers.get("Host") == f"{HOST}:{PORT}" and self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")
    def access_token(self):
        auth=self.headers.get("Authorization","")
        return auth[7:] if auth.startswith("Bearer ") else ""
    def authorized(self):
        return (self.host_ok() and secrets.compare_digest(self.headers.get("X-Parking-Admin", ""), TOKEN)
                and verify_operator(self.access_token()))
    def media(self, path, head_only=False):
        if not self.host_ok() or self.headers.get("Sec-Fetch-Site","same-origin") != "same-origin":
            return self.send_error(403)
        ticket=path[len(VIDEO_PREFIX):]
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}",ticket):
            return self.send_error(404)
        p=PLAYBACK.get(ticket,self.headers.get("Cookie",""),verify_operator)
        if not p:
            return self.send_error(403)
        return send_video(self,p,head_only,PLAYBACK.active)

    def do_HEAD(self):
        path=urlsplit(self.path).path
        if path.startswith(VIDEO_PREFIX):
            return self.media(path,True)
        return self.send_error(404)

    def do_GET(self):
        if not self.host_ok():
            return self.json({"error":"ローカル接続のみ"}, 403)
        path = urlsplit(self.path).path
        if path.startswith(VIDEO_PREFIX):
            return self.media(path)
        if path == "/api/vision/session":
            return self.json({"token": TOKEN})
        if path.startswith("/api/"):
            if not self.authorized():
                return self.json({"error":"管理画面から接続してください"}, 403)
            if path == "/api/vision/accuracy.csv":
                with LOCK:
                    report = finished_report()
                    if not report or urlsplit(self.path).query != report.parent.name:
                        return self.json({"error":"対象の診断CSVはありません。判定終了後に再度お試しください。"},404)
                    source = report.open("rb")
                with source:
                    self.send_response(200)
                    self.send_header("Content-Type","text/csv; charset=utf-8")
                    self.send_header("Content-Disposition",'attachment; filename="parking-accuracy.csv"')
                    self.send_header("Content-Length",str(os.fstat(source.fileno()).st_size))
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Cross-Origin-Resource-Policy","same-origin")
                    self.end_headers()
                    shutil.copyfileobj(source,self.wfile)
                return
            if path == "/api/vision/bundle":
                from admin_vision_bundle import build_bundle
                with LOCK:
                    if running(): return self.json({"error":"判定を停止してからZIPを作成してください"},409)
                    try: archive=build_bundle(ROOT,VISION,WORK)
                    except (OSError,ValueError) as exc: return self.json({"error":str(exc)},400)
                try:
                    self.send_response(200)
                    self.send_header("Content-Type","application/zip")
                    self.send_header("Content-Disposition",'attachment; filename="parking-research-transfer.zip"')
                    self.send_header("Content-Length",str(archive.stat().st_size))
                    self.send_header("Cache-Control","no-store")
                    self.send_header("Cross-Origin-Resource-Policy","same-origin")
                    self.end_headers()
                    with archive.open("rb") as source: shutil.copyfileobj(source,self.wfile)
                finally: archive.unlink(missing_ok=True)
                return
            with LOCK:
                if path == "/api/vision/cameras/status":
                    return self.json(CAMERAS.status())
                if path.startswith("/api/vision/cameras/frame/"):
                    frame = CAMERAS.frame(path.rsplit("/", 1)[-1])
                    if frame:
                        return self.send_bytes(200, frame, "image/jpeg")
                    return self.json({"error":"新しい映像を待機中"}, 404)
                if path == "/api/vision/status":
                    if running() and JOB["directory"] and (JOB["directory"]/"access.token").exists():
                        write_job_token(JOB["directory"],self.access_token())
                    profiles = {}
                    for p in PROFILES:
                        try:
                            _, cfg = read_config(p)
                            profiles[p] = {**calibration_summary(cfg),"registered": True, "zones":len(cfg.get("space_zones",{})),
                                           "camera":cfg.get("source"), "backend":cfg.get("camera_backend", "auto"), "cameraId":cfg["camera_id"], "facility":cfg["facility_id"],
                                           "detectionAreaPoints":len(cfg.get("detection_area") or []),
                                           "zoneChoices":[{"uid":uid,"label":(cfg.get("space_labels") or {}).get(uid,uid)} for uid in cfg.get("space_zones",{})],
                                           "gate":cfg.get("pedestrian_gate") or {},
                                           "history":daily_history(cfg["facility_id"],cfg["camera_id"]) if p in ("usb","camo") else []}
                        except (OSError, ValueError):
                            profiles[p] = {"registered":False}
                    directory = JOB["directory"]
                    approval = None
                    if directory and running():
                        try:
                            approval = json.loads((directory/"approval.json").read_text(encoding="utf-8"))
                        except (OSError, ValueError):
                            pass
                    summary = None
                    if directory:
                        try:
                            summary = json.loads((directory/"pedestrian.json").read_text(encoding="utf-8"))
                        except (OSError,ValueError):
                            pass
                    guidance=None
                    if directory:
                        try:
                            guidance=json.loads((directory/"guidance.json").read_text(encoding="utf-8"))
                        except (OSError,ValueError):
                            pass
                    return self.json({"guidance":guidance,"publishRequested":JOB.get("publish",False),"pedestrian":summary, "approval":approval, "running":running(), "mode":JOB["mode"], "profile":JOB["profile"],
                        "report":directory.name if finished_report() else None,
                        "exit":JOB["exit"], "log":list(LOG), "profiles":profiles,
                        "preview":bool(directory and (directory/"preview.jpg").is_file()),
                        "gate_preview":bool(directory and (directory/"gate-preview.jpg").is_file())})
                if path in ("/api/vision/preview","/api/vision/gate-preview") and JOB["directory"]:
                    try:
                        filename = "gate-preview.jpg" if path.endswith("/gate-preview") else "preview.jpg"
                        return self.send_bytes(200, (JOB["directory"]/filename).read_bytes(), "image/jpeg")
                    except OSError:
                        pass
            return self.json({"error":"データなし"}, 404)
        # Only tracked-style root frontend assets. Never serve configuration, recordings or directories.
        name = "index.html" if path == "/" else path[1:]
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.(html|js|css)", name):
            return self.json({"error":"not found"}, 404)
        file = ROOT / name
        if not file.is_file() or file.is_symlink():
            return self.json({"error":"not found"}, 404)
        mime = {".js":"text/javascript", ".css":"text/css", ".html":"text/html"}[file.suffix]
        return self.send_bytes(200, file.read_bytes(), mime+"; charset=utf-8")
    def do_POST(self):
        if not self.authorized() or self.headers.get("Origin") != ORIGIN:
            return self.json({"error":"ローカル管理画面のみ"}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536 or self.headers.get_content_type() != "application/json":
                raise ValueError("リクエスト形式が不正です")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError("リクエスト形式が不正です")
            action = urlsplit(self.path).path
            if action.startswith("/api/vision/drive/"):
                from drive_recordings import handle, safe_drive_error
                key = re.search(r'publishableKey:\s*"([^"]+)"', (ROOT/"sync-config.js").read_text(encoding="utf-8"))
                if not key:
                    raise ValueError("クラウド接続設定が見つかりません")
                try:
                    operation=action.rsplit("/",1)[-1]
                    if operation=="playback-close":
                        ticket=data.get("id")
                        if not isinstance(ticket,str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}",ticket):
                            raise ValueError("再生IDが不正です")
                        PLAYBACK.clear(ticket)
                        return self.json({"ok":True})
                    if operation in ("disconnect","clear-cache","delete","playback"):
                        PLAYBACK.clear()
                    result=handle(operation, data, PROJECT_URL, key.group(1), self.access_token(), running)
                    if operation=="playback":
                        info,cookie=PLAYBACK.grant(result["path"],self.access_token())
                        return self.json(info,cookie=cookie)
                    return self.json(result)
                except ValueError as exc:
                    return self.json({"error":str(exc)},400)
                except Exception as exc:
                    stages = {"status":"Google Drive接続確認", "connect":"Google Drive接続",
                              "list":"録画一覧取得", "upload":"録画アップロード",
                              "download":"録画ダウンロード", "playback":"録画再生準備",
                              "pick":"録画ファイル選択", "delete":"録画削除", "clear-cache":"キャッシュ削除"}
                    return self.json({"error":safe_drive_error(exc, stages.get(operation, "Google Drive操作"))},400)
            with LOCK:
                if action == "/api/vision/cameras/scan":
                    if running():
                        raise ValueError("判定・校正を停止してから検索してください")
                    CAMERAS.scan(data.get("backend"), data.get("extra"))
                    return self.json(CAMERAS.status())
                elif action == "/api/vision/cameras/preview":
                    if running():
                        raise ValueError("判定・校正を停止してからプレビューしてください")
                    profile = data.get("profile")
                    if profile not in ("usb", "camo"):
                        raise ValueError("ライブカメラの入力設定を選択してください")
                    try:
                        _, cfg = read_config(profile)
                    except FileNotFoundError:
                        cfg = {}
                    key = CAMERAS.start(data.get("number"), data.get("backend"), profile, cfg)
                    return self.json({"id": key})
                elif action == "/api/vision/cameras/stop":
                    preview_id = data.get("id")
                    if not isinstance(preview_id, str) or not re.fullmatch(r"[a-f0-9]{32}", preview_id):
                        raise ValueError("プレビューIDが不正です")
                    CAMERAS.stop(preview_id)
                elif action == "/api/vision/stop":
                    PLAYBACK.clear()
                    if running() and JOB["mode"] in ("live", "video"):
                        (JOB["directory"]/"stop").touch()
                    elif running():
                        raise ValueError("校正はQ/Escで終了してください。静止画は処理完了までお待ちください")
                elif action == "/api/vision/approve":
                    if not running() or JOB["mode"] != "video":
                        raise ValueError("確認待ちの録画がありません")
                    directory = JOB["directory"]
                    pending = json.loads((directory/"approval.json").read_text(encoding="utf-8"))
                    if data.get("id") != pending["id"]:
                        raise ValueError("確認対象が変更されました。再読み込みしてください")
                    options = pending.get("emptyChoices", [])
                    allowed = {item["uid"] for item in options}
                    ids = data.get("emptyIds", [item["uid"] for item in options if item.get("checked")])
                    if (not isinstance(ids, list) or any(not isinstance(i, str) or i not in allowed for i in ids)
                            or len(set(ids)) != len(ids)):
                        raise ValueError("表示中の区画から選んでください")
                    answer = directory / ("approved-" + pending["id"])
                    tmp = answer.with_suffix(".tmp")
                    tmp.write_text(json.dumps(ids), encoding="utf-8")
                    os.replace(tmp, answer)
                elif action == "/api/vision/register":
                    if running():
                        raise ValueError("判定中は登録を変更できません")
                    profile = data["profile"]
                    if data.get("facility") != map_facility(PROFILES[profile][1]):
                        raise ValueError("管理マップで対象施設を選択してください")
                    register(profile, data)
                elif action == "/api/vision/start":
                    data["_access"]=self.access_token()
                    launch(data)
                else:
                    return self.json({"error":"not found"},404)
            return self.json({"ok":True})
        except (ValueError, OSError, KeyError, TypeError) as exc:
            return self.json({"error": str(exc)}, 400)

def main():
    with ThreadingHTTPServer((HOST, PORT), Handler) as server:
        print("管理者アプリ:", ORIGIN, flush=True)
        webbrowser.open(ORIGIN)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            with LOCK:
                CAMERAS.close()
                PLAYBACK.clear()
                if running() and JOB["mode"] in ("live", "video"):
                    (JOB["directory"]/"stop").touch()
            if JOB["process"] is not None:
                # Wait for graceful recording/visibility cleanup. Native calibration uses Q/Esc.
                JOB["process"].wait()
            shutil.rmtree(WORK, ignore_errors=True)

if __name__ == "__main__":
    main()
