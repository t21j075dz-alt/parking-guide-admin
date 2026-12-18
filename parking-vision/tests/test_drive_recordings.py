import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import drive_recordings as d

class DriveRecordingTests(unittest.TestCase):
    def test_google_error_mapping_and_no_secret_leak(self):
        class FakeHttpError(Exception):
            resp=Mock(status=403)
            content=json.dumps({"error":{"message":"private access_token=SECRET", "errors":[
                {"reason":"accessNotConfigured","message":"secret URL"}]}}).encode()
        message=d.safe_drive_error(FakeHttpError("https://private?token=SECRET"),"API確認")
        self.assertIn("HTTP 403 / accessNotConfigured",message)
        self.assertIn("Google Drive APIを有効",message)
        self.assertNotIn("SECRET",message)
        self.assertNotIn("https://",message)
        refresh=Exception("invalid_grant: bad request",{"error":"invalid_grant","error_description":"secret"})
        self.assertIn("invalid_grant",d.safe_drive_error(refresh,"認証更新"))
        self.assertNotIn("secret",d.safe_drive_error(refresh,"認証更新"))
        self.assertNotIn("SECRET",d.safe_drive_error(RuntimeError("SECRET"),"操作"))

    def test_successful_oauth_saved_even_when_drive_api_disabled(self):
        config={"installed":{"auth_uri":"https://accounts.google.com/o/oauth2/auth",
                           "token_uri":"https://oauth2.googleapis.com/token",
                           "client_id":"test.apps.googleusercontent.com"}}
        class Disabled(Exception):
            resp=Mock(status=403)
            content=b'{"error":{"errors":[{"reason":"accessNotConfigured"}]}}'
        creds=Mock(valid=True,granted_scopes=d.SCOPES)
        creds.to_json.return_value='{"fake":"local-test-token"}'
        Creds,Request,Flow,build=Mock(),Mock(),Mock(),Mock()
        Flow.from_client_config.return_value.run_local_server.return_value=creds
        Creds.from_authorized_user_file.return_value=creds
        execute=build.return_value.about.return_value.get.return_value.execute
        execute.side_effect=Disabled()
        with tempfile.TemporaryDirectory() as tmp, patch.object(d,"libraries",return_value=(Creds,Request,Flow,build,Mock(),Mock())):
            directory=Path(tmp)
            with self.assertRaisesRegex(ValueError,"accessNotConfigured"):
                d.connect(directory,config)
            self.assertEqual((directory/"token.json").read_text(),creds.to_json())
            execute.side_effect=None
            execute.return_value={"user":{"permissionId":"account"}}
            _,about=d.connect(directory)
            self.assertEqual(about["user"]["permissionId"],"account")
            Flow.from_client_config.assert_called_once()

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

    def test_multiple_video_picker(self):
        owner="bc8ec4f9-d530-4215-a74c-e08ba24f207c"
        with tempfile.TemporaryDirectory() as folder, patch.object(d,"BASE",Path(folder)), \
                patch.object(d,"Catalog",return_value=Mock(owner=owner)), patch.object(d.subprocess,"run") as run:
            paths=[Path(folder)/"動画1.mp4",Path(folder)/"動画2.mov"]
            for p in paths:
                p.write_bytes(b"video")
            run.return_value=Mock(returncode=0,stdout=json.dumps([str(p) for p in paths]+[str(paths[0])]))
            result=d.handle("pick",{"multiple":True},"project","key","token",lambda:False)
            self.assertEqual(result,{"paths":[str(p.resolve()) for p in paths]})
            self.assertIn("askopenfilenames",run.call_args.args[0][-1])
            run.return_value=Mock(returncode=0,stdout="[]")
            self.assertEqual(d.handle("pick",{"multiple":True},"project","key","token",lambda:False),{"paths":[]})
            run.return_value=Mock(returncode=0,stdout=json.dumps([str(paths[0])]*101))
            with self.assertRaises(ValueError):
                d.handle("pick",{"multiple":True},"project","key","token",lambda:False)

    def test_context_and_query_injection(self):
        self.assertEqual(d.valid_context({"facility_id":"home-test-001","camera_id":"camera-1"}),
                         {"facility_id":"home-test-001","camera_id":"camera-1"})
        for value in ["","a' OR true","../data",None,42]:
            with self.assertRaises(ValueError):
                d.valid_context({"facility_id":value,"camera_id":"camera-1"})
            with self.assertRaises(ValueError):
                d.prop("sha256",value if value != None and value != 42 else "'")
        self.assertEqual(d.prop("camera","camera-1"),"appProperties has { key='camera' and value='camera-1' }")

    def test_drive_search_uses_actual_api_parameter_names_and_paginates(self):
        # A permissive Mock accepts misspelled kwargs. Match the SDK signature
        # explicitly to reject unknown keyword names just like googleapiclient.
        calls=[]
        service=Mock()
        def strict_list(*, q, spaces, pageSize, fields, pageToken):
            calls.append((q,spaces,pageSize,fields,pageToken))
            request=Mock()
            request.execute.return_value=(
                {"files":[{"id":"one"}], "nextPageToken":"next"}
                if pageToken is None else {"files":[{"id":"two"}]})
            return request
        service.files.return_value.list.side_effect=strict_list
        rows=d.list_drive(service,"trashed = false")
        self.assertEqual(rows,[{"id":"one"},{"id":"two"}])
        self.assertEqual([call[4] for call in calls],[None,"next"])
        self.assertEqual([call[2] for call in calls],[100,100])

    def test_storage_folder_existing_reused_and_new_created(self):
        owner="bc8ec4f9-d530-4215-a74c-e08ba24f207c"
        service=Mock()
        files=service.files.return_value
        files.get.return_value.execute.return_value={
            "id":"folder_1","name":"Parking Research - 録画データ",
            "mimeType":"application/vnd.google-apps.folder","appProperties":{"parkingOwner":owner},
            "shared":False,"permissions":[{"type":"user","role":"owner"}]}
        files.list.return_value.execute.return_value={"files":[{"id":"folder_1"}]}
        info=d.storage_info(service,owner)
        self.assertEqual(info["url"],"https://drive.google.com/drive/folders/folder_1")
        files.create.assert_not_called()
        files.list.return_value.execute.return_value={"files":[]}
        files.create.return_value.execute.return_value={"id":"folder_1"}
        self.assertEqual(d.storage_info(service,owner)["id"],"folder_1")
        self.assertEqual(files.create.call_args.kwargs["body"]["appProperties"],{"parkingOwner":owner})
        files.get.return_value.execute.return_value["permissions"]=[{"type":"anyone","role":"reader"}]
        with self.assertRaises(ValueError):
            d.storage_info(service,owner)

    def test_direct_view_link_rejects_untrusted_ids(self):
        self.assertEqual(d.drive_link("file_12-3"),"https://drive.google.com/file/d/file_12-3/view")
        for bad in ("a/b","https://example.com","../x","",None):
            with self.assertRaises(ValueError):
                d.drive_link(bad)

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
