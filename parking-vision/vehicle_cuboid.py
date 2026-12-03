"""Experimental vehicle cuboids. Never authoritative parking evidence.

Projection P maps metric ground coordinates (X,Y,Z,1) to normalized image
coordinates. Without P the overlay is an explicitly uncalibrated illustration.
No frames, plates, or geometry are sent to the cloud.
"""
import csv
import math
from pathlib import Path

import cv2
import numpy as np


def bounds(points):
    lo, hi = points.min(axis=0), points.max(axis=0)
    return np.r_[lo, hi]


def area(box):
    return max(0., box[2]-box[0])*max(0., box[3]-box[1])


def overlap(a, b):
    return area([max(a[0], b[0]), max(a[1], b[1]),
                 min(a[2], b[2]), min(a[3], b[3])])


def project(p, xyz):
    homogeneous = np.concatenate((xyz, np.ones((*xyz.shape[:-1], 1))), axis=-1)
    image = homogeneous @ p.T
    with np.errstate(divide="ignore", invalid="ignore"):
        xy = image[..., :2]/image[..., 2:3]
    return xy, np.all(image[..., 2] > 1e-8, axis=-1)


def world_corners(center, yaw, dimensions):
    length, width, height = dimensions
    corners = np.array([[-length/2, -width/2], [length/2, -width/2],
                        [length/2, width/2], [-length/2, width/2]])
    c, s = np.cos(yaw), np.sin(yaw)
    x = corners[:, 0]*c[..., None] - corners[:, 1]*s[..., None]
    y = corners[:, 0]*s[..., None] + corners[:, 1]*c[..., None]
    xy = np.stack((x, y), axis=-1)+center[..., None, :]
    base = np.concatenate((xy, np.zeros((*xy.shape[:-1], 1))), axis=-1)
    top = base.copy()
    top[..., 2] = height
    return np.concatenate((base, top), axis=-2)


def fit_calibrated(p, box, dimensions, prior_yaw=None, contour=None):
    # Backproject a visible lower-center cue, then search nearby ground
    # centers and headings. Box agreement is not proof of physical pose.
    h = p[:, [0, 1, 3]]
    ray = np.linalg.solve(h, [(box[0]+box[2])/2, box[3], 1.])
    if abs(ray[2]) < 1e-8:
        return None
    anchor = ray[:2]/ray[2]
    if not np.isfinite(anchor).all():
        return None
    scale = max(dimensions[:2])
    delta = np.linspace(-.8, .8, 9)*scale
    xx, yy, aa = np.meshgrid(delta, delta, np.arange(0., np.pi, np.pi/12),
                            indexing="ij")
    center = anchor + np.stack((xx.ravel(), yy.ravel()), axis=-1)
    yaw = aa.ravel()
    size = np.maximum(box[2:]-box[:2], 1e-5)
    hull = None
    if contour is not None and len(contour) >= 3:
        hull = cv2.convexHull(np.asarray(contour, dtype=np.float32))
        if cv2.contourArea(hull) < 1e-9:
            hull = None
    def search(center, yaw):
        pts, valid = project(p, world_corners(center, yaw, dimensions))
        with np.errstate(invalid="ignore"):
            edges = np.concatenate((pts.min(axis=1), pts.max(axis=1)), axis=1)
            loss = np.mean(((edges-box)/np.tile(size, 2))**2, axis=1)
        if prior_yaw is not None:
            loss += .015*np.sin(yaw-prior_yaw)**2
        loss[~valid | ~np.isfinite(loss)] = np.inf
        # Compare visible silhouette with a few best projected hulls.
        # Occlusion is handled before fitting, not by shrinking the vehicle.
        order = np.argsort(loss)[:12]
        best = None
        for i in order:
            if not np.isfinite(loss[i]):
                continue
            score = float(loss[i])
            if hull is not None:
                projected = cv2.convexHull(pts[i].astype(np.float32))
                inter, _ = cv2.intersectConvexConvex(hull, projected)
                union = cv2.contourArea(hull)+cv2.contourArea(projected)-inter
                score += .08*(1.-max(0., inter)/max(union, 1e-9))
            if best is None or score < best[0]:
                best = (score, center[i], float(yaw[i]), pts[i], float(loss[i]))
        return best
    best = search(center, yaw)
    if best is None:
        return None
    for step in (.10, .035):
        d = np.arange(-2, 3)*scale*step
        x, y, a = np.meshgrid(d, d, np.arange(-2, 3)*np.pi*step/2,
                             indexing="ij")
        fine = search(best[1]+np.stack((x.ravel(), y.ravel()), axis=-1),
                      best[2]+a.ravel())
        if fine is not None and fine[0] < best[0]:
            best = fine
    if best[4] > .035:  # experimental reprojection gate
        return None
    return best[3], best[2] % np.pi


