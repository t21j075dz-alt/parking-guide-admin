import unittest
from unittest.mock import patch
import monitor_display as ui


class MonitorDisplayTests(unittest.TestCase):
    def test_unassigned_and_heavy(self):
        rows = ui.details([dict(name="bus", track_id=0, confidence=.83, zone_candidate="a"),
                           dict(name="truck", zone_candidate="b", zone_basis="ambiguous-sensor",
                                review_only=True)], [], {0:"parked"}, {"a":"A-1"})
        self.assertEqual(rows[0][:5], ["A-1","バス","駐車中","0","83%"])
        self.assertEqual(rows[1][:3], ["—","トラック","再検出"])
        self.assertIn("候補が重複", rows[1][-1])

    def test_monitor(self):
        import cv2
        import numpy as np
        frame = np.full((360,640,3), 125, np.uint8)
        zones = {str(i):[(.5,.5)]*4 for i in range(32)}
        args = (frame,zones,{"0":"occupied"},[],[],{}, {}, [])
        with patch.object(ui, "jp_line", wraps=ui.jp_line) as draw:
            video = ui.render(*args, seconds=65)
            titles = [call.args[1] for call in draw.call_args_list]
            self.assertIn("現在の空き状況ではありません", titles)
            self.assertIn("00:01:05", titles)
            self.assertIn("31", titles)
            self.assertEqual(sum(call.args[0].shape[0]==608 for call in draw.call_args_list),1)
        self.assertTrue((frame==125).all())
        self.assertEqual(video.shape, ui.render(*args).shape)
        self.assertEqual(ui.table([],video.shape,8,True).shape, video.shape)

    def test_dense_labels_follow_distinct_stalls(self):
        chips = [(190+i*44,185-i*18,"B-"+str(11+i),ui.RED) for i in range(8)]
        chips += [(1150,170+i*37,"A-"+str(10-i),ui.GRAY) for i in range(10)]
        chips += [(1140,292,"トラック",ui.BLUE)]
        layout = ui.chip_layout(chips,1280,720,round)
        self.assertEqual(len(layout),len(chips))
        for i,(x,y,a,_) in enumerate(layout):
            for u,v,c,_ in layout[:i]:
                self.assertTrue(abs(x-u)>=a+c+3 or abs(y-v)>=31)
