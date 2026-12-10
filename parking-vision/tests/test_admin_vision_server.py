"""Local controller request boundary; no cameras, credentials, models or cloud."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
import admin_vision_server as controller

class AdminVisionServerTests(unittest.TestCase):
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

    def test_never_serves_private_files(self):
        for path in ["/parking-vision/config.json","/parking-vision/config.example.json","/.git/config","/../config.json","/README.md"]:
            self.assertEqual(self.request("GET",path)[0],404)
        self.assertEqual(self.request("GET","/index.html")[0],200)
