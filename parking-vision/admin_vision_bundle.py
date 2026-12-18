"""Create a local, allowlisted transfer archive. No database secrets or recordings."""
import json
import hashlib
import re
from pathlib import Path
import tempfile
import zipfile
from admin_vision_contract import PROFILES, PROJECT_URL
from detection_area import validate_area, validate_coverage

MODEL_KEYS=("vehicle_model","obstacle_model","pedestrian_model")
CONFIG_KEYS=set("""facility_id camera_id source supabase_url publishable_key vehicle_model obstacle_model pedestrian_model confidence tracking_confidence park_seconds space_uids space_zones entry_zone exit_zone tracker_file image_size occupied_hold_seconds blocked_confirm_seconds reid_window_seconds camera_backend night_vision_mode camera_kind camera_capture_width camera_capture_height camera_capture_fps camera_preview_max_width camera_preview_max_height camera_manual_exposure camera_snapshots_enabled public_snapshots_enabled public_snapshot_masks safety_alerts_enabled safety_pedestrian_threshold safety_bicycle_threshold safety_confirm_seconds safety_clear_seconds safety_monitor_zone pedestrian_gate pedestrian_operations recording_fps recording_segment_seconds yolo_recording_fps video_demo_only""".split())

def portable_calibration(cfg, original, profile):
    """Keep normalized recorded geometry, but never machine paths or live capture approval."""
    if "detection_area" in original:
        area = validate_area(original["detection_area"])
        validate_coverage(area, cfg.get("space_zones", {}))
        cfg["detection_area"] = area
    labels = original.get("space_labels")
    if isinstance(labels, dict):
        cfg["space_labels"] = {
            uid: label for uid, label in labels.items()
            if uid in cfg.get("space_uids", []) and isinstance(label, str)
            and re.fullmatch(r"[A-Za-z0-9_-]{1,48}", label)
        }
    if profile == "nikko_video":
        recorded = original.get("recorded_calibration")
        if isinstance(recorded, dict):
            width, height = recorded.get("width"), recorded.get("height")
            if type(width) is int and type(height) is int and min(width, height) > 0:
                # Only the fixed-camera dimensions are needed for current common calibration.
                cfg["recorded_calibration"] = {
                    "width": width, "height": height, "kind": "recorded_video",
                    "scope": "nikko_fixed_camera",
                }


def build_bundle(root,vision,work):
    root,vision,work=map(Path,(root,vision,work))
    files=json.loads((vision/"transfer-source-files.json").read_text(encoding="utf-8"))
    descriptor={"included_configs":[],"included_models":[],"missing_models":[],"missing_source":[],"notes":["Python環境は含みません。","カメラ再登録・画角確認が必要。","元動画・写真・履歴・認証情報は含みません。"]}
    fd=tempfile.NamedTemporaryFile(dir=work,suffix=".zip",delete=False)
    path=Path(fd.name);fd.close()
    models={}
    total=0
    try:
        with zipfile.ZipFile(path,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            for name in files:
                relative=Path(name)
                if relative.is_absolute() or ".." in relative.parts or any(part in (".git",".venv",".venv-lab","recordings","reports","dataset") for part in relative.parts):
                    raise ValueError("移行対象のソース一覧が不正です")
                if relative.suffix.lower() not in (".js",".css",".html",".json",".py",".ps1",".cmd",".sql",".md",".txt",".yaml",".yml",".ts") and relative.name!=".gitignore":
                    raise ValueError("移行対象外のファイル形式です")
                if relative.name.startswith("config") and relative.name!="config.example.json":
                    raise ValueError("個別設定はサニタイズして出力します")
                p=root/name
                if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
                    descriptor["missing_source"].append(name);continue
                z.write(p,name)
            for profile,(filename,facility) in PROFILES.items():
                p=vision/filename
                if not p.is_file() or p.is_symlink():continue
                original=json.loads(p.read_text(encoding="utf-8-sig"))
                if original.get("facility_id")!=facility:continue
                cfg={k:v for k,v in original.items() if k in CONFIG_KEYS}
                portable_calibration(cfg, original, profile)
                cfg["supabase_url"]=PROJECT_URL
                key=re.search(r'publishableKey:\s*"([^"]+)"',(root/"sync-config.js").read_text(encoding="utf-8")).group(1)
                if not key.startswith("sb_publishable_"):raise ValueError("公開用キーを確認できません")
                cfg["publishable_key"]=key
                cfg.update(camera_verified_external=False,allow_unverified_initial_empty=False,initially_confirmed_empty_uids=[],camera_snapshots_enabled=False,public_snapshots_enabled=False)
                cfg["source"]=-1
                for k in MODEL_KEYS:
                    value=cfg.get(k)
                    if not isinstance(value,str) or not value:continue
                    model=Path(value)
                    if not model.is_absolute():model=vision/model
                    if model.suffix.lower()!=".pt" or not model.is_file() or model.is_symlink():
                        descriptor["missing_models"].append({"profile":profile,"type":k,"filename":Path(value).name})
                        cfg[k]=Path(value).name
                        continue
                    model=model.resolve()
                    if model not in models:
                        total+=model.stat().st_size
                        if total>1024**3:raise ValueError("モデル合計が1GBを超えます。必要なモデルを個別移行してください")
                        name="models/"+hashlib.sha256(str(model).encode()).hexdigest()[:10]+"_"+model.name
                        models[model]=name
                        z.write(model,"parking-vision/"+name)
                        descriptor["included_models"].append(name)
                    cfg[k]=models[model]
                cfg["tracker_file"]="botsort-parking.yaml"
                z.writestr("parking-vision/"+filename,json.dumps(cfg,ensure_ascii=False,indent=2))
                descriptor["included_configs"].append(filename)
            z.writestr("TRANSFER-MANIFEST.json",json.dumps(descriptor,ensure_ascii=False,indent=2))
            z.writestr("PC移行手順.txt","1. ZIPを新しい空フォルダに展開。\n2. Python 3.11または3.12を用意し、parking-vision/研究室PC_初回セットアップ.cmd を実行（YOLO、TrackTrack、Driveの依存関係を専用環境へ導入）。\n3. 同じ管理者アカウントでログイン。次回は駐車場_管理者アプリを開始.cmd。動画アップロードで同じ研究用OAuth認証JSON・Googleアカウントを使ってDriveへ再接続。\n4. マップ自動読込後に実カメラを再登録。日光の同一固定カメラの録画は移行済み共通校正と判定範囲を目視照合。録画はDriveから取得。\n5. TRANSFER-MANIFEST.jsonの不足モデルを確認。\n6. 送信OFFで動作検証後に運用開始。\n")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise
