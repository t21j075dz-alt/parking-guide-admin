import unittest
from covered_tracking import CoveredObservation,merge_covered

ROI=[(.7,.7),(1.,.7),(1.,1.),(.7,1.)]
def car(tid=1,point=(.85,.85),box=(80,80,100,100)):
    return dict(name="car",track_id=tid,point=point,bbox=list(box),confidence=.8)

class CoveredTests(unittest.TestCase):
    def test_initial_unknown_and_visible_then_hidden(self):
        t=CoveredObservation(ROI)
        self.assertEqual(t.update([],0.),("UNKNOWN",[],[]))
        self.assertEqual(t.update([car()],.1)[0],"UNKNOWN")
        self.assertEqual(t.update([car()],.4),("VISIBLE",[1],[]))
        self.assertEqual(t.update([],1.),("POSSIBLE HIDDEN",[],[1]))
        self.assertEqual(t.update([],121.),("UNKNOWN",[],[]))
    def test_same_id_outside_clears_only_hypothesis(self):
        t=CoveredObservation(ROI)
        t.update([car()],0.)
        t.update([car()],.3)
        self.assertEqual(t.update([car(2)],.4),("POSSIBLE HIDDEN",[],[1]))
        self.assertEqual(t.update([car(point=(.5,.5))],.5),("UNKNOWN",[],[]))
    def test_held_not_observation(self):
        t=CoveredObservation(ROI)
        t.update([dict(car(),tracking_held=True)],0.)
        self.assertEqual(t.update([dict(car(),tracking_held=True)],.3)[0],"UNKNOWN")
    def test_crop_duplicate(self):
        self.assertEqual(len(merge_covered([car()],[car(None)])),1)
        result=merge_covered([car()],[car(None,box=(50,50,70,70))])
        self.assertEqual(result[1]["detection_source"],"covered_crop")

if __name__=="__main__":
    unittest.main()
