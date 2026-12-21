"""Synthetic projected stalls. No camera, network or classifier weights."""
from unittest import TestCase
from unittest.mock import Mock
import numpy as np
from monitor import inside
from stall_review import StallReview, detail_grid, project_details, sample_body


def zone(x,y):
    return [(x-.05,y-.035),(x+.05,y-.035),(x+.05,y+.035),(x-.05,y+.035)]


class DetailChecks(TestCase):
    def setUp(self):
        self.labels={"five":"A-5","eight":"A-8","far":"B-18","other":"A-14"}
        self.zones={k:zone(x,y) for k,x,y in (
            ("five",.86,.62),("eight",.86,.35),("far",.25,.14),("other",.5,.25))}
        self.frame=np.zeros((1000,1000,3),np.uint8)
        self.frame[:,::12]=255
        self.frame[:,1::12]=255
        self.model=Mock()
        self.model.predict.side_effect=lambda crops,**opts:[crop.shape for crop in crops]
        self.review=StallReview(self.zones,self.model,[],inside,None,nikko_labels=self.labels)

    def test_each_pass_includes_three_targets_even_with_other_requests(self):
        for t in range(12):
            self.review.scan_index=t
            self.review.focus=("new","another")
            groups,_=self.review.focus_plan()
            self.assertLessEqual(len(groups),2)
            self.assertEqual(set(groups[-1][:3]),{"five","eight","far"})
            self.assertIn("eight",groups[0])

    def test_grid_round_trip_and_seams(self):
        image,slots=detail_grid(self.frame,self.zones,list(self.labels))
        self.assertEqual(image.shape,(832,832,3))
        for key,(x,y,r,b),(a,c,w,h) in slots:
            box=[a+.2*w,c+.25*h,a+.8*w,c+.75*h]
            item,=project_details([dict(bbox=box)],slots,1000,1000)
            self.assertEqual(item["detail_key"],key)
            np.testing.assert_allclose(item["bbox"],[x+.2*(r-x),y+.25*(b-y),x+.8*(r-x),y+.75*(b-y)])
            self.assertEqual(item["point"],item["bottom_points"][1])
        self.assertFalse(list(project_details([dict(bbox=[360,120,520,280])],slots,1000,1000)))

    def test_weak_detection_requires_three_views_and_ground_agreement(self):
        box=[208,69,292,162]
        signature=sample_body(self.frame,box)
        self.assertIsNotNone(signature)
        states=dict.fromkeys(self.zones,"unknown")
        d=dict(name="van",bbox=box,confidence=.37,image_size=(1000,1000),
               _signature=signature,view_count=3,ground_count=3,detail_votes=("far",))
        for change in (dict(ground_count=2),dict(view_count=2),dict(detail_votes=("five",)),dict(_signature=None)):
            self.review.reset()
            for t in range(10):
                self.review.observe([dict(d,**change)],t,[],states)
            self.assertFalse(self.review.confirmed)
        self.review.reset()
        for t in range(8):
            self.review.observe([d],t,[],states)
        self.assertEqual(self.review.confirmed,{"far"})

    def test_single_weak_scan_does_not_reset_or_advance_stationary_confirmation(self):
        d=dict(name="car",bbox=[818,548,902,642],confidence=.45,image_size=(1000,1000),view_count=2)
        states=dict.fromkeys(self.zones,"unknown")
        for t in range(8):
            self.review.observe([d],t,[],states)
        self.assertIn("five",self.review.confirmed)
        stamp=self.review.pending["five"]
        for t in (8,9):
            self.review.observe([dict(d,view_count=1)],t,[],states)
            self.assertEqual(self.review.pending["five"],stamp)
        self.review.observe([dict(d,view_count=1)],10,[],states)
        self.assertNotIn("five",self.review.confirmed)

    def test_reassigned_foreground_vehicle_cannot_be_held_twice(self):
        box=[820,550,900,640]
        for uid in ("far","five","eight"):
            self.review.reset()
            self.review.checked=set(self.zones)
            self.review.last=4
            self.review.row_memory[uid]=(1,box,sample_body(self.frame,box))
            self.review.check_row(uid,self.frame,4,[dict(bbox=box,zone_candidate="other",confidence=.91)],
                                  {uid:"unknown"},"unknown",False)
            self.assertNotIn(uid,self.review.visual_hold)
            self.assertNotIn(uid,self.review.row_memory)

    def test_masked_grid_rejoins_full_frame_without_duplicate_vehicles(self):
        groups,_=self.review.focus_plan()
        _,slots=detail_grid(self.frame,self.zones,groups[-1])
        car=[208,69,292,162]
        def detect(shape,w,h,classes,offset):
            if shape[0:2]==(832,832):
                _,(x,y,r,b),(a,c,dw,dh)=next(slot for slot in slots if slot[0]=="far")
                bbox=[a+(car[0]-x)*dw/(r-x),c+(car[1]-y)*dh/(b-y),
                      a+(car[2]-x)*dw/(r-x),c+(car[3]-y)*dh/(b-y)]
                return [dict(bbox=bbox,confidence=.54,name="van")]
            x,y=offset
            if x<car[0] and y<car[1] and x+shape[1]>car[2] and y+shape[0]>car[3]:
                return [dict(bbox=car,confidence=.48,name="van",point=(.25,.162))]
            return []
        self.review.boxes=detect
        items=self.review.scan(self.frame)
        self.assertEqual(len(items),1)
        self.assertIn("far",items[0]["detail_votes"])
        self.assertGreaterEqual(items[0]["view_count"],3)
        self.assertGreaterEqual(items[0]["ground_count"],3)

    def test_previous_car_is_not_held_on_departure_or_darkness(self):
        for key in ("far","five","eight"):
            for mode in ("departing","dark","timeout"):
                self.review.reset()
                self.review.checked=set(self.zones)
                box=[80,60,230,150]
                self.review.row_memory[key]=(0,box,sample_body(self.frame,box))
                self.review.last=10
                states={key:"unknown"}
                self.review.check_row(key,self.frame,10,[],states,"unknown",False)
                self.assertIn(key,self.review.visual_hold)
                self.review.visual_hold.clear()
                now=26 if mode=="timeout" else 11
                self.review.last=now
                self.review.check_row(key,self.frame,now,[],states,
                                      "exiting" if mode=="departing" else "unknown",mode=="dark")
                self.assertNotIn(key,self.review.visual_hold)
                self.assertNotIn(key,self.review.row_memory)

