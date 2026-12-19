"""Local controller request boundary; no cameras, credentials, models or cloud."""
import http.client
import json
import threading
import tempfile
from pathlib import Path
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import admin_vision_server as controller

class AdminVisionServerTests(unittest.TestCase):
    def test_empty_selection_is_bound_to_the_current_preview(self):
        headers = {"X-Parking-Admin":controller.TOKEN,"Authorization":"Bearer test-admin-access",
                   "Content-Type":"application/json","Origin":self.origin}
        with tempfile.TemporaryDirectory() as tmp, patch.dict(controller.JOB, directory=Path(tmp), mode="video"), patch.object(controller,"running",return_value=True):
            pending = {"id":"xyz","emptyChoices":[{"uid":"a"}]}
            (Path(tmp)/"approval.json").write_text(json.dumps(pending))
            def send(key,ids):
                return self.request("POST","/api/vision/approve",headers,json.dumps({"id":key,"emptyIds":ids}))[0]
            for key, ids in [("old",["a"]),("xyz",["b"]),("xyz",["a","a"]),("xyz","a")]:
                self.assertEqual(send(key,ids),400)
            self.assertEqual(send("xyz",["a"]),200)
            self.assertEqual(json.loads((Path(tmp)/"approved-xyz").read_text()),["a"])

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), controller.Handler)
        self.port = self.server.server_address[1]
        self.host = "127.0.0.1:" + str(self.port)
        self.origin = "http://" + self.host
        self.patch = patch.multiple(controller, PORT=self.port, ORIGIN=self.origin, verify_operator=lambda token:token=="test-admin-access")
        self.patch.start()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.patch.stop()

    def request(self, method, path, headers=None, body=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_report_requires_finished_job_and_current_id(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(controller.JOB, directory=Path(tmp), mode="video"):
            path = "/api/vision/accuracy.csv?" + Path(tmp).name
            headers = {"X-Parking-Admin":controller.TOKEN,"Authorization":"Bearer test-admin-access"}
            (Path(tmp)/"accuracy.csv").write_bytes(b"test,csv")
            self.assertEqual(self.request("GET",path)[0],403)
            with patch.object(controller,"running",return_value=True):
                self.assertEqual(self.request("GET",path,headers)[0],404)
            with patch.object(controller,"running",return_value=False):
                self.assertEqual(self.request("GET",path+"old",headers)[0],404)
                self.assertEqual(self.request("GET",path,headers),(200,b"test,csv"))

    def test_host_and_cross_site_rejected(self):
        self.assertEqual(self.request("GET","/api/vision/session",{"Host":"attacker.example"})[0],403)
        self.assertEqual(self.request("GET","/api/vision/session",{"Sec-Fetch-Site":"cross-site"})[0],403)

    def test_api_requires_token_and_matching_origin(self):
        self.assertEqual(self.request("GET","/api/vision/status")[0],403)
        self.assertEqual(self.request("GET","/api/vision/preview")[0],403)
        code, body = self.request("GET","/api/vision/session")
        self.assertEqual(code,200)
        token = json.loads(body)["token"]
        self.assertEqual(self.request("GET","/api/vision/status",{"X-Parking-Admin":token})[0],403)
        self.assertEqual(self.request("GET","/api/vision/bundle",{"X-Parking-Admin":token,"Authorization":"Bearer non-admin"})[0],403)
        headers = {"X-Parking-Admin":token,"Authorization":"Bearer test-admin-access","Content-Type":"application/json","Origin":"http://wrong.example"}
        self.assertEqual(self.request("POST","/api/vision/stop",headers,"{}")[0],403)
        headers["Origin"] = self.origin
        with patch.object(controller,"running",return_value=False):
            self.assertEqual(self.request("POST","/api/vision/stop",headers,"{}")[0],200)

    def test_raw_camera_requires_admin_and_is_blocked_during_yolo(self):
        self.assertEqual(self.request("GET","/api/vision/cameras/status")[0],403)
        self.assertEqual(self.request("GET","/api/vision/cameras/frame/unknown")[0],403)
        headers = {"X-Parking-Admin":controller.TOKEN,"Authorization":"Bearer test-admin-access",
                   "Content-Type":"application/json","Origin":self.origin}
        self.assertEqual(self.request("GET","/api/vision/cameras/status",headers)[0],200)
        self.assertEqual(self.request("GET","/api/vision/cameras/frame/unknown",headers)[0],404)
        with patch.object(controller,"running",return_value=True):
            for action in ("preview","scan"):
                self.assertEqual(self.request("POST","/api/vision/cameras/"+action,headers,"{}")[0],400)
        with patch.object(controller,"running",return_value=False):
            self.assertEqual(self.request("POST","/api/vision/cameras/preview",headers,
                json.dumps({"profile":"nikko_video","number":0,"backend":"auto"}))[0],400)

    def test_backend_change_invalidates_calibration(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"config.json"
            cfg={"facility_id":"home-test-001","camera_id":"home-camera-01","source":0,
                 "camera_kind":"usb","camera_backend":"dshow","camera_verified_external":True,
                 "space_uids":["space_a"],"space_zones":{"space_a":[[0,0],[1,1]]},
                 "calibration_capture":{"source":0},"entry_zone":[[0,0]],
                 "initially_confirmed_empty_uids":["space_a"], "detection_area":[[0,0],[1,0],[1,1],[0,1]]}
            path.write_text(json.dumps(cfg),encoding="utf-8")
            with patch.object(controller,"VISION",Path(temp)):
                controller.register("usb",{"ids":["space_a"],"camera":0,"backend":"auto","external":True})
                actual=json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(actual["camera_backend"],"auto")
            self.assertEqual(actual["space_zones"],{})
            self.assertNotIn("calibration_capture",actual)
            self.assertEqual(actual["initially_confirmed_empty_uids"],[])
            self.assertEqual(actual["detection_area"],[])

    def test_roi_calibration_launch_does_not_request_slot_rewrite(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            path=root/"config_nikko_video_demo.json"
            video=root/"test.mp4"
            video.write_bytes(b"test")
            cfg={"facility_id":"nikko-test-001","space_uids":["space_001"]}
            path.write_text(json.dumps(cfg),encoding="utf-8")
            with patch.object(controller,"VISION",root):
                cmd,_=controller.build_command({"profile":"nikko_video","mode":"calibrate",
                    "facility":"nikko-test-001","ids":["space_001"],"media":str(video),"detectionAreaOnly":True},root)
            self.assertEqual(cmd,["calibrate.py","--config",str(path),"--detection-area-only","--source",str(video)])
            self.assertEqual(json.loads(path.read_text()),cfg)

    def test_never_serves_private_files(self):
        for path in ["/parking-vision/config.json","/parking-vision/config.example.json","/.git/config","/../config.json","/README.md"]:
            self.assertEqual(self.request("GET",path)[0],404)
        self.assertEqual(self.request("GET","/index.html")[0],200)
