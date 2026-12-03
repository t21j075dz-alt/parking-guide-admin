"""Recorded-video high-recall experiment, not a parking-state classifier."""
import csv
import math
from pathlib import Path

VEHICLES={"car","truck","bus","van","vehicle","motorcycle","bicycle","tricycle","awning_tricycle"}
FOUR={"car","truck","bus","van","vehicle"}

def area(b):
    return max(0.,b[2]-b[0])*max(0.,b[3]-b[1])

def iou(a,b):
    inter=area((max(a[0],b[0]),max(a[1],b[1]),min(a[2],b[2]),min(a[3],b[3])))
    return inter/max(1e-9,area(a)+area(b)-inter)

def same_group(a,b):
    return (a in FOUR and b in FOUR) or a==b

def in_roi(point,roi):
    if not roi:
        return True
    x,y=point
    inside=False
    for (a,b),(c,d) in zip(roi,roi[1:]+roi[:1]):
        cross=(x-a)*(d-b)-(y-b)*(c-a)
        if abs(cross)<1e-8 and min(a,c)<=x<=max(a,c) and min(b,d)<=y<=max(b,d):
            return True
        if (b>y)!=(d>y) and x<(c-a)*(y-b)/(d-b)+a:
            inside=not inside
    return inside

def choose_roi(frame,cv2,*,title="Parking ROI",instruction="駐車場の外周をクリック｜Enter：確定　R：やり直し　Q：中止"):
    """Click polygon vertices; Enter confirms, R clears, Q cancels."""
    h,w=frame.shape[:2]
    scale=min(1.,1280/w,760/h)
    sw,sh=max(1,round(w*scale)),max(1,round(h*scale))
    image=cv2.resize(frame,(sw,sh))
    from japanese_display import OverlayText
    painter=OverlayText(cv2,image,sw)
    print("【範囲設定】"+instruction)
    pts=[]
    cv2.namedWindow(title,cv2.WINDOW_AUTOSIZE)
    def click(event,x,y,flags,param):
        if event==cv2.EVENT_LBUTTONDOWN and 0<=x<sw and 0<=y<sh:
            pts.append((x,y))
    cv2.setMouseCallback(title,click)
    try:
        while True:
            view=image.copy()
            for i,point in enumerate(pts):
                cv2.circle(view,point,4,(255,220,0),-1)
                if i:
                    cv2.line(view,pts[i-1],point,(255,220,0),2)
            if len(pts)>=3:
                cv2.line(view,pts[-1],pts[0],(255,220,0),1)
            view=cv2.copyMakeBorder(view,0,36,0,0,cv2.BORDER_CONSTANT,value=(24,29,38))
            message=instruction if painter.font is not None else "Click corners | ENTER confirm | R clear | Q cancel"
            while message and painter.measure(message)[0]>sw-16:
                message=message[:-1]
            painter.draw(view,message,8,sh+24,(245,245,245))
            cv2.imshow(title,view)
            key=cv2.waitKey(40)&255
            if key in (13,10) and len(pts)>=3:
                import numpy as np
                if cv2.contourArea(np.asarray(pts,dtype=np.int32))>=100:
                    return [(x/sw,y/sh) for x,y in pts]
            if key in (ord("r"),ord("R")):
                pts.clear()
            if key in (27,ord("q"),ord("Q")) or cv2.getWindowProperty(title,cv2.WND_PROP_VISIBLE)<1:
                raise ValueError("ROI selection cancelled")
    finally:
        cv2.destroyWindow(title)

def secondary_records(result,shape,offset=(0,0),*,include_people=False):
    """Independent tracker IDs are namespaced negative before stable-ID fusion."""
    h,w=shape[:2]
    boxes=result.boxes
    if boxes is None:
        return []
    ids=boxes.id.int().cpu().tolist() if boxes.id is not None else [None]*len(boxes)
    records=[]
    for xy,cls,conf,raw in zip(boxes.xyxy.cpu().tolist(),boxes.cls.int().cpu().tolist(),
                               boxes.conf.cpu().tolist(),ids):
        name=str(result.names[cls]).lower()
        if name not in VEHICLES and not (include_people and name=="person"):
            continue
        x1,y1,x2,y2=xy
        x1+=offset[0]; x2+=offset[0]; y1+=offset[1]; y2+=offset[1]
        b=[max(0.,x1),max(0.,y1),min(w-1.,x2),min(h-1.,y2)]
        if area(b)<=0:
            continue
        records.append(dict(name=name,bbox=b,point=((b[0]+b[2])/(2*w),b[3]/h),
                            confidence=float(conf),track_id=None if raw is None else -1-int(raw),
                            detection_source="supplement"))
    return records

