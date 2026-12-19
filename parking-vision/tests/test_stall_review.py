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

    def test_known_vacancy_recovers_after_transient_contact(self):
        self.run_frame(0,"available")
        self.boxes.clear()
        for t in (1,2,3,4):
            self.assertEqual(self.run_frame(t,"available")[0]["A-1"],"unknown")
        self.assertEqual(self.run_frame(5,"available")[0]["A-1"],"available")
        self.assertEqual(self.run_frame(6,"unknown")[0]["A-1"],"unknown")

    def test_no_vacancy_after_parked_vehicle_disappears(self):
        for t in range(6):
            self.run_frame(t,"available")
        self.boxes.clear()
        for t in range(6,20):
            self.assertNotEqual(self.run_frame(t,"available")[0]["A-1"],"available")
        self.assertEqual(self.run_frame(20,"available",departures=["A-1"])[0]["A-1"],"available")

    def test_textured_hold_is_bounded_and_cancelled_on_change(self):
        for change in ("image","movement","timeout","dark"):
            self.review.reset()
            self.boxes = fixture()[1][:1]
            self.frame[36:81,32:56] = 225
            for t in range(6):
                self.run_frame(t)
            self.boxes.clear()
            for t in range(6,11):
                self.assertEqual(self.run_frame(t)[0]["A-1"],"occupied")
            self.assertIn("A-1",self.review.visual_hold)
            if change=="image":
                self.frame[:]=0
            main = [dict(zone_candidate="A-1",demo_moving=True)] if change=="movement" else []
            t = 13.1 if change=="timeout" else 11
            self.assertEqual(self.run_frame(t,main=main,dark=change=="dark")[0]["A-1"],"unknown")

    def test_focused_crops_are_bounded(self):
        self.run_frame(0)
        self.boxes.clear()
        self.run_frame(1)
        first = self.review.focus
        self.assertEqual(len(first),2)
        self.run_frame(2)
        self.assertTrue(set(first).isdisjoint(self.review.focus))
        self.review.reset()
        self.assertFalse(self.review.focus)

    def test_loss_does_not_mean_free(self):
        for t in range(6):
            self.run_frame(t)
        self.boxes.clear()
        self.assertEqual(set(self.run_frame(6,"available")[0].values()),{"occupied"})
        self.assertEqual(set(self.run_frame(8.6,"available")[0].values()),{"unknown"})
        self.review.reset()
        self.assertEqual(set(self.run_frame(0)[0].values()),{"unknown"})

    def test_nikko_gap_and_recovery(self):
        from monitor_display import describe
        # A-18 elapsed timestamps from the report, synthetic geometry.
        for t in (16,17.1,18.3,19.5,20.6,21.7,23.4):
            self.run_frame(t)
        count = self.review.pending["A-1"][2]
        box = self.boxes.pop(0)
        car = dict(bbox=box,name="car",stationary=True)
        states,phases = self.run_frame(24.733,main=[car])
        self.assertEqual(phases["A-1"],"stopped")
        self.assertEqual(self.review.pending["A-1"][2],count)
        shown = self.review.for_display([car],states,24.733)
        self.assertEqual(describe(shown[0],{},False)[0],"駐車中")
        self.assertNotIn("zone_candidate",car)
        self.boxes.insert(0,box)
        self.assertEqual(self.run_frame(25.767)[0]["A-1"],"occupied")
        self.assertEqual(self.review.pending["A-1"][2],count+1)

    def test_movement_or_new_zone_cancels_hold(self):
        for t in range(6):
            self.run_frame(t)
        main = [dict(bbox=self.boxes[0],demo_moving=True),
                dict(bbox=self.boxes[1],zone_candidate="A-3"),
                dict(bbox=self.boxes[3],departing_space=True)]
        self.boxes.clear()
        states,_ = self.run_frame(6,main=main)
        for key in ("A-1","A-2","A-4"):
            self.assertEqual(states[key],"unknown")
        self.assertEqual(states["A-5"],"occupied")

    def test_stationary_box_noise_only_after_confirmation(self):
        for t in range(6):
            self.run_frame(t)
        x,y,r,b = self.boxes[0]
        self.boxes[0] = (x+13,y,r+13,b)
        self.assertEqual(self.run_frame(6)[0]["A-1"],"occupied")
        self.boxes[0] = (x+25,y,r+25,b)
        self.assertEqual(self.run_frame(7)[0]["A-1"],"unknown")

    def test_csv_records_hold_without_extra_observations(self):
        import csv
        from tempfile import TemporaryDirectory
        from accuracy_report import AccuracyReport
        for t in range(6):
            states, phases = self.run_frame(t)
        with TemporaryDirectory() as folder:
            report = AccuracyReport(folder,None,{},self.zones,"録画")
            report.observe(5.8,1,states,phases,[],self.review)
            self.boxes.clear()
            states, phases = self.run_frame(6)
            report.observe(6,1,states,phases,[],self.review)
            states, phases = self.run_frame(9)
            report.observe(9,1,states,phases,[],self.review)
            report.close()
            with report.path.open(encoding="utf-8-sig") as stream:
                rows = [r for r in csv.DictReader(stream) if r["区画名"]=="A-1"]
            self.assertEqual(rows[1]["判定の内訳"],"拡大検出・一時保持")
            self.assertEqual(rows[1]["拡大確認回数"],rows[0]["拡大確認回数"])
            self.assertEqual(rows[2]["判定結果"],"未確認")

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

