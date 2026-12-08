import unittest
from admin_vision_contract import validate_ids, validate_layout, validate_profile, map_facility, PROJECT_URL, compare_saved_rows

class AdminVisionContractTests(unittest.TestCase):
    def config(self):
        return {"facility_id":"home-test-001", "space_zones":{"space_001":[]},
                "source":0,"camera_verified_external":True,"supabase_url":PROJECT_URL}
    def test_camera_zero_and_valid_ids(self):
        validate_profile(self.config(), "usb", "live")
        validate_layout(self.config(), ["space_001","space_002"])
    def test_mismatched_ids_rejected(self):
        with self.assertRaises(ValueError):
            validate_layout(self.config(), ["space_002"])
    def test_wrong_facility_or_mode_rejected(self):
        for p,m in [("home_video","live"),("usb","video")]:
            with self.assertRaises(ValueError):
                validate_profile(self.config(), p, m)
    def test_unsafe_empty_and_wrong_project_rejected(self):
        for patch in [{"allow_unverified_initial_empty":True},{"supabase_url":"https://example.com"}]:
            with self.assertRaises(ValueError):
                validate_profile(dict(self.config(), **patch), "usb", "live")
    def test_recorded_alias(self):
        self.assertEqual(map_facility("home-video-demo-001"),"home-test-001")
    def test_duplicate_invalid_ids(self):
        for ids in [[],["space_001","space_001"],["wrong"]]:
            with self.assertRaises(ValueError):
                validate_ids(ids)

    def test_readback_requires_exact_fresh_result(self):
        row = {"space_uid":"space_001","status":"occupied","source":"yolo","checked_at":"2026-12-08T05:00:00Z"}
        self.assertTrue(compare_saved_rows([row], [dict(row, checked_at="2026-12-08T05:00:00+00:00")]))
        self.assertFalse(compare_saved_rows([row], [dict(row, status="available")]))
        self.assertFalse(compare_saved_rows([row], [dict(row, source="recorded_video_demo")]))
        self.assertFalse(compare_saved_rows([row], [dict(row, checked_at="2026-12-08T04:59:55Z")]))
        self.assertFalse(compare_saved_rows([row], []))
