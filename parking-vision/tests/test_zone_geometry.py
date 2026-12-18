"""Regression: camera calibration corners may be clicked in any order."""
import unittest

from monitor import inside, load_config, space_for
from zone_geometry import normalize_corners, audit_zones, small_zone_ids, detail_inference_plan


class ZoneGeometryRegressionTest(unittest.TestCase):
    def test_crossed_click_order_is_repaired(self):
        crossing = [[.1, .2], [.3, .5], [.3, .2], [.1, .5]]
        ordered = normalize_corners(crossing)
        self.assertTrue(inside((.2, .35), ordered))
        self.assertFalse(inside((.7, .35), ordered))
        self.assertEqual(space_for((.2, .35), {"space_001": ordered}), "space_001")

    def test_small_valid_quadrilateral_is_not_a_calibration_error(self):
        corners=[[.45,.30],[.453,.304],[.453,.30],[.45,.304]]
        zone=normalize_corners(corners)
        self.assertTrue(inside((.4515,.302),zone))
        self.assertEqual(small_zone_ids({"space_tiny":zone}),["space_tiny"])
        self.assertEqual(audit_zones({"space_tiny":zone}),[])
        with self.assertRaises(ValueError):
            normalize_corners([[.45,.30],[.451,.301],[.452,.302],[.453,.303]])

    def test_small_stall_uses_high_detail_and_only_explicit_roi(self):
        zones={"s":normalize_corners([[.45,.3],[.453,.3],[.453,.304],[.45,.304]])}
        roi=[[.4,.2],[.7,.2],[.7,.6],[.4,.6]]
        crop,size=detail_inference_plan(1920,1080,zones,roi,960)
        self.assertGreater(size,960)
        self.assertGreater(crop[0],0)
        self.assertGreater(crop[1],0)
        self.assertLess(crop[2],1920)
        self.assertLess(crop[3],1080)
        self.assertEqual(detail_inference_plan(1920,1080,zones,roi,960,"off"),((0,0,1920,1080),960))
        self.assertEqual(detail_inference_plan(1920,1080,zones,[],960),((0,0,1920,1080),1536))
        self.assertEqual(detail_inference_plan(1920,1080,{"n":[[.1,.1],[.3,.1],[.3,.3],[.1,.3]]},roi,960),((0,0,1920,1080),960))

    def test_reject_duplicate_and_collinear_points(self):
        with self.assertRaises(ValueError):
            normalize_corners([[.1,.1],[.1,.1],[.3,.3],[.3,.1]])
        with self.assertRaises(ValueError):
            normalize_corners([[.1,.1],[.2,.2],[.3,.3],[.4,.4]])

    def test_detect_real_stall_overlap_but_not_touching_edge(self):
        touching = {
            "A": normalize_corners([[.1,.3],[.4,.3],[.4,.8],[.1,.8]]),
            "B": normalize_corners([[.4,.3],[.7,.3],[.7,.8],[.4,.8]]),
        }
        self.assertFalse(any("重なって" in s for s in audit_zones(touching)))
        overlapping = {**touching,
                       "C": normalize_corners([[.2,.35],[.6,.35],[.6,.85],[.2,.85]])}
        self.assertTrue(any("重なって" in s for s in audit_zones(overlapping)))


if __name__ == "__main__":
    unittest.main()
