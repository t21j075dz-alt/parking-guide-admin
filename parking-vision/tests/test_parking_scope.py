import unittest
from parking_scope import in_scope,validate_scope,quality_image_size,counted_vehicle
from stable_ids import StableIdMatcher
class ScopeTests(unittest.TestCase):
    def test_no_gap_expansion(self):
        zones={"a":[[.1,.1],[.3,.1],[.3,.3],[.1,.3]],"b":[[.6,.1],[.8,.1],[.8,.3],[.6,.3]]}
        self.assertFalse(in_scope({"point":(.45,.2)},zones))
        self.assertTrue(in_scope({"point":(.3,.2)},zones))
        poly=[[.05,.05],[.9,.05],[.9,.5],[.05,.5]]
        self.assertTrue(validate_scope(poly,zones))
        self.assertTrue(in_scope({"point":(.45,.2)},zones,poly))
        with self.assertRaises(ValueError):validate_scope(zones["a"],zones)
    def test_quality_and_counts(self):
        self.assertEqual(quality_image_size({}),1280)
        self.assertEqual(quality_image_size({"detection_quality":"maximum"}),1536)
        self.assertFalse(counted_vehicle({"name":"car","track_id":69,"in_count_area":False,"confidence":.9}))
        self.assertFalse(counted_vehicle({"name":"bicycle","track_id":1,"confidence":.9}))
        self.assertTrue(counted_vehicle({"name":"car","track_id":1,"confidence":.9}))
    def test_confirm_id_only_inside(self):
        m=StableIdMatcher(confirm_observations=3,confirm_seconds=.4,new_confidence=.35)
        def car(raw,eligible=True):
            return {"name":"car","track_id":raw,"point":(.2,.2),"bbox":[10,10,50,50],"confidence":.42,"id_eligible":eligible}
        for t in (0,.2,.4):
            self.assertIsNone(m.update([car(69,False)],t)[0]["track_id"])
        self.assertIsNone(m.update([car(70)],.6)[0]["track_id"])
        self.assertIsNone(m.update([car(70)],.8)[0]["track_id"])
        self.assertEqual(m.update([car(70)],1.01)[0]["track_id"],1)
        self.assertEqual(m.update([car(70,False)],1.2)[0]["track_id"],1)
        self.assertEqual(m.next_id,2)

    def test_fixed_crop_keeps_gate_and_approach(self):
        from parking_scope import inference_crop
        c={"space_zones":{"a":[[.4,.3],[.5,.3],[.5,.4],[.4,.4]]},"pedestrian_gate":{"enabled":True,"a":[.55,.5],"b":[.65,.5],"inside":[.6,.4]}}
        x1,y1,x2,y2=inference_crop(c,(1080,1920,3))
        self.assertLess(x1,.4*1920)
        self.assertGreater(x2,.65*1920)
        self.assertGreater(y2,.5*1080)
        c["detection_quality"]="standard"
        self.assertIsNone(inference_crop(c,(1080,1920,3)))
