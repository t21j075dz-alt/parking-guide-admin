import csv
from pathlib import Path
import tempfile
import unittest

from monitor import inside
from stall_review import StallReview
from accuracy_report import AccuracyReport

ZONES = {"a":[[.1,.3],[.45,.3],[.45,.8],[.1,.8]],
         "b":[[.45,.3],[.8,.3],[.8,.8],[.45,.8]]}


def fragment(box=(110,410,195,580), score=.28, name="car"):
    return dict(bbox=box, image_size=(1000,1000), confidence=score,name=name)


class FragmentTests(unittest.TestCase):
    def setUp(self):
        self.review = StallReview(ZONES,None,[],inside,None)
        self.hits = [fragment()]
        self.review.scan = lambda f:self.hits

    def apply(self,t,main=None,**kw):
        states = dict.fromkeys(ZONES,"available")
        self.review.apply(None,t,main or [],states,{},**kw)
        return states

    def test_partial_and_reset(self):
        for name in ("car","bus","truck"):
            self.review.reset()
            self.hits = [fragment(name=name)]
            for t in range(7):
                self.assertEqual(self.apply(t),{"a":"unknown","b":"available"})
            self.assertEqual(self.apply(7),{"a":"occupied","b":"available"})
            self.assertEqual(self.apply(7.2,departures=["a"])["a"],"available")
            self.assertNotIn("a", self.review.pending)

    def test_competing_moving_dark(self):
        for group,main in [([fragment((395,410,505,580))],[]),
                           ([fragment(),fragment((350,410,430,590))],[]),
                           ([fragment()],[dict(fragment(),zone_candidate="b")]),
                           ([fragment()],[dict(fragment(),demo_moving=True)]),
                           ([fragment(score=.1)],[])]:
            self.review.reset()
            self.hits = group
            for t in range(10):
                self.assertNotIn("occupied",self.apply(t,main).values())
        self.hits = [fragment()]
        self.review.reset()
        for t in range(8):
            self.apply(t)
        self.assertNotIn("occupied",self.apply(8,dark=True).values())

    def test_movement_and_gap(self):
        for t in range(10):
            self.hits = [fragment((110,410+40*(t%2),195,580+40*(t%2)))]
            self.assertNotIn("occupied",self.apply(t).values())
        self.assertNotIn("occupied",self.apply(15).values())

    def test_short_occlusion_and_expiry(self):
        for t in range(8):
            self.apply(t)
        self.hits = []
        self.assertEqual(self.apply(8)["a"],"occupied")
        self.assertEqual(self.apply(9.6)["a"],"unknown")

    def test_alternating_confidence(self):
        for t in range(8):
            self.hits = [fragment((175,395,370,670),.85 if t%2 else .25)]
            state = self.apply(t)
            self.assertEqual(state["a"],"unknown" if t<7 else "occupied")

    def test_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            c = folder/"control"
            c.mkdir()
            cfg = {"space_uids":["a","b","c"],"space_labels":{"a":"=test","c":"A-3"}}
            report = AccuracyReport(folder,c,cfg,ZONES,"録画")
            for t in range(8):
                report.observe(t,1,self.apply(t),None,[],self.review)
            self.assertFalse((c/"accuracy.csv").exists())
            report.observe(0,2,self.apply(0),None,[],self.review)
            report.observe(.5,2,self.apply(.5),None,[],self.review)
            report.close()
            self.assertEqual(report.path.read_bytes(),(c/"accuracy.csv").read_bytes())
            with report.path.open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows),30)
            self.assertEqual(rows[0]["区画名"],"'=test")
            self.assertEqual(rows[2]["判定結果"],"未登録")
            self.assertEqual(rows[21]["判定の内訳"],"部分検出")
            self.assertEqual(rows[21]["判定結果"],"駐車中")
            self.assertEqual(rows[-1]["周回"],"2")
            self.assertEqual(rows[-1]["記録区分"],"終了")
