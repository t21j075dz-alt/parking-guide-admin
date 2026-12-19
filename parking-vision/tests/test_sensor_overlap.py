import unittest
from monitor import inside, classify_spaces
from vehicle_zone import annotate_vehicle_zones, sensor_candidate
from recorded_parking_states import RecordedParkingStateMachine

class VirtualSensorTests(unittest.TestCase):
    zones = {"a":[[.1,.3],[.45,.3],[.45,.8],[.1,.8]],
             "b":[[.45,.3],[.8,.3],[.8,.8],[.45,.8]]}
    def detection(self, box, **kwargs):
        return dict(bbox=box,image_size=(1000,1000), confidence=.9,track_id=1,point=(.27,.9), **kwargs)
    def test_overhang_covers_sensor(self):
        d=self.detection([60,150,440,930])
        uid,touched,_=sensor_candidate(d,self.zones,inside)
        self.assertEqual((uid,touched),("a",{"a"}))
        annotate_vehicle_zones([d],self.zones,inside,(1000,1000,3),sensor_mode=True)
        self.assertEqual(classify_spaces([d],[],self.zones,{1})["a"],"occupied")
    def test_two_sensors_ambiguous(self):
        uid,touched,_=sensor_candidate(self.detection([70,180,850,930]),self.zones,inside)
        self.assertIsNone(uid)
        self.assertEqual(touched,{"a","b"})
    def test_video_waits_for_stationarity_and_does_not_clear_on_loss(self):
        machine=RecordedParkingStateMachine(self.zones,geometry_mode="sensor")
        for t in range(6):
            status,_=machine.update([self.detection([60,150,440,930])],self.zones,inside,t)
            self.assertEqual(status["a"],"unknown" if t<5 else "occupied")
        status,_=machine.update([],self.zones,inside,7)
        self.assertEqual(status["a"],"occupied")
    def test_partial_cover_is_uncertain(self):
        d=self.detection([100,150,240,900])
        uid,touched,_=sensor_candidate(d,self.zones,inside)
        self.assertIsNone(uid)
        self.assertIn("a",touched)

    def test_optimal_assignment_and_close_alternatives(self):
        from vehicle_zone import _joint_choices
        self.assertEqual(_joint_choices([{"a":.90},{"a":.80,"b":.76}]),{0:"a",1:"b"})
        self.assertEqual(_joint_choices([{"a":.8,"b":.81},{"a":.82,"b":.81}]),{})
        self.assertEqual(_joint_choices([{"a":.7,"b":.7},{"b":.8,"c":.8},{"a":.98}]),
                         {0:"b",1:"c",2:"a"})

    def test_large_assignment(self):
        from vehicle_zone import _joint_choices
        rows = [{str(i):.9,str(i+1):.55} for i in range(12)]
        self.assertEqual(_joint_choices(rows),{i:str(i) for i in range(12)})

    def test_ambiguous_vehicle_with_supported_neighbour(self):
        from vehicle_zone import sensor_matches
        zones = {uid:[(.1,y),(.3,y),(.3,y+.1),(.1,y+.1)]
                 for uid,y in (("far",.45),("near",.55))}
        far,near = [self.detection([120,y,280,y+300]) for y in (250,340)]
        def winners(items):
            return [uid for uid,_,_ in sensor_matches(items,zones,inside)]
        self.assertEqual(winners([near]),[None])
        self.assertEqual(winners([near,far]),["near","far"])
        self.assertEqual(winners([far,near]),["far","near"])
        self.assertEqual(winners([near,near]),[None,None])
        self.assertEqual(winners([dict(far,confidence=.1),near])[1],None)

    def test_replaced_track_can_depart_after_stationary_confirmation(self):
        machine=RecordedParkingStateMachine(self.zones,geometry_mode="sensor",initially_confirmed_empty_uids=[])
        for t in range(6):
            machine.update([self.detection([60,150,440,930])],self.zones,inside,t)
        self.assertEqual(machine.stalls["a"].phase,"stopped")
        for t in range(6,15):
            d = self.detection([60,150,440,930])
            d["track_id"] = 2
            machine.update([d],self.zones,inside,t)
            if t<13:
                self.assertEqual(machine.stalls["a"].track_id,1)
        self.assertEqual(machine.stalls["a"].track_id,2)
        d = self.detection([820,400,980,900])
        d["track_id"] = 2
        _,phases = machine.update([d],self.zones,inside,15)
        self.assertEqual(phases["a"],"exiting")
        self.assertEqual(machine.update([],self.zones,inside,17)[0]["a"],"available")

    def test_ground_tie_breaker_requires_clear_evidence(self):
        from vehicle_zone import _ground_scores
        row={"a":.6,"b":.6}
        same = _ground_scores(self.detection([220,250,680,780]),row,self.zones,inside)
        self.assertEqual(same,row)
        aligned = _ground_scores(self.detection([20,250,560,780]),row,self.zones,inside)
        self.assertGreater(aligned["a"],aligned["b"])
