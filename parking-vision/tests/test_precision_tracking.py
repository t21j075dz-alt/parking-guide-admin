import unittest
from precision_tracking import tile_windows,append_tiles
from recall_tracking import ContinuityDisplay
from stable_ids import StableIdMatcher

def car(tid=None,box=(10,10,100,100),point=(.3,.4),conf=.8):
    return dict(name="car",track_id=tid,bbox=list(box),point=point,confidence=conf)

class PrecisionTests(unittest.TestCase):
    def test_tiles_cover_edges(self):
        tiles=tile_windows(1920,1080)
        self.assertEqual(len(tiles),4)
        self.assertEqual(tiles[0][:2],(0,0))
        self.assertEqual(tiles[-1][2:],(1920,1080))
        self.assertGreater(tiles[0][2],tiles[1][0])
    def test_tile_dedup(self):
        out=append_tiles([car(1)],[car(),car(box=(200,20,280,100))])
        self.assertEqual(len(out),2)
        self.assertEqual(out[0]["track_id"],1)
        self.assertTrue(out[1]["recall_seed"])
    def test_initial_seed_and_later_id(self):
        m=StableIdMatcher(recall_seeds=True)
        a=dict(car(),recall_seed=True)
        first=m.update([a],0.)[0]
        self.assertIsNotNone(first["track_id"])
        second=m.update([car(9)],.1)[0]
        self.assertEqual(second["track_id"],first["track_id"])
    def test_weak_seed_not_assigned(self):
        m=StableIdMatcher(recall_seeds=True)
        self.assertIsNone(m.update([dict(car(conf=.3),recall_seed=True)],0.)[0]["track_id"])
    def test_stationary_lock_and_expiration(self):
        c=ContinuityDisplay(parked_hold=12.,lock_seconds=2.)
        for i in range(6):
            c.update([car(1)],i*.5,None)
        held=c.update([],10.,None)
        self.assertTrue(held[0]["parking_position_held"])
        self.assertIsNone(held[0]["confidence"])
        self.assertEqual(c.update([],15.,None),[])
    def test_moving_not_locked(self):
        c=ContinuityDisplay(parked_hold=12.,lock_seconds=2.)
        for i in range(6):
            c.update([car(1,point=(.1+i*.03,.4))],i*.5,None)
        self.assertEqual(c.update([],4.,None),[])

if __name__=="__main__":
    unittest.main()
