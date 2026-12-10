import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from pedestrian_flow import gate_settings,CrossingCounter,business_open,save_counts,daily_history
from tracking_display import display_state,BLUE,RED,ORANGE,WHITE,GREEN,GRAY

class FlowTests(unittest.TestCase):
    def setUp(self):
        self.gate=gate_settings({"enabled":True,"a":[.2,.5],"b":[.8,.5],"inside":[.5,.8]})
    def test_in_out_and_duplicate(self):
        c=CrossingCounter(self.gate)
        def tick(y,t,x=.5):
            return c.observe([{"name":"person","person_confirmed":True,"track_id":1,"point":[x,y]}],t)
        self.assertEqual(tick(.3,0),[])
        self.assertEqual(tick(.3,1),[])
        self.assertEqual(tick(.7,2),[])
        self.assertEqual(tick(.7,3),["entry"])
        self.assertEqual(tick(.7,4),[])
        tick(.3,5)
        self.assertEqual(tick(.3,6),["exit"])
        self.assertEqual((c.entered,c.exited),(1,1))
    def test_outside_line_or_missing_not_counted(self):
        for x,gap in [(.95,1),(.5,8)]:
            c=CrossingCounter(self.gate)
            for t,y in [(0,.3),(1,.3),(1+gap,.7),(2+gap,.7)]:
                c.observe([{"name":"person","person_confirmed":True,"track_id":1,"point":[x,y]}],t)
            self.assertEqual(c.entered,0)
    def test_hours_overnight_and_closed(self):
        now=datetime(2026,12,7,16,tzinfo=timezone.utc) # Tue 01:00 JST
        self.assertTrue(business_open({"weeklyHours":{"1":[["22:00","02:00"]]}},now))
        self.assertFalse(business_open({},now))
        self.assertFalse(business_open({"closed":True,"weeklyHours":{"1":[["22:00","02:00"]]}},now))
    def test_counts_persist_by_camera(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.sqlite3"
            now=datetime(2026,12,8,1,tzinfo=timezone.utc)
            save_counts("a","b",["entry","exit"],now,path)
            save_counts("a","b",["entry"],now,path)
            self.assertEqual(daily_history("a","b",path),[{"day":"2026-12-08","entered":2,"exited":1}])
            self.assertEqual(daily_history("a","c",path),[])
    def test_display_colors(self):
        car={"name":"car"}
        self.assertEqual(display_state(car,"moving")[0],BLUE)
        self.assertEqual(display_state(car,"parked")[0],RED)
        self.assertEqual(display_state(car,"exiting")[0],ORANGE)
        self.assertEqual(display_state(dict(car,zone_candidate="space_1"),"moving")[0],ORANGE)
        self.assertEqual(display_state(car,"moving","stopped")[0],RED)
        self.assertEqual(display_state({"name":"person"},"parked")[0],WHITE)
        self.assertEqual(display_state({"name":"motorcycle"},"parked")[0],GREEN)
        self.assertEqual(display_state(dict(car,night_verified=False),"parked")[0],GRAY)
