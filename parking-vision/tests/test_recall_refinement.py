import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from recall_roi import save_roi,load_roi
from covered_tracking import covered_match,CoveredObservation
from precision_tracking import append_tiles

class RecallRefinementTests(unittest.TestCase):
    def test_roi_roundtrip_and_source_guard(self):
        with TemporaryDirectory() as folder:
            src=Path(folder)/"movie.mp4"
            src.write_bytes(b"video")
            path=Path(folder)/"roi.json"
            polygon=[(.1,.1),(.9,.1),(.9,.9),(.1,.9)]
            save_roi(path,src,(1080,1920,3),polygon,None)
            self.assertEqual(load_roi(path,src,(1080,1920,3))["parking"],polygon)
            with self.assertRaises(ValueError):
                load_roi(path,src,(720,1280,3))
    def test_partial_candidate_never_confirmed(self):
        polygon=[(.7,.7),(1.,.7),(1.,1.),(.7,1.)]
        d=dict(name="car",track_id=None,point=(.85,.95),bbox=[75,75,95,99],confidence=.22)
        self.assertTrue(covered_match(d,polygon,(100,100,3)))
        t=CoveredObservation(polygon,(100,100,3))
        self.assertEqual(t.update([d],0.),("PARTIAL CANDIDATE",[],[]))
        self.assertEqual(t.update([],1.),("UNKNOWN",[],[]))
    def test_corroborated_seed_without_raw_id(self):
        d=dict(name="car",track_id=None,point=(.5,.5),bbox=[10,10,40,40],confidence=.8)
        out=append_tiles([d],[d])
        self.assertEqual(len(out),1)
        self.assertTrue(out[0]["recall_seed"])

if __name__=="__main__":
    unittest.main()
