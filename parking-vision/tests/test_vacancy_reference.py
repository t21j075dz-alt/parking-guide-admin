import csv
import tempfile
import unittest
from types import SimpleNamespace
import numpy as np
from vacancy_reference import VacancyReference, choices
from accuracy_report import AccuracyReport


class TestVacancy(unittest.TestCase):
    def setUp(self):
        self.frame = np.full((100,200,3),130,np.uint8)
        self.zones = {"a":[[0,0],[.49,0],[.49,1],[0,1]],"b":[[.5,0],[1,0],[1,1],[.5,1]]}
        self.ref = VacancyReference(self.zones)
        self.ref.register(self.frame, ["a"])

    def run_at(self,t,frame=None,vehicles=(),blockers=(),review=None,dark=False,state="unknown"):
        states = {"a":state,"b":"unknown"}
        phases = dict(states)
        self.ref.apply(self.frame if frame is None else frame,t,states,phases,vehicles,blockers,review,dark)
        self.assertEqual(states["b"],"unknown")
        return states["a"]

    def test_stability_and_loop(self):
        self.assertEqual([self.run_at(t) for t in range(4)],["unknown"]*3+["available"])
        self.ref.reset()
        self.assertEqual(self.run_at(0),"unknown")
        self.assertEqual(self.run_at(5),"unknown")

    def test_changed_surface_and_occupied(self):
        changed = self.frame.copy()
        changed[20:52,22:49]=40
        for t in range(6):
            self.assertEqual(self.run_at(t,changed),"unknown")
        for t in range(6,11):
            self.assertEqual(self.run_at(t,state="occupied"),"occupied")
        self.assertEqual(self.run_at(11),"unknown")

    def test_obstacle_and_candidate(self):
        for t in range(5):
            self.run_at(t)
        self.assertEqual(self.run_at(5,blockers=[dict(bbox=[10,30,50,80])]),"unknown")
        for t in range(6,11):
            self.assertEqual(self.run_at(t,vehicles=[dict(zone_candidate="a")]),"unknown")
        for t in range(11,16):
            self.assertEqual(self.run_at(t,dark=True),"unknown")

    def test_neighbor_and_uncertain(self):
        review = SimpleNamespace(pending={},confirmed=set(),visual_hold=set(),contacts={"a":["b"]},
                                 visible=[],warning=None,checked={"a"},last=0)
        for t in range(4):
            review.last=t
            result = self.run_at(t,vehicles=[dict(zone_candidate="b",zone_touched=["a"],demo_stopped=True,confidence=.8)],review=review)
        self.assertEqual(result,"available")
        review.contacts["a"]=[None]
        self.assertEqual(self.run_at(4,review=review),"unknown")
        review.contacts.clear()
        for t in range(6,11):
            self.assertEqual(self.run_at(t,review=review),"unknown")

    def test_thumbnail_and_csv(self):
        opts=choices(self.frame,self.zones,{"a":"A-2"},["a"])
        self.assertTrue(opts[0]["checked"] and opts[0]["thumbnail"])
        self.assertFalse(opts[1]["checked"])
        with tempfile.TemporaryDirectory() as folder:
            report=AccuracyReport(folder,None,{},self.zones,"録画")
            for t in range(4):
                report.observe(t,1,{"a":self.run_at(t)}, {}, [], None, vacancy=self.ref)
            report.close()
            with report.path.open(encoding="utf-8-sig") as stream:
                rows=list(csv.DictReader(stream))
            self.assertEqual(rows[-2]["空き判定の根拠"],"目視確認済みの路面と一致")
            self.assertEqual(rows[-1]["空き判定の根拠"],"空き基準未設定")

    def test_preview_answer(self):
        import cv2
        import json
        from pathlib import Path
        from unittest.mock import patch
        from admin_vision_contract import approve_preview
        with tempfile.TemporaryDirectory() as folder:
            selected = []
            def respond(_):
                pending = json.loads((Path(folder)/"approval.json").read_text(encoding="utf-8"))
                self.assertEqual(pending["emptyChoices"][0]["uid"],"a")
                (Path(folder)/("approved-"+pending["id"])).write_text('["a"]')
            with patch("time.sleep",side_effect=respond):
                self.assertTrue(approve_preview(folder,self.frame,cv2,"確認",choices(self.frame,self.zones,None,[]),selected))
            self.assertEqual(selected,["a"])
            self.assertFalse((Path(folder)/"approval.json").exists())
