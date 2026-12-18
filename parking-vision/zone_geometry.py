# -*- coding: utf-8 -*-
"""Validate fixed-camera parking polygons and repair click-order crossings."""
from __future__ import annotations

from math import atan2


def signed_area(points):
    return .5 * sum(a[0] * b[1] - b[0] * a[1]
                    for a, b in zip(points, points[1:] + points[:1]))


def normalize_corners(points):
    """Sort four arbitrary corner clicks around their centroid.

    Reject repeated, degenerate and non-convex quadrilaterals. A valid
    distant stall is not invalid merely because its screen area is small.
    """
    if len(points) != 4:
        raise ValueError("四隅の4点を登録してください")
    coordinates = [[float(x), float(y)] for x, y in points]
    if any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in coordinates):
        raise ValueError("座標は0～1の範囲にしてください")
    coordinates = [[round(x,8),round(y,8)] for x,y in coordinates]
    if len({tuple(p) for p in coordinates}) != 4:
        raise ValueError("同じ位置を複数回クリックしています")
    cx = sum(p[0] for p in coordinates) / 4
    cy = sum(p[1] for p in coordinates) / 4
    ordered = sorted(coordinates, key=lambda p: atan2(p[1] - cy, p[0] - cx))
    # Use the local footprint scale, not a screen-wide minimum area.
    # This also avoids rejecting perspective-narrowed stalls at the horizon.
    width = max(p[0] for p in ordered) - min(p[0] for p in ordered)
    height = max(p[1] for p in ordered) - min(p[1] for p in ordered)
    area = abs(signed_area(ordered))
    if width <= 0 or height <= 0 or area < max(1e-12, width * height * .0001):
        raise ValueError("駐車枠の四隅がほぼ一直線、または面積がありません")
    signs = []
    for i in range(4):
        a, b, c = (ordered[i], ordered[(i+1)%4], ordered[(i+2)%4])
        cross = ((b[0]-a[0]) * (c[1]-b[1]) -
                 (b[1]-a[1]) * (c[0]-b[0]))
        if abs(cross) < max(1e-13, area * .0001):
            raise ValueError("四隅の形が崩れています。離れた4点で登録してください")
        signs.append(cross > 0)
    if len(set(signs)) != 1:
        raise ValueError("四隅が凸四角形になりません。区画線に沿って登録してください")
    return ordered


def _inside(point, polygon):
    x, y = point
    hit = False
    for i, (a, b) in enumerate(polygon):
        c, d = polygon[(i+1)%len(polygon)]
        if (b > y) != (d > y) and x < (c - a) * (y - b) / (d - b) + a:
            hit = not hit
    return hit


def small_zone_ids(zones):
    """Identify distant zones for enhanced inference, not rejection."""
    return [uid for uid, poly in zones.items() if
            abs(signed_area(poly)) < .00035
            or max(p[0] for p in poly)-min(p[0] for p in poly) < .015
            or max(p[1] for p in poly)-min(p[1] for p in poly) < .012]


def detail_inference_plan(width, height, zones, detection_area, image_size, mode="auto"):
    """One fixed ROI and inference size per frame shape; no tiled duplicate IDs.

    Crop only the already-masked explicit detection area, with context margin.
    Results must be mapped back to the original pixels before classification.
    """
    image_size = int(image_size)
    full = (0, 0, width, height)
    if mode not in ("auto", "off"):
        raise ValueError("small_object_mode は auto / off のいずれかです")
    if mode == "off" or not small_zone_ids(zones):
        return full, image_size
    if detection_area:
        from math import floor, ceil
        x = [p[0] for p in detection_area]
        y = [p[1] for p in detection_area]
        # Keep enough context around the mask, without admitting road pixels.
        crop = (max(0, floor((min(x)-.025)*width)),
                max(0, floor((min(y)-.025)*height)),
                min(width, ceil((max(x)+.025)*width)),
                min(height, ceil((max(y)+.025)*height)))
    else:
        crop = full
    if crop[2]-crop[0] < 2 or crop[3]-crop[1] < 2:
        crop = full  # Never create an invalid tensor from a tiny ROI.
    return crop, max(image_size, 1536)


def audit_zones(zones):
    """Print-only warnings; never mark a stall free from its shape alone."""
    warnings = []
    for uid, polygon in zones.items():
        area = abs(signed_area(polygon))
        if area > .35:
            warnings.append(f"{uid}: 枠が画面に対して大きすぎる可能性があります")
    # Sample overlap area, ignoring mere shared edges and rounding noise.
    overlaps = {}
    for yi in range(1, 60):
        for xi in range(1, 80):
            point = (xi/80, yi/60)
            matched = [uid for uid, poly in zones.items() if _inside(point, poly)]
            if len(matched) > 1:
                for i, a in enumerate(matched):
                    for b in matched[i+1:]:
                        key = tuple(sorted((a, b)))
                        overlaps[key] = overlaps.get(key, 0) + 1
    for (a, b), count in overlaps.items():
        if count >= 4:
            warnings.append(f"{a} と {b}: 駐車枠の登録範囲が重なっています（サンプル点{count}件）")
    return warnings
