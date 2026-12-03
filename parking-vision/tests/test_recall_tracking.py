import unittest
from recall_tracking import merge_records, in_roi, ContinuityDisplay

def car(tid,box=(0,0,100,100),point=(.3,.4)):
    return dict(name="car",track_id=tid,bbox=list(box),point=point,confidence=.8)

class RecallTests(unittest.TestCase):
    def test_merge_duplicate_and_distinct(self):
        a=car(1); a["segmentation_contour"]=[(1,1),(2,2),(3,1)]
        out=merge_records([a],[car(-2),car(-3,(120,0,220,100))])
        self.assertEqual(len(out),2)
        self.assertEqual(out[0]["track_id"],1)
        self.assertEqual(out[0]["detection_source"],"both")
        self.assertIn("segmentation_contour",out[0])
    def test_missing_primary_id(self):
        self.assertEqual(merge_records([car(None)],[car(-3)])[0]["track_id"],-3)
    def test_roi_boundary(self):
        roi=[(.1,.1),(.9,.1),(.9,.9),(.1,.9)]
        self.assertTrue(in_roi((.5,.5),roi))
        self.assertTrue(in_roi((.1,.5),roi))
        self.assertFalse(in_roi((.05,.5),roi))
    def test_hold_and_expire(self):
        c=ContinuityDisplay()
        self.assertEqual(c.update([car(1)],0.,None),[])
        c.update([car(1)],.2,None)
        h=c.update([],1.,None)
        self.assertTrue(h[0]["tracking_held"])
        self.assertIsNone(h[0]["confidence"])
        self.assertEqual(c.update([],4.3,None),[])
    def test_exit_roi_and_no_duplicate_ghost(self):
        c=ContinuityDisplay()
        roi=[(.1,.1),(.9,.1),(.9,.9),(.1,.9)]
        c.update([car(1)],0.,roi)
        self.assertEqual(c.update([car(2)],.2,roi),[])
        c.update([car(1,point=(.01,.4))],.3,roi)
        self.assertNotIn(1,c.last)

if __name__=="__main__":
    unittest.main()