def merge_records(primary,secondary):
    """One-to-one high-IoU duplicate suppression, preserve trained masks."""
    result=[dict(d,detection_source="trained") for d in primary]
    pairs=[]
    for i,a in enumerate(primary):
        for j,b in enumerate(secondary):
            if same_group(a["name"],b["name"]):
                score=iou(a["bbox"],b["bbox"])
                if score>=.60:
                    pairs.append((score,i,j))
    used_i=set(); used_j=set()
    for score,i,j in sorted(pairs,reverse=True):
        if i in used_i or j in used_j:
            continue
        used_i.add(i); used_j.add(j)
        a=result[i]; b=secondary[j]
        a["detection_source"]="both"
        if a.get("track_id") is None and b.get("track_id") is not None:
            a["track_id"]=b["track_id"]
        # Do not replace original mask or box with a different vehicle.
        a["confidence"]=max(float(a["confidence"]),float(b["confidence"]))
    result.extend(dict(b) for j,b in enumerate(secondary) if j not in used_j)
    return result

def roi_crop(frame,roi):
    if not roi:
        return frame,(0,0)
    h,w=frame.shape[:2]
    margin=.035
    x1=max(0,int((min(x for x,y in roi)-margin)*w))
    y1=max(0,int((min(y for x,y in roi)-margin)*h))
    x2=min(w,math.ceil((max(x for x,y in roi)+margin)*w))
    y2=min(h,math.ceil((max(y for x,y in roi)+margin)*h))
    return frame[y1:y2,x1:x2],(x1,y1)

class ContinuityDisplay:
    """Keep short missing observations visible as HELD, never fresh evidence."""
    def __init__(self, parked_hold=4., lock_seconds=0.):
        self.last={}
        self.anchors={}
        self.parked_hold=float(parked_hold)
        self.lock_seconds=float(lock_seconds)
    def update(self,observations,now,roi,extra_roi=None):
        seen=set()
        for d in observations:
            tid=d.get("track_id")
            if tid is None:
                continue
            seen.add(tid)
            if not in_roi(d["point"],roi) and not (extra_roi and in_roi(d["point"],extra_roi)):
                self.last.pop(tid,None)
                self.anchors.pop(tid,None)
                continue
            previous=self.last.get(tid)
            stationary=False
            if previous is not None and 0<now-previous[1]<=.75:
                distance=math.dist(previous[0]["point"],d["point"])
                stationary=distance/max(now-previous[1],.001)<.025
            if self.lock_seconds>0:
                anchor=self.anchors.get(tid)
                if (anchor is None or previous is None or now-previous[1]>.75 or
                        math.dist(anchor[0],d["point"])>.012 or
                        iou(anchor[2],d["bbox"])<.55):
                    anchor=(tuple(d["point"]),now,list(d["bbox"]))
                    self.anchors[tid]=anchor
                stationary=now-anchor[1]>=self.lock_seconds
            self.last[tid]=(dict(d),now,stationary)
        held=[]
        for tid,(d,stamp,stationary) in list(self.last.items()):
            gap=now-stamp
            if gap<0 or gap>(self.parked_hold if stationary else 1.2):
                del self.last[tid]
                self.anchors.pop(tid,None)
            elif tid not in seen:
                # A new observed vehicle at the same position may be an ID
                # switch; do not paint a second phantom box over it.
                if any(iou(d["bbox"],v["bbox"])>=.45 for v in observations):
                    continue
                copy=dict(d,tracking_held=True,held_age=gap,confidence=None,
                          parking_position_held=stationary and self.lock_seconds>0)
                copy.pop("segmentation_contour",None)
                copy.pop("segmentation_bottom_points",None)
                held.append(copy)
        return held

class RecallLog:
    def __init__(self,path):
        self.stream=open(Path(path),"w",encoding="utf-8-sig",newline="")
        self.writer=csv.writer(self.stream)
        self.writer.writerow(["cycle","frame","seconds","stable_id","raw_id","source","status","confidence","bbox"])
    def write(self,cycle,frame,seconds,observed,held):
        if not observed and not held:
            self.writer.writerow([cycle,frame,round(seconds,3),"","","","empty","",""])
        for d in observed+held:
            self.writer.writerow([cycle,frame,round(seconds,3),d.get("track_id"),d.get("raw_track_id"),
                d.get("detection_source"),"held" if d.get("tracking_held") else "observed",
                d.get("confidence"),d.get("bbox")])
    def close(self):
        self.stream.close()
