"""Public readback and publication state are tested without a database."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, Mock
from guidance_publish import public_status, set_live_visibility, write_guidance_state


class GuidancePublicationTest(unittest.TestCase):
    def setUp(self):
        self.writer=SimpleNamespace(url="https://example.test",key="public",access_token="signed-admin",_ensure_token=Mock())
        self.row={"facility_id":"nikko-test-001","space_uid":"s1","status":"available","source":"recorded_video_demo","camera_id":"nikko-recording-01","occupancy_phase":"available","checked_at":"2026-12-18T00:00:00Z"}

    def response(self,rows):
        return io.BytesIO(json.dumps(rows).encode())

    def test_anon_readback_and_matching_fresh_data(self):
        with patch("guidance_publish.request.urlopen",side_effect=[self.response([{"facility_id":"nikko-test-001"}]),self.response([dict(self.row,checked_at="2026-12-18T00:00:00+00:00")])]) as read:
            self.assertEqual(public_status(self.writer,[self.row]),{"visible":True,"confirmed":1,"available":1,"total":1})
            for call in read.call_args_list:
                headers=call.args[0].headers
                self.assertEqual(headers["Apikey"],"public")
                self.assertNotIn("Authorization",headers)

    def test_other_camera_or_old_timestamp_not_confirmed(self):
        for changes in ({"camera_id":"other"},{"source":"yolo"},{"checked_at":"2026-12-17T23:59:00Z"},{"occupancy_phase":"stopped"}):
            with patch("guidance_publish.request.urlopen",side_effect=[self.response([{}]),self.response([dict(self.row,**changes)])]):
                self.assertEqual(public_status(self.writer,[self.row])["confirmed"],0)

    def test_hidden_and_live_visibility_boundary(self):
        with patch("guidance_publish.request.urlopen",return_value=self.response([])) as read:
            self.assertFalse(public_status(self.writer,[self.row])["visible"])
            self.assertEqual(read.call_count,1)
        with self.assertRaises(ValueError):
            set_live_visibility(self.writer,True,"nikko-test-001")
        with patch("guidance_publish.request.urlopen",return_value=self.response([{"facility_id":"home-test-001","is_published":False}])) as read:
            set_live_visibility(self.writer,False,"home-test-001")
            self.assertEqual(read.call_args.args[0].headers["Authorization"],"Bearer signed-admin")

    def test_guidance_state_is_atomic_and_readable(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_guidance_state(Path(tmp),"active",available=2,total=4)
            data=json.loads((Path(tmp)/"guidance.json").read_text())
            self.assertEqual(data["available"],2)
            self.assertEqual(data["state"],"active")
            self.assertNotIn("access_token",data)
