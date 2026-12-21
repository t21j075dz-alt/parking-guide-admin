import unittest
import numpy as np
from monitor import inside
from stall_review import StallReview, sample_body
from vacancy_reference import VacancyReference
from video_demo_support import demo_status_rows


class VisiblePavement(unittest.TestCase):
    def setUp(self):
        self.zones={"space_008":[(.4,.35),(.6,.35),(.6,.65),(.4,.65)]}
        self.ref=VacancyReference(self.zones,[])
        self.review=StallReview(self.zones,None,[],inside,None,nikko_labels={"space_008":"A-8"})
        self.frame=np.random.default_rng(2).integers(123,140,(200,400,3),dtype=np.uint8)
        self.frame[30:36,40:180]=220  # lane marking outside the stall
        self.uid="space_008"

    def step(self,t,vehicles=(),blocks=(),state="unknown",dark=False,scan=True):
        states={self.uid:state}
        phases={self.uid:"stopped" if state=="occupied" else state}
        if scan:
            self.review.observe([],t,[],states)
        self.ref.apply(self.frame,t,states,phases,vehicles,blocks,self.review,dark)
        self.assertEqual(states[self.uid]=="available",phases[self.uid]=="available")
        return states[self.uid]

    def test_without_selection_to_user_payload(self):
        for t in range(8):
            self.assertEqual(self.step(t),"unknown")
        state=self.step(8)
        self.assertEqual(state,"available")
        config=dict(facility_id="nikko-test-001",camera_id="nikko-recording-01",source=-1,
                    camera_verified_external=False,video_demo_only=True,space_uids=[self.uid],space_zones=self.zones)
        row=demo_status_rows(config,{self.uid:state},"2026-12-21T04:07:00Z",{self.uid:state})[0]
        self.assertEqual((row["source"],row["status"],row["occupancy_phase"]),
                         ("recorded_video_demo","available","available"))
        self.assertEqual(self.step(9,[dict(zone_candidate="front",bbox=(160,86,240,160))]),"unknown")
        self.assertEqual(self.step(10),"unknown")

    def test_blind_spots_and_changed_surface(self):
        for _ in range(10):
            self.assertEqual(self.step(_,scan=False),"unknown")
        for t in range(10,21):
            self.assertEqual(self.step(t,blocks=[dict(bbox=(165,80,180,100))]),"unknown")
        self.frame[90:120,175:223]=[52,72,126]
        for t in range(21,32):
            self.assertEqual(self.step(t),"unknown")
        self.frame.fill(130)
        for t in range(32,43):
            self.assertEqual(self.step(t),"unknown")

    def test_exit_with_pedestrian(self):
        self.assertEqual(self.step(1,state="available",blocks=[dict(point=(.5,.5))]),"unknown")
        self.assertEqual(self.step(2,state="available"),"available")

    def test_occlusion_with_real_review_history(self):
        self.frame[45:116,160:200]=45
        box=[160,45,240,116]
        car=dict(bbox=box,image_size=(400,200),confidence=.85,name="car")
        self.review.scan=lambda f:[dict(car,_signature=sample_body(f,box))]
        for t in range(7):
            states={self.uid:"unknown"}
            self.review.apply(self.frame,t,[],states,{})
        self.assertEqual(states[self.uid],"occupied")
        self.assertIn(self.uid,self.review.row_memory)
        self.review.scan=lambda f:[]
        self.frame[85:180,150:250]=236
        front=dict(zone_candidate="front",confidence=.8,bbox=[150,85,250,180])
        for t in range(7,19):
            states={self.uid:"unknown"}
            self.review.apply(self.frame,t,[front],states,{})
            self.assertEqual(states[self.uid],"occupied")
        self.assertIn(self.uid,self.review.visual_hold)
        self.review.apply(self.frame,19,[front],{self.uid:"unknown"},{},dark=True)
        self.assertFalse(self.review.row_memory)

    def test_loss_and_darkness_are_not_vacancy(self):
        self.step(0,state="occupied")
        for t in range(1,14):
            self.assertEqual(self.step(t),"unknown")
        self.ref.reset()
        for t in range(14,25):
            self.assertEqual(self.step(t,dark=True),"unknown")

    def test_row_memory_requires_visible_texture_and_expires(self):
        self.review.scan=lambda frame:[]
        box=[160,45,240,116]
        self.frame[45:116,160:200]=45
        front=dict(zone_candidate="front",confidence=.8,bbox=[150,85,250,180])
        self.review.row_memory[self.uid]=(0,box,sample_body(self.frame,box))
        self.frame[85:180,150:250]=236
        def observed(t):
            states={self.uid:"unknown"}
            self.review.apply(self.frame,t,[front],states,{})
            return states[self.uid]
        for t in range(1,26):
            self.assertEqual(observed(t),"occupied")
        self.assertEqual(observed(26),"unknown")
        self.review.row_memory[self.uid]=(27,box,sample_body(self.frame,box))
        self.frame[45:85,160:200]=215
        self.assertEqual(observed(28),"unknown")
        self.assertFalse(self.review.row_memory)
