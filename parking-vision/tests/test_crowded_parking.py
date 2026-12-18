import unittest
from monitor import inside, recover_sensor_cars
from vehicle_zone import sensor_matches, annotate_vehicle_zones
from recorded_parking_states import RecordedParkingStateMachine
from stable_ids import StableIdMatcher


def stall(x,y):
    return [[x-.03,y-.03],[x+.03,y-.03],[x+.03,y+.03],[x-.03,y+.03]]


def car(box, tid=1, score=.9):
    return dict(name="car",bbox=box,track_id=tid,point=((box[0]+box[2])/2000,box[3]/1000),
                image_size=(1000,1000),confidence=score)


class CrowdedParking(unittest.TestCase):
    zones={"back":stall(.50,.33),"front":stall(.50,.48)}

    def test_two_rows(self):
        cars=[car([410,230,590,380]),car([400,300,600,560],2)]
        annotate_vehicle_zones(cars,self.zones,inside,(1000,1000,3),sensor_mode=True)
        self.assertEqual([c["zone_candidate"] for c in cars],["back","front"])
        machine=RecordedParkingStateMachine(self.zones,"sensor",[])
        for t in (0,1,2,3,4,5):
            status,_=machine.update(cars,self.zones,inside,t)
            self.assertEqual(set(status.values()),{"unknown" if t<5 else "occupied"})

    def test_ambiguous_and_duplicate(self):
        duplicate = car([410,230,590,380])
        for dets in ([duplicate,dict(duplicate,track_id=3)], [car([320,195,680,505])]):
            self.assertTrue(all(uid is None for uid,_,_ in sensor_matches(dets,self.zones,inside)))

    def test_repeat_weak(self):
        tracker=StableIdMatcher()
        for t in (0,.25,.5):
            v=car([410,230,590,380],7,.41)
            annotate_vehicle_zones([v],self.zones,inside,(1000,1000,3),sensor_mode=True)
            detection=tracker.update([v],t)[0]
            self.assertEqual(detection["track_id"] is not None,t>=.5)

    def test_low_confidence_or_intermittent(self):
        for score,interval in ((.32,.3),(.4,2)):
            tracker=StableIdMatcher()
            for i in range(6):
                v=car([410,230,590,380],7,score)
                annotate_vehicle_zones([v],self.zones,inside,(1000,1000,3),sensor_mode=True)
                self.assertIsNone(tracker.update([v],i*interval)[0]["track_id"])

    def test_missing_auxiliary(self):
        first=car([410,230,590,380])
        vehicles=[first]
        recover_sensor_cars(vehicles,[first.copy(),car([410,410,590,560],2),car([0,0,90,70],3)],
                            self.zones,(1000,1000))
        self.assertEqual([d["track_id"] for d in vehicles],[1,-3])

    def test_low_fps_and_loss(self):
        machine=RecordedParkingStateMachine(self.zones,"sensor",[])
        for t in (0,2.2,4.4,6.6):
            status,_=machine.update([car([410,230,590,380])],self.zones,inside,t)
        self.assertEqual(status["back"],"occupied")
        self.assertEqual(machine.update([],self.zones,inside,15)[0]["back"],"occupied")