def illustrative_box(box, contour, frame_shape):
    # Pixel-space approximation: an image rectangle does NOT establish
    # ground contact. The bottom and top are constructed only for display.
    h, w = frame_shape[:2]
    x1, y1, x2, y2 = box*np.array([w, h, w, h])
    bw, bh = x2-x1, y2-y1
    yaw = 0.
    if contour is not None and len(contour) >= 3:
        pts = np.asarray(contour)*[w, h]
        (_, _), (a,b), deg = cv2.minAreaRect(pts.astype(np.float32))
        if max(a,b) > 1.2*min(a,b):
            yaw = math.radians(deg+(90 if b > a else 0)) % math.pi
    # Limit the illustrative depth to the lower portion of the visible box.
    # Heading from silhouette is not a world-space yaw.
    slant = float(np.clip(math.cos(yaw)*.16*bw, -.16*bw, .16*bw))
    depth = .25*bh
    base = np.array([[x1+max(0., slant), y2-depth],
                     [x2+min(0., slant), y2-depth],
                     [x2-max(0., slant), y2],
                     [x1-min(0., slant), y2]])
    top = base - [0., .75*bh]
    return np.vstack((base, top))/[w,h], yaw


def footprint_candidate(points, zones):
    footprint = cv2.convexHull(np.asarray(points[:4], dtype=np.float32))
    a = cv2.contourArea(footprint)
    if a <= 1e-9:
        return None, 0.
    scores = []
    for uid, polygon in zones.items():
        z = np.asarray(polygon, dtype=np.float32)
        if len(z) < 3 or not cv2.isContourConvex(z):
            continue
        inter, _ = cv2.intersectConvexConvex(footprint, z)
        scores.append((min(1., max(0., inter/a)), uid))
    scores.sort(reverse=True)
    if not scores:
        return None, 0.
    score, uid = scores[0]
    runner = scores[1][0] if len(scores)>1 else 0.
    return (uid if score >= .55 and score-runner >= .15 else None), score


