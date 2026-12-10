import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import drive_recordings as d

class DriveRecordingTests(unittest.TestCase):
    def test_video_path_and_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"動画.mp4"
            p.write_bytes(b"sample")
            self.assertEqual(d.video_path(str(p)),p.resolve())
            self.assertEqual(d.digest(p),hashlib.sha256(b"sample").hexdigest())
            self.assertEqual(d.digest(p,"md5"),hashlib.md5(b"sample").hexdigest())
            with self.assertRaises(ValueError):
                d.video_path("relative.mp4")
            p.write_bytes(b"")
            with self.assertRaises(ValueError):
                d.video_path(str(p))

    def test_context_and_query_injection(self):
        self.assertEqual(d.valid_context({"facility_id":"home-test-001","camera_id":"camera-1"}),
                         {"facility_id":"home-test-001","camera_id":"camera-1"})
        for value in ["","a' OR true","../data",None,42]:
            with self.assertRaises(ValueError):
                d.valid_context({"facility_id":value,"camera_id":"camera-1"})
            with self.assertRaises(ValueError):
                d.prop("sha256",value if value != None and value != 42 else "'")
        self.assertEqual(d.prop("camera","camera-1"),"appProperties has { key='camera' and value='camera-1' }")

    def test_token_file_replaced_and_owner_path(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(d,"BASE",Path(folder)):
            p=d.owner_dir("bc8ec4f9-d530-4215-a74c-e08ba24f207c")/"token.json"
            d.write_token(p,"first")
            d.write_token(p,"second")
            self.assertEqual(p.read_text(),"second")
            self.assertEqual(list(p.parent.glob("*.tmp")),[])
            with self.assertRaises(ValueError):
                d.owner_dir("../outside")

if __name__ == "__main__":
    unittest.main()
