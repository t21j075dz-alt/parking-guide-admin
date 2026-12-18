import unittest
from unittest.mock import Mock, patch

from detection_area import validate_area,validate_coverage,contains,filter_detections,mask_frame
from monitor import infer_frame, detector_boxes


class DetectionAreaTests(unittest.TestCase):
    def setUp(self):
        # Parking area with a notch cut out for the external road.
        self.roi=validate_area([[.1,.2],[.9,.2],[.9,.9],[.6,.9],[.6,.5],[.4,.5],[.4,.9],[.1,.9]])

    def test_concave_roi_filters_road_and_preserves_approach(self):
        parking={"name":"car","point":(.25,.7)}
        approach={"name":"car","point":(.5,.3)}
        external_road={"name":"car","point":(.5,.7)}
        outside_person={"name":"person","point":(.95,.7)}
        inside_person={"name":"person","point":(.75,.7)}
        hits=[parking,approach,external_road,outside_person,inside_person]
        self.assertEqual(filter_detections(hits,self.roi),[parking,approach,inside_person])
        self.assertTrue(contains((.4,.7),self.roi))
        self.assertIs(filter_detections(hits,[]),hits)

    def test_invalid_polygon_rejected(self):
        for polygon in ([[0,0],[1,1],[0,1],[1,0]],[[0,0],[1,0],[0,0]],
                        [[0,0],[1,0],[.5,0]],[[0,0],[1,0],[1,1.1]]):
            with self.assertRaises(ValueError):
                validate_area(polygon)

    def test_all_parking_slots_must_be_covered_including_edges(self):
        validate_coverage(self.roi,{"space_1":[[.15,.55],[.3,.55],[.3,.8],[.15,.8]]})
        # All four corners inside the boundary, but edges cross a notch.
        with self.assertRaisesRegex(ValueError,"space_2"):
            validate_coverage(self.roi,{"space_2":[[.2,.4],[.8,.4],[.8,.8],[.2,.8]]})
        with self.assertRaises(ValueError):
            validate_coverage(self.roi,{"space_3":[[.01,.2],[.3,.2],[.3,.3],[.01,.3]]})

    def test_primary_obstacle_inference_both_mask_and_filter(self):
        import numpy as np
        frame=np.ones((40,60,3),dtype=np.uint8)
        masked=np.zeros_like(frame)
        car={"name":"car","point":(.25,.7),"confidence":.9}
        roadcar={"name":"car","point":(.5,.7),"confidence":.9}
        person={"name":"person","point":(.75,.7),"confidence":.9}
        roadperson={"name":"person","point":(.5,.7),"confidence":.9}
        obstacle={"name":"cone","point":(.5,.7),"confidence":.9}
        primary,aux=Mock(),Mock()
        primary.track.return_value=[object()]
        aux.predict.return_value=[object()]
        with patch("monitor.inference_frame",return_value=(frame,False,1)), \
             patch("monitor.mask_frame",return_value=masked) as masking, \
             patch("monitor.detector_boxes",side_effect=[[car,roadcar],[person,roadperson],[obstacle]]):
            vehicles,blockers=infer_frame(primary,aux,frame,.15,detection_area=self.roi)
        self.assertEqual(vehicles,[car])
        self.assertEqual(blockers,[person])
        self.assertIs(primary.track.call_args.args[0],masked)
        self.assertIs(aux.predict.call_args.args[0],masked)
        masking.assert_called_once()
        self.assertTrue((frame==1).all())

    def test_small_valid_detection_area_is_accepted(self):
        roi=validate_area([[.5,.4],[.502,.4],[.502,.403],[.5,.403]])
        self.assertTrue(contains((.501,.401),roi))

    def test_detail_crop_maps_box_and_contact_to_original_coordinates(self):
        import numpy as np
        frame=np.ones((100,200,3),dtype=np.uint8)
        masked=np.zeros_like(frame)
        # Fake model emits crop-relative detections. Full-frame car
        # at (65,47) is inside the permitted window; second outside.
        def tensor(values):
            m=Mock()
            m.cpu.return_value.tolist.return_value=values
            m.int.return_value=m
            return m
        boxes=Mock()
        boxes.xyxy=tensor([[10,10,20,17],[75,10,80,17]])
        boxes.cls=tensor([0,0])
        boxes.conf=tensor([.9,.9])
        boxes.id=tensor([7,8])
        result=Mock()
        result.boxes=boxes
        result.names={0:"car"}
        primary=Mock()
        primary.track.return_value=[result]
        roi=[[.2,.2],[.6,.2],[.6,.8],[.2,.8]]
        with patch("monitor.inference_frame",return_value=(frame,False,100)),patch("monitor.mask_frame",return_value=masked):
            cars,_=infer_frame(primary,None,frame,.15,detection_area=roi,
                               detail_plan=((50,30,130,80),1536))
        self.assertEqual(primary.track.call_args.args[0].shape,(50,80,3))
        self.assertEqual(primary.track.call_args.kwargs["imgsz"],1536)
        self.assertEqual(len(cars),1)
        self.assertEqual(cars[0]["bbox"],[60,40,70,47])
        self.assertAlmostEqual(cars[0]["point"][0],.325)
        self.assertAlmostEqual(cars[0]["point"][1],.47)
        self.assertEqual(cars[0]["track_id"],7)

    def test_real_opencv_mask_preserves_frame_dimensions_and_source(self):
        try:
            import cv2
        except ImportError:
            self.skipTest("OpenCV is not installed in this test environment")
        import numpy as np
        frame=np.full((101,101,3),200,dtype=np.uint8)
        masked=mask_frame(frame,self.roi)
        self.assertEqual(masked.shape,frame.shape)
        self.assertTrue((masked[70,50]==0).all())
        self.assertTrue((masked[70,25]==200).all())
        self.assertTrue((frame==200).all())


if __name__=="__main__":
    unittest.main()
