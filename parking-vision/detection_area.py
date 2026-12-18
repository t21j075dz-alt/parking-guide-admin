"""Normalized fixed-camera detection area: explicit polygon, no guessing."""
from functools import lru_cache
from math import isfinite

EPS = 1e-9


def edges(poly):
    return zip(poly, poly[1:] + poly[:1])


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def on_segment(p, a, b):
    return abs(cross(a,b,p)) <= EPS and all(
        min(a[i],b[i])-EPS <= p[i] <= max(a[i],b[i])+EPS for i in (0,1))


def intersects(a,b,c,d):
    sides = cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
    if (sides[0] > EPS and sides[1] < -EPS or sides[0] < -EPS and sides[1] > EPS) and (
        sides[2] > EPS and sides[3] < -EPS or sides[2] < -EPS and sides[3] > EPS):
        return True
    return any((on_segment(c,a,b),on_segment(d,a,b),on_segment(a,c,d),on_segment(b,c,d)))


def contains(point, polygon):
    """Boundary is included. Empty polygon means the old full-frame mode."""
    if not polygon:
        return True
    if not isinstance(point,(tuple,list)) or len(point)!=2:
        return False
    x,y=point
    if not all(isinstance(v,(int,float)) and isfinite(v) for v in (x,y)):
        return False
    hit=False
    for a,b in edges(polygon):
        if on_segment(point,a,b):
            return True
        if (a[1]>y)!=(b[1]>y) and x < (b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]:
            hit=not hit
    return hit


def validate_area(points):
    """Clicks must follow boundary order, can describe concave areas."""
    if points is None or points == []:
        return []
    if not isinstance(points,(tuple,list)) or not 3 <= len(points) <= 64:
        raise ValueError("判定範囲は境界に沿った3〜64点を登録してください")
    if any(not isinstance(p,(tuple,list)) or len(p)!=2 or
           any(type(v) not in (float,int) or not isfinite(v) or not 0<=v<=1 for v in p) for p in points):
        raise ValueError("判定範囲の座標が不正です")
    polygon=[list(p) for p in points]
    if len(set(map(tuple,polygon)))!=len(polygon):
        raise ValueError("判定範囲に同じ頂点が複数あります")
    e=list(edges(polygon))
    for i,(a,b) in enumerate(e):
        for j,(c,d) in enumerate(e):
            if j<=i or j==i+1 or (i==0 and j==len(e)-1):
                continue
            if intersects(a,b,c,d):
                raise ValueError("判定範囲の線が交差しています。境界に沿って順に指定してください")
    for i,p in enumerate(polygon):
        prev,nxt=polygon[i-1],polygon[(i+1)%len(polygon)]
        if abs(cross(prev,p,nxt))<=EPS and (on_segment(prev,p,nxt) or on_segment(nxt,prev,p)):
            raise ValueError("判定範囲の境界が折り返しています")
    if abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in e)) < 2e-9:
        raise ValueError("判定範囲の面積がありません。境界に沿って指定してください")
    return polygon


def segment_contained(a,b,polygon):
    """Check intervals split at every boundary crossing, including notches."""
    if not contains(a,polygon) or not contains(b,polygon):
        return False
    dx,dy=b[0]-a[0],b[1]-a[1]
    ts=[0.,1.]
    for c,d in edges(polygon):
        ex,ey=d[0]-c[0],d[1]-c[1]
        denom=dx*ey-dy*ex
        if abs(denom)>EPS:
            u,v=c[0]-a[0],c[1]-a[1]
            t=(u*ey-v*ex)/denom
            s=(u*dy-v*dx)/denom
            if -EPS<=t<=1+EPS and -EPS<=s<=1+EPS:
                ts.append(min(1.,max(0.,t)))
        elif abs(cross(a,b,c))<=EPS:
            length=dx*dx+dy*dy
            if length>EPS*EPS:
                for p in (c,d):
                    t=((p[0]-a[0])*dx+(p[1]-a[1])*dy)/length
                    if 0<=t<=1:ts.append(t)
    ts.sort()
    return all(contains((a[0]+dx*(l+r)/2,a[1]+dy*(l+r)/2),polygon)
               for l,r in zip(ts,ts[1:]))


def validate_coverage(polygon,zones):
    if not polygon:
        return
    outside=[uid for uid,zone in zones.items() if not all(
        segment_contained(a,b,polygon) for a,b in edges(zone))]
    if outside:
        raise ValueError("判定範囲の外に登録済み駐車枠があります。すべての判定区画を囲んでください: "+", ".join(outside[:8]))


def heavy_contact(d, polygon):
    """大型車の下辺中心が斜めの外周からはみ出す場合も車体下部を確認。"""
    if d.get("name") not in {"bus","truck"} or not d.get("image_size") or not d.get("bbox"):
        return False
    w,h = d["image_size"]
    x,y,r,b = d["bbox"]
    if min(w,h,r-x,b-y) <= 0:
        return False
    def row(fraction):
        return sum(contains(((x+(r-x)*u)/w,(y+(b-y)*fraction)/h),polygon)
                   for u in (.15,.325,.5,.675,.85))
    # At least one lower contact and a majority of the body must be in the ROI.
    return row(.87) >= 1 and row(.70) >= 3 and row(.50) >= 3


def filter_detections(detections, polygon):
    if not polygon:
        return detections
    return [d for d in detections if contains(d.get("point"),polygon) or heavy_contact(d,polygon)]


@lru_cache(maxsize=4)
def _mask(height,width,points):
    import cv2
    import numpy as np
    mask=np.zeros((height,width),dtype=np.uint8)
    coords=np.array([(round(x*(width-1)),round(y*(height-1))) for x,y in points],dtype=np.int32)
    cv2.fillPoly(mask,[coords],255)
    mask.setflags(write=False)
    return mask


def mask_frame(frame,polygon):
    if not polygon:
        return frame
    import cv2
    h,w=frame.shape[:2]
    return cv2.bitwise_and(frame,frame,mask=_mask(h,w,tuple(map(tuple,polygon))))


def display_area(frame,polygon):
    """Darken excluded area on a copy; raw frames remain unchanged."""
    if not polygon:
        return frame
    import cv2
    import numpy as np
    h,w=frame.shape[:2]
    output=frame.copy()
    outside=_mask(h,w,tuple(map(tuple,polygon)))==0
    output[outside]=(output[outside].astype(np.float32)*.38).astype(output.dtype)
    points=np.array([(round(x*(w-1)),round(y*(h-1))) for x,y in polygon],dtype=np.int32)
    cv2.polylines(output,[points],True,(255,215,0),2,cv2.LINE_AA)
    return output
