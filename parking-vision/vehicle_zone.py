# -*- coding: utf-8 -*-
"""Fixed-camera approximate parking-zone mapping.

A reliable pair of image-derived tyre contacts is preferred. When tyre
detection fails, count sample points in the vehicle's lower silhouette
instead of pretending the bottom of the YOLO box is a tyre position.
This module estimates a candidate *zone*, not that the vehicle is parked.
A separate stable-track stationary check is mandatory for OCCUPIED.
"""
from __future__ import annotations
from functools import lru_cache


def _unique_zone(point, zones, inside):
    matched = [uid for uid, poly in zones.items() if inside(point, poly)]
    return matched[0] if len(matched) == 1 else None


def sensor_polygon(polygon):
    """Central 40% of each calibrated stall, in image coordinates."""
    cx = sum(p[0] for p in polygon) / len(polygon)
    cy = sum(p[1] for p in polygon) / len(polygon)
    return [(cx + (x-cx)*.4, cy + (y-cy)*.4) for x,y in polygon]


@lru_cache(maxsize=2048)
def _sensor_grid(polygon, inside):
    sensor = sensor_polygon(polygon)
    xs,ys = zip(*sensor)
    left,right,top,bottom = min(xs),max(xs),min(ys),max(ys)
    samples = ((left+(right-left)*(i+.5)/7, top+(bottom-top)*(j+.5)/7)
               for i in range(7) for j in range(7))
    return (left,right,top,bottom,sum(xs)/len(xs),sum(ys)/len(ys),
            tuple(point for point in samples if inside(point,sensor)))


def _sensor_options(detection, zones, inside):
    """Approximate virtual sensor coverage by a detected vehicle rectangle.

    A small sensor under a larger car may be fully covered even when the car
    is not contained within the stall. Ambiguous adjacent stalls stay unknown.
    """
    box, size = detection.get("bbox"), detection.get("image_size")
    if box is None or len(box) != 4 or not size or min(size) <= 0:
        return {}, set(), None
    w,h = size
    x1,y1,x2,y2 = map(float, box)
    if x2 <= x1 or y2 <= y1:
        return {}, set(), None
    anchor = ((x1+x2)/(2*w), (y1+.96*(y2-y1))/h)
    covered, touched = {}, set()
    for uid, polygon in zones.items():
        left,right,top,bottom,cx,cy,points = _sensor_grid(tuple(map(tuple,polygon)),inside)
        if x2/w <= left or x1/w >= right or y2/h <= top or y1/h >= bottom:
            continue
        if not points:
            continue
        fraction = sum(x1/w <= x <= x2/w and y1/h <= y <= y2/h
                       for x,y in points) / len(points)
        if fraction > 0:
            touched.add(uid)
        if fraction >= .60 and min(x2-x1,y2-y1) >= 3:
            # センサーの中心を車体枠内の相対座標に変換。遠近でサイズが違っても比較可能。
            u = (cx*w-x1)/(x2-x1)
            v = (cy*h-y1)/(y2-y1)
            covered[uid] = fraction - abs(u-.50) - .85*abs(v-.68)
    # In shallow, stacked bays a roof often covers the complete sensor
    # behind it. Require an exclusive lower band before breaking that tie.
    if detection.get("stacked_row") and len(touched)>1:
        band = lower_band(detection, touched, zones, inside)
        if band and band in covered and covered[band]>=.32:
            covered = {band:max(.52,covered[band])}
        elif band and band not in covered:
            covered = {}
    return covered, touched, anchor


def lower_band(detection, touched, zones, inside):
    """Identify a single road contact in foreshortened rows, never by label order."""
    w,h = detection["image_size"]
    x,y,r,b = detection["bbox"]
    if min(r-x,b-y)<8:
        return None
    points = [((x+u*(r-x))/w,(y+v*(b-y))/h)
              for v in (.84,.93) for u in (.2,.35,.5,.65,.8)]
    votes = {uid:sum(inside(p,zones[uid]) for p in points) for uid in touched}
    ranked = sorted(votes,key=votes.get,reverse=True)
    if len(ranked)<2 or votes[ranked[0]]<8 or votes[ranked[1]]>1:
        return None
    key = ranked[0]
    xs,ys = zip(*zones[key])
    sw,sh = (max(xs)-min(xs))*w,(max(ys)-min(ys))*h
    if not (.35*sw <= r-x <= 1.55*sw and .75*sh <= b-y <= 3.6*sh):
        return None
    if not all(inside(points[i],zones[key]) for i in (2,7)):
        return None
    if any(uid!=key and min(p[1] for p in zones[uid]) < min(ys)
           and min(p[0] for p in zones[uid]) <= points[2][0] <= max(p[0] for p in zones[uid])
           for uid in touched):
        return key
    return None


