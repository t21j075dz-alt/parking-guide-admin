"""Single-frame research diagnostic. Never writes parking_live_status."""
import argparse
from pathlib import Path
import cv2
import numpy as np
from ultralytics import YOLO
from monitor import load_config, infer_frame, classify_spaces, DEFAULT_TRACKER
from monitor_display import render
from monitor import (model_classes, auxiliary_model, HEAVY_CLASSES, detector_boxes,
                     merge_auxiliary, mark_vehicle_overlap, review_weights, inside)
from night_vision import inference_frame
from detection_area import mask_frame, filter_detections
from admin_vision_contract import write_preview
from zone_geometry import detail_inference_plan

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    cfg = load_config(a.config)
    frame = cv2.imdecode(np.fromfile(a.image, dtype=np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise ValueError("画像を読み込めません")
    vehicle = YOLO(cfg.get("vehicle_model", "yolo11n.pt"))
    obstacle = YOLO(cfg["obstacle_model"]) if cfg.get("obstacle_model") else None
    confidence = float(cfg.get("confidence", .35))
    h,w=frame.shape[:2]
    plan=detail_inference_plan(w,h,cfg["space_zones"],cfg.get("detection_area"),
        int(cfg.get("image_size",960)),cfg.get("small_object_mode","auto"))
    vehicles, blockers = infer_frame(vehicle, obstacle, frame, confidence,
        cfg.get("tracker_file", DEFAULT_TRACKER), int(cfg.get("image_size", 960)),
        confidence, cfg.get("night_vision_mode", "auto"), detection_area=cfg.get("detection_area"), detail_plan=plan)
    missing = HEAVY_CLASSES - model_classes(vehicle)
    extra_model = auxiliary_model(YOLO, cfg, missing)
    if extra_model is not None:
        area = cfg.get("detection_area")
        image, _, _ = inference_frame(frame, mode=cfg.get("night_vision_mode", "auto"))
        aux = extra_model.predict(mask_frame(image, area), conf=confidence,
                                  imgsz=int(cfg.get("image_size",960)), verbose=False)[0]
        merge_auxiliary(vehicles, filter_detections(detector_boxes(aux,w,h,missing),area), confidence)
        mark_vehicle_overlap(blockers, vehicles)
    vehicles = [v for v in vehicles if v["confidence"] >= confidence]
    for v in vehicles:
        v["static_image"] = True
    result = classify_spaces(vehicles, blockers, cfg["space_zones"])
    # A single image cannot establish stationary vehicles or verify vacancy.
    result = {uid: ("unknown" if value in ("available", "occupied") else value)
              for uid, value in result.items()}
    review = None
    visible = vehicles
    if cfg.get("small_object_mode","auto")=="auto":
        from stall_review import StallReview
        review = StallReview(cfg["space_zones"], YOLO(review_weights(cfg,model_classes(vehicle))),
                             cfg.get("detection_area"), inside, detector_boxes, confidence)
        review.observe(review.scan(frame),0,vehicles,result)
        visible = review.for_display(vehicles,result,0)
    zones = cfg["space_zones"]
    preview = render(frame, zones, result, visible, blockers, {}, cfg.get("space_labels") or {},
                     cfg.get("detection_area"), still=True,
                     missing=sum(uid not in zones for uid in cfg.get("space_uids", [])))
    write_preview(Path(a.output), preview, cv2)
    from accuracy_report import AccuracyReport
    report = AccuracyReport(a.output, a.output, cfg, zones, "静止画")
    report.observe(0,1,result,None,visible,review)
    report.close()
    print("画像判定完了（停車・空きの確定なし、クラウド送信なし）")
    print("検出車両候補:", len(visible), "障害物候補:", len(blockers))
    print(" / ".join(uid + "=" + value for uid, value in result.items()))

if __name__ == "__main__":
    main()
