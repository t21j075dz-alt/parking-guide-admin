"""Nikko replay, using synthetic frames and the real tracker/review/status pipeline."""
import unittest
import numpy as np
from monitor import inside
from recorded_parking_states import RecordedParkingStateMachine
from stall_review import StallReview
from vacancy_reference import VacancyReference, replaced_vehicle
from video_demo_support import demo_status_rows


class ReplayRecovery(unittest.TestCase):
    uid = "space_007"

    def setUp(self):
        self.zones = {self.uid:[(.4,.35),(.6,.35),(.6,.65),(.4,.65)]}
        self.machine = RecordedParkingStateMachine(self.zones,"sensor",[],True)
        self.review = StallReview(self.zones,None,[],inside,None,nikko_labels={self.uid:"A-7"})
        self.review.scan = lambda frame:[]
        self.ref = VacancyReference(self.zones,[])
        self.road = np.random.default_rng(7).integers(123,140,(200,400,3),dtype=np.uint8)
        self.road[30:36,40:180] = 220
        self.car = self.road.copy()
        self.car[65:120,160:240] = 50
        self.car[90:115,160:240] = 222

    def step(self,t,detect=False,frame=None,objects=(),blocks=(),dark=False,neighbour=None):
        if frame is None:
            frame = self.car if detect else self.road
        cars = [dict(bbox=[160,45,240,120],image_size=(400,200),confidence=.93,
                     track_id=3,zone_candidate=self.uid,night_verified=True)] if detect else []
        states,phases = self.machine.update(cars,self.zones,inside,t)
        self.review.apply(frame,t,cars,states,phases,dark)
        if neighbour:
            phases["front"] = neighbour
        self.ref.apply(frame,t,states,phases,[*cars,*objects],blocks,self.review,dark,self.machine)
        config = dict(facility_id="nikko-test-001",camera_id="nikko-recording-01",source=-1,
                      camera_verified_external=False,video_demo_only=True,
                      space_uids=[self.uid],space_zones=self.zones)
        row = demo_status_rows(config,states,"2026-12-21T04:07:00Z",phases)[0]
        self.assertEqual(row["status"]=="available",row["occupancy_phase"]=="available")
        return row["status"]

    def park(self):
        for t in range(9):
            state = self.step(t,True)
        self.assertEqual(state,"occupied")

    def test_untracked_departure_clears_stale_owner_then_new_car_blocks_immediately(self):
        self.park()
        self.review.occupied_history.add(self.uid)
        for t in range(9,19):
            self.assertEqual(self.step(t),"occupied")
        self.assertEqual(self.step(19),"available")
        self.assertIn("画像変化",self.ref.decisions[self.uid])
        self.assertNotIn(self.uid,self.review.occupied_history)
        self.assertIsNone(self.machine.stalls[self.uid].track_id)
        self.assertEqual(self.step(20),"available")
        self.assertEqual(self.step(21,True),"unknown")
        for t in range(22,30):
            state = self.step(t,True)
        self.assertEqual(state,"occupied")

    def test_review_only_history_can_clear_after_surface_change(self):
        self.review.scan = lambda frame:[dict(bbox=[160,45,240,120],image_size=(400,200),
                                            confidence=.93,name="car")]
        for t in range(10):
            state = self.step(t,frame=self.car)
        self.assertEqual(state,"occupied")
        self.review.scan = lambda frame:[]
        for t in range(10,34):
            state = self.step(t)
        self.assertEqual(state,"available")

    def test_lost_id_without_ground_change_or_exposure_shift_cannot_clear(self):
        self.park()
        for t in range(9,27):
            self.assertEqual(self.step(t,frame=self.car),"occupied")
        before = self.ref.parked_surfaces[self.uid]
        self.assertFalse(replaced_vehicle(before,before+45))

    def test_stop_and_restart_after_obstruction_and_darkness(self):
        self.park()
        for t in range(9,19):
            self.step(t)
        self.assertEqual(self.step(19,blocks=[dict(point=(.5,.5))]),"occupied")
        for t in range(20,30):
            self.assertEqual(self.step(t),"occupied")
        self.assertEqual(self.step(30,dark=True),"occupied")
        for t in range(31,41):
            self.assertEqual(self.step(t),"occupied")
        self.assertEqual(self.step(41),"available")

    def test_partial_edge_of_neighbour_vs_bus_and_unassigned_box(self):
        edge = dict(zone_candidate="front",bbox=[160,121,240,195],confidence=.8,demo_stopped=True)
        self.road[121:130,160:240] = 25
        for t in range(9):
            state = self.step(t,objects=[edge],neighbour="stopped")
        self.assertEqual(state,"available")
        self.assertIn("隣接車",self.ref.decisions[self.uid])
        self.assertEqual(self.step(9,objects=[edge],neighbour="unknown"),"unknown")
        for t in range(10,22):
            bus = dict(edge,bbox=[160,85,240,195])
            self.assertEqual(self.step(t,objects=[bus],neighbour="stopped"),"unknown")

    def test_shaded_local_road_different_from_global_tone(self):
        self.road[:,:130] += 48
        self.road[:,270:] += 48
        for t in range(9):
            state = self.step(t)
        self.assertEqual(state,"available")
        self.road[70:130,160:240] += 48
        self.assertEqual(self.step(9),"unknown")

    def test_infrequent_scans_must_be_distinct_and_sufficient(self):
        for t in (0,2,4,6,8):
            self.assertEqual(self.step(t),"unknown")
        self.assertEqual(self.step(10),"available")
        self.assertEqual(self.step(15),"unknown")

    def test_unseen_stall_and_loop_reset(self):
        self.park()
        self.ref.reset()
        self.assertFalse(self.ref.parked_surfaces)
        self.ref = VacancyReference(self.zones,[(0,0),(.48,0),(.48,1),(0,1)])
        self.machine = RecordedParkingStateMachine(self.zones,"sensor",[],True)
        for t in range(10,25):
            self.assertEqual(self.step(t),"unknown")
        self.assertIn("監視範囲外",self.ref.decisions[self.uid])

    def test_ambiguous_contact_or_review_error_stops_confirmation(self):
        for t in range(8):
            self.step(t)
        self.review.scan = lambda frame:[dict(bbox=[160,45,240,120],image_size=(400,200),
                                              confidence=.25,name="car")]
        self.assertEqual(self.step(8),"unknown")
        self.review.scan = lambda frame:[]
        for t in range(9,17):
            self.assertEqual(self.step(t),"unknown")
        self.review.warning = "拡大判定エラー"
        self.assertEqual(self.step(16.5),"unknown")
        self.assertNotIn(self.uid,self.ref.trials)

    def test_registered_vacancy_after_missed_exit(self):
        self.ref.register(self.road,[self.uid])
        self.park()
        for t in range(9,19):
            self.assertEqual(self.step(t),"occupied")
        self.assertEqual(self.step(19),"available")
        self.assertEqual(self.step(20),"available")
        self.assertEqual(self.step(21,frame=self.car),"unknown")
