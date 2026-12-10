"""Single-frame research diagnostic. Never writes parking_live_status."""
import argparse
from pathlib import Path
import cv2
import numpy as np
from ultralytics import YOLO
from monitor import load_config, infer_frame, classify_spaces, overlay, DEFAULT_TRACKER
from admin_vision_contract import write_preview
from parking_scope import in_scope, validate_scope, quality_image_size, inference_crop
from stable_ids import FOUR_WHEEL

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
    vehicles, blockers = infer_frame(vehicle, obstacle, frame, confidence,
        cfg.get("tracker_file", DEFAULT_TRACKER), quality_image_size(cfg),
        confidence, cfg.get("night_vision_mode", "auto"),crop=inference_crop(cfg,frame.shape))
    polygon=validate_scope(cfg.get("parking_monitor_polygon"),cfg["space_zones"])
    vehicles = [v for v in vehicles if v["confidence"] >= confidence and in_scope(v,cfg["space_zones"],polygon)]
    blockers = [b for b in blockers if in_scope(b,cfg["space_zones"],polygon)]
    for v in vehicles:
        v["static_image"] = True
    result = classify_spaces(vehicles, blockers, cfg["space_zones"])
    # A single image cannot establish stationary vehicles or verify vacancy.
    result = {uid: ("unknown" if value in ("available", "occupied") else value)
              for uid, value in result.items()}
    write_preview(Path(a.output), overlay(frame, cfg["space_zones"], result, vehicles, blockers, parking_polygon=polygon), cv2)
    print("画像判定完了（停車・空きの確定なし、クラウド送信なし）")
    print("検出車両候補:", sum(v["name"] in FOUR_WHEEL for v in vehicles), "障害物候補:", len(blockers))
    print(" / ".join(uid + "=" + value for uid, value in result.items()))

if __name__ == "__main__":
    main()