def _clear_choice(scores):
    if not scores:
        return None
    best = max(scores, key=scores.get)
    if len(scores) == 1:
        return best
    runner = max(value for uid,value in scores.items() if uid != best)
    return best if scores[best] >= .44 and scores[best]-runner >= .16 else None


def sensor_candidate(detection, zones, inside):
    scores, touched, anchor = _sensor_options(detection,zones,inside)
    return _clear_choice(scores), touched, anchor


def _assignment(rows,keys):
    """Return an optimizer with an optional excluded edge and unmatched rows."""
    index = {uid:i for i,uid in enumerate(keys)}
    # Small local groups do not require additional packages.
    if len(keys)<=7 and len(rows)<=8:
        def solve(exclude=None):
            @lru_cache(None)
            def best(i,used):
                if i == len(rows):
                    return 0.,()
                answer = best(i+1,used)
                for uid,value in rows[i].items():
                    bit = 1 << index[uid]
                    if used & bit or (i,uid)==exclude:
                        continue
                    score,pairs = best(i+1,used|bit)
                    if score+value > answer[0]:
                        answer = score+value,((i,uid),)+pairs
                return answer
            result = best(0,0)
            best.cache_clear()
            return result
        return solve
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    weight = np.zeros((len(rows),len(keys)+len(rows)))
    for i,row in enumerate(rows):
        for uid,value in row.items():
            weight[i,index[uid]] = value
    def solve(exclude=None):
        matrix = weight.copy()
        if exclude:
            i,uid = exclude
            matrix[i,index[uid]] = 0
        ii,jj = linear_sum_assignment(-matrix)
        return float(matrix[ii,jj].sum()),[(int(i),keys[j]) for i,j in zip(ii,jj) if matrix[i,j]>0]
    return solve


def _joint_choices(rows):
    """Keep only edges whose removal makes the best assignment materially worse."""
    solve = _assignment(rows,sorted({uid for row in rows for uid in row}))
    best,pairs = solve()
    return {i:uid for i,uid in pairs if best-solve((i,uid))[0] >= .16-1e-9}


def _separate_boxes(a,b):
    """Nearly coincident detections must not fill two adjacent spaces."""
    x,y,r,s = a
    u,v,m,n = b
    return (abs(x+r-u-m) >= .40*max(r-x,m-u) or abs(s-n) >= .20*max(s-y,n-v))


def _ground_scores(vehicle,row,zones,inside):
    """Break close multi-car ties only with a unique lower-body majority."""
    if len(row)<2:
        return row
    x,y,r,b = vehicle["bbox"]
    w,h = vehicle["image_size"]
    points = [((x+u*(r-x))/w,(y+v*(b-y))/h)
              for u in (.25,.5,.75) for v in (.72,.86,.95)]
    votes = {uid:sum(inside(p,zones[uid]) for p in points) for uid in row}
    first,second = sorted(votes.values(),reverse=True)[:2]
    if first<6 or second>2:
        return row
    return {uid:value+(.20 if votes[uid]==first else 0) for uid,value in row.items()}


def sensor_matches(vehicles, zones, inside, joint=None):
    """Resolve competing sensors together without filling unsupported spaces."""
    options = [_sensor_options(d,zones,inside) for d in vehicles]
    winners = [None]*len(options)
    requests = {}
    for i,(scores,_,_) in enumerate(options):
        uid = _clear_choice(scores)
        if uid is not None:
            requests.setdefault(uid,{})[i] = scores[uid]
    reliable = {i for i,v in enumerate(vehicles) if v.get("confidence",1) >= .35
                and v.get("night_verified") is not False}
    for uid,ranking in requests.items():
        i = _clear_choice({k:v for k,v in ranking.items() if k in reliable} or ranking)
        if i is not None:
            winners[i] = uid

    # Resolve only connected groups with multiple vehicles and alternative zones.
    # A single ambiguous vehicle never gains a stall by elimination alone.
    edges = {}
    by_zone = {}
    for i in sorted(reliable):
        scores = options[i][0]
        if not scores:
            continue
        peak = max(scores.values())
        row = {uid:v for uid,v in scores.items() if v>=.44 and peak-v<=.24}
        if not row:
            continue
        edges[i] = row
        for uid in row:
            by_zone.setdefault(uid,set()).add(i)
    remaining = set(edges)
    while remaining:
        todo = [remaining.pop()]
        group = []
        while todo:
            i = todo.pop()
            group.append(i)
            for uid in edges[i]:
                new = by_zone[uid] & remaining
                remaining.difference_update(new)
                todo.extend(new)
        if len(group)<2 or not any(len(edges[i])>1 for i in group):
            continue
        if any(not _separate_boxes(vehicles[i]["bbox"],vehicles[j]["bbox"])
               for k,i in enumerate(group) for j in group[:k]):
            continue
        try:
            chosen = _joint_choices([_ground_scores(vehicles[i],edges[i],zones,inside) for i in group])
        except ImportError:
            # Minimal offline tools without SciPy retain the conservative local result.
            continue
        claimed = set(chosen.values())
        for k,i in enumerate(group):
            uid = chosen.get(k)
            if joint is not None and uid and winners[i]!=uid:
                joint.add(uid)
            winners[i] = uid
        for i,uid in enumerate(winners):
            if i not in group and uid in claimed:
                winners[i] = None
    return [(winners[i], touched, anchor)
            for i,(_,touched,anchor) in enumerate(options)]


