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
