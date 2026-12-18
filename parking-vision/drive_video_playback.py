"""Authenticated, loopback-only playback of a verified Drive cache file.

An HTML video element cannot supply the existing administrator Authorization
header. A short-lived capability and a separate HttpOnly/SameSite cookie are
issued only after the controller verifies the operator and downloads the
selected catalog entry. Neither a local path nor an OAuth token is exposed.
"""
from pathlib import Path
import re
import secrets
import threading
import time
from http.cookies import CookieError, SimpleCookie

PREFIX = "/api/vision/drive/media/"
COOKIE_NAME = "parking_video"
TTL = 60 * 60
MIME = {".mp4":"video/mp4", ".mov":"video/quicktime", ".webm":"video/webm",
        ".mkv":"video/x-matroska", ".avi":"video/x-msvideo"}


class Playback:
    def __init__(self):
        self.lock = threading.RLock()
        self.current = None

    def grant(self, path, access):
        file = Path(path).resolve(strict=True)
        if not file.is_file() or file.suffix.lower() not in MIME or not access:
            raise ValueError("再生できる動画を確認できません")
        st = file.stat()
        if st.st_size <= 0:
            raise ValueError("動画が空です")
        ticket, cookie = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        with self.lock:
            self.current = {"id":ticket, "cookie":cookie, "access":access, "path":file,
                            "size":st.st_size, "mtime":st.st_mtime_ns, "expires":time.monotonic()+TTL}
        return {"id":ticket, "url":PREFIX+ticket}, (
            f"{COOKIE_NAME}={cookie}; Path={PREFIX}; HttpOnly; SameSite=Strict; Max-Age={TTL}")

    def clear(self, ticket=None):
        with self.lock:
            if self.current and (ticket is None or ticket == self.current["id"]):
                self.current = None

    def get(self, ticket, cookie_header, verify):
        try:
            cookies = SimpleCookie()
            cookies.load(cookie_header or "")
            cookie = cookies[COOKIE_NAME].value if COOKIE_NAME in cookies else ""
            if not re.fullmatch(r"[A-Za-z0-9_-]{43}",cookie):
                return None
        except (CookieError, ValueError, TypeError):
            return None
        with self.lock:
            p = self.current
            if p and p["expires"] < time.monotonic():
                self.current = None
                return None
            if (not p or
                not secrets.compare_digest(ticket, p["id"]) or
                not secrets.compare_digest(cookie, p["cookie"])):
                return None
        if not verify(p["access"]):
            self.clear(ticket)
            return None
        try:
            st = p["path"].stat()
            if st.st_size != p["size"] or st.st_mtime_ns != p["mtime"]:
                self.clear(ticket)
                return None
        except OSError:
            self.clear(ticket)
            return None
        with self.lock:
            return p if self.current is p else None

    def active(self, playback):
        with self.lock:
            return self.current is playback and playback["expires"] >= time.monotonic()


def byte_range(header, size):
    """Return (status, start, end) for a single HTTP bytes range."""
    if not header:
        return 200, 0, size-1
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", header.strip())
    if not match or not any(match.groups()):
        raise ValueError("invalid range")
    start, end = match.groups()
    if not start:
        suffix = int(end)
        if suffix <= 0:
            raise ValueError("invalid suffix")
        return 206, max(0,size-suffix), size-1
    first = int(start)
    last = min(size-1,int(end)) if end else size-1
    if first >= size or first > last:
        raise ValueError("unsatisfiable range")
    return 206, first, last


def send_video(handler, playback, head_only=False, active=lambda _:True):
    """Stream, not buffer, the requested byte range."""
    size = playback["size"]
    try:
        code, start, end = byte_range(handler.headers.get("Range"),size)
    except ValueError:
        handler.send_response(416)
        handler.send_header("Content-Range",f"bytes */{size}")
        handler.send_header("Content-Length","0")
        handler.send_header("Cache-Control","no-store")
        handler.end_headers()
        return
    try:
        source = playback["path"].open("rb")
    except OSError:
        handler.send_error(404)
        return
    with source:
        handler.send_response(code)
        handler.send_header("Content-Type",MIME[playback["path"].suffix.lower()])
        handler.send_header("Content-Length",str(end-start+1))
        handler.send_header("Accept-Ranges","bytes")
        if code == 206:
            handler.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        handler.send_header("Cache-Control","no-store")
        handler.send_header("Cross-Origin-Resource-Policy","same-origin")
        handler.send_header("X-Content-Type-Options","nosniff")
        handler.send_header("X-Frame-Options","DENY")
        handler.send_header("Referrer-Policy","no-referrer")
        handler.end_headers()
        if head_only:
            return
        source.seek(start)
        remaining = end-start+1
        try:
            while remaining and active(playback):
                chunk = source.read(min(256*1024,remaining))
                if not chunk:
                    break
                handler.wfile.write(chunk)
                remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
