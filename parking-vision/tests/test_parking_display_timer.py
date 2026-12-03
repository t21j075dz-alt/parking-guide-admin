import unittest
from types import SimpleNamespace
from parking_display_timer import format_parking_time, live_timers, recorded_timers
from recorded_parking_states import StallProgress

class ParkingTimerTests(unittest.TestCase):
    def test_seconds_and_long_stay(self):
        self.assertEqual(format_parking_time(134.9),"00:02:14")
        self.assertEqual(format_parking_time(90061),"25:01:01")
        self.assertIsNone(format_parking_time(-1))
        self.assertIsNone(format_parking_time(float("nan")))
    def test_live_known_and_unknown(self):
        a=SimpleNamespace(phase="parked",parked_clock=10.,parked_at="verified")
        b=SimpleNamespace(phase="parked",parked_clock=12.,parked_at=None)
        c=SimpleNamespace(phase="exiting",parked_clock=10.,parked_at="verified")
        self.assertEqual(live_timers({1:a,2:b,3:c},15.9),{1:"00:00:05",2:"~00:00:03"})
    def test_recorded_clock_and_exit_rollback(self):
        s=StallProgress(track_id=1)
        s.set_phase("stopped",5.)
        self.assertEqual(recorded_timers({"A":s},15.),{1:"~00:00:10"})
        s.set_phase("exiting",16.)
        self.assertEqual(recorded_timers({"A":s},17.),{})
        s.set_phase("stopped",18.)
        self.assertEqual(recorded_timers({"A":s},20.),{1:"~00:00:15"})
        s.set_phase("available",21.)
        s.set_phase("stopped",24.)
        self.assertEqual(recorded_timers({"A":s},25.),{1:"~00:00:01"})
    def test_ambiguous_id_not_timed(self):
        a=StallProgress(track_id=1); a.set_phase("stopped",5.)
        b=StallProgress(track_id=1); b.set_phase("stopped",6.)
        self.assertEqual(recorded_timers({"A":a,"B":b},10.),{})
    def test_new_recorded_machine_starts_without_timer(self):
        s=StallProgress(track_id=1)
        self.assertEqual(recorded_timers({"A":s},100.),{})

if __name__=="__main__":
    unittest.main()