def locate_vehicle_zone(detection, zones, inside):
    """All camera modes use the bottom footprint, never wheel circles.

    Legacy image-circle wheel guesses incorrectly changed stall ownership
    when the car turned. Existing wheel_points are intentionally ignored.
    """
    from recorded_parking_states import bottom_footprint_candidate

    candidate, touched, _ = bottom_footprint_candidate(
        detection, zones, inside
    )
    basis = ("bottom-footprint" if candidate else
             "ambiguous-bottom" if touched else "no-bottom-contact")
    return candidate, touched, basis


def _point_to_segment_distance(point, a, b):
    """Normalized image distance from a contact point to a zone edge."""
    px, py = point
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    fraction = 0.0 if length_sq < 1e-12 else max(
        0., min(1., ((px - ax) * dx + (py - ay) * dy) / length_sq)
    )
    return ((px - (ax + fraction * dx)) ** 2 +
            (py - (ay + fraction * dy)) ** 2) ** .5


def nearest_monitored_spaces(detection, zones, inside, distance_limit=.055):
    """Potential stall interaction even before the wheels cross its border.

    A rectangular vehicle detection need not mean its wheels are there.
    This defines monitoring relevance, not a definite occupied state.
    """
    size = detection.get("image_size")
    box = detection.get("bbox")
    if not size or not box or len(box) != 4:
        return set()
    width, height = size
    if width <= 0 or height <= 0:
        return set()
    x1, _, x2, y2 = [float(v) for v in box]
    contact_points = [((x1 + (x2 - x1) * f) / width, y2 / height)
                      for f in (0.30, 0.50, 0.70)]
    nearby = set()
    for uid, polygon in zones.items():
        if any(inside(point, polygon) for point in contact_points):
            nearby.add(uid)
            continue
        if any(min(_point_to_segment_distance(point, a, b)
                   for a, b in zip(polygon, polygon[1:] + polygon[:1]))
               <= distance_limit for point in contact_points):
            nearby.add(uid)
    return nearby


def is_monitored_vehicle(vehicle, zones, inside, entry_zone=None,
                         exit_zone=None):
    """Keep the parking/entrance region; reject distant false car tracks.

    Historical/offline detections lacking an image bounding box pass through.
    """
    if "bbox" not in vehicle or "image_size" not in vehicle:
        return True
    if vehicle.get("zone_candidate") or vehicle.get("zone_touched"):
        return True
    if vehicle.get("zone_nearby"):
        return True
    # A real car needs several moving frames BEFORE its wheels enter the
    # stall. Include a modest approach corridor around the calibrated zones
    # for motion verification. This never confirms occupancy on its own.
    if nearest_monitored_spaces(vehicle, zones, inside, distance_limit=.13):
        vehicle["approach_only"] = True
        return True
    for region in (entry_zone or [], exit_zone or []):
        if len(region) >= 3 and inside(vehicle.get("point", (-1., -1.)), region):
            return True
    return False

def annotate_vehicle_zones(vehicles, zones, inside, frame_shape, sensor_mode=False):
    height, width = frame_shape[:2]
    for vehicle in vehicles:
        vehicle["image_size"] = (width, height)
    matches = sensor_matches(vehicles,zones,inside) if sensor_mode else []
    for i,vehicle in enumerate(vehicles):
        if sensor_mode:
            candidate, touched, _ = matches[i]
            basis = "sensor-overlap" if candidate else "ambiguous-sensor" if touched else "no-sensor-contact"
        else:
            candidate, touched, basis = locate_vehicle_zone(vehicle, zones, inside)
        vehicle["zone_candidate"] = candidate
        vehicle["zone_touched"] = sorted(touched)
        vehicle["zone_basis"] = basis
        vehicle["zone_nearby"] = sorted(nearest_monitored_spaces(
            vehicle, zones, inside))
    return vehicles
