"""Tests for image-based zone estimates and stationary-only occupation."""
import unittest

from monitor import VehicleTracker, classify_spaces, inside
from vehicle_zone import annotate_vehicle_zones, locate_vehicle_zone
from recorded_parking_states import bottom_footprint_candidate, RecordedParkingStateMachine


class CameraZoneTests(unittest.TestCase):
    def setUp(self):
        # Neighboring left/right parking spaces, as seen from a fixed camera.
        self.zones = {
            "space_001": [[0, .35], [.5, .35], [.5, .98], [0, .98]],
            "space_003": [[.5, .35], [1, .35], [1, .98], [.5, .98]],
        }

    def test_missing_wheels_can_use_lower_body_when_single_zone(self):
        det = {"track_id": 11, "name": "car", "confidence": .9,
               "point": (.24, .74), "bbox": [30, 20, 170, 160],
               "bottom_points": [(.24, .8)], "wheel_points": []}
        annotate_vehicle_zones([det], self.zones, inside, (200, 400, 3))
        self.assertEqual(det["zone_candidate"], "space_001")
        self.assertEqual(det["zone_basis"], "bottom-footprint")
        self.assertEqual(classify_spaces([det], [], self.zones, parked_track_ids=set())["space_001"], "unknown")
        self.assertEqual(classify_spaces([det], [], self.zones, parked_track_ids={11})["space_001"], "occupied")

    def test_straddled_lower_body_remains_uncertain(self):
        det = {"track_id": 11, "point": (.5, .75),
               "bbox": [120, 30, 280, 180], "wheel_points": []}
        uid, touched, basis = locate_vehicle_zone({**det, "image_size": (400, 200)}, self.zones, inside)
        self.assertIsNone(uid)
        self.assertGreaterEqual(len(touched), 2)

    def test_distant_sub_ten_pixel_box_can_be_confirmed_but_not_instantly(self):
        zones={"s":[[.5,.3],[.505,.3],[.505,.31],[.5,.31]]}
        # 8×7px box in the source image, below the former 10px cutoff.
        det={"bbox":[960,324,968,331],"image_size":(1920,1080),"confidence":.9,"track_id":1}
        uid,touched,_=bottom_footprint_candidate(det,zones,inside)
        self.assertEqual(uid,"s")
        self.assertIn("s",touched)
        machine=RecordedParkingStateMachine(["s"],initially_confirmed_empty_uids=[])
        for t in range(6):
            statuses,_=machine.update([dict(det)],zones,inside,t)
            self.assertEqual(statuses["s"],"occupied" if t==5 else "unknown")
        # Actual moving track leaving the distant area, not simple ID loss.
        statuses,_=machine.update([dict(det,bbox=[976,324,984,331])],zones,inside,6)
        self.assertEqual(statuses["s"],"occupied")
        statuses,phases=machine.update([dict(det,bbox=[990,324,998,331])],zones,inside,8)
        self.assertEqual(phases["s"],"available")

    def test_sub_three_pixel_and_weak_car_cannot_confirm_or_show_empty(self):
        zones={"s":[[.5,.3],[.51,.3],[.51,.32],[.5,.32]]}
        for bbox,confidence in (([963,328,965,330],.9),([960,324,968,331],.22)):
            machine=RecordedParkingStateMachine(["s"],initially_confirmed_empty_uids=["s"])
            det={"bbox":bbox,"image_size":(1920,1080),"confidence":confidence,"track_id":1}
            for t in range(8):
                statuses,_=machine.update([dict(det)],zones,inside,t)
                self.assertEqual(statuses["s"],"unknown")

    def test_tracker_can_park_using_estimated_zone_not_wheel(self):
        tracker = VehicleTracker("home-test-001", "cam1", park_seconds=5)
        det = {"track_id": 7, "point": (.26, .77),
               "zone_candidate": "space_001"}
        for t in range(0, 10):
            tracker.update([det], self.zones, [], float(t))
        self.assertEqual(tracker.vehicles[7].phase, "parked")
        self.assertEqual(tracker.vehicles[7].space_uid, "space_001")


if __name__ == "__main__":
    unittest.main()
