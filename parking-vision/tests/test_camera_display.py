import unittest
from camera_display import place_label, intersects, clip_box, render, FOOTER

class CameraDisplayTests(unittest.TestCase):
    def test_collision_and_bounds(self):
        used=[]
        for _ in range(30):
            rect=place_label((90,60,130,110),(55,20),(240,180),used)
            if rect is None:
                break
            self.assertTrue(all(not intersects(rect,r) for r in used))
            self.assertGreaterEqual(rect[0],0)
            self.assertLessEqual(rect[2],240)
            self.assertLessEqual(rect[3],180)
            used.append(rect)
        self.assertGreater(len(used),1)
        self.assertIsNone(place_label((0,0,20,20),(300,20),(240,180),[]))
    def test_clipping(self):
        self.assertEqual(clip_box([-10,-10,100,90],80,70),(0,0,79,69))
        self.assertIsNone(clip_box([1,1,1,4],80,70))
    def test_no_mutation_and_fixed_size(self):
        import numpy as np
        frame=np.zeros((360,640,3),dtype=np.uint8)
        cars=[{"name":"car","track_id":i,"confidence":.9,"bbox":[100,100,200,180]} for i in range(20)]
        before=[dict(d) for d in cars]
        for mode in ("compact","detail","clean"):
            self.assertEqual(render(frame,{}, {},cars,[],mode=mode).shape,(360+FOOTER,640,3))
        self.assertEqual(cars,before)
        self.assertFalse(frame.any())
        self.assertEqual(render(frame,{}, {},[],[]).shape,(360+FOOTER,640,3))

if __name__=="__main__":
    unittest.main()
