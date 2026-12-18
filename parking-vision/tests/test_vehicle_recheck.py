import unittest
from unittest.mock import Mock, patch
import numpy as np
from detection_area import contains,filter_detections
from monitor import inside,review_weights,model_classes
from stall_review import StallReview


class VehicleRecheck(unittest.TestCase):
    def setUp(self):
        self.size=(1511,701)
        self.area=[[x/1511,y/701] for x,y in [(15,428),(184,321),(90,277),
                   (453,110),(1460,232),(1491,609),(1432,699),(644,699)]]
        self.bus=self.det("bus",[102,305,534,582])
        self.truck=self.det("truck",[472,155,624,275])
        self.zones={"truck":[[.34,.31],[.39,.31],[.39,.36],[.34,.36]]}
        self.model=Mock()
        self.review=StallReview(self.zones,self.model,self.area,inside,None)

    def det(self,name,box):
        x,y,r,b=box
        return dict(name=name,bbox=box,confidence=.83,image_size=self.size,
                    point=((x+r)/3022,b/701))

    def test_edge_and_road(self):
        self.assertFalse(contains(self.bus["point"],self.area))
        road=self.det("truck",[410,0,680,92])
        outside=self.det("bus",[43,490,290,650])
        car=dict(self.bus,name="car")
        self.assertEqual(filter_detections([self.bus,self.truck,road,outside,car],self.area),
                         [self.bus,self.truck])

    def test_full_view_and_crop(self):
        frame=np.zeros((701,1511,3),np.uint8)
        self.model.predict.side_effect=lambda images,**kw:[im.shape for im in images]
        self.review.boxes=lambda shape,*args: [self.bus,self.truck] if shape==frame.shape else []
        for t in range(6):
            states={"truck":"unknown"}
            phases=states.copy()
            self.review.apply(frame,t,[],states,phases)
            self.assertEqual(states["truck"],"unknown" if t<5 else "occupied")
        visible=self.review.for_display([],states,5)
        self.assertEqual(len(visible),2)
        self.assertEqual(self.review.confirmed,{"truck"})
        self.assertIsNone(visible[0]["recorded_display_phase"])
        self.assertEqual(visible[1]["recorded_display_phase"],"stopped")
        self.assertEqual(self.review.for_display([],states,8),[])

    def test_display_only_and_class_merge(self):
        states={"truck":"unknown"}
        main=[dict(self.truck,name="car",track_id=32)]
        self.review.observe([self.truck],0,main,states)
        visible=self.review.for_display(main,states,0)
        self.assertEqual([(d["name"],d["track_id"]) for d in visible],[("truck",32)])
        self.assertEqual(main[0]["name"],"car")
        self.review.reset()
        self.assertEqual(self.review.for_display([],states,0),[])

    def test_low_confidence_never_parks(self):
        for t in range(9):
            self.review.observe([dict(self.truck,confidence=.27)],t,[],{"truck":"unknown"})
        self.assertFalse(self.review.confirmed)

    def test_aliases_and_review_model(self):
        self.assertEqual(model_classes(Mock(names=["mini bus","box-truck"])),{"bus","truck"})
        with patch("pathlib.Path.is_file",return_value=False):
            self.assertEqual(review_weights({"vehicle_model":"onlycars.pt"},{"car"}),"yolo11n.pt")