class CrowdedStalls(unittest.TestCase):
    def setUp(self):
        self.zones = {uid:[(.1,y),(.3,y),(.3,y+.1),(.1,y+.1)]
                      for uid,y in (("far",.45),("near",.55))}
        self.cars = [dict(bbox=[120,y,280,y+300],name="car",image_size=(1000,1000),
                          confidence=.82,point=(.2,(y+300)/1000)) for y in (250,340)]
        self.review = StallReview(self.zones,None,[],inside,None)
        self.review.scan = lambda frame:self.cars

    def step(self,now,main=None):
        states = dict.fromkeys(self.zones,"unknown")
        self.review.apply(None,now,main or [],states,{})
        return states

    def test_two_overlapping_cars_and_one_car(self):
        for t in range(9):
            states = self.step(t)
        self.assertEqual(states,{"near":"occupied","far":"occupied"})
        self.review.reset()
        self.cars = self.cars[1:]
        for t in range(9):
            states = self.step(t)
        self.assertEqual(states,{"near":"occupied","far":"unknown"})
        self.assertEqual(self.review.notes["near"],"車体下部で照合")

    def test_crop_dedup_preserves_two_lower_edges(self):
        self.review.model = Mock()
        self.review.model.predict.side_effect=lambda crops,**kw:[None for _ in crops]
        self.review.boxes=lambda *args:self.cars*2 if args[-1]==(0,0) else []
        found = StallReview.scan(self.review,np.zeros((1000,1000,3),dtype=np.uint8))
        self.assertCountEqual([d["lower_uid"] for d in found],["far","near"])

    def test_corroborated_only_by_current_stationary_track(self):
        self.cars = self.cars[:1]
        for t in range(8):
            self.step(t)
        live = dict(self.cars.pop(),zone_candidate="far",stationary=True,track_id=4)
        for t in range(8,15):
            self.assertEqual(self.step(t,[live])["far"],"occupied")
        self.assertEqual(self.review.notes["far"],"全景の静止車両で再確認")
        self.assertEqual(self.step(15,[dict(live,demo_moving=True)])["far"],"unknown")
        self.assertEqual(self.step(16,[live])["far"],"unknown")

    def test_adjacent_car_does_not_cancel_the_other_stall(self):
        for t in range(9):
            self.step(t)
        self.cars.pop(0)
        self.assertEqual(self.step(9),{"near":"occupied","far":"occupied"})
        self.step(10)
        self.step(11)
        self.assertEqual(self.step(12),{"near":"occupied","far":"unknown"})

    def test_shared_boundary_cannot_activate_two_stalls(self):
        self.cars = [dict(self.cars[0],bbox=[120,500,280,560],confidence=.32)]
        for t in range(10):
            self.assertNotIn("occupied",self.step(t).values())

    def test_small_distant_fragment_with_pixel_noise(self):
        zones = {"a":[(.1,.1),(.14,.1),(.14,.13),(.1,.13)]}
        review = StallReview(zones,None,[],inside,None)
        for t in range(8):
            x = 102+t%2
            d = dict(bbox=[x,102,x+5,109],image_size=(1000,1000),confidence=.51)
            review.observe([d],t,[],{"a":"unknown"})
            self.assertEqual(review.confirmed,{"a"} if t==7 else set())
        self.assertEqual(review.notes["a"],"車体端で照合")
        review.reset()
        review.observe([dict(d,confidence=.25)],0,[],{"a":"unknown"})
        self.assertFalse(review.pending)

    def test_stationary_track_can_bridge_ambiguous_sensor_only_until_movement(self):
        self.cars = self.cars[:1]
        for t in range(7):
            self.step(t)
        main = dict(self.cars.pop(),track_id=15,stationary=True,zone_touched=["far","near"])
        # Full frame track has no usable bottom-centre estimate.
        main.pop("image_size")
        for t in range(7,14):
            self.assertEqual(self.step(t,[main])["far"],"occupied")
        self.assertEqual(self.step(14,[dict(main,departing_space=True)])["far"],"unknown")

    def test_csv_explains_adjacent_assignments(self):
        import csv
        from tempfile import TemporaryDirectory
        from accuracy_report import AccuracyReport
        with TemporaryDirectory() as folder:
            report = AccuracyReport(folder,None,{"space_labels":{"far":"B-17","near":"B-16"}},self.zones,"録画")
            for t in range(7):
                report.observe(t,1,self.step(t),None,[],self.review)
            report.close()
            with report.path.open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            far,near = rows[-2:]
            self.assertEqual(far["センサー接触候補数"],"2")
            self.assertEqual(far["接触候補の割当先"],"B-16、B-17")
            self.assertEqual(near["区画照合の詳細"],"複数車両の一対一照合")
            self.assertEqual(near["判定結果"],"駐車中")

    def test_zoom_only_evidence_retained_for_confirmation(self):
        self.cars = [dict(self.cars[0],focused=True)]
        self.review.focus = ("far",)
        for t in range(7):
            states = self.step(t)
            self.assertIn("far",self.review.focused_last)
            self.assertIn("far",self.review.focus)
        self.assertEqual(states["far"],"occupied")
        self.assertIn("個別拡大",self.review.notes["far"])
