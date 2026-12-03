import tempfile
import unittest
from pathlib import Path
from tracker_selection import select_tracker

class TrackerSelectionTests(unittest.TestCase):
    def test_config_is_unchanged(self):
        self.assertEqual(select_tracker("config", "custom.yaml"), "custom.yaml")
    def test_baseline_choices(self):
        self.assertEqual(Path(select_tracker("botsort", "custom.yaml")).name,
                         "botsort-parking.yaml")
        self.assertEqual(select_tracker("bytetrack", "custom.yaml"), "bytetrack.yaml")
    def test_tracktrack_uses_installed_config(self):
        with tempfile.TemporaryDirectory() as folder:
            yaml = Path(folder)/"cfg"/"trackers"/"tracktrack.yaml"
            yaml.parent.mkdir(parents=True)
            yaml.write_text("tracker_type: tracktrack", encoding="utf-8")
            self.assertEqual(select_tracker("tracktrack", "old.yaml", package_dir=folder),
                             str(yaml.resolve()))
    def test_missing_tracktrack_never_falls_back(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "TrackTrack"):
                select_tracker("tracktrack", "old.yaml", package_dir=folder)
    def test_unknown(self):
        with self.assertRaises(ValueError):
            select_tracker("invalid", "old.yaml")

if __name__ == "__main__":
    unittest.main()
