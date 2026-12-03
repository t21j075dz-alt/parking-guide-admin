import unittest
from temporal_tracking import TemporalCandidates,CoveredTransitions
from stable_ids import StableIdMatcher

def car(tid=None,point=(.3,.4),box=(10,10,60,60),conf=.32):
    return dict(name="car",track_id=tid,bbox=list(box),point=point,confidence=conf,recall_seed=True)

class TemporalTests(unittest.TestCase):
    def test_weak_repeated_gets_id(self):
        t=TemporalCandidates()
        m=StableIdMatcher(recall_seeds=True,min_new_confidence=.40)
        for now in (0.,.07,.14):
            result=m.update(t.update([car()],now),now)
        self.assertIsNotNone(result[0]["track_id"])
        self.assertEqual(m.update(t.update([car()],.21),.21)[0]["track_id"],result[0]["track_id"])
    def test_single_weak_does_not_get_id(self):
        t=TemporalCandidates()
        m=StableIdMatcher(recall_seeds=True,min_new_confidence=.40)
        self.assertIsNone(m.update(t.update([car()],0.),0.)[0]["track_id"])
    def test_ambiguous_not_promoted(self):
        t=TemporalCandidates()
        t.update([car()],0.)
        for now in (.07,.14,.21,.28):
            result=t.update([car(),car()],now)
        self.assertFalse(any(d.get("recall_confirmed") for d in result))
    def test_candidate_gap_resets(self):
        t=TemporalCandidates()
        t.update([car()],0.)
        t.update([car()],.1)
        self.assertFalse(t.update([car()],1.)[0].get("recall_confirmed"))
    def test_gate_crossing_and_unknown(self):
        roof=[(.7,.5),(1.,.5),(1.,1.),(.7,1.)]
        approach=[(.3,.5),(.6,.5),(.6,1.),(.3,1.)]
        t=CoveredTransitions(roof,approach)
        self.assertEqual(t.update([car(1,(.8,.7),conf=.8)],0.),[])
        self.assertEqual(t.update([car(1,(.5,.7),conf=.8)],.5),[(1,"exit_candidate")])
        self.assertEqual(t.update([car(1,(.8,.7),conf=.8)],1.),[(1,"entry_candidate")])
        self.assertEqual(t.update([],5.),[])
        self.assertEqual(t.update([car(1,(.5,.7),conf=.8)],6.),[])
    def test_gate_held_not_observation(self):
        roof=[(.7,.5),(1.,.5),(1.,1.),(.7,1.)]
        approach=[(.3,.5),(.6,.5),(.6,1.),(.3,1.)]
        t=CoveredTransitions(roof,approach)
        t.update([car(1,(.5,.7),conf=.8)],0.)
        self.assertEqual(t.update([dict(car(1,(.8,.7),conf=.8),tracking_held=True)],.5),[])

if __name__=="__main__":
    unittest.main()
