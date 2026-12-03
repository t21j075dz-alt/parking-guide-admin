import unittest
import numpy as np
from vehicle_cuboid import (VehicleCuboids, fit_calibrated, project, world_corners,
                            bounds, footprint_candidate)

class CuboidTests(unittest.TestCase):
    def test_hold_and_expire(self):
        tracker = VehicleCuboids()
        d = {"track_id": 1, "name":"car", "confidence":.9,
             "bbox":[100,100,300,250]}
        first = tracker.update([d],0.,(480,640,3),{})[0]
        self.assertEqual(first["kind"],"illustrative")
        smaller = dict(d,bbox=[100,100,200,180])
        held = tracker.update([smaller],.2,(480,640,3),{})[0]
        self.assertTrue(held["kind"].startswith("held"))
        np.testing.assert_allclose(first["points"],held["points"])
        self.assertIsNone(held["zone"])
        self.assertEqual(tracker.update([],1.,(480,640,3),{}),[])
    def test_no_initialization_on_overlap(self):
        t = VehicleCuboids()
        a = {"track_id":1,"name":"car","confidence":.9,"bbox":[100,100,300,250]}
        self.assertEqual(t.update([a,dict(a,track_id=2)],0.,(480,640,3),{}),[])
    def test_footprint(self):
        points = np.array([[.2,.2],[.4,.2],[.4,.4],[.2,.4]])
        uid, frac = footprint_candidate(points,{"A":[[.1,.1],[.5,.1],[.5,.5],[.1,.5]]})
        self.assertEqual(uid,"A")
        self.assertAlmostEqual(frac,1.,places=4)
    def test_calibrated_reprojection(self):
        p = np.array([[.3,.5,0.,5.],[0.,.35,-.4,4.],[0.,1.,0.,10.]])
        dims=(4.5,1.8,1.55)
        pts, valid=project(p,world_corners(np.array([0.,3.]),np.array(.4),dims))
        self.assertTrue(valid)
        fit=fit_calibrated(p,bounds(pts),dims)
        self.assertIsNotNone(fit)
        self.assertLess(np.max(np.abs(bounds(fit[0])-bounds(pts))),.035)
    def test_reset_clock(self):
        t=VehicleCuboids()
        d={"track_id":1,"name":"car","confidence":.9,"bbox":[100,100,300,250]}
        t.update([d],2.,(480,640,3),{})
        self.assertEqual(t.update([],0.,(480,640,3),{}),[])

if __name__ == "__main__":
    unittest.main()
