"""Single-frame research diagnostic. Never writes parking_live_status."""
import argparse
from pathlib import Path
import cv2
import numpy as np
from ultralytics import YOLO
from monitor import load_config, infer_frame, classify_spaces, overlay, DEFAULT_TRACKER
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
    vehicles = [v for v in vehicles if v["confidence"] >= confidence]
    for v in vehicles:
        v["static_image"] = True
    result = classify_spaces(vehicles, blockers, cfg["space_zones"])
    # A single image cannot establish stationary vehicles or verify vacancy.
    result = {uid: ("unknown" if value in ("available", "occupied") else value)
              for uid, value in result.items()}
    write_preview(Path(a.output), overlay(frame, cfg["space_zones"], result, vehicles, blockers, space_labels=cfg.get("space_labels"), detection_area=cfg.get("detection_area")), cv2)
    print("画像判定完了（停車・空きの確定なし、クラウド送信なし）")
    print("検出車両候補:", len(vehicles), "障害物候補:", len(blockers))
    print(" / ".join(uid + "=" + value for uid, value in result.items()))

if __name__ == "__main__":
    main()
