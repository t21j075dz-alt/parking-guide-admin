import unittest
from japanese_display import japanese,japanese_font,OverlayText
from camera_display import render,FOOTER

class JapaneseDisplayTests(unittest.TestCase):
    def test_translate(self):
        self.assertEqual(japanese("RECORDED VIDEO / NOT LIVE"),"録画映像（ライブではありません）")
        self.assertEqual(japanese("V12 00:01:05 LOCK?"),"V12 00:01:05 位置保持")
        self.assertEqual(japanese("COVERED: POSSIBLE HIDDEN"),"屋根付き： 遮蔽の可能性")
        self.assertEqual(japanese("CAR 25 | PERSON 1"),"車両 25 | 歩行者 1")
        self.assertEqual(japanese("TRACKTRACK | 3D EST"),"TRACKTRACK | 立体推定")
    def test_actual_glyph_draw_if_font_available(self):
        import cv2
        import numpy as np
        if japanese_font(13) is None:
            self.skipTest("Japanese system font unavailable")
        frame=np.zeros((120,640,3),dtype=np.uint8)
        p=OverlayText(cv2,frame,640)
        self.assertEqual(p.translate("PARKED"),"駐車中")
        self.assertGreater(p.measure("駐車中")[0],0)
        p.draw(frame,"駐車中",8,30,(255,255,255))
        self.assertTrue(frame.any())
        self.assertEqual(render(frame,{}, {},[],[]).shape,(120+FOOTER,640,3))

if __name__=="__main__":
    unittest.main()
