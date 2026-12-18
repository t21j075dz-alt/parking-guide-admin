import json
from pathlib import Path
import tempfile
import unittest
import zipfile
from admin_vision_bundle import build_bundle
class TransferTest(unittest.TestCase):
    def test_only_allowlisted_files_and_sanitized_model_settings(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);vision=root/"parking-vision";vision.mkdir();work=root/"work";work.mkdir()
            (root/"sync-config.js").write_text('publishableKey: "sb_publishable_test"',encoding="utf-8")
            (root/"index.html").write_text("source",encoding="utf-8")
            (vision/"transfer-source-files.json").write_text(json.dumps(["index.html","sync-config.js","parking-vision/transfer-source-files.json"]))
            (vision/"model.pt").write_bytes(b"model")
            (vision/"personal.mp4").write_bytes(b"private recording")
            (vision/"config.json").write_text(json.dumps({"facility_id":"home-test-001","camera_id":"home-camera","source":0,"vehicle_model":"model.pt","obstacle_model":"missing.pt","password":"secret","service_role_key":"secret","publishable_key":"secret","space_zones":{"space_001":[[0,0],[1,0],[1,1],[0,1]]},"camera_verified_external":True}),encoding="utf-8")
            archive=build_bundle(root,vision,work)
            with zipfile.ZipFile(archive) as z:
                self.assertNotIn("parking-vision/personal.mp4",z.namelist())
                cfg=json.loads(z.read("parking-vision/config.json"))
                self.assertNotIn("password",cfg);self.assertNotIn("service_role_key",cfg)
                self.assertEqual(cfg["publishable_key"],"sb_publishable_test")
                self.assertEqual(cfg["source"],-1);self.assertFalse(cfg["camera_verified_external"])
                self.assertIn("parking-vision/"+cfg["vehicle_model"],z.namelist())
                manifest=json.loads(z.read("TRANSFER-MANIFEST.json"))
                self.assertEqual(manifest["missing_models"][0]["filename"],"missing.pt")

    def test_nikko_fixed_camera_calibration_and_roi_survive_transfer(self):
        from nikko_video_config import checked_ready, assert_shared_view
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);vision=root/"parking-vision";vision.mkdir();work=root/"work";work.mkdir()
            (root/"sync-config.js").write_text('publishableKey: "sb_publishable_test"',encoding="utf-8")
            (vision/"transfer-source-files.json").write_text(json.dumps(["sync-config.js","parking-vision/transfer-source-files.json"]))
            area=[[0,0],[.9,0],[.9,.9],[0,.9]]
            zone=[[.1,.1],[.3,.1],[.3,.3],[.1,.3]]
            config={"facility_id":"nikko-test-001","camera_id":"nikko-recording-01",
                    "video_demo_only":True,"source":-1,"camera_verified_external":False,
                    "space_uids":["space_001"],"space_zones":{"space_001":zone},
                    "space_labels":{"space_001":"A-1","space_fake":"B-2"},
                    "detection_area":area,"recorded_calibration":{"width":1280,"height":720,
                    "kind":"recorded_video","scope":"nikko_fixed_camera","signature":"private-signature",
                    "old_path":"private.mov"},"initially_confirmed_empty_uids":["space_001"],
                    "camera_snapshots_enabled":True}
            (vision/"config_nikko_video_demo.json").write_text(json.dumps(config),encoding="utf-8")
            archive=build_bundle(root,vision,work)
            with zipfile.ZipFile(archive) as z:
                cfg=json.loads(z.read("parking-vision/config_nikko_video_demo.json"))
                self.assertEqual(cfg["space_zones"],config["space_zones"])
                self.assertEqual(cfg["space_labels"],{"space_001":"A-1"})
                self.assertEqual(cfg["detection_area"],area)
                self.assertEqual(cfg["recorded_calibration"],{"width":1280,"height":720,
                    "kind":"recorded_video","scope":"nikko_fixed_camera"})
                self.assertFalse(cfg["camera_snapshots_enabled"])
                self.assertEqual(cfg["initially_confirmed_empty_uids"],[])
                video=vision/"original.mp4";video.write_bytes(b"test video")
                self.assertEqual(checked_ready(cfg,video),{"space_001":zone})
                assert_shared_view(cfg,1920,1080)
                with self.assertRaises(ValueError):
                    assert_shared_view(cfg,640,480)

    def test_transfer_source_includes_current_launcher_and_label_helpers(self):
        source=Path(__file__).resolve().parents[1]/"transfer-source-files.json"
        entries=json.loads(source.read_text(encoding="utf-8"))
        for path in ("camera-labels.js","parking-vision/zone_labels.py",
                     "parking-vision/setup_lab_admin.ps1","parking-vision/研究室PC_初回セットアップ.cmd",
                     "parking-vision/requirements-drive.txt","parking-vision/guidance_publish.py",
                     "parking-vision/detection_area.py"):
            self.assertIn(path,entries)
