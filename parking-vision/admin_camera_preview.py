"""Local camera discovery and raw preview, independent from the YOLO job.

Camera indices are backend-dependent. Neither a successful probe nor an index
establishes whether a device is an external/USB/Camo camera.
"""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from admin_vision_contract import write_preview
from camera_profiles import capture_preferences
from camera_recording import open_camera

BACKENDS = ("dshow", "msmf", "auto")
DEFAULT_BACKEND = "dshow" if os.name == "nt" else "auto"
PROBE_TIMEOUT = 4
PREVIEW_LEASE = 10
MAX_FRAME_AGE = 3
SCRIPT = Path(__file__).resolve()


def validate_camera(number, backend):
    if type(number) is not int or not 0 <= number <= 99 or backend not in BACKENDS:
        raise ValueError("カメラ番号・接続方式が不正です")
    if os.name != "nt" and backend != "auto":
        raise ValueError("このOSでは自動接続を選択してください")
    return number, backend


def read_frame(camera, attempts=5):
    for _ in range(attempts):
        ok, frame = camera.read()
        if ok and frame is not None and frame.size:
            return frame
        time.sleep(.05)
    return None


def probe_worker(number, backend):
    import cv2
    camera = open_camera(cv2, number, backend)
    try:
        frame = read_frame(camera) if camera.isOpened() else None
        if frame is None:
            return 1
        height, width = frame.shape[:2]
        # open_camera may print diagnostics; only the last line is JSON.
        print(json.dumps({"number": number, "backend": backend,
                          "width": width, "height": height}), flush=True)
        return 0
    finally:
        camera.release()


def preview_worker(number, backend, directory):
    import cv2
    directory = Path(directory)
    cfg = json.loads((directory / "settings.json").read_text(encoding="utf-8"))
    width, height, fps = capture_preferences(cfg)
    camera = open_camera(cv2, number, backend, cfg.get("camera_manual_exposure"),
                         width, height, fps)
    try:
        if not camera.isOpened():
            return 1
        while not (directory / "stop").exists():
            frame = read_frame(camera)
            if frame is None:
                return 1
            write_preview(directory, frame, cv2)
            # Raw preview is not a recording or a YOLO inference stream.
            time.sleep(.10)
        return 0
    finally:
        camera.release()


class CameraManager:
    def __init__(self, work):
        self.work = Path(work)
        self.lock = threading.RLock()
        self.scanning = False
        self.candidates = []
        self.error = ""
        self.preview = None
        self.closed = False

    def scan(self, backend, extra=None):
        validate_camera(0, backend)
        if extra is not None:
            validate_camera(extra, backend)
        with self.lock:
            if self.scanning:
                raise ValueError("カメラを検索中です")
            self._stop_locked()
            self.scanning = True
            self.candidates = []
            self.error = ""
            numbers = sorted(set(range(8)) | ({extra} if extra is not None else set()))
            threading.Thread(target=self._scan, args=(numbers, backend), daemon=True).start()

    def _scan(self, numbers, backend):
        try:
            for number in numbers:
                with self.lock:
                    if self.closed:
                        break
                try:
                    result = subprocess.run([sys.executable, str(SCRIPT), "probe", str(number), backend],
                                            capture_output=True, text=True, encoding="utf-8",
                                            errors="replace", timeout=PROBE_TIMEOUT)
                    if result.returncode:
                        continue
                    row = json.loads(result.stdout.strip().splitlines()[-1])
                    if row["number"] == number and row["backend"] == backend:
                        with self.lock:
                            self.candidates.append(row)
                except (subprocess.TimeoutExpired, OSError, ValueError, KeyError, IndexError):
                    continue
        finally:
            with self.lock:
                self.scanning = False
                if not self.candidates:
                    self.error = "映像を取得できるカメラが見つかりません。接続・使用中のアプリ・接続方式を確認してください。"

    def start(self, number, backend, profile, config):
        validate_camera(number, backend)
        if profile not in ("usb", "camo"):
            raise ValueError("ライブカメラの入力設定を選択してください")
        with self.lock:
            if self.scanning:
                raise ValueError("カメラ検索が完了するまでお待ちください")
            self._stop_locked()
            self.error = ""
            directory = Path(tempfile.mkdtemp(prefix="camera-preview-", dir=self.work))
            try:
                settings = {k: config[k] for k in ("camera_capture_width", "camera_capture_height",
                            "camera_capture_fps", "camera_manual_exposure") if k in config}
                capture_preferences(settings)
                (directory / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
                process = subprocess.Popen([sys.executable, str(SCRIPT), "preview", str(number), backend,
                                            str(directory)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                shutil.rmtree(directory, ignore_errors=True)
                raise
            state = {"id": secrets.token_hex(16), "process": process, "directory": directory,
                     "number": number, "backend": backend, "profile": profile,
                     "lease": time.monotonic() + PREVIEW_LEASE}
            self.preview = state
            threading.Thread(target=self._watch, args=(state,), daemon=True).start()
            return state["id"]

    def _watch(self, state):
        while True:
            time.sleep(.25)
            with self.lock:
                if self.preview is not state:
                    return
                if state["process"].poll() is not None:
                    self._stop_locked()
                    self.error = "カメラ映像を取得できません。接続・使用中のアプリを確認してください。"
                    return
                if time.monotonic() > state["lease"]:
                    self._stop_locked()
                    self.error = "プレビューを終了しました。再表示できます。"
                    return

    def _stop_locked(self):
        state = self.preview
        if state is None:
            return
        process = state["process"]
        directory = state["directory"]
        (directory / "stop").touch()
        if process.poll() is None:
            try:
                process.wait(timeout=.7)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        self.preview = None
        shutil.rmtree(directory, ignore_errors=True)

    def stop(self, preview_id=None):
        with self.lock:
            if self.preview and (preview_id is None or preview_id == self.preview["id"]):
                self._stop_locked()

    def close(self):
        with self.lock:
            self.closed = True
            self._stop_locked()

    def status(self):
        with self.lock:
            p = self.preview
            return {"scanning": self.scanning, "candidates": list(self.candidates),
                    "defaultBackend": DEFAULT_BACKEND, "backends": list(BACKENDS) if os.name == "nt" else ["auto"],
                    "error": self.error, "preview": {k:p[k] for k in ("id","number","backend","profile")} if p else None}

    def frame(self, preview_id, profile=None):
        with self.lock:
            p = self.preview
            if not p or preview_id != p["id"] or (profile is not None and profile != p["profile"]):
                return None
            p["lease"] = time.monotonic() + PREVIEW_LEASE
            try:
                path = p["directory"] / "preview.jpg"
                if time.time() - path.stat().st_mtime <= MAX_FRAME_AGE:
                    return path.read_bytes()
            except OSError:
                pass
            return None


if __name__ == "__main__":
    mode, number, backend, *args = sys.argv[1:]
    number, backend = validate_camera(int(number), backend)
    if mode == "probe":
        raise SystemExit(probe_worker(number, backend))
    if mode == "preview" and len(args) == 1:
        raise SystemExit(preview_worker(number, backend, args[0]))
    raise SystemExit(2)