class VehicleCuboids:
    def __init__(self, config=None):
        config = config or {}
        self.p = None
        if config.get("cuboid_projection_matrix") is not None:
            p = np.asarray(config["cuboid_projection_matrix"], dtype=float)
            if (p.shape != (3,4) or not np.isfinite(p).all()
                    or np.linalg.matrix_rank(p[:, [0,1,3]]) != 3):
                raise ValueError("Invalid cuboid_projection_matrix")
            self.p = p
        self.states = {}
        self.max_hold = .8
        self.last_time = None

    def update(self, detections, now, frame_shape, zones):
        now = float(now)
        if self.last_time is not None and now < self.last_time:
            self.states.clear()
        self.last_time = now
        h,w = frame_shape[:2]
        norm = np.array([w,h,w,h], dtype=float)
        candidates = []
        for d in detections:
            if d.get("track_id") is None or d.get("name") not in {
                    "car", "van", "truck", "bus", "vehicle"}:
                continue
            b = np.asarray(d.get("bbox"), dtype=float)
            if b.shape != (4,) or not np.isfinite(b).all() or area(b) <= 0:
                continue
            candidates.append((d, b/norm))
        active = set()
        output = []
        for d,b in candidates:
            ident = int(d["track_id"])
            if ident in active:
                continue
            active.add(ident)
            prev = self.states.get(ident)
            if prev is not None and (now-prev["last"] > self.max_hold or
                    np.linalg.norm((b[:2]+b[2:]-prev["box"][:2]-prev["box"][2:])/2) > .15):
                self.states.pop(ident, None)
                prev = None
            mask = d.get("segmentation_contour")
            contour = (np.asarray(mask, dtype=float)/[w,h]
                       if mask is not None and len(mask)>=3 else None)
            if contour is not None and not np.isfinite(contour).all():
                contour = None
            crowded = any(other is not d and overlap(b, ob) >
                          .12*min(area(b),area(ob)) for other,ob in candidates)
            cropped = min(b[0],b[1],1-b[2],1-b[3]) < .003
            shrink = prev is not None and area(b) < .70*area(prev["box"])
            weak = float(d.get("confidence") or 0.) < .35
            # Never learn a new size/heading while visibly overlapping,
            # cropped, weak, or substantially smaller than the last good box.
            if crowded or cropped or shrink or weak:
                if prev is not None:
                    output.append(self._held(ident, prev, now))
                continue
            dimensions = {"truck": (7.,2.4,2.8), "bus": (10.,2.5,3.2),
                          "van": (4.8,1.85,1.95)}.get(d["name"], (4.5,1.8,1.55))
            if self.p is None:
                points,yaw = illustrative_box(b, contour, frame_shape)
                kind = "illustrative"
            else:
                fit = fit_calibrated(self.p, b, dimensions,
                                     prev["yaw"] if prev else None, contour)
                if fit is None:
                    if prev is not None:
                        output.append(self._held(ident, prev, now))
                    continue
                points,yaw = fit
                kind = "calibrated-estimate"
            # Preserve corresponding corners under a 180-degree heading flip.
            if prev is not None:
                flipped = points[[2,3,0,1,6,7,4,5]]
                if np.linalg.norm(flipped-prev["points"]) < np.linalg.norm(points-prev["points"]):
                    points = flipped
            center = (b[:2]+b[2:])/2
            dt = now-prev["last"] if prev else 0.
            velocity = ((center-prev["center"])/dt if prev and dt > .001
                        else np.zeros(2))
            velocity = np.clip(velocity, -.15, .15)
            state = dict(points=points, yaw=yaw, box=b, center=center,
                         velocity=velocity, last=now, kind=kind)
            self.states[ident] = state
            uid, score = footprint_candidate(points, zones) if self.p is not None else (None,0.)
            output.append(dict(track_id=ident, points=points, yaw=yaw,
                               kind=kind, zone=uid, overlap=score, age=0.))
        for ident, prev in list(self.states.items()):
            if now-prev["last"] > self.max_hold:
                del self.states[ident]
            elif ident not in active:
                output.append(self._held(ident, prev, now))
        return output

    def _held(self, ident, previous, now):
        age = max(0., now-previous["last"])
        points = previous["points"] + previous["velocity"]*age
        return dict(track_id=ident, points=points, yaw=previous["yaw"],
                    kind="held-"+previous["kind"], zone=None, overlap=0., age=age)


def draw_cuboids(frame, items, *, labels=True):
    canvas = frame.copy()
    h,w = canvas.shape[:2]
    for item in items:
        pts = np.rint(np.clip(item["points"], -2, 3)*[w,h]).astype(np.int32)
        held = item["kind"].startswith("held")
        color = (0,180,255) if held else (255,220,30)
        for i,j in [(i,(i+1)%4) for i in range(4)]+[(i+4,(i+1)%4+4) for i in range(4)]+[(i,i+4) for i in range(4)]:
            if held:
                for t in np.arange(0.,1.,.2):
                    a = pts[i]+(pts[j]-pts[i])*t
                    b = pts[i]+(pts[j]-pts[i])*min(1.,t+.10)
                    cv2.line(canvas,tuple(a.astype(int)),tuple(b.astype(int)),color,2,cv2.LINE_AA)
            else:
                cv2.line(canvas,tuple(pts[i]),tuple(pts[j]),color,2,cv2.LINE_AA)
        if not labels:
            continue
        x,y = pts[4]
        cv2.putText(canvas, f"3D ID{item['track_id']} {item['kind']}",
                    (max(0,int(x)),max(15,int(y)-6)),cv2.FONT_HERSHEY_SIMPLEX,
                    .45,color,1,cv2.LINE_AA)
    return canvas


class CuboidRecorder:
    def __init__(self, folder):
        self.stream = open(Path(folder)/"vehicle_cuboid_diagnostics.csv","w",
                           encoding="utf-8-sig",newline="")
        self.writer = csv.writer(self.stream)
        self.writer.writerow(["cycle","seconds","track_id","kind","yaw_deg",
                              "candidate_zone","footprint_fraction","hold_seconds",
                              *[f"{axis}{i}" for i in range(8) for axis in ("x","y")]])
    def write(self, items, seconds, cycle):
        for item in items:
            self.writer.writerow([cycle,round(seconds,3),item["track_id"],item["kind"],
                                  round(math.degrees(item["yaw"]),2),item["zone"] or "",
                                  round(item["overlap"],4),round(item["age"],3),
                                  *np.round(item["points"].ravel(),6)])
    def close(self):
        self.stream.close()
