import unittest
from unittest.mock import Mock, patch
import tempfile
import json
import sys
try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


@unittest.skipIf(cv2 is None,"OpenCVが必要です")
class Guides(unittest.TestCase):
    def setUp(self):
        from zone_labels import jp_font
        try:
            jp_font(18)
        except RuntimeError as exc:
            self.skipTest(str(exc))

    def test_camera_editors_cancel(self):
        import calibrate
        camera = Mock()
        camera.read.return_value = True,np.zeros((360,640,3),np.uint8)
        with tempfile.TemporaryDirectory() as folder:
            path = calibrate.Path(folder)/"test.json"
            original = json.dumps(dict(space_uids=["space_1"],source="test.mp4"))
            path.write_text(original)
            for flags,guide in [([], "四隅"),(["--detection-area-only"], "外周")]:
                frames = []
                with patch.object(calibrate,"open_camera",return_value=camera), patch.multiple(
                    cv2,namedWindow=Mock(),setMouseCallback=Mock(),destroyAllWindows=Mock(),
                    imshow=lambda key,x:frames.append(x.copy()),waitKey=lambda n:27
                ), patch.object(calibrate,"jp_title"), patch.object(
                    calibrate,"jp_line",wraps=calibrate.jp_line
                ) as line, patch.object(sys,"argv",["prog","--config",str(path),*flags]):
                    calibrate.main()
                messages = "".join(c.args[1] for c in line.call_args_list)
                self.assertIn(guide,messages)
                self.assertIn("保存",messages)
                self.assertGreater(frames[0][360:].max(),200)
                self.assertEqual(path.read_text(),original)

    def test_small_frame_and_cache(self):
        from zone_labels import jp_line
        a = np.zeros((24,110,3),np.uint8)
        b = a.copy()
        for image in (a,b):
            jp_line(image,"録画　区画の位置を確認",(105,26),18)
        self.assertTrue(np.array_equal(a,b))
        self.assertGreater(a.max(),0)

    def test_reset_hide_and_cancel(self):
        import calibrate
        camera=Mock()
        camera.read.return_value=True,np.zeros((360,640,3),np.uint8)
        old=[[.1,.1],[.3,.1],[.3,.4],[.1,.4]]
        cfg=dict(space_uids=["space_1"],space_zones={"space_1":old},source="a.mp4",
                 entry_zone=old,initially_confirmed_empty_uids=["space_1"])
        with tempfile.TemporaryDirectory() as folder:
            path=calibrate.Path(folder)/"test.json"
            for keys in ("hq","c\x1bq","c\r\x1b","c\rq"):
                path.write_text(json.dumps(cfg))
                frames=[]
                with patch.object(calibrate,"open_camera",return_value=camera), patch.multiple(
                    cv2,namedWindow=Mock(),setMouseCallback=Mock(),destroyAllWindows=Mock(),
                    imshow=lambda key,x:frames.append(x.copy()),waitKey=Mock(side_effect=list(map(ord,keys)))
                ),patch.object(calibrate,"jp_title"),patch.object(sys,"argv",["prog","--config",str(path)]):
                    calibrate.main()
                saved=json.loads(path.read_text())
                if keys=="hq":
                    self.assertGreater(frames[0][:360].max(),0)
                    self.assertEqual(frames[1][:360].max(),0)
                if keys=="c\rq":
                    self.assertEqual(saved["space_zones"],{})
                    self.assertEqual(saved["entry_zone"],old)
                    self.assertEqual(saved["space_uids"],["space_1"])
                    self.assertEqual(saved["initially_confirmed_empty_uids"],[])
                    self.assertEqual(json.loads(next(path.parent.glob("config_backup*")).read_text()),cfg)
                else:
                    self.assertEqual(saved,cfg)

    def test_jump_missing_slot(self):
        import calibrate
        camera=Mock()
        camera.read.return_value=True,np.zeros((360,640,3),np.uint8)
        cfg=dict(space_uids=["space_1","space_2","space_3","space_4"],
                 space_zones={"space_1":[[.1,.1],[.3,.1],[.3,.4],[.1,.4]],
                              "space_3":[[.4,.1],[.5,.1],[.5,.4],[.4,.4]]},source="a.mp4")
        with tempfile.TemporaryDirectory() as folder:
            path=calibrate.Path(folder)/"test.json"
            path.write_text(json.dumps(cfg))
            with patch.object(calibrate,"open_camera",return_value=camera), patch.multiple(
                cv2,namedWindow=Mock(),setMouseCallback=Mock(),destroyAllWindows=Mock(),
                imshow=Mock(),waitKey=Mock(side_effect=[ord("m"),27])
            ),patch.object(calibrate,"jp_title"),patch.object(calibrate,"jp_line") as lines,patch.object(
                sys,"argv",["prog","--config",str(path)]):
                calibrate.main()
            labels=[call.args[1] for call in lines.call_args_list if "四隅をクリック" in call.args[1]]
            self.assertIn("2／4",labels[0])
            self.assertIn("4／4",labels[1])
