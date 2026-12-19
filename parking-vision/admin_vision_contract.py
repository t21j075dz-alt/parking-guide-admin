"""Local admin integration; no credentials or images are persisted to GitHub."""
from pathlib import Path
from urllib import parse, request
import json
import os

PROJECT_URL = "https://gahoqlpuufqjqpyaaykt.supabase.co"
PROFILES = {
    "usb": ("config.json", "home-test-001"),
    "camo": ("config_camo.json", "home-test-001"),
    "home_video": ("config_video_demo.json", "home-video-demo-001"),
    "nikko_video": ("config_nikko_video_demo.json", "nikko-test-001"),
}

def map_facility(facility):
    return "home-test-001" if facility == "home-video-demo-001" else facility

def validate_ids(ids):
    import re
    if (not isinstance(ids, list) or not 1 <= len(ids) <= 999
            or any(not isinstance(x, str) or not re.fullmatch(r"space_[A-Za-z0-9_-]{1,40}", x) for x in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("マップの区画IDが空、重複、または不正です")
    return ids

def validate_profile(config, profile, mode):
    _, facility = PROFILES[profile]
    if config.get("facility_id") != facility:
        raise ValueError("設定と対象施設が一致しません")
    if mode == "live" and profile not in ("usb", "camo"):
        raise ValueError("録画専用設定をライブ判定には使用できません")
    if mode == "video" and profile not in ("home_video", "nikko_video"):
        raise ValueError("録画専用設定を選択してください")
    if mode == "live" and (type(config.get("source")) is not int or config["source"] < 0
                           or config.get("camera_verified_external") is not True):
        raise ValueError("外付けカメラの確認と登録が必要です")
    if mode in ("live", "video", "image") and not config.get("space_zones"):
        raise ValueError("区画の校正が必要です")
    if config.get("allow_unverified_initial_empty"):
        raise ValueError("未確認区画の空き扱いは禁止です")
    if config.get("supabase_url", "").rstrip("/") != PROJECT_URL:
        raise ValueError("接続先が研究用Supabaseと一致しません")

def validate_layout(config, ids):
    allowed = set(validate_ids(ids))
    zones = set(config.get("space_zones") or {})
    if not zones or not zones <= allowed:
        raise ValueError("判定区画IDと管理マップが一致しません。校正・クラウド保存を確認してください")

def verify_cloud_layout(writer, config):
    if writer.url != PROJECT_URL:
        raise ValueError("研究用Supabase以外には送信できません")
    writer._ensure_token()
    facility = map_facility(config["facility_id"])
    query = parse.urlencode({"facility_id": "eq." + facility, "select": "layout_data"})
    req = request.Request(writer.url + "/rest/v1/parking_layouts?" + query,
                          headers={"apikey": writer.key, "Authorization": "Bearer " + writer.access_token})
    with request.urlopen(req, timeout=10) as res:
        rows = json.load(res)
    if len(rows) != 1:
        raise ValueError("クラウドに対象マップがありません")
    layout = rows[0]["layout_data"]
    if layout.get("facilityId") != facility:
        raise ValueError("クラウドマップの施設IDが不一致です")
    validate_layout(config, [o["uid"] for o in layout.get("objects", [])
                            if o.get("objectType") == "parkingSpace" and o.get("cameraCoverage") != "outside"])

def write_preview(directory, image, cv2, filename="preview.jpg"):
    h, w = image.shape[:2]
    if w > 1280:
        image = cv2.resize(image, (1280, max(1, round(h * 1280 / w))))
    ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if ok:
        temp = Path(directory) / (filename + ".tmp")
        temp.write_bytes(data.tobytes())
        try:
            os.replace(temp, Path(directory) / filename)
            return True
        except PermissionError:
            # Windows may have the previous preview open for a read.
            return False
    return False


def compare_saved_rows(expected, actual):
    """Match UID, source, status, and observation timestamp; never trust stale rows."""
    from datetime import datetime
    by_uid = {r.get("space_uid"): r for r in actual}
    def timestamp(value):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    for row in expected:
        got = by_uid.get(row["space_uid"])
        if not got or any(got.get(k) != row.get(k) for k in ("status", "source", "camera_id")):
            return False
        try:
            if timestamp(got["checked_at"]) != timestamp(row["checked_at"]):
                return False
        except (KeyError, TypeError, ValueError, AttributeError):
            return False
    return bool(expected)

def readback_status(writer, rows):
    """Read exactly the same facility from REST after a successful write."""
    writer._ensure_token()
    query = parse.urlencode({"facility_id": "eq." + rows[0]["facility_id"],
                             "select": "space_uid,status,source,camera_id,checked_at"})
    req = request.Request(writer.url + "/rest/v1/parking_live_status?" + query,
                          headers={"apikey": writer.key, "Authorization": "Bearer " + writer.access_token})
    with request.urlopen(req, timeout=4) as res:
        saved = json.load(res)
    return compare_saved_rows(rows, saved)

def approve_preview(control, view, cv2, description, empty_choices=None, selected=None):
    """Wait for a unique browser confirmation; no native window or silent approval."""
    import secrets
    import time
    directory = Path(control)
    key = secrets.token_hex(12)
    # Do not allow approval of an older frame if JPEG generation/replacement fails.
    for _ in range(10):
        if write_preview(directory, view, cv2):
            break
        time.sleep(.05)
    else:
        raise ValueError("確認用の映像を表示できません。録画を開始しません")
    approval = directory / "approval.json"
    pending = directory / "approval.tmp"
    pending.write_text(json.dumps({"id": key, "description": description, "emptyChoices": empty_choices or []}, ensure_ascii=False), encoding="utf-8")
    os.replace(pending, approval)
    try:
        while not (directory / "stop").exists():
            answer = directory / ("approved-" + key)
            if answer.exists():
                if selected is not None:
                    ids = json.loads(answer.read_text(encoding="utf-8") or "[]")
                    allowed = {item["uid"] for item in empty_choices or []}
                    if not isinstance(ids, list) or any(i not in allowed for i in ids):
                        raise ValueError("空き区画を確認できません")
                    selected[:] = ids
                answer.unlink()
                return True
            time.sleep(.1)
        return False
    finally:
        approval.unlink(missing_ok=True)
