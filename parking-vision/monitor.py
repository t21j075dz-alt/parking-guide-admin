#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""駐車場カメラ → YOLO → 車両追跡 → Supabase。

使い方: python monitor.py --config config.json --preview
※ カメラ映像はノートPC内に分割録画します。クラウドには状態と匿名追跡情報のみ送ります。
"""
from __future__ import annotations
import monitor_display
from accuracy_report import AccuracyReport
from zone_labels import jp_line, jp_show, OBJECT_NAMES

import argparse
from collections import defaultdict, deque
from dataclasses import dataclass, field
from math import hypot
from statistics import median
from datetime import datetime, timezone
from getpass import getpass
import json
from pathlib import Path
import sys
import time
from urllib import error, parse, request
from uuid import uuid4

from camera_recording import RecordingCamera, open_camera
from camera_profiles import capture_preferences, assert_calibrated_view, fit_preview_dimensions
from yolo_visual_recording import YoloVisualRecorder
from camera_snapshots import SnapshotPublisher
from stable_ids import StableIdMatcher
from vehicle_segmentation import (
    attach_vehicle_contours, draw_vehicle_contours, best_visible_bbox,
    tracked_segment_detections, SegmentationDiagnosticRecorder,
    DisplayBoxSmoother,
)
from segmentation_quality import resolve_segmentation_settings, infer_segments
from person_stability import PersonIdStabilizer
from traffic_safety import CrowdSafetyMonitor
from person_diagnostics import PersonDiagnosticRecorder
from vehicle_zone import annotate_vehicle_zones, is_monitored_vehicle, sensor_polygon
from night_vision import inference_frame, is_low_light
from night_vehicle_evidence import NightVehicleEvidenceGate
from parking_diagnostics import ParkingDiagnosticRecorder
from zone_geometry import normalize_corners, audit_zones, small_zone_ids, detail_inference_plan
from detection_area import validate_area, validate_coverage, mask_frame, filter_detections, display_area
from zone_labels import fitted_label, short_label
from tracker_selection import select_tracker
from tracking_display import display_state, TWO_WHEELS
from pedestrian_flow import gate_settings, CrossingCounter, business_open, save_counts, write_summary, draw_gate

# 古いconfig.jsonでも、同梱の駐車場用トラッカーを優先する。
_TRACKER_PROFILE = Path(__file__).with_name("botsort-parking.yaml")
DEFAULT_TRACKER = str(_TRACKER_PROFILE) if _TRACKER_PROFILE.is_file() else "botsort.yaml"

# VisDroneのクラス名と標準COCOのクラス名を両方扱う。
# ユーザーが以前学習したVisDroneモデルは、motor=二輪車、
# pedestrian/people=歩行者などの名前を使っている。
VEHICLE_NAMES = {
    "car", "truck", "bus", "motorcycle", "bicycle", "vehicle", "van",
    "tricycle", "awning_tricycle",
}
CLASS_ALIASES = {
    "pedestrian": "person",
    "people": "person",
    "motor": "motorcycle",
    "lorry": "truck", "heavy_truck": "truck", "トラック": "truck",
    "large_truck":"truck", "box_truck":"truck", "cargo_truck":"truck", "semi_truck":"truck",
    "minibus":"bus", "mini_bus":"bus", "school_bus":"bus", "tour_bus":"bus",
    "coach": "bus", "city_bus": "bus", "バス": "bus",
}
BLOCKING_NAMES = {
    "person", "cone", "traffic_cone", "traffic cone", "カラーコーン",
    "shopping_cart", "shopping cart", "cart", "trolley", "カート",
    "barrier", "barricade", "bollard", "obstacle", "障害物",
}
STATUS_NAMES = {"available": "空き", "occupied": "駐車中", "blocked": "障害物あり", "unknown": "確認できない"}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def inside(point, polygon) -> bool:
    """正規化した画面座標(0～1)が四角形/多角形に含まれるか調べる。"""
    x, y = point
    hit = False
    for index, (a, b) in enumerate(polygon):
        c, d = polygon[(index + 1) % len(polygon)]
        if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
            hit = not hit
    return hit


def valid_polygon(points) -> bool:
    return isinstance(points, list) and len(points) >= 3 and all(
        isinstance(p, list) and len(p) == 2
        and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in p)
        for p in points
    )


def load_config(path: str) -> dict:
    content = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("facility_id", "camera_id", "supabase_url", "publishable_key"):
        if not content.get(key):
            raise ValueError(f"設定ファイルの {key} を入力してください")
    # USBカメラ番号0は有効。Pythonでは bool(0) == False なので別判定する。
    if content.get("source") is None or content.get("source") == "":
        raise ValueError("カメラの source を入力してください")
    # 自宅実験は、目視確認した外付けUSBまたはCamo仮想カメラのみを許可。
    # Camoの設定はUSBカメラとは別JSONにして、区画座標を混ぜない。
    if content.get("facility_id") == "home-test-001":
        if (not isinstance(content["source"], int) or content["source"] < 0
                or content.get("camera_verified_external") is not True):
            raise ValueError(
                "外付けUSB WebカメラまたはCamoの選択・目視確認が必要です。Camoならsetup_camo.pyを実行してください"
            )
    zones = content.get("space_zones") or {}
    if not zones:
        raise ValueError("駐車枠の撮影範囲が未登録です。先に calibrate.py を実行してください")
    for uid, polygon in zones.items():
        if not valid_polygon(polygon):
            raise ValueError(f"{uid} の四隅座標が正しくありません")
        if len(polygon) == 4:
            # Old calibrations may have saved corner clicks in crossing order.
            # Repair the ordering in memory without rewriting config.json.
            try:
                ordered = normalize_corners(polygon)
            except ValueError as exc:
                raise ValueError(f"{uid} の四隅を再登録してください: {exc}") from exc
            if ordered != polygon:
                print(f"【区画座標の補正】{uid} の4点を正しい周回順に整えました（元ファイルは維持）")
            zones[uid] = ordered
    small = small_zone_ids(zones)
    if small:
        print(f"【小区画】{len(small)}区画を登録済みとして扱います（小ささだけでは除外しません）")
    for warning in audit_zones(zones):
        print(f"【区画の位置に注意】{warning}")
    if content.get("parking_geometry", "sensor") not in ("sensor", "legacy"):
        raise ValueError("parking_geometry は sensor / legacy のいずれかです")
    if content.get("small_object_mode", "auto") not in ("auto", "off"):
        raise ValueError("small_object_mode は auto / off のいずれかです")
    for name in ("entry_zone", "exit_zone", "safety_monitor_zone"):
        if content.get(name) and not valid_polygon(content[name]):
            raise ValueError(f"{name} の範囲が正しくありません")
    content["detection_area"] = validate_area(content.get("detection_area"))
    validate_coverage(content["detection_area"],zones)
    for key in ("safety_pedestrian_threshold", "safety_bicycle_threshold"):
        if key in content and (not isinstance(content[key], int) or
                               isinstance(content[key], bool) or content[key] < 1):
            raise ValueError(f"{key} は1以上の整数を設定してください")
    for key in ("safety_confirm_seconds", "safety_clear_seconds"):
        if key in content and (not isinstance(content[key], (int, float)) or
                               isinstance(content[key], bool) or content[key] <= 0):
            raise ValueError(f"{key} は0より大きい秒数を設定してください")
    confirmed = content.get("initially_confirmed_empty_uids", [])
    if not isinstance(confirmed, list) or any(uid not in zones for uid in confirmed):
        raise ValueError("initially_confirmed_empty_uids は登録済み区画IDにしてください")
    for key in ("confidence", "tracking_confidence"):
        value = float(content.get(key, .35 if key == "confidence" else .15))
        if not 0 < value <= 1:
            raise ValueError(f"{key} は0より大きく1以下で設定してください")
    if content.get("night_vision_mode", "auto") not in ("auto", "on", "off"):
        raise ValueError("night_vision_mode は auto / on / off のどれかを選んでください")
    if float(content.get("occupied_hold_seconds", 8)) < 0:
        raise ValueError("occupied_hold_seconds は0以上にしてください")
    if float(content.get("reid_window_seconds", 12)) <= 0:
        raise ValueError("reid_window_seconds は0より大きくしてください")
    return content


def space_for(point, zones) -> str | None:
    matches = [uid for uid, polygon in zones.items() if inside(point, polygon)]
    return matches[0] if len(matches) == 1 else None  # 重なる場合は特定できない


@dataclass
class Vehicle:
    camera_id: str
    facility_id: str
    track_id: int
    session_id: str = field(default_factory=lambda: str(uuid4()))
    phase: str = "entering"
    arrived_from_outside: bool = False
    entered_at: str = field(default_factory=utc_now)
    parked_at: str | None = None
    left_space_at: str | None = None
    exited_at: str | None = None
    last_seen_at: str = field(default_factory=utc_now)
    seen_monotonic: float = 0.0
    position_x: float = 0.0
    position_y: float = 0.0
    space_uid: str | None = None
    candidate_uid: str | None = None
    candidate_since: float = 0.0
    candidate_started_at: str | None = None
    outside_since: float = 0.0
    outside_started_at: str | None = None
    locations: deque = field(default_factory=lambda: deque(maxlen=150))
    zone_history: deque = field(default_factory=lambda: deque(maxlen=150))
    stationary: bool = False
    smoothed_uid: str | None = None
    zone_votes: int = 0
    park_anchor: tuple[float, float] | None = None

    def _stable_space(self, uid: str | None, now: float) -> str | None:
        """Do not erase a stall vote because wheels are missing for one frame.

        Only recorded observations within 4.5 seconds count. A competing
        stall or too few votes gives UNKNOWN, never a best-guess occupancy.
        """
        self.zone_history.append((now, uid))
        recent = [zone for clock, zone in self.zone_history if now - clock <= 4.5]
        votes = {zone: recent.count(zone) for zone in set(recent) if zone is not None}
        ordered = sorted(votes.items(), key=lambda item: item[1], reverse=True)
        top, count = ordered[0] if ordered else (None, 0)
        second = ordered[1][1] if len(ordered) > 1 else 0
        self.zone_votes = count
        if (top and count >= 3 and count > second * 2 and
                count >= 0.32 * len(recent)):
            return top
        return None

    def _is_stationary(self, now: float) -> bool:
        """Robust to occasional YOLO box jitter, but not a passing car.

        Requires more than 1.8 seconds of observations with an unmoving
        endpoint and most points near the median. No vehicle ID means no
        stationary state and therefore no new OCCUPIED detection.
        """
        recent = [(t, p) for t, p in self.locations if now - t <= 3.5]
        if len(recent) < 3 or recent[-1][0] - recent[0][0] < 1.8:
            return False
        xs = [p[0] for _, p in recent]
        ys = [p[1] for _, p in recent]
        center = (median(xs), median(ys))
        distances = sorted(hypot(p[0] - center[0], p[1] - center[1])
                           for _, p in recent)
        p80 = distances[min(len(distances) - 1, int(.8 * (len(distances) - 1)))]
        # A continuously moving car can have a compact box for 1-2 frames;
        # compare the endpoints as well as spread over a >=1.8-second window.
        return p80 <= .022 and hypot(xs[-1] - xs[0], ys[-1] - ys[0]) <= .028

    def observe(self, point: tuple[float, float], uid: str | None,
                in_exit: bool, now: float, park_seconds: float):
        self.seen_monotonic = now
        self.last_seen_at = utc_now()
        self.position_x, self.position_y = point
        self.locations.append((now, point))
        self.stationary = self._is_stationary(now)
        self.smoothed_uid = self._stable_space(uid, now)
        if uid is None and self.phase in {"entering", "moving"}:
            self.arrived_from_outside = True

        if self.phase in {"entering", "moving"}:
            # Require multiple observations of the same zone and at least
            # park_seconds of a stable position, even if raw zone estimates
            # temporarily disappear on shadows or camera edges.
            if self.smoothed_uid and self.stationary:
                if self.candidate_uid != self.smoothed_uid:
                    self.candidate_uid = self.smoothed_uid
                    self.candidate_since = now
                    self.candidate_started_at = utc_now()
                elif now - self.candidate_since >= park_seconds:
                    self.phase, self.space_uid = "parked", self.smoothed_uid
                    self.park_anchor = point
                    # Camera started while already parked => start unknown.
                    self.parked_at = (self.candidate_started_at or utc_now()) if self.arrived_from_outside else None
            else:
                # A few lost zone samples are covered by smoothed_uid;
                # real motion resets parking confirmation.
                self.candidate_uid = None
                self.candidate_started_at = None
                if self.phase == "entering" and len(self.locations) > 3:
                    self.phase = "moving"

        if self.phase == "parked":
            moved_from_space = (self.park_anchor is not None
                                and hypot(point[0] - self.park_anchor[0],
                                          point[1] - self.park_anchor[1]) >= .045)
            # Missing zone estimates ALONE are not evidence of departure.
            if not self.stationary and moved_from_space and uid != self.space_uid:
                if self.outside_since == 0.0:
                    self.outside_since = now
                    self.outside_started_at = utc_now()
                elif now - self.outside_since >= 2:
                    self.phase = "exiting"
                    self.left_space_at = self.outside_started_at or utc_now()
            else:
                self.outside_since = 0.0
                self.outside_started_at = None

        if self.phase == "exiting" and not in_exit:
            # Leaving a parking stall is not the same as leaving the car
            # park. A continuously tracked vehicle may park again in a
            # DIFFERENT stall before it exits the camera scene. The existing
            # phase machine otherwise stayed EXITING for the rest of the
            # video, even when the recorded-demo stall state was STOPPED.
            # Require fresh, stationary evidence in a new stable stall; an
            # uncertain location, a moving pass or the old stall cannot
            # create a second parking event.
            new_stall = (self.smoothed_uid is not None and
                         self.smoothed_uid != self.space_uid)
            if new_stall and self.stationary:
                if self.candidate_uid != self.smoothed_uid:
                    self.candidate_uid = self.smoothed_uid
                    self.candidate_since = now
                    self.candidate_started_at = utc_now()
                elif now - self.candidate_since >= park_seconds:
                    self.phase = "parked"
                    self.space_uid = self.smoothed_uid
                    self.park_anchor = point
                    self.parked_at = self.candidate_started_at or utc_now()
                    self.candidate_uid = None
                    self.candidate_started_at = None
                    self.left_space_at = None
                    self.outside_since = 0.0
                    self.outside_started_at = None
            else:
                self.candidate_uid = None
                self.candidate_started_at = None

        if in_exit and self.phase in {"moving", "exiting"}:
            self.phase = "exited"
            self.exited_at = utc_now()

    def row(self) -> dict:
        return {
            "session_id": self.session_id, "facility_id": self.facility_id,
            "camera_id": self.camera_id, "track_id": self.track_id,
            "phase": self.phase, "space_uid": self.space_uid,
            "entered_at": self.entered_at, "parked_at": self.parked_at,
            "left_space_at": self.left_space_at, "exited_at": self.exited_at,
            "last_seen_at": self.last_seen_at,
            "position_x": self.position_x, "position_y": self.position_y,
        }


class VehicleTracker:
    def __init__(self, facility_id: str, camera_id: str, park_seconds: float = 5,
                 lost_seconds: float = 12):
        self.facility_id, self.camera_id = facility_id, camera_id
        self.park_seconds = park_seconds
        self.lost_seconds = lost_seconds
        self.vehicles: dict[int, Vehicle] = {}

    def update(self, detections: list[dict], zones: dict, exit_zone: list,
               now: float) -> list[dict]:
        changed = []
        for detected in detections:
            track_id = detected.get("track_id")
            if track_id is None:
                continue  # YOLO追跡IDなしでも区画の占有判定は別処理で行う
            point = detected["point"]
            uid = detected.get("zone_candidate") if "zone_candidate" in detected else space_for(point, zones)
            entry = self.vehicles.get(int(track_id))
            is_new = entry is None
            if is_new:
                entry = Vehicle(self.camera_id, self.facility_id, int(track_id))
                self.vehicles[int(track_id)] = entry
            previous = entry.phase
            entry.observe(point, uid, bool(exit_zone and inside(point, exit_zone)), now, self.park_seconds)
            detected["zone_smoothed"] = entry.smoothed_uid
            detected["stationary"] = entry.stationary
            detected["zone_votes"] = entry.zone_votes
            # If a reliably parked vehicle briefly loses its wheel and
            # lower-body position, keep the previously verified stall,
            # unless this frame gives contradictory zone evidence.
            detected["confirmed_parked_space"] = (
                entry.space_uid if entry.phase == "parked"
                and (uid in (None, entry.space_uid))
                and detected.get("zone_basis") not in ("conflict", "ambiguous-sensor", "no-sensor-contact")
                and (entry.stationary or uid == entry.space_uid)
                else None)
            if is_new or entry.phase != previous:
                changed.append(entry.row())
        for track_id, entry in list(self.vehicles.items()):
            if entry.phase == "exited":
                changed.append(entry.row())
                del self.vehicles[track_id]
            elif now - entry.seen_monotonic > self.lost_seconds:
                entry.phase = "lost"  # IDが消えたことを「退出」とは決めつけない
                changed.append(entry.row())
                del self.vehicles[track_id]
        return changed


class SpaceObserver:
    """誤った「空き」を防ぐため不確実な区画をunknownに戻す。

    車両が一時的に検出されなくなっても「空き」にしない。過去に
    占有された区画は、追跡上の出庫を確認した場合のみ「空き」に戻す。
    初期時点で車のない区画も、明示設定がなければunknownのまま。
    """

    def __init__(self, space_uids, allow_initial_empty=False,
                 absence_hold_seconds=8.0, initially_confirmed_empty_uids=(),
                 blocked_confirm_seconds=2.0,
                 initial_empty_deadline_epoch=None):
        self.states = {uid: "unknown" for uid in space_uids}
        self.candidates = {}
        self.since = {}
        self.frames = defaultdict(int)
        self.allow_initial_empty = bool(allow_initial_empty)
        self.initial_approved = set(initially_confirmed_empty_uids)
        # Explicitly verified empty spaces are valid only within a short
        # operator-confirmed time window. Legacy configs without a deadline
        # keep their original behavior for compatibility.
        self.initial_empty_deadline_epoch = initial_empty_deadline_epoch
        self.absence_hold_seconds = float(absence_hold_seconds)
        self.blocked_confirm_seconds = max(0.3, float(blocked_confirm_seconds))
        self.last_vehicle_seen = {}
        self.had_vehicle = set()
        self.departure_verified = set()

    def update(self, raw: dict[str, str], now: float, departures=()) -> dict[str, str]:
        if (self.initial_empty_deadline_epoch is not None
                and time.time() >= float(self.initial_empty_deadline_epoch)):
            # An old human confirmation cannot be reused as evidence of
            # empty spaces hours later or after a different car arrives.
            self.initial_approved.clear()
        for uid in departures:
            if uid in self.states:
                self.departure_verified.add(uid)
        for uid, reported in raw.items():
            if uid not in self.states:
                continue
            desired = reported
            if reported == "occupied":
                self.last_vehicle_seen[uid] = now
                self.had_vehicle.add(uid)
                self.departure_verified.discard(uid)
            elif reported == "available":
                last_seen = self.last_vehicle_seen.get(uid)
                if last_seen is not None and now - last_seen < self.absence_hold_seconds:
                    # 検出が瞬断しただけでは占有解除しない
                    desired = "occupied"
                elif uid in self.had_vehicle and uid not in self.departure_verified:
                    # 車が見えなくなっただけでは退出と断定できない
                    desired = "unknown"
                elif (uid not in self.had_vehicle and not self.allow_initial_empty
                      and uid not in self.initial_approved):
                    # 初期フレームで見えない車があるかもしれない
                    desired = "unknown"
            elif reported == "unknown":
                # If a wheel pair is briefly lost but this space was recently
                # confirmed occupied, keep OCCUPIED for the configured hold.
                # A persistent uncertain view returns to UNKNOWN, never FREE.
                last_seen = self.last_vehicle_seen.get(uid)
                if last_seen is not None and now - last_seen < self.absence_hold_seconds:
                    desired = "occupied"
            elif reported != "blocked":
                desired = "unknown"

            if desired != self.candidates.get(uid):
                self.candidates[uid] = desired
                self.since[uid] = now
                self.frames[uid] = 1
            else:
                self.frames[uid] += 1
            # A passing person / shadow-like false detection must not make
            # a space BLOCKED for a single short-lived YOLO prediction.
            min_seconds = (5.0 if desired == "available"
                           else self.blocked_confirm_seconds if desired == "blocked"
                           else 0.3)
            if desired == "blocked" and self.states[uid] == "available":
                # During the confirmation window a person might really be
                # present; don't continue showing a stale AVAILABLE status.
                self.states[uid] = "unknown"
            if self.frames[uid] >= 2 and now - self.since[uid] >= min_seconds:
                self.states[uid] = desired
        return self.states.copy()

class SupabaseWriter:
    """Supabase Authの管理者アカウントで更新。秘密鍵をブラウザーへ置かない。"""
    def __init__(self, url: str, key: str, email: str, password: str):
        self.url = url.rstrip("/")
        self.key = key
        self.email = email
        self.access_token = ""
        self.refresh_token = ""
        self.expires_at = 0.0
        self._sign_in(password)

    def _call(self, url: str, body: dict | list, token: str = "",
              prefer: str = "") -> dict:
        headers = {"apikey": self.key, "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if prefer:
            headers["Prefer"] = prefer
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = request.Request(url, data=payload, headers=headers, method="POST")
        with request.urlopen(req, timeout=10) as response:
            data = response.read()
            return json.loads(data) if data else {}

    def _sign_in(self, password: str):
        response = self._call(
            f"{self.url}/auth/v1/token?grant_type=password",
            {"email": self.email, "password": password},
        )
        self._store_tokens(response)

    def _store_tokens(self, data):
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]
        self.expires_at = time.monotonic() + int(data.get("expires_in", 3600))

    @classmethod
    def from_browser(cls,url,key,token_path):
        self=cls.__new__(cls)
        self.url=url.rstrip("/")
        self.key=key
        self.token_path=Path(token_path)
        self._ensure_token()
        return self

    def _ensure_token(self):
        if getattr(self,"token_path",None) is not None:
            self.access_token=self.token_path.read_text(encoding="utf-8").strip()
            if not self.access_token: raise ValueError("管理者認証がありません")
            return
        if time.monotonic() + 60 < self.expires_at:
            return
        data = self._call(
            f"{self.url}/auth/v1/token?grant_type=refresh_token",
            {"refresh_token": self.refresh_token},
        )
        self._store_tokens(data)

    def upsert(self, table: str, records: list[dict], conflict: str):
        if not records:
            return
        self._ensure_token()
        self._call(
            f"{self.url}/rest/v1/{table}?on_conflict={parse.quote(conflict, safe=',')}",
            records, token=self.access_token,
            prefer="resolution=merge-duplicates,return=minimal",
        )


HEAVY_CLASSES = {"truck", "bus"}


def model_classes(model):
    names = model.names
    labels = names.values() if isinstance(names, dict) else names
    keys = (str(n).lower().strip().replace("-", "_").replace(" ","_") for n in labels)
    return {CLASS_ALIASES.get(key, key) for key in keys}


def review_weights(config, primary_classes):
    # A car-only custom model cannot recover a bus even with a better crop.
    primary = config.get("vehicle_model") or "yolo11n.pt"
    for file in (Path(primary).with_name("yolo11s.pt"), Path("yolo11s.pt")):
        if file.is_file():
            return str(file)
    if not HEAVY_CLASSES <= primary_classes or not ({"vehicle","car","van"} & primary_classes):
        return "yolo11n.pt"
    return primary


def auxiliary_model(factory, config, missing):
    if not missing:
        return None
    path = config.get("pedestrian_model") or "yolo11n.pt"
    model = factory(path)
    if not missing <= model_classes(model) and path != "yolo11n.pt":
        print("補助モデルのクラス不足のため yolo11n.pt を使用します", flush=True)
        model = factory("yolo11n.pt")
    absent = missing - model_classes(model)
    if absent:
        raise ValueError("補助モデルに必要なクラスがありません: " + ", ".join(sorted(absent)))
    print("補助YOLOで検出: " + ", ".join(sorted(missing)), flush=True)
    return model


def box_iou(a, b):
    overlap = max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))
    union = sum((r[2]-r[0])*(r[3]-r[1]) for r in (a,b)) - overlap
    return overlap / union if union > 0 else 0.


def merge_auxiliary(vehicles, extras, confidence):
    """主モデルと重なる大型車は主モデルの座標・追跡番号を維持する。"""
    for d in extras:
        if d["name"] in HEAVY_CLASSES:
            candidates = ((box_iou(v["bbox"], d["bbox"]), v) for v in vehicles
                          if v["name"] in {"car","van","vehicle","truck","bus"})
            score, match = max(candidates, key=lambda pair: pair[0], default=(0, None))
            if score >= .55:
                if match["name"] not in HEAVY_CLASSES and d["confidence"] >= confidence:
                    match["name"] = d["name"]
                    match["confidence"] = min(match["confidence"], d["confidence"])
                continue
        if d.get("track_id") is not None:
            d["track_id"] = -1-int(d["track_id"])
        vehicles.append(d)


def recover_sensor_cars(vehicles, extras, zones, size):
    """補助モデルが検出した乗用車のうち、主モデルにない区画だけを補完する。"""
    from vehicle_zone import sensor_candidate
    if not extras:
        return
    taken = set()
    for v in vehicles:
        _, touched, _ = sensor_candidate(dict(v,image_size=size),zones,inside)
        taken.update(touched)
    for d in sorted(extras,key=lambda v:v["confidence"],reverse=True):
        if d["confidence"] < .50 or d.get("track_id") is None:
            continue
        uid, touched, _ = sensor_candidate(dict(d,image_size=size),zones,inside)
        if not uid or uid in taken or any(box_iou(v["bbox"],d["bbox"]) >= .30 for v in vehicles):
            continue
        vehicles.append(dict(d,track_id=-1-int(d["track_id"]),auxiliary_car=True))
        taken.update(touched)


def detector_boxes(result, width: int, height: int, allowed: set[str], offset=(0, 0)) -> list[dict]:
    output = []
    if not result or result.boxes is None:
        return output
    names = result.names
    boxes = result.boxes
    ids = boxes.id.int().cpu().tolist() if boxes.id is not None else [None] * len(boxes)
    for bbox, class_id, score, track_id in zip(
        boxes.xyxy.cpu().tolist(), boxes.cls.int().cpu().tolist(),
        boxes.conf.cpu().tolist(), ids,
    ):
        raw_name = str(names[int(class_id)]).lower().strip().replace("-", "_")
        name = CLASS_ALIASES.get(raw_name.replace(" ","_"), raw_name)
        if name not in allowed:
            continue
        # Ultralytics returns coordinates relative to its input image.
        # Restore crop-origin pixels before any full-frame geometry / tracking.
        dx,dy = offset
        x1,y1,x2,y2 = bbox[0]+dx,bbox[1]+dy,bbox[2]+dx,bbox[3]+dy
        bbox = [x1,y1,x2,y2]
        # 下辺中央を車両が地面に接している位置の近似として用いる。
        point = (min(1., max(0., (x1 + x2) / (2 * width))),
                 min(1., max(0., y2 / height)))
        # 下端の接地位置が区画境界をまたぐ場合は、安全側に「未確認」。
        contact = [
            (min(1., max(0., (x1 + (x2-x1)*fraction) / width)),
             min(1., max(0., y2 / height)))
            for fraction in (0.25, 0.5, 0.75)
        ]
        output.append({"name": name, "image_size": (width,height), "point": point, "bottom_points": contact,
                       "track_id": track_id, "confidence": float(score), "bbox": bbox})
    return output



def mark_vehicle_overlap(blockers: list[dict], vehicles: list[dict]):
    """Mark blocker predictions merged into the vehicle silhouette as uncertain.

    A real person standing in front of a car can overlap the car too: do not
    silently mark the touched area free; downgrade it to UNKNOWN instead.
    """
    for blocker in blockers:
        box = blocker.get("bbox")
        if not box or len(box) != 4:
            continue
        bx1, by1, bx2, by2 = (float(value) for value in box)
        area = max(0., bx2-bx1) * max(0., by2-by1)
        if area <= 0:
            continue
        for vehicle in vehicles:
            vehicle_box = vehicle.get("bbox")
            if not vehicle_box or len(vehicle_box) != 4:
                continue
            vx1, vy1, vx2, vy2 = (float(value) for value in vehicle_box)
            overlap = (max(0., min(bx2, vx2) - max(bx1, vx1))
                       * max(0., min(by2, vy2) - max(by1, vy1))) / area
            if overlap >= 0.55:
                blocker["near_vehicle"] = True
                break
    return blockers


def classify_spaces(vehicles: list[dict], blockers: list[dict], zones: dict,
                    parked_track_ids: set[int] | None = None) -> dict[str, str]:
    """Camera bottom-footprint only. Parked track and unique zone required."""
    occupied, blocked, uncertain = set(), set(), set()

    def put_legacy(detection, definite):
        center_uid = space_for(detection["point"], zones)
        points = detection.get("bottom_points") or [detection["point"]]
        touched = {space_for(point, zones) for point in points}
        touched.discard(None)
        if center_uid and (not touched or touched == {center_uid}):
            definite.add(center_uid)
        elif touched:
            uncertain.update(touched)
            if center_uid:
                uncertain.add(center_uid)
        elif center_uid:
            definite.add(center_uid)

    for vehicle in vehicles:
        # Actual camera detections have zone_candidate based solely on the
        # lower vehicle silhouette. Never use wheel_points, even in old JSON.
        if "zone_candidate" not in vehicle:
            point_uid = space_for(vehicle["point"], zones)
            touched = {space_for(p, zones) for p in
                       (vehicle.get("bottom_points") or [vehicle["point"]])}
            touched.discard(None)
            raw_id = vehicle.get("track_id")
            is_parked = (parked_track_ids is None or
                         raw_id is not None and int(raw_id) in parked_track_ids)
            if point_uid and touched <= {point_uid} and is_parked:
                occupied.add(point_uid)
            else:
                uncertain.update(touched)
                if point_uid:
                    uncertain.add(point_uid)
            continue

        candidate = vehicle.get("zone_candidate")
        touched = set(vehicle.get("zone_touched") or [])
        if vehicle.get("night_verified") is False:
            uncertain.update(touched)
            if candidate:
                uncertain.add(candidate)
            continue
        raw_id = vehicle.get("track_id")
        is_parked = (parked_track_ids is None or
                     raw_id is not None and int(raw_id) in parked_track_ids)
        confirmed = vehicle.get("confirmed_parked_space")
        chosen = candidate or confirmed
        if is_parked and chosen:
            occupied.add(chosen)
            uncertain.update(touched - {chosen})
        else:
            uncertain.update(touched)
            if candidate:
                uncertain.add(candidate)
            if confirmed:
                uncertain.add(confirmed)
    for blocker in blockers:
        put_legacy(blocker, uncertain if blocker.get("near_vehicle") else blocked)
    return {
        uid: ("occupied" if uid in occupied else
              "unknown" if uid in uncertain else
              "blocked" if uid in blocked else "available")
        for uid in zones
    }


def infer_frame(vehicle_model, obstacle_model, frame, confidence: float,
                tracker_file: str = DEFAULT_TRACKER, image_size: int = 960,
                occupancy_confidence: float = 0.35,
                night_vision_mode: str = "auto", detection_area=None, detail_plan=None):
    """モデルが使えるか確認し、車体底面判定で追跡する。"""
    height, width = frame.shape[:2]
    model_frame, _, _ = inference_frame(frame, mode=night_vision_mode)
    model_frame = mask_frame(model_frame,detection_area)
    offset = (0, 0)
    if detail_plan is not None:
        (x1,y1,x2,y2), image_size = detail_plan
        if (x1,y1,x2,y2) != (0,0,width,height):
            # One tracked view, not multiple independently tracked tiles.
            model_frame = model_frame[y1:y2,x1:x2].copy()
            offset = (x1,y1)
    results = vehicle_model.track(
        model_frame, persist=True, tracker=tracker_file, conf=confidence,
        imgsz=image_size, verbose=False,
    )
    vehicles = detector_boxes(results[0], width, height, VEHICLE_NAMES, offset)
    # Parking is determined later from calibrated zones and tracked observations.
    # Untrained Hough wheel-circle estimates are not executed.
    # 追跡器には低確信度の検出も渡すが、占有判定には最低限の信頼を求める。
    # 信頼度だけで車両候補を除外せず、明示した判定範囲の外だけ除外する。
    blockers = [d for d in detector_boxes(results[0], width, height, BLOCKING_NAMES, offset)
                if d["confidence"] >= occupancy_confidence]
    if obstacle_model:
        results_extra = obstacle_model.predict(model_frame, conf=confidence, verbose=False)
        # Pedestrians come from a tracking model, never an untracked second detection.
        blockers.extend(detector_boxes(results_extra[0], width, height, BLOCKING_NAMES - {"person"}, offset))
    vehicles = filter_detections(vehicles,detection_area)
    blockers = filter_detections(blockers,detection_area)
    mark_vehicle_overlap(blockers, vehicles)
    return vehicles, blockers


def overlay(frame, zones, statuses, vehicle_detections, obstacles, phases=None,
            segmentation_preview=False, segmentation_tracking=False, space_labels=None,
            detection_area=None, sensor_mode=False):
    """YOLOの認識結果を、研究発表で見返せる映像に描画する。

    検出の囲み・クラス名・信頼度・追跡ID・駐車状態を必ず区別する。
    ラベルと凡例には日本語フォントを使う。
    生のカメラ画像は変更せず、別の画像を返す。
    """
    import cv2

    height, width = frame.shape[:2]
    phases = phases or {}
    space_labels = space_labels or {}
    # 下部に説明帯を足し、白飛びした画像の上でも文字を読めるようにする。
    view = cv2.copyMakeBorder(
        display_area(frame,detection_area).copy(), 0, 98, 0, 0, cv2.BORDER_CONSTANT, value=(22, 25, 29)
    )
    labels = {
        "available": ("空き", (70, 195, 70)),
        "occupied": ("駐車中", (0, 155, 255)),
        "blocked": ("障害物", (65, 70, 235)),
        "unknown": ("未確認", (195, 195, 195)),
    }

    def draw_text(message, pos, scale=.52, color=(255, 255, 255), thickness=1):
        x, y = int(pos[0]), int(pos[1])
        x, y = max(4, x), max(16, y)
        jp_line(view,message,(x,y),round(scale*32),color)

    occupied_labels = []
    dense = len(zones) > 12
    for uid, polygon in zones.items():
        points = [(int(x * width), int(y * height)) for x, y in polygon]
        state, color = labels.get(statuses.get(uid, "unknown"), labels["unknown"])
        for first, second in zip(points, points[1:] + points[:1]):
            cv2.line(view, first, second, color, 2 if dense else 3, cv2.LINE_AA)
        if sensor_mode:
            sensor = [(int(x * width), int(y * height)) for x,y in sensor_polygon(polygon)]
            for a,b in zip(sensor, sensor[1:] + sensor[:1]):
                cv2.line(view, a, b, color, 2, cv2.LINE_AA)
        number = short_label(uid, space_labels)
        options = [number] if dense else [f"{number}: {state}", number]
        label = fitted_label(cv2, points, options, occupied_labels, width, height)
        if label:
            draw_text(*label, color, 1)

    for detection in vehicle_detections + obstacles:
        # Correct ONLY the drawn tracking box. All state calculations retain
        # the original YOLO detector bbox and bottom-footprint logic.
        bbox = detection.get("display_bbox") or detection.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        x1, y1, x2, y2 = (int(v) for v in bbox)
        x1 = max(0, min(width - 1, x1))
        x2 = max(0, min(width - 1, x2))
        y1 = max(0, min(height - 1, y1))
        y2 = max(0, min(height - 1, y2))
        is_obstacle = detection in obstacles
        unverified = (not is_obstacle and (detection.get("monitored") is False
                        or detection.get("night_verified") is False))
        ident = detection.get("track_id")
        phase = phases.get(int(ident), "") if ident is not None and not is_obstacle and detection.get("monitored", True) else ""
        if is_obstacle and detection.get("name") != "person":
            color, state_label = (125,125,125) if detection.get("near_vehicle") else (70,80,240), "OBSTACLE"
        else:
            color, state_label = display_state(detection, phase, detection.get("recorded_display_phase"))
        if not is_obstacle and state_label == "DRIVING" and (
                detection.get("demo_stopped") or detection.get("stationary")
                or detection.get("zone_basis") == "ambiguous-sensor"):
            color, state_label = (175,175,175), "CHECK_ZONE"
        if detection.get("review_only") and state_label != "PARKED":
            color,state_label = (225,195,80),"REVIEW"
        cv2.rectangle(view, (x1, y1), (x2, y2), color, 2, cv2.LINE_AA)
        if is_obstacle and detection.get("name") == "person":
            track_label = ("P" + str(ident)
                           if detection.get("person_confirmed") and ident is not None
                           else "ID:CHECKING")
        elif is_obstacle:
            track_label = ""  # traffic cones / carts do not have person IDs
        else:
            track_label = ("V" + str(ident)) if ident is not None else ("RAW" + str(detection["ignored_raw_track_id"]) if detection.get("ignored_raw_track_id") is not None else "ID?")
        confidence = detection.get("confidence")
        value = f"{float(confidence):.2f}" if confidence is not None else "-"
        name = detection.get("name")
        kind = OBJECT_NAMES.get(name, "障害物" if is_obstacle else "車両")
        state_text = {"CHECK_ZONE":"区画確認中","DRIVING":"走行中","PARKED":"駐車中","PARKING IN":"入庫中","EXITING":"出庫中",
                      "PARKING IN / CHECKING":"入庫確認中","UNVERIFIED":"未確認","TWO WHEEL":"二輪",
                      "PEDESTRIAN":"歩行者","OBSTACLE":"障害物"}.get(state_label,"確認中")
        identity = f"番号{ident}" if ident is not None and track_label != "ID:CHECKING" else "番号確認中" if track_label else ""
        line = f"{kind} {identity} 信頼度 {value}"
        if detection.get("review_only"):
            line = f"{kind} 再検出 {value}"
            state_text = "駐車中" if state_label=="PARKED" else "確認中"
        if state_text != kind:
            line += " " + state_text
        if detection.get("near_vehicle"):
            line += " 車両付近・未確認"
        if detection.get("id_mask_bridged"):
            line += " 輪郭で追跡補完"
        if not is_obstacle and detection.get("monitored") is False:
            line += " 判定範囲外"
        elif not is_obstacle and detection.get("night_verified") is False:
            line += " 夜間・接近未確認"
        text_y = y1 - 7 if y1 >= 31 else min(height - 28, y2 + 17)
        draw_text(line, (x1, text_y), .48, (255,255,255), 2)
        if not is_obstacle:
            reported = detection.get("zone_candidate") or detection.get("zone_smoothed")
            if detection.get("zone_basis") in ("ambiguous-sensor","no-sensor-contact"):
                reported = None
            label = short_label(reported,space_labels) if reported else "未確定"
            stop = "静止" if detection.get("stationary") else "静止未確認"
            if detection.get("demo_stopped"):
                stop = "静止"
            reason = {"ambiguous-sensor":"候補競合・一部接触","no-sensor-contact":"センサー外"}.get(detection.get("zone_basis"))
            if detection.get("review_only"):
                reason = "再検出" if reported else "区画未確定"
            elif ident is None:
                reason = "追跡待ち"
            diagnostic = f"区画 {label}　{reason or stop}" if reported else (reason or "区画未確定")
            draw_text(diagnostic,(x1,min(height-3,max(text_y+18,y2+16))),.43,(245,210,80),1)
            # 車体底面方式に統一。ホイール推定点は表示しない。

    # RECではなくYOLO ANALYSIS。推論が間に合わずコマを複製しても
    # 「毎フレーム新しい判定が走った」と誤解されないように時刻を固定。
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
    occupied = sum(status=="occupied" for status in statuses.values())
    uncertain = sum(status=="unknown" for status in statuses.values())
    draw_text(f"駐車中 {occupied}／{len(zones)}区画　未確認 {uncertain}　判定時刻 {stamp}　Q 終了", (12,height+24),.58)
    buses = sum(v.get("name")=="bus" for v in vehicle_detections)
    trucks = sum(v.get("name")=="truck" for v in vehicle_detections)
    draw_text(f"車両候補 {len(vehicle_detections)}台（バス {buses}台・トラック {trucks}台）　歩行者・障害物 {len(obstacles)}件",(12,height+48))
    draw_text("検出枠　青 走行　赤 駐車　橙 入出庫　白 歩行者　緑 二輪　灰 未確認",(12,height+71),.47)
    footer = "区画　緑 空き　橙 駐車中　赤 障害物　灰 未確認　" + (
        "輪郭追跡の試験中" if segmentation_tracking else "輪郭は表示のみ" if segmentation_preview
        else "センサー判定" if sensor_mode else "車体下部で判定")
    draw_text(footer, (12, height + 91), .40, (180, 185, 190))
    # Keep the timing warning in the PowerShell log; repeated video frames
    # still carry the same YOLO ANALYSIS timestamp.

    return view


def main():
    parser = argparse.ArgumentParser(description="YOLO駐車場カメラ監視・車両追跡")
    parser.add_argument("--admin-control-dir", default="", help=argparse.SUPPRESS)
    parser.add_argument("--admin-stdin-auth", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--admin-browser-auth", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--record-pedestrian-flow", action="store_true", help="ライブの営業中通過をローカルの日別統計に保存（クラウド共有と独立）")
    parser.add_argument("--tracker", choices=("tracktrack","botsort","bytetrack","config"), default="tracktrack", help="通常運用の追跡方式（標準TrackTrack）")
    parser.add_argument("--config", default="config.json", help="撮影範囲とクラウド設定")
    parser.add_argument("--preview", action="store_true", help="検知範囲と状態を表示する")
    parser.add_argument("--dry-run", action="store_true", help="クラウドに書き込まず試す")
    parser.add_argument("--segmentation-preview", action="store_true",
                        help="車両輪郭の研究用プレビューを追加（駐車判定は変更しない）")
    parser.add_argument("--segmentation-tracking", action="store_true",
                        help="検出・輪郭・追跡を同じ-segモデルで行う実験モード（dry-run専用）")
    parser.add_argument("--legacy-zone-geometry", action="store_true",
                        help="セグ追跡実験で区画位置だけ従来の矩形下端方式へ戻して比較")
    parser.add_argument("--segmentation-quality",
                        choices=("auto", "standard", "high", "maximum"),
                        default="auto",
                        help="輪郭の品質: auto=追跡時high/単独表示時standard、standard=従来、high=高精度、maximum=最大")
    parser.add_argument("--segmentation-model", default="",
                        help="輪郭用のモデルを任意で上書き（省略時は品質設定に従う）")
    parser.add_argument("--segmentation-imgsz", type=int, default=0,
                        help="輪郭解析の解像度を任意で上書き（0は品質設定に従う）")
    parser.add_argument("--video", default="", help="録画動画を実時間に合わせてYOLO判定する")
    parser.add_argument("--loop-video", action="store_true",
                        help="録画動画を停止操作まで繰り返し再生する（動画実演専用）")
    parser.add_argument("--video-process-all-frames", action="store_true",
                        help="録画を間引かず全フレーム判定する。遅いPCでは再生速度も落ちる")
    parser.add_argument("--recording-root", default="",
                        help="録画実演の出力先フォルダ（動画再生時のみ指定可能）")
    parser.add_argument("--demo-publish", action="store_true",
                        help="録画実演専用施設だけに判定を共有（実カメラ施設とは分離）")
    parser.add_argument("--share-recorded-stills", action="store_true",
                        help="日光録画専用。明示承認後、5秒ごとの録画静止画を全アプリへ共有")
    parser.add_argument("--verified-empty", default="",
                        help="録画の冒頭で目視確認した空き区画ID（カンマ区切り、省略可能）")
    args = parser.parse_args()
    if args.legacy_zone_geometry and not args.segmentation_tracking:
        raise ValueError("--legacy-zone-geometry は --segmentation-tracking と併用してください")
    if args.segmentation_tracking:
        args.segmentation_preview = True
        if not args.dry_run:
            raise ValueError("セグメンテーション追跡の比較実験は必ず --dry-run を付けてください（誤案内防止）")
    config = load_config(args.config)
    control = Path(args.admin_control_dir) if args.admin_control_dir else None
    if args.admin_stdin_auth and control is None:
        raise ValueError("管理画面経由の起動が必要です")
    def stop_requested():
        if control is None: return False
        if (control / "stop").exists(): return True
        if args.admin_browser_auth:
            try: return time.time() - (control/"heartbeat").stat().st_mtime > 180
            except OSError: return True
        return False
    show_details, detail_page = False, 0
    last_preview = 0.
    last_gate_preview = 0.0
    last_detail_plan = None
    last_readback = -1e9
    last_public_check = -1e9
    from guidance_publish import public_status, set_live_visibility, write_guidance_state
    from video_demo_support import (
        require_demo_mode, parse_verified_empty, draw_demo_watermark,
        verify_overlay_with_operator, demo_status_rows, set_demo_visibility,
        invalidate_nikko_outside_camera_rows,
    )
    require_demo_mode(config, args)
    video_mode = bool(args.video)
    if args.share_recorded_stills and (
            not video_mode or config.get("facility_id") != "nikko-test-001"
            or not args.demo_publish or args.dry_run):
        raise ValueError("録画画像の共有は日光録画の明示公開モードでだけ使用できます")
    if args.loop_video and not video_mode:
        raise ValueError("--loop-video は --video と一緒に指定してください")
    if args.recording_root and not video_mode:
        raise ValueError("--recording-root は --video と一緒に指定してください")
    if args.video_process_all_frames and not video_mode:
        raise ValueError("--video-process-all-frames は --video と一緒に指定してください")
    if args.verified_empty and not video_mode:
        raise ValueError("--verified-empty は録画実演用です")
    try:
        import cv2
        from ultralytics import YOLO
    except ImportError as ex:
        raise SystemExit("必要なライブラリがありません。python -m pip install -r requirements.txt") from ex

    tracker_file = select_tracker(args.tracker, config.get("tracker_file", DEFAULT_TRACKER))
    print("【追跡方式】" + str(tracker_file), flush=True)
    gate = gate_settings(config.get("pedestrian_gate"))
    if args.record_pedestrian_flow and (video_mode or not gate):
        raise ValueError("営業集計の保存にはライブと出入口登録が必要です")
    persist_people = args.record_pedestrian_flow or (control is None and not args.dry_run and not video_mode and bool(gate))
    people_flow = CrossingCounter(gate)
    last_people_summary = -1e9
    operations = config.get("pedestrian_operations", {})
    camera = None
    if video_mode:
        from video_replay import VideoReplay
        recording = VideoReplay(args.video, cv2, loop=args.loop_video,
                                root=args.recording_root or None,
                                process_all_frames=args.video_process_all_frames)
        print("【入力】録画映像を再生しながらYOLO推論（実カメラは使用しません）")
        print("【速度】"+("精度優先・全コマ判定（実時間より遅くなる場合あり）"
                        if args.video_process_all_frames else
                        "元映像の実時間ペース・推論が遅い時はコマを間引く"))
        print("【重要】動画の状態は実際の駐車場の現在の空きではありません。")
    else:
        source = config["source"]
        req_w, req_h, req_fps = capture_preferences(config)
        camera = open_camera(cv2, source, config.get("camera_backend", "auto"),
                             config.get("camera_manual_exposure"),
                             req_w, req_h, req_fps)
        if not camera.isOpened():
            raise SystemExit("カメラを開けません。config.json の source を確認してください")
        if isinstance(source, str) and Path(source).suffix.lower() in {
            ".mp4", ".mov", ".avi", ".mkv", ".webm"
        } and not args.dry_run:
            raise SystemExit("録画ファイルは実カメラとして公開できません。--video を使用してください")
    vehicle_model = YOLO(config.get("vehicle_model", "yolo11n.pt"))
    obstacle_path = config.get("obstacle_model")
    obstacle_model = YOLO(obstacle_path) if obstacle_path else None
    # Custom vehicle-only weights may not detect people or two-wheelers.
    primary_classes = model_classes(vehicle_model)
    missing = ({"person","bicycle","motorcycle"} | HEAVY_CLASSES) - primary_classes
    pedestrian_model = auxiliary_model(YOLO, config, missing)
    segmentation_model = None
    segmentation_settings = None
    if args.segmentation_preview:
        segmentation_settings = resolve_segmentation_settings(
            args.segmentation_quality, tracking=args.segmentation_tracking,
            model=args.segmentation_model, imgsz=args.segmentation_imgsz)
        segmentation_model = YOLO(segmentation_settings.model)
        if getattr(segmentation_model, "task", None) != "segment":
            raise ValueError("セグメンテーションモデル（-seg.pt）を指定してください")
        print(f"【車両輪郭プレビュー】品質={segmentation_settings.quality} / "
              f"モデル={segmentation_settings.model} / "
              f"解析解像度={segmentation_settings.imgsz}px / "
              f"高解像度マスク={'あり' if segmentation_settings.retina_masks else 'なし'}")
        if segmentation_settings.quality in ('high', 'maximum'):
            print("【処理負荷に注意】高精度設定はモデルのダウンロード・推論時間・メモリ消費が増えます。")
            print("【比較】以前と同じ輪郭設定へ戻す場合は -SegmentationQuality Standard を使用してください。")
        if args.segmentation_tracking:
            print("【車両セグメンテーション追跡】車両検出・マスク・生IDを同じYOLO-segモデルで生成します。")
            print("【比較実験】明示した判定範囲の内側では、区画外の匿名ID追跡も継続。区画への公開はしません。")
        else:
            print("【安全】輪郭は表示と比較CSVのみに使用。駐車状態・追跡ID・Supabase判定は従来方式。")

    writer = None
    if not args.dry_run and (not video_mode or args.demo_publish):
        print("Supabaseの管理者アカウントでログインします。")
        if args.admin_browser_auth:
            if control is None: raise ValueError("管理画面経由の起動が必要です")
            writer=SupabaseWriter.from_browser(config["supabase_url"],config["publishable_key"],control/"access.token")
        elif args.admin_stdin_auth:
            credentials = json.loads(sys.stdin.readline())
            email, password = credentials["email"], credentials["password"]
            del credentials
        else:
            email = input("管理者メールアドレス: ").strip()
            password = getpass("パスワード（画面に表示されません）: ")
        if not args.admin_browser_auth:
            writer = SupabaseWriter(config["supabase_url"], config["publishable_key"], email, password)
            del password
        if control is not None:
            from admin_vision_contract import verify_cloud_layout
            verify_cloud_layout(writer, config)

    zones = config["space_zones"]
    managed_visibility = writer is not None and (video_mode or control is not None)
    def change_visibility(value):
        if video_mode:
            set_demo_visibility(writer,value,config["facility_id"])
        elif managed_visibility:
            set_live_visibility(writer,value,config["facility_id"])
    write_guidance_state(control,"waiting" if writer else "local",total=len(zones))
    detection_area = config.get("detection_area") or []
    if detection_area:
        print("【カメラ判定範囲】指定した多角形の内側だけを推論・追跡・集計します。外側は除外。")
    else:
        print("【カメラ判定範囲】未設定（従来の全画面検出）。管理者アプリで範囲を設定できます。")
    initial_empty_deadline = None
    if config.get("initial_empty_verified_at"):
        try:
            stamp = datetime.fromisoformat(str(config["initial_empty_verified_at"]).replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                raise ValueError("timezone missing")
            ttl = max(0, min(900, int(config.get("initial_empty_valid_seconds", 900))))
            initial_empty_deadline = stamp.timestamp() + ttl
            if time.time() >= initial_empty_deadline:
                print("【初期空車確認は期限切れ】空車を勝手に認めません。現地で再確認してください。")
        except (TypeError, ValueError, OverflowError) as exc:
            initial_empty_deadline = 0
            print(f"【初期空車確認が無効】確認日時を解釈できません: {type(exc).__name__}")
    verified_video_empty = parse_verified_empty(args.verified_empty, zones) if video_mode else []
    vacancy = None
    nikko_replay = video_mode and config["facility_id"] == "nikko-test-001"
    if nikko_replay:
        print(f"【日光録画】画角内{len(zones)}区画を判定。"
              f"冒頭の空き候補={len(verified_video_empty)}。"
              "全区画を未確認から始めます。画角外は判定対象外です。")
    elif video_mode and args.verified_empty:
        print("【自宅録画】初期の空車確認は従来の録画用状態機械では使用しません。")
    confirmed_empty = ([] if video_mode else
                       config.get("initially_confirmed_empty_uids", []))
    from recorded_parking_states import RecordedParkingStateMachine
    geometry_mode = (("legacy" if args.legacy_zone_geometry else "fusion")
                     if args.segmentation_tracking else config.get("parking_geometry", "sensor"))
    sensor_mode = geometry_mode == "sensor"
    review = None
    if sensor_mode and config.get("small_object_mode","auto") == "auto":
        from stall_review import StallReview
        # Use an independent predictor. predict() on the tracked model changes its callbacks.
        weights = review_weights(config,primary_classes)
        print(f"【拡大・大型車の再検出】{Path(weights).name}", flush=True)
        review = StallReview(zones, YOLO(weights),
                             detection_area, inside, detector_boxes, float(config.get("confidence",.35)),
                             nikko_labels=(config.get("space_labels") or {}) if nikko_replay else None).background()
        print(f"【全区画の拡大判定】校正済み {len(zones)}区画",flush=True)
    missing_zones = [uid for uid in config.get("space_uids",[]) if uid not in zones]
    if missing_zones:
        print("【未校正・判定対象外】" + "、".join(short_label(uid,config.get("space_labels") or {}) for uid in missing_zones),flush=True)
    print(f"【区画位置の判定】{geometry_mode}")
    demo_machine = (RecordedParkingStateMachine(
        zones, geometry_mode=geometry_mode,
        initially_confirmed_empty_uids=([] if nikko_replay else None), verify_entry=nikko_replay and sensor_mode)
        if video_mode else None)
    if video_mode and args.segmentation_tracking:
        print(f"【区画位置の判定】{geometry_mode}（比較実験・クラウド無送信）")
    previous_demo_phases = None
    observer = SpaceObserver(
        zones,
        allow_initial_empty=(False if video_mode else bool(config.get("allow_unverified_initial_empty", False))),
        absence_hold_seconds=float(config.get("occupied_hold_seconds", 8)),
        blocked_confirm_seconds=float(config.get("blocked_confirm_seconds", 2)),
        initially_confirmed_empty_uids=confirmed_empty,
        initial_empty_deadline_epoch=(None if video_mode else initial_empty_deadline),
    )
    tracks = VehicleTracker(config["facility_id"], config["camera_id"],
                            float(config.get("park_seconds", 5)),
                            lost_seconds=float(config.get("reid_window_seconds", 12)))
    if video_mode and args.share_recorded_stills:
        from recorded_snapshots import RecordedSnapshotPublisher
        snapshots = RecordedSnapshotPublisher(writer, config)
    else:
        snapshots = None if video_mode else SnapshotPublisher(writer, config)
    stable_ids = StableIdMatcher(max_missing=float(config.get("reid_window_seconds", 12)))
    box_smoother = DisplayBoxSmoother() if args.segmentation_tracking else None
    stable_people = PersonIdStabilizer(visible_seconds=1.0)
    traffic_safety = CrowdSafetyMonitor(
        spaces=config.get("space_zones", {}),
        entry_zone=config.get("entry_zone", []),
        monitor_zone=config.get("safety_monitor_zone", []),
        person_threshold=int(config.get("safety_pedestrian_threshold", 3)),
        bicycle_threshold=int(config.get("safety_bicycle_threshold", 2)),
        confirm_seconds=float(config.get("safety_confirm_seconds", 2.0)),
        clear_seconds=float(config.get("safety_clear_seconds", 5.0)),
    ) if (not video_mode and config.get("safety_alerts_enabled", False) is True) else None
    current_traffic_safety = None
    night_evidence = NightVehicleEvidenceGate(
        lifetime_seconds=float(config.get("reid_window_seconds", 12)))
    last_push, last_print = 0., 0.
    previous_statuses = None
    pending_sessions = {}  # 出口通過・追跡消失など、画面から消える直前のイベントも保存する
    # 実カメラのときだけ別スレッドで生映像を録画する。
    # 動画再生のときはVideoReplayを用いて元動画を変更せず推論する。
    if not video_mode:
        recording = RecordingCamera(
            camera, cv2,
            fps=int(config.get("recording_fps", 10)),
            segment_seconds=int(config.get("recording_segment_seconds", 600)),
        )
    sequence = 0
    handled_cycle_number = 0
    visual_recorder = None
    accuracy = None
    diagnostic_recorder = None
    person_diagnostic_recorder = None
    segmentation_diagnostic_recorder = None
    demo_visible = False
    try:
        folder = recording.start()
        accuracy = AccuracyReport(folder, control, config, zones, "録画" if video_mode else "ライブ")
        diagnostic_recorder = ParkingDiagnosticRecorder(folder)
        person_diagnostic_recorder = PersonDiagnosticRecorder(folder)
        if segmentation_model is not None:
            segmentation_diagnostic_recorder = SegmentationDiagnosticRecorder(
                folder, settings=segmentation_settings)
        # 設定したカメラと区画座標の画角が一致するかを、映像取得後に必ず確認。
        # これが失敗した場合はライブ送信せず安全に録画を閉じる。
        first_frame, sequence = recording.next_frame(sequence)
        first_h, first_w = first_frame.shape[:2]
        if video_mode and config.get("facility_id") == "nikko-test-001":
            # 録画用の校正情報は実カメラの校正と別管理。解像度も照合する。
            from nikko_video_config import assert_shared_view
            assert_shared_view(config,first_w,first_h)
        else:
            assert_calibrated_view(config, first_w, first_h)
        print(f"【映像サイズ】{first_w} x {first_h}（元画像を切り抜かずに解析）")
        if video_mode:
            if nikko_replay:
                # 画角が動く映像は静止カメラ用の一組の区画座標では判定できない。
                # 先頭・中間・末尾の映像それぞれに区画を重ねて目視確認。
                from import_nikko_map_alignment import verify_samples
                from vacancy_reference import VacancyReference, choices as vacancy_choices
                vacancy = VacancyReference(zones,detection_area)
                if control is None:
                    vacancy.register(first_frame, verified_video_empty)
                    verify_samples(args.video, zones, (first_w, first_h), space_labels=config.get("space_labels"), detection_area=detection_area)
                else:
                    from admin_vision_contract import approve_preview
                    def approve_sample(view, message, raw_frame, first):
                        selected = list(verified_video_empty) if first else []
                        options = vacancy_choices(raw_frame, zones, config.get("space_labels"), selected)
                        if not approve_preview(control, view, cv2, message, options, selected):
                            return False
                        vacancy.register(raw_frame, selected)
                        return True

                    verify_samples(args.video, zones, (first_w, first_h),
                        sample_approve=approve_sample, space_labels=config.get("space_labels"), detection_area=detection_area)
                print(f"【空き路面の照合】基準を登録できた区画は{len(vacancy.samples)}区画です。")
            elif control is not None:
                from admin_vision_contract import approve_preview
                if not approve_preview(control, draw_demo_watermark(overlay(first_frame, zones,
                        {uid: "unknown" for uid in zones}, [], [], space_labels=config.get("space_labels"), detection_area=detection_area, sensor_mode=sensor_mode), cv2, 0), cv2,
                        "録画冒頭の映像と区画が一致している場合のみ承認してください"):
                    return
            elif not verify_overlay_with_operator(first_frame, zones, cv2, space_labels=config.get("space_labels"), detection_area=detection_area):
                print(f"【実演中止】録画と{len(zones)}区画が一致しないため共有しません。")
                return
            if nikko_replay:
                print("【日光の初期状態】空きは路面の自動確認、登録画像との照合、出庫の検知で判定します。"
                      "動画の映像に基づいて車の入庫・停車・退出を追跡します。")
            else:
                print("【自宅録画の初期状態】全区画「空き」から開始します。"
                      "車両が検出された区画は5秒間の確定まで「確認中」です。")
            if writer:
                change_visibility(False)
                if nikko_replay:
                    # 前回の録画にだけ映っていた区画の空き判定を失効。
                    # 公開OFFの間に完了させ、失敗時は公開しない。
                    invalidate_nikko_outside_camera_rows(writer, zones.keys())
                print("【録画実演】判定データの送信後、この実験施設だけ共有をONにします。")
            # 確認画面や認証にかかった時間は動画の再生時間に含めない。
            recording.reset_clock_after_confirmation()
        elif managed_visibility:
            change_visibility(False)
        print("【画角】iPhone/Camoのレンズ・ズーム・トリミング設定は端末側をご確認ください。")
        # 生映像とYOLO判定済み映像は同じ実験フォルダに別々に保存する。
        visual_recorder = YoloVisualRecorder(
            folder, cv2, session_start=recording._started,
            fps=int(config.get("yolo_recording_fps", 5)),
            segment_seconds=int(config.get("recording_segment_seconds", 600)),
        )
        print(f"【録画保存先】{folder}")
        if video_mode:
            print("【保存】元動画はそのまま。YOLO判定付き動画とCSVを研究フォルダに保存します。")
        else:
            print("【録画について】生映像とYOLO判定付き動画をPC内に別々に保存します")
        print("【原因の特定】同じフォルダの「駐車区画_判定診断.csv」に位置・停止・区画投票を記録します")
        while not stop_requested():
            frame, sequence = recording.next_frame(sequence)
            if frame is None:  # ループOFFのときだけ録画の終端で終了。
                break
            if video_mode and recording.cycle_number != handled_cycle_number:
                # 同じ動画の2周目を別の観測として開始する。前周の車両ID、
                # 停止秒数、占有状態、通知の差分を絶対に引き継がない。
                handled_cycle_number = recording.cycle_number
                if vacancy is not None:
                    vacancy.reset()
                if review is not None:
                    review.reset()
                demo_machine = RecordedParkingStateMachine(
                    zones, geometry_mode=geometry_mode,
                    initially_confirmed_empty_uids=([] if nikko_replay else None), verify_entry=nikko_replay and sensor_mode)
                if box_smoother is not None:
                    box_smoother = DisplayBoxSmoother()
                tracks = VehicleTracker(config["facility_id"], config["camera_id"],
                                        float(config.get("park_seconds", 5)),
                                        lost_seconds=float(config.get("reid_window_seconds", 12)))
                stable_ids = StableIdMatcher(max_missing=float(config.get("reid_window_seconds", 12)))
                stable_people = PersonIdStabilizer(visible_seconds=1.0)
                night_evidence = NightVehicleEvidenceGate(
                    lifetime_seconds=float(config.get("reid_window_seconds", 12)))
                previous_statuses = None
                previous_demo_phases = None
                pending_sessions.clear()
                last_push = 0.
                people_flow = CrossingCounter(gate)  # replay loop: separate trial
                for model in (vehicle_model, segmentation_model, pedestrian_model):
                    if model is None:
                        continue
                    predictor = getattr(model, "predictor", None)
                    for tracker in getattr(predictor, "trackers", []) or []:
                        reset = getattr(tracker, "reset", None)
                        if callable(reset):
                            reset()
                print("【周回初期化】前回の追跡IDと駐車状態をリセットしました。")
            if snapshots:
                try:
                    if video_mode:
                        snapshots.publish(frame, recording.frame_index / recording.fps,
                                          recording.cycle_number + 1)
                    else:
                        snapshots.publish(frame)
                except (error.URLError, error.HTTPError, OSError, ValueError, KeyError) as exc:
                    print(f"カメラ写真の共有に失敗: {type(exc).__name__}")
            # Small stalls benefit from a fixed, higher-detail inference view.
            # The mask remains in original coordinates and outside-road pixels
            # stay excluded. Segmentation comparison uses its original view.
            h,w = frame.shape[:2]
            detail_plan = detail_inference_plan(w,h,zones,detection_area,
                int(config.get("image_size",960)),
                "off" if args.segmentation_tracking else config.get("small_object_mode","auto"))
            if detail_plan != last_detail_plan:
                crop, detail_size = detail_plan
                print(f"【小区画推論】入力 {detail_size}px / 元映像上の推論範囲 {crop[2]-crop[0]}×{crop[3]-crop[1]}px")
                last_detail_plan = detail_plan
            vehicles, blockers = infer_frame(
                vehicle_model, obstacle_model, frame,
                float(config.get("tracking_confidence", 0.15)),
                tracker_file=tracker_file,
                image_size=int(config.get("image_size", 960)),
                occupancy_confidence=float(config.get("confidence", 0.35)),
                night_vision_mode=str(config.get("night_vision_mode", "auto")),
                detection_area=detection_area, detail_plan=detail_plan,
            )
            if segmentation_model is not None:
                segmentation_frame, _, _ = inference_frame(
                    frame, mode=str(config.get("night_vision_mode", "auto")))
                segmentation_frame=mask_frame(segmentation_frame,detection_area)
                if args.segmentation_tracking:
                    # The same segment model supplies raw YOLO tracking IDs,
                    # detection boxes, classes AND instance masks. The
                    # traditional detector remains available for blockers.
                    segmentation_results = infer_segments(
                        segmentation_model, segmentation_frame,
                        segmentation_settings, tracking=True,
                        tracker_file=tracker_file,
                        confidence=min(.10, float(config.get("tracking_confidence", .15))),
                    )
                    vehicles = tracked_segment_detections(
                        segmentation_results[0], frame.shape, VEHICLE_NAMES,
                        CLASS_ALIASES, config["space_zones"], inside,
                    )
                    vehicles=filter_detections(vehicles,detection_area)
                    mark_vehicle_overlap(blockers, vehicles)
                else:
                    segmentation_results = infer_segments(
                        segmentation_model, segmentation_frame,
                        segmentation_settings,
                        confidence=max(.25, float(config.get("confidence", .35))),
                    )
                    attach_vehicle_contours(
                        vehicles, segmentation_results[0],
                        frame.shape, config["space_zones"], inside,
                    )
            if pedestrian_model is not None:
                # Only supply classes missing from the primary model. Do not double-count people.
                aux_frame, _, _ = inference_frame(frame, mode=config.get("night_vision_mode", "auto"))
                aux_frame=mask_frame(aux_frame,detection_area)
                aux = pedestrian_model.track(aux_frame, persist=True, tracker=tracker_file,
                    conf=float(config.get("tracking_confidence", .15)), imgsz=int(config.get("image_size",960)), verbose=False)[0]
                h,w = frame.shape[:2]
                if "person" not in primary_classes:
                    blockers = [d for d in blockers if d.get("name") != "person"]
                    blockers.extend(d for d in detector_boxes(aux,w,h,{"person"})
                                    if d["confidence"] >= float(config.get("confidence",.35)))
                # Re-check large vehicles even if the primary weights list these labels.
                extras = detector_boxes(aux, w, h, (missing - {"person"}) | HEAVY_CLASSES)
                extras = [d for d in extras if d["name"] in missing or d["confidence"] >= .35]
                merge_auxiliary(vehicles, filter_detections(extras, detection_area),
                                float(config.get("confidence", .35)))
                if sensor_mode:
                    other_cars = filter_detections(detector_boxes(aux,w,h,{"car"}),detection_area)
                    recover_sensor_cars(vehicles,other_cars,zones,(w,h))
                vehicles=filter_detections(vehicles,detection_area)
                blockers=filter_detections(blockers,detection_area)
                mark_vehicle_overlap(blockers,vehicles)
            # Apply the boundary after ALL detection sources as well, before IDs,
            # occupancy, pedestrian crossings, diagnostics and safety statistics.
            vehicles=filter_detections(vehicles,detection_area)
            blockers=filter_detections(blockers,detection_area)
            now = time.monotonic()
            # Video replay uses footage timestamps for identity and motion.
            # CPU stalls do not become fake 5-second vehicle observations.
            track_now = recording.frame_index / recording.fps if video_mode else now
            # Human IDs are independent from vehicle IDs. A person detected
            # only once receives no displayed ID, and old YOLO raw IDs are
            # not exposed or uploaded as person identities.
            stable_people.update(blockers, track_now)
            stamp = datetime.now(timezone.utc)
            # Recorded playback counts crossings for this loop only, not business statistics.
            open_now = business_open(operations, stamp)
            crossings = people_flow.observe(blockers, track_now, enabled=(video_mode or not persist_people or open_now))
            if crossings and persist_people and not video_mode and open_now:
                save_counts(config["facility_id"], config["camera_id"], crossings, stamp)
            person_diagnostic_recorder.write(blockers, track_now if video_mode else now)
            if traffic_safety is not None:
                current_traffic_safety = traffic_safety.observe(
                    vehicles, blockers, now=now)

            # Map each raw vehicle to the parking area *before* stable ID
            # association. Nighttime reflections and distant parked cars
            # otherwise pollute ID memory and swap with actual incoming cars.
            if nikko_replay and sensor_mode:
                for vehicle in vehicles:
                    vehicle["stacked_row"] = True
            annotate_vehicle_zones(vehicles, zones, inside, frame.shape, sensor_mode=sensor_mode)
            monitored_raw = []
            ignored = []
            for vehicle in vehicles:
                relevant = (nikko_replay or is_monitored_vehicle(
                    vehicle, zones, inside, config.get("entry_zone", []),
                    config.get("exit_zone", [])))
                # 日光は区画外を走行中の車もIDを維持して追跡する。
                # 満空の確定は監視区画の四辺形内だけで行う。
                vehicle["monitored"] = relevant
                if relevant:
                    monitored_raw.append(vehicle)
                else:
                    vehicle["ignored_raw_track_id"] = vehicle.get("track_id")
                    if not args.segmentation_tracking:
                        vehicle["track_id"] = None  # Not a managed vehicle session.
                    ignored.append(vehicle)
            if args.segmentation_tracking:
                # Important: a turning vehicle may temporarily travel BELOW
                # or OUTSIDE every calibrated stall. Its identity must not
                # disappear solely because its tyres left the parking area.
                # State/occupancy processing still uses ONLY monitored cars.
                all_stable = stable_ids.update(vehicles, track_now, frame=frame)
                monitored_vehicles = [v for v in all_stable if v["monitored"]]
                ignored = [v for v in all_stable if not v["monitored"]]
            else:
                monitored_vehicles = stable_ids.update(monitored_raw, track_now, frame=frame)
            dark = is_low_light(frame)
            night_evidence.update(monitored_vehicles, track_now, low_light=dark)
            # Keep doubtful car boxes visible for diagnosis, but never start
            # a live vehicle session for them merely because YOLO says 'car'.
            verified_vehicles = [d for d in monitored_vehicles if d["night_verified"]]
            vehicles = monitored_vehicles + ignored
            if segmentation_model is not None:
                for vehicle in vehicles:
                    box = best_visible_bbox(vehicle)
                    if box is not None and box is not vehicle.get("bbox"):
                        vehicle["display_bbox"] = box
            if box_smoother is not None:
                box_smoother.update(vehicles, track_now, frame.shape)
            events = tracks.update(verified_vehicles, zones,
                                   config.get("exit_zone", []), track_now)
            for event in events:
                pending_sessions[event["session_id"]] = event
            # 区画占有だけには信頼度が低い検出を使わない
            occupancy_vehicles = [d for d in monitored_vehicles
                                  if d["confidence"] >= float(config.get("confidence", 0.35))]
            parked_ids = {int(track_id) for track_id, entry in tracks.vehicles.items()
                          if entry.phase == "parked"}
            if sensor_mode:
                occupancy_vehicles += [dict(d, night_verified=False) for d in monitored_vehicles
                                       if d["confidence"] < float(config.get("confidence", 0.35))]
            raw = classify_spaces(occupancy_vehicles, blockers, zones,
                                  parked_track_ids=parked_ids)
            departures = [event["space_uid"] for event in events
                          if event["phase"] == "exiting" and event.get("space_uid")]
            for detection in vehicles:
                ident = detection.get("track_id")
                record = tracks.vehicles.get(int(ident)) if ident is not None else None
                detection["departing_space"] = bool(record and record.phase == "parked" and record.outside_since > 0)
            if video_mode:
                # Camera-independent recorded-video state machine. Time is
                # derived from the actual source-video frame index, not
                # inference completion, so 5s always means 5s of footage.
                video_seconds = recording.frame_index / recording.fps
                statuses, demo_phases = demo_machine.update(
                    monitored_vehicles, zones, inside, video_seconds
                )
                if review is not None:
                    review.apply(frame,video_seconds,monitored_vehicles,statuses,demo_phases,dark)
                if vacancy is not None:
                    vacancy.apply(frame, video_seconds, statuses, demo_phases, vehicles, blockers, review, dark, machine=demo_machine)
                changed = (statuses != previous_statuses
                           or demo_phases != previous_demo_phases)
                if changed:
                    recording.log_status(statuses, phases=demo_phases)
                previous_demo_phases = demo_phases.copy()
            else:
                if review is not None:
                    review.apply(frame,now,monitored_vehicles,raw,None,dark,departures)
                statuses = observer.update(raw, now, departures=departures)
                demo_phases = None
                changed = statuses != previous_statuses
                if changed:
                    recording.log_status(statuses)
            # ネットワーク更新が遅くても、推論直後の判定映像を先に保存する。
            phases = {int(tid): record.phase for tid, record in tracks.vehicles.items()}
            for detection in vehicles:
                ident = detection.get("track_id")
                detection["phase"] = phases.get(int(ident), "untracked") if ident is not None else "untracked"
                if video_mode and ident is not None:
                    matches = [stall.phase for stall in demo_machine.stalls.values() if stall.track_id == int(ident)]
                    detection["recorded_display_phase"] = next((p for p in matches if p in ("exiting","parking_in","stopped")),None)
            if video_mode or review is not None:
                for detection in vehicles:
                    uid = detection.get("zone_candidate")
                    # A track ID can change while the stall is still confirmed.
                    stopped_here = (video_mode and uid and demo_phases.get(uid) == "stopped"
                                    and detection.get("demo_zone") == uid and detection.get("demo_stopped"))
                    if ((stopped_here or (review is not None and uid in review.confirmed))
                            and detection.get("night_verified") is not False
                            and not detection.get("departing_space") and not detection.get("demo_moving")
                            and detection.get("recorded_display_phase") not in ("exiting","parking_in")):
                        detection["recorded_display_phase"] = "stopped"
            diagnostic_recorder.write(
                vehicles, zones, statuses, track_now,
                video_seconds=(track_now if video_mode else None),
            )
            if segmentation_diagnostic_recorder is not None:
                segmentation_diagnostic_recorder.write(vehicles, track_now)
            annotated_frame = (draw_vehicle_contours(frame, vehicles)
                               if segmentation_model is not None else frame)
            annotated_frame = draw_gate(annotated_frame, gate, cv2)
            visible = review.for_display(vehicles, statuses, track_now) if review else vehicles
            labels = config.get("space_labels") or {}
            accuracy.observe(track_now if video_mode else now-recording._started,
                             recording.cycle_number+1 if video_mode else 1,
                             statuses, demo_phases, visible, review, dark, vacancy=vacancy)
            if nikko_replay and sensor_mode:
                # Retain suppressed track proposals in the CSV, not on the monitor.
                visible = [v for v in visible if v.get("confidence",0)>=.48
                           or v.get("recorded_display_phase") in ("stopped","parking_in","exiting")
                           or (v.get("track_id") is not None and v.get("demo_moving"))]
            annotated = monitor_display.render(
                annotated_frame, zones, statuses, visible, blockers, phases, labels,
                detection_area, track_now if video_mode else None,
                len(missing_zones), review, dark)
            if now - last_people_summary >= 1 or crossings:
                write_summary(control, {"configured":bool(gate),"recorded":video_mode,"dry_run":args.dry_run,
                    "business_open":open_now,"persistent":persist_people,"entered":people_flow.entered,"exited":people_flow.exited,
                    "monitorRows":monitor_display.details(visible, blockers, phases, labels) if control is not None else [],
                    "visible":people_flow.current,"checked_at":utc_now()})
                last_people_summary = now
            visual_recorder.write(annotated, now=time.monotonic())
            if control is not None and time.monotonic() - last_preview >= .125:
                from admin_vision_contract import write_preview
                write_preview(control, annotated, cv2)
                if time.monotonic() - last_gate_preview >= 1:
                    write_preview(control, frame, cv2, "gate-preview.jpg")
                    last_gate_preview = time.monotonic()
                last_preview = time.monotonic()
            # Publish phase changes promptly, and refresh freshness every 2 seconds
            # (rate limit to at most one write per second during rapid motion).
            heartbeat = 2 if writer and control is not None else 5
            should_send = (changed and now-last_push>=1) or now-last_push>=heartbeat or (bool(pending_sessions) and now-last_push>=1)
            if should_send:
                if writer:
                    rows = (demo_status_rows(config, statuses, utc_now(), demo_phases)
                            if video_mode else [{
                        "facility_id": config["facility_id"], "space_uid": uid,
                        "status": status, "confidence": None,
                        "source": "yolo", "checked_at": utc_now(),
                    } for uid, status in statuses.items()])
                    try:
                        for row in rows:
                            row["camera_id"] = config["camera_id"]
                        writer.upsert("parking_live_status", rows, "facility_id,space_uid")
                        if control is not None:
                            print("【区画データ送信成功】" + utc_now(), flush=True)
                            if now - last_readback >= 20:
                                from admin_vision_contract import readback_status
                                last_readback = now
                                try:
                                    confirmed = readback_status(writer, rows)
                                    print("【DB読戻し照合】" + ("一致" if confirmed else "不一致・別の送信元や区画設定を確認"), flush=True)
                                except (error.URLError, OSError, ValueError, KeyError) as exc:
                                    print("【DB読戻し照合失敗】" + type(exc).__name__, flush=True)
                        # 警告は人数・台数とブール値のみ。動画/個人ID/追跡位置は送らない。
                        # 警告テーブル未作成でも、従来の満空・車両セッションは継続する。
                        if traffic_safety is not None and current_traffic_safety is not None:
                            try:
                                writer.upsert("parking_safety_live", [{
                                    "facility_id": config["facility_id"],
                                    "camera_id": config["camera_id"],
                                    "pedestrian_count": current_traffic_safety["pedestrian_count"],
                                    "bicycle_count": current_traffic_safety["bicycle_count"],
                                    "pedestrian_warning": current_traffic_safety["pedestrian_warning"],
                                    "bicycle_warning": current_traffic_safety["bicycle_warning"],
                                    "checked_at": utc_now(),
                                }], "facility_id,camera_id")
                            except (error.URLError, error.HTTPError, OSError, KeyError) as safety_exc:
                                print(f"安全警告の共有に失敗: {type(safety_exc).__name__}")
                        if managed_visibility and not demo_visible:
                            change_visibility(True)
                            demo_visible=True
                        if control is not None and (now-last_public_check>=5 or last_public_check<0):
                            last_public_check=now
                            try:
                                public=public_status(writer,rows)
                                status=("active" if public["confirmed"]==public["total"] else
                                        "partial" if public["visible"] else "hidden")
                                write_guidance_state(control,status,**public)
                            except (error.URLError,OSError,ValueError,KeyError,TypeError):
                                write_guidance_state(control,"unverified",total=len(rows))
                        # 追跡IDは同じカメラ稼働中だけ有効。車の画像は保存しない。
                        session_rows = {entry.session_id: entry.row() for entry in tracks.vehicles.values()}
                        for sid, event in pending_sessions.items():
                            session_rows.setdefault(sid, event)  # 終了済みイベントのみ復元する
                        writer.upsert("parking_vehicle_sessions", list(session_rows.values()), "session_id")
                        pending_sessions.clear()
                    except (error.URLError, error.HTTPError, OSError, ValueError, KeyError) as exc:
                        write_guidance_state(control,"error",total=len(rows))
                        print(f"クラウド共有に失敗: {type(exc).__name__}（認証・権限・通信をご確認ください）")
                if changed or now - last_print >= 5:
                    print(" / ".join(f"{uid}={STATUS_NAMES[status]}" for uid, status in statuses.items()))
                    last_print = now
                if not writer:
                    pending_sessions.clear()
                previous_statuses, last_push = statuses.copy(), now
            # 非プレビューでも上で保存済み。画面には同じ判定結果を表示する。
            if args.preview:
                screen = monitor_display.table(
                    monitor_display.details(visible, blockers, phases, labels),
                    annotated.shape, detail_page, video_mode) if show_details else annotated
                max_w = int(config.get("camera_preview_max_width", 1280))
                max_h = int(config.get("camera_preview_max_height", 800))
                shown_w, shown_h = fit_preview_dimensions(
                    screen.shape[1], screen.shape[0], max_w, max_h
                )
                # 画角維持・切り抜きなし。プレビューだけ縦横比を保ち縮小。
                view = (cv2.resize(screen, (shown_w, shown_h),
                                   interpolation=cv2.INTER_AREA)
                        if (shown_w, shown_h) != (screen.shape[1], screen.shape[0])
                        else screen)
                source = "録画" if video_mode else "カメラ"
                jp_show(cv2, "ParkingMonitor", source + "の判定　D 詳細切替　N 次のページ　Q 終了", view)
                key = cv2.waitKey(1) & 0xFF
                if key in (ord("d"), ord("D")):
                    show_details, detail_page = not show_details, 0
                elif show_details and key in (ord("n"), ord("N")):
                    detail_page += 1
                elif key in (ord("q"), ord("Q")):
                    break
    finally:
        if review is not None:
            review.close()
        # 再生可能なMP4にするため、停止時には両方のライターを閉じる。
        if visual_recorder is not None:
            visual_recorder.close()
        if diagnostic_recorder is not None:
            diagnostic_recorder.close()
        if person_diagnostic_recorder is not None:
            person_diagnostic_recorder.close()
        if segmentation_diagnostic_recorder is not None:
            segmentation_diagnostic_recorder.close()
        recording.close()  # 停止・通信断時にも動画とCSVを確定する。
        if accuracy is not None:
            try:
                accuracy.close()
            except OSError as exc:
                print(f"【診断CSVの確定失敗】{exc}",flush=True)
        if managed_visibility:
            try:
                change_visibility(False)
                write_guidance_state(control,"stopped",total=len(zones))
            except (error.URLError,error.HTTPError,OSError,ValueError):
                write_guidance_state(control,"stop_error",total=len(zones))
                print("【重要】利用者アプリの公開OFFに失敗しました。20秒で古い状態は無効になりますが公開設定を確認してください。")
        if video_mode and args.share_recorded_stills and snapshots is not None:
            try:
                snapshots.disable_public()
            except (error.URLError, error.HTTPError, OSError, ValueError) as exc:
                print(f"【重要】録画写真の公開解除に失敗: {exc}。各アプリでは20秒で期限切れです。")
        if camera is not None:
            camera.release()
        if args.preview:
            cv2.destroyAllWindows()
        if recording.folder:
            print(f"【録画を見返す】{recording.folder}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("【手動停止】録画実演を停止しました。共有設定と出力ファイルを閉じます。")
    except error.HTTPError as exc:
        sys.exit(f"クラウド認証・保存に失敗しました（HTTP {exc.code}）。ログインと権限を確認してください")
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        sys.exit(f"設定を確認してください: {exc}")
