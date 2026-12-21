import unittest
from unittest.mock import Mock
import numpy as np
from monitor import inside
from recorded_parking_states import RecordedParkingStateMachine
from stall_review import StallReview, review_windows
from vehicle_zone import sensor_matches

ZONES = {f"space_{n:03}": [(x,y+dy) for x,dy in ((.75,0),(.95,0),(.95,.06),(.75,.06))]
         for n,y in ((11,.20),(10,.26),(9,.32),(8,.38),(7,.44))}
LABELS = {k:"A-"+str(int(k[-3:])) for k in ZONES}


def vehicle(bottom,score=.8,tid=1):
    return dict(name="car",bbox=[760,bottom-144,940,bottom],image_size=(1000,1000),
                confidence=score,point=(.85,bottom/1000),stacked_row=True,track_id=tid)


class NikkoReplay(unittest.TestCase):
    def test_row(self):
        cars = [vehicle(b,tid=i+1) for i,b in enumerate([260,320,380,440,500])]
        for item,key in zip(cars,ZONES):
            self.assertEqual(sensor_matches([item],ZONES,inside)[0][0],key)
        for items in (cars,cars[::-1]):
            winners = [uid for uid,_,_ in sensor_matches(items,ZONES,inside)]
            self.assertEqual(winners,[list(ZONES)[v["track_id"]-1] for v in items])
        # A single physical vehicle can never occupy multiple bays.
        self.assertEqual(sum(bool(u) for u,_,_ in sensor_matches([cars[-1]],ZONES,inside)),1)

    def test_roof_overlap_does_not_claim_the_back_row(self):
        for bottom,n in ((300,10),(360,9),(420,8),(480,7)):
            car=vehicle(bottom)
            winner,touched,_=sensor_matches([car],ZONES,inside)[0]
            self.assertGreater(len(touched),1)
            self.assertEqual(winner,f"space_{n:03}")
        self.assertIsNone(sensor_matches([vehicle(405)],ZONES,inside)[0][0])

    def test_same_track_cannot_hold_two_spaces(self):
        machine=RecordedParkingStateMachine(ZONES,"sensor",[],verify_entry=True)
        for t in range(9):
            states,_=machine.update([vehicle(380)],ZONES,inside,t)
        self.assertEqual(states["space_009"],"occupied")
        for t in range(9,23):
            states,_=machine.update([vehicle(440)],ZONES,inside,t)
            self.assertLessEqual(list(states.values()).count("occupied"),1)
        self.assertEqual(states["space_008"],"occupied")
        self.assertEqual(states["space_009"],"unknown")

    def test_weak_track_alone_cannot_latch(self):
        machine = RecordedParkingStateMachine(ZONES,"sensor",[],verify_entry=True)
        for t in range(12):
            states,_ = machine.update([vehicle(440,.38 if t!=4 else .67)],ZONES,inside,t)
            self.assertNotIn("occupied",states.values())
        for t in range(12,19):
            states,_ = machine.update([vehicle(440)],ZONES,inside,t)
        self.assertEqual(states["space_008"],"occupied")

    def test_b18_low_confidence_recurrence(self):
        u="space_043"
        zones={u:ZONES["space_011"]}
        review=StallReview(zones,None,[],inside,None,nikko_labels={u:"B-18"})
        states={u:"unknown"}
        for t,score in zip((74.867,76,77.033,79.267,81.2,83.667),(.353,.357,.391,.387,.372,.366)):
            review.observe([dict(vehicle(260,score),view_count=2)],t,[],states)
            self.assertFalse(review.confirmed)
            self.assertFalse(review.for_display([],states,t))
            self.assertIn("低信頼",review.notes[u])
        for t in range(90,102):
            review.observe([vehicle(260,.45)],t,[],states)
            self.assertFalse(review.confirmed)
        for t in range(102,111):
            review.observe([dict(vehicle(260,.45),view_count=2)],t,[],states)
        self.assertEqual(review.confirmed,{u})

    def test_second_b18_sequence_and_csv(self):
        import csv
        import tempfile
        from accuracy_report import AccuracyReport
        u="space_043"
        zones={u:ZONES["space_011"]}
        review=StallReview(zones,None,[],inside,None,nikko_labels={u:"B-18"})
        states={u:"unknown"}
        # Approximate elapsed times and scores. Synthetic stationary box.
        with tempfile.TemporaryDirectory() as folder:
            report=AccuracyReport(folder,None,{},zones,"録画")
            for t,score in [(295.3,.410),(296.3,.403),(297.367,.389),(298.433,None),
                            (299.467,.411),(299.6,.390),(300.733,.384),(304.4,.3503)]:
                hits=[] if not score else [dict(vehicle(260,score),view_count=2)]
                review.observe(hits,t,[],states)
                self.assertFalse(review.confirmed)
                report.observe(t,1,states,{},[],review)
            report.close()
            with report.path.open(encoding="utf-8-sig") as stream:
                last=list(csv.DictReader(stream))[-1]
            self.assertEqual(last["照合画像数"],"2")
            self.assertEqual(last["検出枠（左 上 右 下）"],"760 116 940 260")
            self.assertIn("低信頼",last["判定の内訳"])

    def test_rotation_uses_labels_and_two_extra_crops(self):
        def square(x):
            return [(x,.10),(x+.06,.10),(x+.06,.16),(x,.16)]
        zones=dict(ZONES,space_015=square(.5),space_043=square(.2))
        labels=dict(LABELS,space_015="A-14",space_043="B-18")
        model=Mock()
        model.predict.side_effect=lambda crops,**kw:[None for crop in crops]
        review=StallReview(zones,model,[],inside,lambda *args:[],nikko_labels=labels)
        frame=np.zeros((1000,1000,3),np.uint8)
        for t,key in enumerate(("space_015","space_043")):
            model.reset_mock()
            review.apply(frame,t,[],dict.fromkeys(zones,"unknown"),{})
            self.assertIn(key,review.focused_last)
            self.assertTrue(set(list(ZONES)[:4]).issubset(review.focused_last))
            self.assertLessEqual(sum(len(c.args[0]) for c in model.predict.call_args_list),
                                 3+len(review_windows(zones,1000,1000)))

    def test_two_boxes_from_one_view_are_not_independent(self):
        model=Mock()
        model.predict.side_effect=lambda crops,**kw:[i.shape for i in crops]
        def detect(shape,*args):
            return [vehicle(260,.41),vehicle(260,.41)] if shape[1]==1000 else []
        review=StallReview(ZONES,model,[],inside,detect,nikko_labels=LABELS)
        hits=review.scan(np.zeros((1000,1000,3),np.uint8))
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]["view_count"],1)
