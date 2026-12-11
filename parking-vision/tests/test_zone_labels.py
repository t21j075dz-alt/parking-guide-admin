import unittest

import cv2

from zone_labels import fitted_label, short_label


class ZoneLabelsTest(unittest.TestCase):
    def test_number_fallback(self):
        self.assertEqual(short_label("space_001", {}), "1")
        self.assertEqual(short_label("space1", {}), "1")
        self.assertEqual(short_label("space_001", {"space_001": "B-7"}), "B-7")
        self.assertEqual(short_label("entry_zone", {}), "entry_zone")

    def test_dense_zones(self):
        used = []
        for i in range(20):
            x = i * 36
            zone = [(x, 0), (x+36, 0), (x+36, 60), (x, 60)]
            text, _, _ = fitted_label(cv2, zone, [f"{i}: OCCUPIED", str(i)], used, 720, 100)
            self.assertEqual(text, str(i))
            self.assertIsNone(fitted_label(cv2, zone, ["1"], used, 720, 100))
        self.assertEqual(len(used), 20)

    def test_narrow_and_obscured(self):
        self.assertIsNone(fitted_label(cv2, [(4,0),(9,0),(9,40),(4,40)], ["A-10"], [], 200, 100))
        self.assertIsNone(fitted_label(cv2, [(0,0),(100,0),(100,60),(0,60)], ["A-10"],
                                       [(40,20,80,40)], 200, 100))
