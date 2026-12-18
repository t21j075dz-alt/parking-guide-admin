"""Private Google Drive recordings for the loopback admin server.
No Drive sharing changes; Google credentials never enter Supabase.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from urllib import request, error, parse
from datetime import datetime
from contextlib import contextmanager

SCOPES = ["https://www.googleapis.com/auth/drive.file"]
EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
CHUNK = 8 * 1024 * 1024
BASE = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ParkingResearchDrive"
MUTEX = threading.Lock()
STATUS = {}
TABLE = "parking_drive_recordings"


# Only display allowlisted reasons, numerical HTTP status and fixed recovery
# instructions. Google exceptions may contain tokens, email addresses or URLs.
DRIVE_REASONS = {
    "accessNotConfigured": "Google CloudでGoogle Drive APIを有効にしてください。",
    "SERVICE_DISABLED": "Google CloudでGoogle Drive APIを有効にしてください。",
    "authError": "Google認証が無効です。接続設定から再認証してください。",
    "UNAUTHENTICATED": "Google認証が無効です。接続設定から再認証してください。",
    "invalid_grant": "Google認証の期限切れ・取消などが考えられます。再接続してください。",
    "invalid_client": "Google Cloudのデスクトップ用OAuthクライアントと認証JSONを確認してください。",
    "access_denied": "Google認証が拒否されました。テストユーザーと承認内容を確認してください。",
    "insufficientPermissions": "Driveのアクセス権限が不足しています。再接続してDriveの権限を許可してください。",
    "ACCESS_TOKEN_SCOPE_INSUFFICIENT": "Driveのアクセス権限が不足しています。再接続してDriveの権限を許可してください。",
    "insufficientFilePermissions": "保存先への書き込み権限がありません。Driveの保存先を確認してください。",
    "storageQuotaExceeded": "Google Driveの保存容量が不足しています。",
    "rateLimitExceeded": "Google Driveの利用制限に達しました。時間をおいて再試行してください。",
    "userRateLimitExceeded": "Google Driveの利用制限に達しました。時間をおいて再試行してください。",
    "dailyLimitExceeded": "Google Driveの利用制限に達しました。時間をおいて再試行してください。",
    "notFound": "Google Driveの対象ファイル・フォルダが見つかりません。",
    "badRequest": "Google Drive APIへのリクエストが不正です。アプリを更新してください。",
    "invalid": "Google Drive APIへのリクエストが不正です。アプリを更新してください。",
}

def safe_drive_error(exc, stage):
    status = getattr(getattr(exc, "resp", None), "status", None)
    status = status if isinstance(status, int) and 100 <= status <= 599 else None
    candidates = []
    # HttpError.content and OAuth error response objects are untrusted.
    # Never return any provider messages or unknown reason values.
    sources = [getattr(exc, "content", None), *getattr(exc, "args", ())]
    for source in sources:
        if isinstance(source, (bytes, str)):
            if source in DRIVE_REASONS:
                candidates.append(source)
            try:
                source = json.loads(source)
            except (TypeError, ValueError):
                continue
        if not isinstance(source, dict):
            continue
        detail = source.get("error", source)
        if isinstance(detail, str):
            candidates.append(detail)
            continue
        if not isinstance(detail, dict):
            continue
        for key in ("reason", "status"):
            candidates.append(detail.get(key))
        for key in ("errors", "details"):
            entries = detail.get(key, [])
            if isinstance(entries, list):
                candidates.extend(item.get("reason") for item in entries if isinstance(item, dict))
    candidates.append(getattr(exc, "error", None))
    reason = next((r for r in candidates if isinstance(r, str) and r in DRIVE_REASONS), None)
    if reason:
        hint = DRIVE_REASONS[reason]
    elif status == 401:
        hint = "Google認証をやり直してください。"
    elif status == 403:
        hint = "Google Drive APIの有効化、アカウントの権限、空き容量を確認してください。"
    elif status == 429 or (status is not None and status >= 500):
        hint = "時間をおいて再試行してください。"
    elif status == 400:
        hint = "アプリを更新して再試行してください。"
    elif isinstance(exc, TimeoutError) or type(exc).__name__ in ("ConnectTimeout", "ReadTimeout", "TransportError", "ServerNotFoundError", "ConnectionError"):
        hint = "ネットワーク接続を確認し、再試行してください。"
    elif isinstance(exc, OSError):
        hint = "研究PCのファイル・保存先・通信設定を確認してください。"
    else:
        hint = "接続設定とアプリのバージョンを確認してください。"
    exception_codes = {
        "RefreshError", "AccessDeniedError", "InvalidGrantError", "InvalidClientError",
        "TransportError", "TimeoutError", "ValueError", "InvalidScopeError", "Warning",
        "FileNotFoundError", "PermissionError", "OSError", "TypeError", "KeyError",
    }
    code = " / ".join(part for part in (f"HTTP {status}" if status else None,
        reason or (type(exc).__name__ if type(exc).__name__ in exception_codes else None)) if part)
    return f"{stage}に失敗しました" + (f"（{code}）" if code else "") + "。" + hint

@contextmanager
def drive_stage(stage):
    try:
        yield
    except Exception as exc:
        raise ValueError(safe_drive_error(exc, stage)) from None

def set_status(owner, message, percent=None):
    STATUS[owner] = {"message": message, "percent": percent}

def owner_dir(owner):
    p = BASE / str(uuid.UUID(owner))
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    return p

def digest(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()

def write_token(path, value):
    tmp = path.with_name("token-" + uuid.uuid4().hex + ".tmp")
    try:
        with os.fdopen(os.open(tmp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
            f.write(value)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)

class Catalog:
    def __init__(self, project, key, token):
        self.project, self.key, self.token = project, key, token
        self.owner = str(uuid.UUID(self.call("/auth/v1/user")["id"]))

    def call(self, path, body=None, method=None, prefer=None):
        headers = {"apikey": self.key, "Authorization": "Bearer " + self.token, "Content-Type": "application/json"}
        if prefer:
            headers["Prefer"] = prefer
        req = request.Request(self.project + path, headers=headers,
            data=json.dumps(body).encode() if body is not None else None, method=method)
        try:
            with request.urlopen(req, timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else None
        except error.HTTPError as exc:
            raise ValueError("Supabaseへの接続・登録に失敗しました (HTTP %d)。再ログインして再試行してください。" % exc.code) from None

    def rows(self, **filters):
        query = {"select": "*", "order": "created_at.desc,id.desc"}
        query.update({k: "eq." + str(v) for k, v in filters.items()})
        rows = []
        for offset in range(0, 100000, 200):
            page = self.call("/rest/v1/" + TABLE + "?" + parse.urlencode(dict(query, limit=200, offset=offset)))
            rows.extend(page)
            if len(page) < 200:
                return rows
        raise ValueError("録画件数の上限を超えました")

    def add(self, row):
        return self.call("/rest/v1/" + TABLE + "?on_conflict=owner_id,google_account,facility_id,camera_id,sha256",
                         row, "POST", "resolution=ignore-duplicates,return=representation")

    def remove(self, row_id):
        self.call("/rest/v1/" + TABLE + "?" + parse.urlencode({"id": "eq." + row_id}), method="DELETE")

def libraries():
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload
        return Credentials, Request, InstalledAppFlow, build, MediaFileUpload, MediaIoBaseDownload
    except ImportError:
        raise ValueError("Google Drive用ライブラリがありません。研究用Pythonで requirements-drive.txt をインストールしてください。") from None

def connect(directory, config=None):
    Credentials, Request, Flow, build, _, _ = libraries()
    token = directory / "token.json"
    if config is not None:
        if not isinstance(config, dict) or not isinstance(config.get("installed"), dict):
            raise ValueError("デスクトップアプリ用の認証JSONを選択してください")
        installed = config["installed"]
        if (installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
                or installed.get("token_uri") != "https://oauth2.googleapis.com/token"
                or not str(installed.get("client_id", "")).endswith(".apps.googleusercontent.com")):
            raise ValueError("Google Cloudで発行したデスクトップアプリ用JSONを選択してください")
        with drive_stage("GoogleのOAuth認証"):
            flow = Flow.from_client_config(config, SCOPES, autogenerate_code_verifier=True)
            creds = flow.run_local_server(host="127.0.0.1", port=0, timeout_seconds=180, prompt="consent")
    else:
        if not token.exists():
            raise ValueError("先にGoogle Driveに接続してください")
        with drive_stage("保存済みGoogle認証の読み込み・更新"):
            creds = Credentials.from_authorized_user_file(str(token), SCOPES)
            if not creds.valid and creds.refresh_token:
                creds.refresh(Request())
    if not creds.valid:
        raise ValueError("Google認証が無効です。JSONを選び直して接続してください")
    granted = getattr(creds, "granted_scopes", None)
    if granted is not None and not set(SCOPES).issubset(granted):
        raise ValueError("Google Driveの権限が許可されていません。再接続してDriveの権限を許可してください")
    with drive_stage("Google認証情報の研究PCへの保存"):
        serialized = creds.to_json()
        if not token.exists() or token.read_text(encoding="utf-8") != serialized:
            write_token(token, serialized)
    with drive_stage("Google Drive APIの初期化・アカウント確認"):
        service = build("drive", "v3", credentials=creds, cache_discovery=False)
        about = service.about().get(fields="user(permissionId,emailAddress),storageQuota(limit,usage)").execute(num_retries=2)
    if not about.get("user", {}).get("permissionId"):
        raise ValueError("Googleアカウントを確認できません")
    return service, about

def list_drive(service, query):
    files, page = [], None
    while True:
        # googleapiclient's discovery-generated methods use Drive's camelCase
        # parameter names, including pageSize and pageToken.
        result = service.files().list(q=query, spaces="drive", pageSize=100,
            fields="nextPageToken,files(id,name,size,md5Checksum,appProperties,trashed)",
            pageToken=page).execute(num_retries=2)
        files.extend(result.get("files", []))
        page = result.get("nextPageToken")
        if not page:
            return files

def prop(key, value):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(value)):
        raise ValueError("録画の識別子が不正です")
    return "appProperties has { key='%s' and value='%s' }" % (key, value)

def folder(service, owner):
    matches = list_drive(service, "trashed = false and mimeType = 'application/vnd.google-apps.folder' and " + prop("parkingOwner", owner))
    if matches:
        return matches[0]["id"]
    return service.files().create(body={"name":"Parking Research - 録画データ",
        "mimeType":"application/vnd.google-apps.folder", "appProperties":{"parkingOwner":owner}},
        fields="id").execute(num_retries=2)["id"]

def drive_link(file_id, is_folder=False):
    if not isinstance(file_id,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}",file_id):
        raise ValueError("Google Driveの識別子が不正です")
    return ("https://drive.google.com/drive/folders/" if is_folder else
            "https://drive.google.com/file/d/") + file_id + ("" if is_folder else "/view")

def storage_info(service, owner):
    with drive_stage("Google Drive録画保存フォルダの検索・作成"):
        folder_id = folder(service, owner)
    with drive_stage("Google Drive録画保存フォルダの情報確認"):
        meta = service.files().get(fileId=folder_id,
            fields="id,name,mimeType,trashed,appProperties,shared,permissions(type,role)").execute(num_retries=2)
    if (meta.get("trashed") or meta.get("mimeType")!="application/vnd.google-apps.folder"
            or meta.get("appProperties",{}).get("parkingOwner")!=owner):
        raise ValueError("録画保存フォルダを確認できません")
    # Never change the sharing settings of an existing folder. Refuse a folder
    # exposed to anyone/a domain rather than putting research video into it.
    if any(permission.get("type") in ("anyone","domain") for permission in meta.get("permissions",[])):
        raise ValueError("録画保存フォルダが一般・組織公開されています。Driveで共有設定を確認してください")
    if meta.get("shared") and not meta.get("permissions"):
        raise ValueError("録画保存フォルダの共有範囲を確認できません")
    return {"id":folder_id,"name":meta.get("name") or "Parking Research - 録画データ",
            "url":drive_link(folder_id,True),"shared":bool(meta.get("shared"))}

def video_path(raw):
    p = Path(str(raw).strip().strip('"'))
    if not p.is_absolute() or p.suffix.lower() not in EXT or not p.is_file() or p.stat().st_size <= 0:
        raise ValueError("研究PC内の録画ファイルの絶対パスを指定してください")
    return p.resolve()

def valid_context(data):
    result = {}
    for k in ("facility_id", "camera_id"):
        v = data.get(k)
        if not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", v):
            raise ValueError("施設とカメラを選択してください")
        result[k] = v
    return result

def upload(service, cat, account, data):
    _, _, _, _, MediaFileUpload, _ = libraries()
    ctx = valid_context(data)
    path = video_path(data.get("path", ""))
    size = path.stat().st_size
    set_status(cat.owner, "ファイルを照合中")
    sha = digest(path)
    md5 = digest(path, "md5")  # Drive integrity checksum, not authentication
    filters = dict(ctx, google_account=account, sha256=sha)
    old = cat.rows(**filters)
    if old:
        try:
            meta = service.files().get(fileId=old[0]["drive_file_id"],fields="id,trashed,size,md5Checksum,appProperties").execute(num_retries=2)
            if not meta.get("trashed") and meta.get("size") == str(size) and meta.get("md5Checksum") == md5 and meta.get("appProperties",{}).get("sha256") == sha:
                return old[0]
        except Exception:
            pass
        raise ValueError("同じ動画の登録がありますがDrive上の状態を確認できません。登録済み動画を確認してください")
    captured = data.get("captured_at") or None
    if captured:
        parsed = datetime.fromisoformat(captured)
        if parsed.tzinfo is None:
            raise ValueError("撮影日時のタイムゾーンが必要です")
    props = {"sha256":sha, "owner":cat.owner, "facility":ctx["facility_id"], "camera":ctx["camera_id"]}
    query = "trashed = false and " + " and ".join(prop(k,v) for k,v in props.items())
    matches = [f for f in list_drive(service, query) if f.get("size") == str(size) and f.get("md5Checksum") == md5]
    if matches:
        file_id = matches[0]["id"]  # recover after catalog-write failure
    else:
        storage = storage_info(service, cat.owner)
        if storage["shared"]:
            raise ValueError("録画保存フォルダが共有されています。共有設定を確認してから登録してください")
        parent = storage["id"]
        media = MediaFileUpload(str(path), chunksize=CHUNK, resumable=True)
        req = service.files().create(body={"name":path.name,"parents":[parent],"appProperties":props}, media_body=media, fields="id,size,md5Checksum")
        result = None
        while result is None:
            progress, result = req.next_chunk(num_retries=3)
            if progress:
                set_status(cat.owner, "アップロード中", int(progress.progress()*100))
        file_id = result["id"]
        if result.get("size") != str(size) or result.get("md5Checksum") != md5:
            raise ValueError("アップロードした動画の照合に失敗しました。元動画が変更されていないことを確認してください")
    if path.stat().st_size != size or digest(path) != sha:
        raise ValueError("転送中に元動画が変化しました。録画を停止して再登録してください")
    set_status(cat.owner, "録画情報を登録中", 100)
    cat.add(dict(ctx, google_account=account, sha256=sha, drive_file_id=file_id,
                 file_name=path.name, file_size=size, captured_at=captured))
    rows = cat.rows(**filters)
    if not rows:
        raise ValueError("動画情報の登録を確認できません。再試行してください")
    return rows[0]

def get_row(cat, account, row_id):
    try:
        row_id = str(uuid.UUID(row_id))
    except (TypeError, ValueError, AttributeError):
        raise ValueError("録画を選択してください") from None
    rows = cat.rows(id=row_id, google_account=account)
    if len(rows) != 1:
        raise ValueError("このGoogleアカウントで利用できる録画ではありません")
    return rows[0]

def download(service, cat, account, directory, row):
    _, _, _, _, _, MediaIoBaseDownload = libraries()
    suffix = Path(row["file_name"]).suffix.lower()
    sha = row["sha256"]
    if suffix not in EXT or not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("録画情報が不正です")
    cache = directory / "cache"
    cache.mkdir(mode=0o700, exist_ok=True)
    account_hash = hashlib.sha256(account.encode()).hexdigest()[:16]
    target = cache / (account_hash + "-" + sha + suffix)
    size = int(row["file_size"])
    meta = service.files().get(fileId=row["drive_file_id"],fields="id,trashed,size,appProperties").execute(num_retries=2)
    if meta.get("trashed") or meta.get("size") != str(size) or meta.get("appProperties",{}).get("sha256") != sha:
        raise ValueError("Drive上の元動画が削除または変更されています")
    if target.is_file() and target.stat().st_size == size and digest(target) == sha:
        return str(target)
    if shutil.disk_usage(cache).free < size + 100*1024*1024:
        raise ValueError("PCの空き容量が不足しています")
    tmp = target.with_name(target.name + ".part")
    try:
        with tmp.open("wb") as f:
            downloader = MediaIoBaseDownload(f, service.files().get_media(fileId=row["drive_file_id"]), chunksize=CHUNK)
            done = False
            while not done:
                progress, done = downloader.next_chunk(num_retries=3)
                if progress:
                    set_status(cat.owner, "ダウンロード中", int(progress.progress()*100))
        if tmp.stat().st_size != size or digest(tmp) != sha:
            raise ValueError("動画の照合に失敗しました。再ダウンロードしてください")
        os.replace(tmp, target)
        return str(target)
    finally:
        tmp.unlink(missing_ok=True)

def handle(action, data, project, key, token, running):
    cat = Catalog(project, key, token)
    if action == "progress":
        return STATUS.get(cat.owner, {"message":"待機中","percent":None})
    if not MUTEX.acquire(blocking=False):
        raise ValueError("別のGoogle Drive操作が実行中です")
    try:
        directory = owner_dir(cat.owner)
        if action == "pick":
            if running():
                raise ValueError("判定を停止してから動画を選択してください")
            multiple = data.get("multiple") is True
            dialog = "askopenfilenames" if multiple else "askopenfilename"
            code = ("import tkinter as t; from tkinter import filedialog; import json; "
                    "r=t.Tk(); r.withdraw(); r.attributes('-topmost',True); "
                    f"p=filedialog.{dialog}(title='録画動画を選択',filetypes=[('動画','*.mp4 *.mov *.avi *.mkv *.webm')]); "
                    + ("print(json.dumps(list(p),ensure_ascii=False)); " if multiple else "print(p); ")
                    + "r.destroy()")
            result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                    encoding="utf-8", timeout=180, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            if result.returncode:
                raise ValueError("ファイル選択を開けません。絶対パスを直接入力してください")
            if multiple:
                try:
                    paths=json.loads(result.stdout.strip())
                except (TypeError,ValueError):
                    raise ValueError("選択した動画を読み取れません") from None
                if not isinstance(paths,list) or len(paths)>100 or any(not isinstance(p,str) for p in paths):
                    raise ValueError("一度に選択できる録画は100本までです")
                return {"paths":list(dict.fromkeys(str(video_path(p)) for p in paths))}
            return {"path": str(video_path(result.stdout.strip())) if result.stdout.strip() else ""}
        if action == "disconnect":
            (directory / "token.json").unlink(missing_ok=True)
            return {"ok":True}
        if action == "status" and not (directory / "token.json").exists():
            return {"connected":False}
        if action == "connect":
            set_status(cat.owner, "ブラウザーでGoogle認証を完了してください")
        service, about = connect(directory, data.get("credentials") if action == "connect" else None)
        account = about["user"]["permissionId"]
        if action in ("status","connect"):
            return {"connected":True,"email":about["user"].get("emailAddress",""),"quota":about.get("storageQuota",{}),
                    "folder":storage_info(service,cat.owner)}
        if action == "list":
            return {"rows":[dict(row,view_url=drive_link(row["drive_file_id"])) for row in cat.rows(google_account=account)]}
        if running():
            raise ValueError("判定・校正を停止してから操作してください")
        if action == "upload":
            return {"row":upload(service,cat,account,data)}
        if action in ("download","playback"):
            row = get_row(cat,account,data.get("id"))
            ctx = valid_context(data)
            if any(row[k] != v for k,v in ctx.items()):
                raise ValueError("録画の施設・カメラと選択中の設定が一致しません")
            return {"path":download(service,cat,account,directory,row),"row":row}
        if action == "delete":
            row = get_row(cat,account,data.get("id"))
            meta = service.files().get(fileId=row["drive_file_id"],fields="id,trashed,appProperties").execute(num_retries=2)
            props = meta.get("appProperties",{})
            if any(props.get(k) != v for k,v in {"owner":cat.owner,"sha256":row["sha256"],"facility":row["facility_id"],"camera":row["camera_id"]}.items()):
                raise ValueError("削除対象の録画情報が一致しません")
            # Trash only: recoverable in Drive; never permanently delete.
            service.files().update(fileId=row["drive_file_id"],body={"trashed":True}).execute(num_retries=2)
            cat.remove(row["id"])
            return {"ok":True}
        if action == "clear-cache":
            cache = directory / "cache"
            if cache.exists():
                shutil.rmtree(cache)
            return {"ok":True}
        raise ValueError("不明なGoogle Drive操作です")
    finally:
        set_status(cat.owner, "待機中")
        MUTEX.release()
