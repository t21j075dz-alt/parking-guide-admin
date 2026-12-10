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

    def test_tiny_car_is_uncertainty_not_occupied(self):
        from recorded_parking_states import bottom_footprint_candidate
        from monitor import inside
        zones={"a":[[.1,.1],[.3,.1],[.3,.3],[.1,.3]]}
        det={"bbox":[198,192,204,198],"image_size":(1000,1000)}
        candidate,touched,anchor=bottom_footprint_candidate(det,zones,inside)
        self.assertIsNone(candidate)
        self.assertEqual(touched,{"a"})
        self.assertIsNotNone(anchor)

    def test_detector_remaps_crop_to_original_pixels(self):
        from monitor import detector_boxes
        class Tensor:
            def __init__(self,values):self.values=values
            def int(self):return self
            def cpu(self):return self
            def tolist(self):return self.values
        class Boxes:
            xyxy=Tensor([[10,20,50,60]])
            cls=Tensor([0])
            conf=Tensor([.8])
            id=Tensor([69])
        class Result:
            names={0:"car"}
            boxes=Boxes()
        d=detector_boxes(Result(),1000,500,{"car"},(300,100))[0]
        self.assertEqual(d["bbox"],[310,120,350,160])
        self.assertEqual(d["point"],(.33,.32))
        self.assertEqual(d["track_id"],69)
