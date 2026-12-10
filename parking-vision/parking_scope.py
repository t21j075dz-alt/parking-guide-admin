"""Strict ground-contact region for parking counts; never expand between stalls."""
from math import isfinite
from stable_ids import FOUR_WHEEL
from zone_geometry import normalize_corners

def contains(point, polygon):
    if not point or len(point)!=2 or len(polygon)<3: return False
    x,y=point
    hit=False
    for (a,b),(c,d) in zip(polygon,polygon[1:]+polygon[:1]):
        cross=(x-a)*(d-b)-(y-b)*(c-a)
        if abs(cross)<=1e-9 and min(a,c)-1e-9<=x<=max(a,c)+1e-9 and min(b,d)-1e-9<=y<=max(b,d)+1e-9:return True
        if (b>y)!=(d>y) and x < (c-a)*(y-b)/(d-b)+a:hit=not hit
    return hit

def validate_scope(polygon,zones):
    if not polygon:return []
    if not isinstance(polygon,list) or len(polygon)!=4 or any(not isinstance(p,list) or len(p)!=2 or any(type(n) not in (int,float) or not isfinite(n) or not 0<=n<=1 for n in p) for p in polygon):
        raise ValueError("駐車場の監視範囲は4点で登録してください")
    polygon=normalize_corners(polygon)
    for uid,zone in zones.items():
        if not all(contains(p,polygon) for p in zone):
            raise ValueError(f"監視範囲に区画 {uid} が収まっていません。範囲・区画を再確認してください")
    return polygon

def in_scope(detection,zones,polygon=None):
    point=detection.get("point")
    if polygon:return contains(point,polygon)
    return any(contains(point,zone) for zone in zones.values())

def counted_vehicle(d):
    return (d.get("in_count_area",d.get("monitored",True)) and d.get("name") in FOUR_WHEEL
            and d.get("track_id") is not None and d.get("night_verified",True)
            and not d.get("static_image") and d.get("confidence",0)>=.35)

def quality_image_size(config):
    quality=config.get("detection_quality","high")
    if quality not in ("standard","high","maximum"):raise ValueError("検出精度設定が不正です")
    return max(int(config.get("image_size",960)),{"standard":960,"high":1280,"maximum":1536}[quality])
