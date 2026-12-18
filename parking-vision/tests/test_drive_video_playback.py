import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from drive_video_playback import Playback, byte_range, PREFIX
import admin_vision_server as controller


class DrivePlaybackTests(unittest.TestCase):
    def test_single_range(self):
        for header, expected in [
            (None,(200,0,9)), ("bytes=2-4",(206,2,4)), ("bytes=3-",(206,3,9)),
            ("bytes=-4",(206,6,9)), ("bytes=0-100",(206,0,9)), ("bytes=-100",(206,0,9))]:
            self.assertEqual(byte_range(header,10),expected)
        for header in ("bytes=10-","bytes=4-3","bytes=-0","bytes=-","bytes=1-2,5-6","wrong"):
            with self.assertRaises(ValueError):
                byte_range(header,10)

    def test_ticket_requires_cookie_and_valid_admin(self):
        with TemporaryDirectory() as folder:
            video=Path(folder)/"video.mp4"
            video.write_bytes(b"0123456789")
            playback=Playback()
            grant,cookie=playback.grant(video,"access")
            cookie=cookie.split(";",1)[0]
            verify=lambda v:v=="access"
            self.assertIsNone(playback.get(grant["id"],"",verify))
            self.assertIsNone(playback.get("bad",cookie,verify))
            self.assertIsNotNone(playback.get(grant["id"],cookie,verify))
            self.assertIsNone(playback.get(grant["id"],cookie,lambda _:False))
            self.assertIsNone(playback.get(grant["id"],cookie,verify))

    def test_cache_modification_invalidates_ticket(self):
        with TemporaryDirectory() as folder:
            video=Path(folder)/"video.mp4"
            video.write_bytes(b"123")
            playback=Playback()
            grant,cookie=playback.grant(video,"access")
            video.write_bytes(b"changed")
            self.assertIsNone(playback.get(grant["id"],cookie.split(";",1)[0],lambda _:True))

    def test_controller_issues_cookie_only_after_authorized_playback_post(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            (root/"sync-config.js").write_text('publishableKey: "test-key"',encoding="utf-8")
            path=root/"movie.mp4"
            path.write_bytes(b"0123456789")
            playback=Playback()
            server=ThreadingHTTPServer(("127.0.0.1",0),controller.Handler)
            port=server.server_address[1]
            origin=f"http://127.0.0.1:{port}"
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def req(method,endpoint,headers,body=None):
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
                try:
                    c.request(method,endpoint,body=body,headers=headers)
                    response=c.getresponse()
                    return response.status,response.read(),dict(response.getheaders())
                finally:c.close()
            try:
                with patch.multiple(controller,PLAYBACK=playback,ROOT=root,PORT=port,
                                    ORIGIN=origin,verify_operator=lambda token:token=="valid"), \
                     patch("drive_recordings.handle",return_value={"path":str(path),"row":{}}):
                    base={"Origin":origin,"Content-Type":"application/json"}
                    endpoint="/api/vision/drive/playback"
                    self.assertEqual(req("POST",endpoint,base,"{}")[0],403)
                    auth=dict(base,Authorization="Bearer valid",**{"X-Parking-Admin":controller.TOKEN})
                    code,data,headers=req("POST",endpoint,auth,"{}")
                    self.assertEqual(code,200)
                    info=json.loads(data)
                    self.assertNotIn("path",info)
                    self.assertTrue(info["url"].startswith(PREFIX))
                    self.assertIn("HttpOnly",headers["Set-Cookie"])
                    self.assertIn("SameSite=Strict",headers["Set-Cookie"])
                    cookie=headers["Set-Cookie"].split(";",1)[0]
                    self.assertEqual(req("GET",info["url"],{"Cookie":cookie,"Range":"bytes=0-1"})[:2],(206,b"01"))
                    self.assertEqual(req("POST","/api/vision/drive/playback-close",auth,json.dumps({"id":info["id"]}))[0],200)
                    self.assertEqual(req("GET",info["url"],{"Cookie":cookie})[0],403)
            finally:
                server.shutdown();server.server_close();thread.join()

    def test_http_media_range_and_origin_boundary(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)/"movie.webm"
            path.write_bytes(b"0123456789")
            playback=Playback()
            grant,cookie=playback.grant(path,"valid")
            cookie=cookie.split(";",1)[0]
            server=ThreadingHTTPServer(("127.0.0.1",0),controller.Handler)
            port=server.server_address[1]
            t=threading.Thread(target=server.serve_forever,daemon=True)
            t.start()
            def get(headers,method="GET"):
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=3)
                try:
                    c.request(method,grant["url"],headers=headers)
                    response=c.getresponse()
                    return response.status,response.read(),dict(response.getheaders())
                finally:
                    c.close()
            try:
                with patch.multiple(controller,PLAYBACK=playback,PORT=port,
                                    verify_operator=lambda token:token=="valid"):
                    self.assertEqual(get({})[0],403)
                    self.assertEqual(get({"Cookie":cookie,"Sec-Fetch-Site":"cross-site"})[0],403)
                    status,body,headers=get({"Cookie":cookie,"Sec-Fetch-Site":"same-origin","Range":"bytes=2-4"})
                    self.assertEqual((status,body),(206,b"234"))
                    self.assertEqual(headers["Content-Range"],"bytes 2-4/10")
                    self.assertEqual(headers["Content-Type"],"video/webm")
                    self.assertEqual(headers["Accept-Ranges"],"bytes")
                    self.assertEqual(get({"Cookie":cookie,"Range":"bytes=40-"})[0],416)
                    self.assertEqual(get({"Cookie":cookie},"HEAD")[0],200)
                    playback.clear(grant["id"])
                    self.assertEqual(get({"Cookie":cookie})[0],403)
            finally:
                server.shutdown();server.server_close();t.join()

if __name__=="__main__":
    unittest.main()
