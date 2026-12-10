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
