import unittest
from unittest.mock import Mock
import numpy as np
from monitor import inside
from stall_review import StallReview,review_windows
from admin_vision_server import calibration_summary


def fixture():
    zones = {}
    boxes = []
    for row in range(4):
        for col in range(8):
            x,y = (col+.5)/8,(row+.5)/4
            uid = f"A-{len(zones)+1}"
            zones[uid] = [[x+dx,y+dy] for dx,dy in ((-.02,-.03),(.02,-.03),(.02,.03),(-.02,.03))]
            boxes.append((round(1000*x)-37,round(600*y)-42,round(1000*x)+37,round(600*y)+18))
    return zones,boxes


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.zones,self.boxes = fixture()
        self.frame = np.zeros((600,1000,3),dtype=np.uint8)
        self.model = Mock()
        self.model.predict.side_effect=lambda crops,**kwargs:[a.shape for a in crops]
        def boxes(shape,w,h,names,offset):
            x,y = offset
            return [dict(bbox=[a,b,c,d],point=((a+c)/(2*w),d/h),confidence=.82)
                    for a,b,c,d in self.boxes if x<=a<c<x+shape[1] and y<=b<d<y+shape[0]]
        self.review = StallReview(self.zones,self.model,[],inside,boxes)

    def run_frame(self,t,initial="unknown",**kwargs):
        states=dict.fromkeys(self.zones,initial)
        phases=dict(states)
        self.review.apply(self.frame,t,kwargs.pop("main",[]),states,phases,**kwargs)
        return states,phases

    def test_32_stalls_and_delayed_confirmation(self):
        ids=[uid for _,group in review_windows(self.zones,1000,600) for uid in group]
        self.assertCountEqual(ids,list(self.zones))
        self.assertEqual(len(self.review.scan(self.frame)),32)
        for t in range(6):
            states,phases=self.run_frame(t)
            self.assertEqual(self.review.checked,set(ids))
            self.assertEqual(set(states.values()),{"unknown" if t<5 else "occupied"})
            self.assertEqual(set(phases.values()),{"unknown" if t<5 else "stopped"})

    def test_loss_does_not_mean_free(self):
        for t in range(6):
            self.run_frame(t)
        self.boxes.clear()
        self.assertEqual(set(self.run_frame(6,"available")[0].values()),{"unknown"})
        self.review.reset()
        self.assertEqual(set(self.run_frame(0)[0].values()),{"unknown"})

    def test_through_traffic_and_conflicts(self):
        for t in range(7):
            a,b,c,d=fixture()[1][0]
            self.boxes[0]=(a+15*(t%2),b,c+15*(t%2),d)
            states,_=self.run_frame(t,main=[dict(bbox=self.boxes[1],zone_candidate="A-3")])
        self.assertEqual(states["A-1"],"unknown")
        self.assertEqual(states["A-2"],"unknown")
        self.assertEqual(states["A-4"],"occupied")

    def test_timeout_dark_and_loop(self):
        for t in [0,1,2,6,7,8,9,10]:
            self.assertEqual(set(self.run_frame(t)[0].values()),{"unknown"})
        self.assertEqual(set(self.run_frame(11)[0].values()),{"occupied"})
        self.assertEqual(set(self.run_frame(12,dark=True)[0].values()),{"unknown"})
        self.assertEqual(set(self.run_frame(0)[0].values()),{"unknown"})

    def test_main_results_and_departures(self):
        for t in range(6):
            self.run_frame(t)
        states={"A-1":"occupied","A-2":"blocked",**dict.fromkeys(list(self.zones)[2:],"unknown")}
        self.review.apply(self.frame,5.2,[],states,None,departures=["A-3"])
        self.assertEqual(list(states.values())[:4],["occupied","blocked","unknown","occupied"])

    def test_registration(self):
        result=calibration_summary({"space_uids":list(self.zones),
                    "space_zones":dict(list(self.zones.items())[:8]),"space_labels":{"A-9":"B-1"}})
        self.assertEqual(result["targetCount"],32)
        self.assertEqual(len(result["missingZones"]),24)
        self.assertEqual(result["missingZones"][0],"B-1")

    def test_background_and_stale_result(self):
        self.review.background()
        self.addCleanup(self.review.close)
        for t in range(6):
            self.run_frame(t)
            self.review.job[0].result(timeout=5)
            states,_=self.run_frame(t+.1)
        self.assertEqual(set(states.values()),{"occupied"})
        self.run_frame(6)
        self.review.job[0].result(timeout=5)
        states,_=self.run_frame(9)
        self.assertEqual(set(states.values()),{"unknown"})
        self.assertIn("遅延",self.review.warning)
        self.review.reset()
        self.assertIsNone(self.review.job)
        self.assertEqual(self.review.checked,set())

    def test_empty_slots_are_not_filled(self):
        self.boxes=self.boxes[::2]
        for t in range(6):
            states,phases=self.run_frame(t,"available")
        self.assertEqual(list(states.values()),["occupied","available"]*16)
        self.assertEqual(list(phases.values()),["stopped","available"]*16)

    def test_handled_model_error(self):
        self.review.background()
        self.addCleanup(self.review.close)
        self.model.predict.side_effect=RuntimeError("test")
        self.run_frame(0)
        self.review.job[0].exception(timeout=5)
        states,_=self.run_frame(.25)
        self.assertEqual(set(states.values()),{"unknown"})
        self.assertIn("エラー",self.review.warning)
