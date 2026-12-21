# -*- coding: utf-8 -*-
"""録画動画の車体底面で6区画を判定する、独立した状態遷移。

初期: 空き (録画実演だけ)
車底面が枠内に5秒以上:
  動いている → 駐車中（入庫動作）
  5秒以上動いていない → 停車中
停車中の同一車両が移動し、車底面が枠外 → 出庫中
車底面が継続して枠外 → 空き

誤判定防止:
- YOLOボックスの『下側だけ』から接地領域を推定し、車体全体で
  隣接区画を占有させない。タイヤキーポイントとは呼ばない。
- 5秒は動画の経過時間。読み飛ばしフレームを5秒の証拠として
  加算しない。2.5秒を超える観測断絶は連続判定をやり直す。
- ID消失だけでは出庫としない。追跡された車の区画外移動が必要。
- 重なり候補が同程度のときは『未確認』にし、隣の区画を駐車中にしない。
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from math import hypot

VALID_PHASES = ("available", "parking_in", "stopped", "exiting", "unknown")
DISPLAY_PHASES = {
    "available": "空き",
    "parking_in": "駐車中",
    "stopped": "停車中",
    "exiting": "出庫中",
    "unknown": "確認中",
}
# The user-facing app already interprets occupied as not available.
STATUS_FOR_PHASE = {
    "available": "available",
    "parking_in": "occupied",
    "stopped": "occupied",
    "exiting": "occupied",
    "unknown": "unknown",
}
ENTRY_SECONDS = 5.0
STOP_SECONDS = 5.0
LEAVE_SECONDS = 1.5
MAX_GAP_SECONDS = 2.5
TRACK_HISTORY_SECONDS = 6.2


def bottom_footprint_candidate(detection, zones, inside):
    """Return (one stall or None, touched stalls, normalized bottom-center).

    This is an image-derived bottom-contact *approximation* across the
    bottom 10% of the box, not a physically measured car underbody.
    """
    box = detection.get("bbox")
    size = detection.get("image_size")
    if not box or len(box) != 4 or not size or min(size) <= 0:
        return None, set(), None
    width, height = size
    x1, y1, x2, y2 = map(float, box)
    if x2 <= x1 or y2 <= y1:
        return None, set(), None
    # 3-9px distant vehicles can provide meaningful observations. Sub-3px
    # boxes may only make a touched stall uncertain, never confirm it.
    tiny = min(x2-x1, y2-y1) < 3
    counts = {uid: 0 for uid in zones}
    ambiguous_hits = set()
    for yf in (.92, .965, .995):
        for xf in (.10, .20, .30, .40, .50, .60, .70, .80, .90):
            point = ((x1 + (x2 - x1) * xf) / width,
                     (y1 + (y2 - y1) * yf) / height)
            hits = [uid for uid, polygon in zones.items() if inside(point, polygon)]
            if len(hits) == 1:
                counts[hits[0]] += 1
            elif len(hits)>1:
                ambiguous_hits.update(hits)
    ranked = sorted(counts.items(), key=lambda pair: pair[1], reverse=True)
    uid, count = ranked[0] if ranked else (None, 0)
    second = ranked[1][1] if len(ranked) > 1 else 0
    total = sum(counts.values())
    touched = {uid for uid, score in counts.items() if score >= 3} | ambiguous_hits
    # Example: 14:11 for two adjacent spaces => strongest one wins.
    # A true 12:12 split remains ambiguous: UNKNOWN, not a false neighbor.
    winner = (
        uid if uid and count >= 5 and count >= total * .60
        and count >= second * 1.35 else None
    )
    anchor = ((x1 + x2) / (2 * width),
              (y1 + (y2 - y1) * .96) / height)
    if winner is None and total >= 12:
        # A car parked diagonally can cover exactly half of two polygons
        # with its rectangular YOLO bbox. This is common in the user's
        # 3rd/4th-space footage (13/13 samples for several minutes).
        # Use the bottom-center proximity to the actual calibrated stalls
        # ONLY when one polygon is substantially nearer. Do not force
        # a win for a symmetric vehicle or a box far from either stall.
        contenders = [(uid, n) for uid, n in ranked[:2] if n >= 6]
        if len(contenders) == 2:
            distances = []
            for zone_uid, n in contenders:
                corners = zones[zone_uid]
                centroid = (
                    sum(float(p[0]) for p in corners) / len(corners),
                    sum(float(p[1]) for p in corners) / len(corners),
                )
                dist = hypot(
                    anchor[0] - centroid[0], anchor[1] - centroid[1]
                )
                distances.append((dist, zone_uid, n))
            distances.sort()
            nearest, zone_uid, n = distances[0]
            runner_up = distances[1][0]
            if (nearest <= .075 and runner_up > 0
                    and nearest <= runner_up * .64
                    and n >= total * .30):
                winner = zone_uid
    if tiny:
        touched.update(uid for uid, n in counts.items() if n)
        if winner:
            touched.add(winner)
        return None, touched, anchor
    return winner, touched, anchor


@dataclass
class TrackHistory:
    samples: deque = field(default_factory=deque)
    last_seen: float = -1.0
    size_samples: deque = field(default_factory=lambda: deque(maxlen=20))

    def update(self, clock, position, size_scale=1.0):
        if self.last_seen >= 0 and clock - self.last_seen > MAX_GAP_SECONDS:
            self.samples.clear()
            self.size_samples.clear()
        self.size_samples.append(size_scale)
        self.last_seen = clock
        self.samples.append((clock, position))
        while self.samples and clock - self.samples[0][0] > max(TRACK_HISTORY_SECONDS, STOP_SECONDS + MAX_GAP_SECONDS):
            self.samples.popleft()

    def motion_scale(self):
        # Median apparent size stabilizes thresholds when a car turns.
        values = sorted(self.size_samples)
        return values[len(values)//2] if values else 1.

    def is_stopped(self, clock):
        if len(self.samples) < 3:
            return False
        last = self.samples[-1][1]
        oldest = next(((t, p) for t, p in reversed(self.samples)
                       if clock - t >= STOP_SECONDS), None)
        if oldest is None:
            return False
        recent = [(t, p) for t, p in self.samples if clock - t <= STOP_SECONDS + .35]
        xs = sorted(p[0] for _, p in recent)
        ys = sorted(p[1] for _, p in recent)
        center = xs[len(xs)//2], ys[len(ys)//2]
        scale = self.motion_scale()
        return (hypot(last[0]-oldest[1][0], last[1]-oldest[1][1]) <= .016 * scale
                and sum(hypot(p[0]-center[0], p[1]-center[1]) <= .017 * scale
                        for _, p in recent) >= .85 * len(recent))

    def is_moving(self, clock):
        # Very slow reversing/parking is often <2% of the frame per 2s.
        # Inspect both short motion (rapid exit) and 5s cumulative drift.
        for window, minimum in ((2.6, .018), (5.2, .025)):
            samples = [(t, p) for t, p in self.samples if clock - t <= window]
            if len(samples) < 2 or samples[-1][0] - samples[0][0] < .4:
                continue
            first, last = samples[0][1], samples[-1][1]
            if hypot(last[0]-first[0], last[1]-first[1]) >= minimum * self.motion_scale():
                return True
        return False


@dataclass
class StallProgress:
    phase: str = "available"
    track_id: int | None = None
    overlap_started: float | None = None
    last_inside: float | None = None
    missing_started: float | None = None
    outside_started: float | None = None
    movement_observed: bool = False
    strong_since: float | None = None
    strong_last: float | None = None
    last_change: float = 0.0
    # Only for the optional recorded-video fusion mode:
    # keep a tentative UNKNOWN for one second AFTER uncertainty fades,
    # rather than showing AVAILABLE in a narrow gap between detections.
    last_uncertain_seen: float | None = None

    def set_phase(self, phase, now):
        if self.phase == phase:
            return
        self.phase = phase
        self.last_change = now


class RecordedParkingStateMachine:
    """Video-only state machine. Output statuses fit existing guide API."""

    def __init__(self, space_uids, geometry_mode="legacy", initially_confirmed_empty_uids=None, verify_entry=False):
        if geometry_mode not in ("legacy", "fusion", "sensor"):
            raise ValueError("geometry_mode must be legacy, fusion or sensor")
        self.geometry_mode = geometry_mode
        self.verify_entry = verify_entry
        if geometry_mode == "fusion":
            from parking_geometry_fusion import ParkingGeometryFusion
            self.geometry_fusion = ParkingGeometryFusion()
        else:
            self.geometry_fusion = None
        # None は従来自宅デモと同じ初期空き。明示的な集合なら、
        # 未確認の区画を勝手に空きにせずunknownから始める（日光）。
        known = None if initially_confirmed_empty_uids is None else set(initially_confirmed_empty_uids)
        if known is not None and not known.issubset(set(space_uids)):
            raise ValueError("初期空き確認の区画IDが録画対象にありません")
        self.stalls = {uid: StallProgress(phase=(
            "available" if known is None or uid in known else "unknown"))
            for uid in space_uids}
        self.tracks = {}
        self.last_clock = -1.
        self.events = []
        self.replacements = {}

    def clear_verified_departure(self,uid,now):
        # Recheck the surface every frame. Do not latch AVAILABLE in the tracker.
        self.stalls[uid] = StallProgress(phase="unknown",last_change=now)
        self.replacements.pop(uid,None)

    def update(self, detections, zones, inside, now):
        now = float(now)
        if now < self.last_clock:
            raise ValueError("録画時刻が逆行しました。再生の最初からやり直してください")
        self.last_clock = now
        observations = {}
        tracked_all = {}
        ambiguous = set()

        if self.geometry_mode == "sensor":
            from vehicle_zone import sensor_matches
            detections = [d for d in detections if d.get("monitored") is not False]
            matches = sensor_matches(detections,zones,inside)
        for i,detection in enumerate(detections):
            if detection.get("monitored") is False:
                continue
            if self.geometry_mode == "sensor":
                uid, touched, anchor = matches[i]
            else:
                uid, touched, anchor = bottom_footprint_candidate(detection, zones, inside)
            if anchor is None:
                continue
            tid = detection.get("track_id")
            x1,y1,x2,y2 = map(float,detection["bbox"])
            if (tid is None or min(x2-x1,y2-y1)<3 or detection.get("night_verified") is False
                    or detection.get("confidence", 0) < .35):
                # Small/weak/untracked candidates must not confirm occupancy
                # or be mistaken for evidence of an empty stall.
                ambiguous.update(touched)
                if uid:
                    ambiguous.add(uid)
                continue
            tid = int(tid)
            if self.geometry_fusion is not None:
                uid, touched, basis = self.geometry_fusion.resolve(
                    detection, uid, touched, now)
                detection["demo_geometry_basis"] = basis
            history = self.tracks.setdefault(tid, TrackHistory())
            width,height = detection["image_size"]
            size_scale = max(.18, min(1., max((x2-x1)/width,(y2-y1)/height)/.09))
            history.update(now, anchor, size_scale)
            tracked_all[tid] = {"zone": uid, "anchor": anchor,
                                "moving": history.is_moving(now),
                                "stopped": history.is_stopped(now),
                                "touched": touched,
                                "confidence": detection["confidence"]}
            if uid is not None:
                if self.geometry_mode == "sensor":
                    ambiguous.update(touched - {uid})
                old = observations.get(uid)
                if old is None or old["confidence"] < detection["confidence"]:
                    observations[uid] = {**tracked_all[tid], "tid": tid}
            else:
                ambiguous.update(touched)
            detection["demo_zone"] = uid
            detection["demo_moving"] = tracked_all[tid]["moving"]
            detection["demo_stopped"] = tracked_all[tid]["stopped"]

        # Prevent unbounded track accumulation over multi-hour videos.
        if self.geometry_fusion is not None:
            self.geometry_fusion.forget_stale(now)
        for tid in list(self.tracks):
            if now - self.tracks[tid].last_seen > 20:
                del self.tracks[tid]

        for uid, stall in self.stalls.items():
            observation = observations.get(uid)
            if stall.phase in ("available", "unknown"):
                if observation is not None:
                    tid = observation["tid"]
                    reset_overlap = (stall.track_id != tid or stall.last_inside is None
                                     or now - stall.last_inside > MAX_GAP_SECONDS)
                    if reset_overlap:
                        stall.overlap_started = now
                        stall.strong_since = stall.strong_last = None
                        stall.movement_observed = False
                    stall.track_id = tid
                    stall.last_inside = now
                    stall.missing_started = None
                    stall.movement_observed |= observation["moving"]
                    if self.verify_entry:
                        # Repeated marginal tracker boxes alone must not create
                        # permanent occupancy. The crop review runs independently.
                        if observation["confidence"] >= .48:
                            if stall.strong_last is None or now-stall.strong_last > 3:
                                stall.strong_since = now
                            stall.strong_last = now
                        if (stall.strong_last is None or now-stall.strong_last > 3
                                or stall.strong_last-stall.strong_since < .5):
                            continue
                    if observation["stopped"] and now - stall.overlap_started >= ENTRY_SECONDS:
                        stall.set_phase("stopped", now)
                    elif (now - stall.overlap_started >= ENTRY_SECONDS
                          and stall.movement_observed):
                        # A moving vehicle spent at least five observed seconds
                        # with its underside above this parking polygon.
                        stall.set_phase("parking_in", now)
                else:
                    if stall.last_inside is not None and now - stall.last_inside > MAX_GAP_SECONDS:
                        stall.track_id = None
                        stall.overlap_started = None
                        stall.last_inside = None
                        stall.movement_observed = False
            elif stall.phase in ("parking_in", "stopped"):
                own = tracked_all.get(stall.track_id)
                # A lost ID alone is not a departure. Rebind only after the
                # replacement has independently stopped in this very stall.
                replacement = (self.geometry_mode == "sensor" and stall.phase=="stopped"
                               and own is None and observation and observation["stopped"]
                               and not observation["moving"] and observation["confidence"]>=.5
                               and not any(other.track_id==observation["tid"]
                                           for other in self.stalls.values() if other is not stall))
                if replacement:
                    new_id = observation["tid"]
                    previous = self.replacements.get(uid)
                    if not previous or previous[0]!=new_id or now-previous[2]>1.0:
                        self.replacements[uid] = (new_id,now,now)
                    elif now-previous[1]>=2:
                        stall.track_id = new_id
                        own = tracked_all[new_id]
                        self.replacements.pop(uid,None)
                    else:
                        self.replacements[uid] = (new_id,previous[1],now)
                else:
                    self.replacements.pop(uid,None)
                if own and own["zone"] == uid:
                    stall.last_inside = now
                    stall.outside_started = None
                    if stall.phase == "parking_in" and own["stopped"]:
                        stall.set_phase("stopped", now)
                elif (own and own["zone"] != uid and own["moving"]
                      and uid not in own["touched"]):
                    if stall.outside_started is None:
                        stall.outside_started = now
                    if stall.phase == "stopped":
                        # The user's exit definition is a stationary car
                        # *starting to move* with its lower edge no longer
                        # inside the stall. Register EXITING immediately
                        # after positive tracked motion out. A momentary
                        # bbox wobble returning inside will be rolled back
                        # below; no 0.5s blind delay until the ID vanishes.
                        stall.set_phase("exiting", now)
                    elif now - stall.outside_started >= LEAVE_SECONDS:
                        # Aborted parking manoeuvre (never stopped).
                        # Only a previously stopped car enters EXITING.
                        stall.set_phase("available", now)
                        stall.track_id = None
                        stall.overlap_started = None
                        stall.last_inside = None
                        stall.movement_observed = False
                else:
                    # Lost detections are not evidence that a car departed.
                    stall.outside_started = None
            else:  # exiting: only reached after observed tracked movement out.
                own = tracked_all.get(stall.track_id)
                if own and own["zone"] == uid:
                    # A temporary geometry wobble: the tracked car is back.
                    stall.outside_started = None
                    stall.set_phase("stopped", now)
                elif observation is not None:
                    # Another car is in the stall; clearing it would be unsafe.
                    stall.outside_started = None
                    stall.set_phase("stopped", now)
                elif stall.outside_started is not None and (
                        (own and own["moving"]) or own is None):
                    # A proven departure can complete even after the car
                    # passes beyond the configured camera monitoring region.
                    # Mere disappearance from STOPPED never reaches here.
                    if now - stall.outside_started >= LEAVE_SECONDS:
                        stall.set_phase("available", now)
                        stall.track_id = None
                        stall.overlap_started = None
                        stall.last_inside = None
                        stall.movement_observed = False
                # Without prior movement *out*, a lost track alone is never free.

        if self.verify_entry:
            # A track can settle into the next bay without a measured exit
            # (e.g. a bouncing sensor assignment). Never retain two owners.
            for uid,stall in list(self.stalls.items()):
                if stall.phase not in ("stopped","parking_in","exiting"):
                    continue
                current = tracked_all.get(stall.track_id)
                target = current.get("zone") if current else None
                if (target and target!=uid and current["stopped"] and not current["moving"]
                        and self.stalls[target].phase=="stopped"
                        and self.stalls[target].track_id==stall.track_id):
                    self.stalls[uid] = StallProgress(phase="unknown",last_change=now)
                    self.replacements.pop(uid,None)

        # a transition-free available stall remains AVAILABLE. A physically
        # visible but unconfirmed car is reported UNKNOWN until 5s.
        phases = {}
        for uid, stall in self.stalls.items():
            # Uncertainty must appear IMMEDIATELY: never show an unverified
            # possibly occupied stall as available just to avoid UI flicker.
            fresh_uncertainty = (
                stall.last_inside is not None or uid in ambiguous
            )
            if stall.phase == "available" and self.geometry_fusion is not None:
                if fresh_uncertainty:
                    stall.last_uncertain_seen = now
                elif (stall.last_uncertain_seen is not None and
                      now - stall.last_uncertain_seen <= 1.0):
                    # The actual supplied footage switched space_004:
                    # UNKNOWN->AVAILABLE->UNKNOWN within 0.7 seconds.
                    # Delay only UNKNOWN->AVAILABLE, never the reverse.
                    fresh_uncertainty = True
                else:
                    stall.last_uncertain_seen = None
            elif stall.phase != "available":
                stall.last_uncertain_seen = None
            phases[uid] = (
                "unknown" if stall.phase == "available" and fresh_uncertainty
                else stall.phase
            )
        statuses = {uid: STATUS_FOR_PHASE[phase] for uid, phase in phases.items()}
        return statuses, phases
