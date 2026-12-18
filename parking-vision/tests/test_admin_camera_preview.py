"""Camera manager tests use synthetic subprocess results; no camera or cloud."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from admin_camera_preview import CameraManager, validate_camera, DEFAULT_BACKEND, MAX_FRAME_AGE


class CameraManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.manager = CameraManager(self.temp.name)

    def tearDown(self):
        self.manager.close()
        self.temp.cleanup()

    def test_scan_reports_only_cameras_with_frames_and_searches_manual_index(self):
        calls = []
        def probe(command, **kwargs):
            number = int(command[-2])
            calls.append(number)
            if number == 1:
                raise subprocess.TimeoutExpired(command, 4)
            if number not in (2, 12):
                return Mock(returncode=1)
            return Mock(returncode=0, stdout="info\n"+json.dumps(
                {"number":number, "backend":DEFAULT_BACKEND, "width":640, "height":480}))
        with patch("admin_camera_preview.subprocess.run", side_effect=probe):
            self.manager.scan(DEFAULT_BACKEND, extra=12)
            for _ in range(100):
                if not self.manager.status()["scanning"]:
                    break
                time.sleep(.01)
        self.assertEqual(calls, list(range(8))+[12])
        self.assertEqual([c["number"] for c in self.manager.status()["candidates"]], [2, 12])

    def test_preview_is_scoped_and_does_not_serve_stale_images(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.return_value = 0
        with patch("admin_camera_preview.subprocess.Popen", return_value=process):
            key = self.manager.start(2, DEFAULT_BACKEND, "usb", {})
        p = self.manager.preview
        image = p["directory"] / "preview.jpg"
        image.write_bytes(b"test-jpeg")
        self.assertIsNone(self.manager.frame("wrong-key"))
        self.assertIsNone(self.manager.frame(key, "camo"))
        self.assertEqual(self.manager.frame(key), b"test-jpeg")
        old = time.time()-MAX_FRAME_AGE-1
        os.utime(image, (old,old))
        self.assertIsNone(self.manager.frame(key))
        self.manager.stop("wrong-key")
        self.assertEqual(self.manager.status()["preview"]["id"], key)
        self.manager.stop(key)
        self.assertIsNone(self.manager.status()["preview"])
        self.assertFalse(p["directory"].exists())
        process.wait.assert_called()

    def test_camera_index_validation(self):
        for value in (True, -1, 100, "1", 1.5):
            with self.assertRaises(ValueError):
                validate_camera(value,DEFAULT_BACKEND)
        with self.assertRaises(ValueError):
            validate_camera(0,"other")

    def test_cannot_open_during_scan_or_recording_profile(self):
        self.manager.scanning = True
        with self.assertRaises(ValueError):
            self.manager.start(0,DEFAULT_BACKEND,"usb",{})
        self.manager.scanning = False
        with self.assertRaises(ValueError):
            self.manager.start(0,DEFAULT_BACKEND,"home_video",{})


if __name__ == "__main__":
    unittest.main()
