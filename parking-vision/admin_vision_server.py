"""Serve the existing administrator app and a loopback-only YOLO controller.
Run with the research Python environment. No public HTTP API or CORS.
"""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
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

from admin_vision_contract import PROFILES, PROJECT_URL, map_facility, validate_ids, validate_layout, validate_profile
from pedestrian_flow import gate_settings, daily_history

VISION = Path(__file__).resolve().parent
ROOT = VISION.parent
HOST = "127.0.0.1"
PORT = 8765
ORIGIN = f"http://{HOST}:{PORT}"
TOKEN = secrets.token_urlsafe(32)
LOCK = threading.RLock()
LOG = deque(maxlen=100)
WORK = Path(tempfile.mkdtemp(prefix="parking-admin-"))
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
        if config.get("source") != camera or config.get("camera_kind") != kind:
            config.update(space_zones={}, entry_zone=[], exit_zone=[], safety_monitor_zone=[], pedestrian_gate={})
            for key in ("calibration_capture", "map_alignment", "initial_empty_verified_at"):
                config.pop(key, None)
            config["initially_confirmed_empty_uids"] = []
        config.update(source=camera, camera_kind=kind, camera_verified_external=True)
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

def build_command(data, directory):
    profile, mode = data["profile"], data["mode"]
    path, cfg = read_config(profile)
    if data.get("facility") != map_facility(cfg["facility_id"]):
        raise ValueError("管理マップで対象施設を選択してください")
    ids = validate_ids(data.get("ids"))
    if mode == "calibrate":
        command = ["calibrate.py", "--config", str(path)]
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
    if data.get("publish") is True:
        email, password = data.get("email"), data.get("password")
        if not isinstance(email, str) or not isinstance(password, str) or not email or not password:
            raise ValueError("送信用管理者の認証情報が必要です")
        command += ["--admin-stdin-auth"]
        if mode == "video":
            command += ["--demo-publish"]
        return command, json.dumps({"email": email, "password": password}, ensure_ascii=False)
    return command + ["--dry-run"], None

def running():
    process = JOB["process"]
    return process is not None and process.poll() is None

def launch(data):
    if running():
        raise ValueError("別の判定・校正が実行中です")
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
    JOB.update(process=process, mode=data["mode"], profile=data["profile"], exit=None, directory=directory)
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
    def json(self, data, status=200):
        self.send_bytes(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")
    def host_ok(self):
        return self.headers.get("Host") == f"{HOST}:{PORT}" and self.headers.get("Sec-Fetch-Site", "same-origin") in ("same-origin", "none")
    def authorized(self):
        return self.host_ok() and secrets.compare_digest(self.headers.get("X-Parking-Admin", ""), TOKEN)
    def do_GET(self):
        if not self.host_ok():
            return self.json({"error":"ローカル接続のみ"}, 403)
        path = urlsplit(self.path).path
        if path == "/api/vision/session":
            return self.json({"token": TOKEN})
        if path.startswith("/api/"):
            if not self.authorized():
                return self.json({"error":"管理画面から接続してください"}, 403)
            with LOCK:
                if path == "/api/vision/status":
                    profiles = {}
                    for p in PROFILES:
                        try:
                            _, cfg = read_config(p)
                            profiles[p] = {"registered": True, "zones":len(cfg.get("space_zones",{})),
                                           "camera":cfg.get("source"), "facility":cfg["facility_id"],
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
                    return self.json({"pedestrian":summary, "approval":approval, "running":running(), "mode":JOB["mode"], "profile":JOB["profile"],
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
            with LOCK:
                if action == "/api/vision/stop":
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
                    (directory / ("approved-" + pending["id"])).touch()
                elif action == "/api/vision/register":
                    if running():
                        raise ValueError("判定中は登録を変更できません")
                    profile = data["profile"]
                    if data.get("facility") != map_facility(PROFILES[profile][1]):
                        raise ValueError("管理マップで対象施設を選択してください")
                    register(profile, data)
                elif action == "/api/vision/start":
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
                if running() and JOB["mode"] in ("live", "video"):
                    (JOB["directory"]/"stop").touch()
            if JOB["process"] is not None:
                # Wait for graceful recording/visibility cleanup. Native calibration uses Q/Esc.
                JOB["process"].wait()
            shutil.rmtree(WORK, ignore_errors=True)

if __name__ == "__main__":
    main()
