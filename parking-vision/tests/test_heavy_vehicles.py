import unittest
from types import SimpleNamespace
from monitor import (HEAVY_CLASSES, auxiliary_model, model_classes, merge_auxiliary,
                     classify_spaces, inside)
from vehicle_zone import annotate_vehicle_zones


class HeavyVehicleTests(unittest.TestCase):
    def test_fallback(self):
        self.assertIsNone(auxiliary_model(None, {}, set()))
        def factory(path):
            return SimpleNamespace(names=["lorry","coach"] if path=="yolo11n.pt" else ["car"])
        model = auxiliary_model(factory, {"pedestrian_model":"custom.pt"}, HEAVY_CLASSES)
        self.assertEqual(model_classes(model), HEAVY_CLASSES)

    def test_sensor_and_identity(self):
        zones = {"a":[[.1,.3],[.45,.3],[.45,.8],[.1,.8]]}
        for name in HEAVY_CLASSES:
            v = dict(name=name, bbox=[60,150,440,930], confidence=.9, track_id=1,
                     point=(.25,.93), image_size=(1000,1000))
            vehicles = []
            merge_auxiliary(vehicles, [v.copy()], .35)
            self.assertEqual(vehicles[0]["track_id"], -2)
            annotate_vehicle_zones(vehicles,zones,inside,(1000,1000,3),sensor_mode=True)
            self.assertEqual(classify_spaces(vehicles,[],zones,{-2})["a"], "occupied")
            primary = [dict(v,name="vehicle")]
            merge_auxiliary(primary,[v.copy()],.35)
            self.assertEqual([(d["name"],d["track_id"]) for d in primary],[(name,1)])
            merge_auxiliary(primary,[dict(v,bbox=[500,100,900,920])],.35)
            self.assertEqual(len(primary),2)
