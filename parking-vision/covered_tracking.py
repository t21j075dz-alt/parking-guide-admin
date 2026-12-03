"""Covered parking experiment. A roof is never evidence of an empty stall."""
import csv
import math
from pathlib import Path
from recall_tracking import in_roi, secondary_records, FOUR
from precision_tracking import append_tiles

def target_crop(frame,polygon):
    h,w=frame.shape[:2]
    # Keep context around the exposed sides and the approach.
    x1=max(0,int((min(x for x,y in polygon)-.06)*w))
    y1=max(0,int((min(y for x,y in polygon)-.06)*h))
    x2=min(w,math.ceil((max(x for x,y in polygon)+.06)*w))
    y2=min(h,math.ceil((max(y for x,y in polygon)+.06)*h))
    return frame[y1:y2,x1:x2],(x1,y1)

def covered_match(record,polygon,shape):
    if in_roi(record["point"],polygon):
        return True
    if shape is None:
        return False
    h,w=shape[:2]
    x1,y1,x2,y2=record["bbox"]
    # A clipped vehicle may have its nominal bottom-center outside the
    # selected polygon. Require majority of sampled visible box area.
    hits=sum(in_roi(((x1+(x2-x1)*a)/w,(y1+(y2-y1)*b)/h),polygon)
             for a in (.2,.5,.8) for b in (.2,.5,.8))
    return hits>=5

def covered_candidates(model,frame,polygon,imgsz=960):
    import cv2
    crop,offset=target_crop(frame,polygon)
    h,w=frame.shape[:2]
    ch,cw=crop.shape[:2]
    # Add neutral context at the image border; never mirror a vehicle.
    pad=max(16,round(.12*min(ch,cw)))
    left=pad if offset[0]==0 else 0
    top=pad if offset[1]==0 else 0
    right=pad if offset[0]+cw>=w else 0
    bottom=pad if offset[1]+ch>=h else 0
    padded=cv2.copyMakeBorder(crop,top,bottom,left,right,cv2.BORDER_CONSTANT,value=(114,114,114))
    result=model.predict(padded,imgsz=imgsz,conf=.15,iou=.65,max_det=100,verbose=False)[0]
    return [dict(d,track_id=None) for d in secondary_records(result,frame.shape,(offset[0]-left,offset[1]-top))
            if d["name"] in FOUR and covered_match(d,polygon,frame.shape)]

def merge_covered(observations,candidates):
    result=append_tiles(observations,candidates)
    for d in result[len(observations):]:
        d["detection_source"]="covered_crop"
    return result

class CoveredObservation:
    """Track observed cars at the covered polygon, not physical occupancy.

    A confirmed ID disappearing in the polygon is a POSSIBLE hidden car,
    not a verified entry or parking event. Seeing another ID never clears it.
    An observed same-ID outside the polygon removes that hypothesis.
    """
    def __init__(self,polygon,frame_shape=None):
        self.polygon=polygon
        self.frame_shape=frame_shape
        self.pending={}
        self.confirmed={}
        self.max_memory=120.
    def update(self,observations,now):
        visible=set()
        candidate=False
        for d in observations:
            tid=d.get("track_id")
            if d.get("name") not in FOUR or d.get("tracking_held"):
                continue
            if not covered_match(d,self.polygon,self.frame_shape):
                self.pending.pop(tid,None)
                self.confirmed.pop(tid,None)
                continue
            if tid is None or float(d.get("confidence") or 0)<.40:
                candidate=candidate or float(d.get("confidence") or 0)>=.15
                continue
            old=self.pending.get(tid)
            first=old[0] if old and 0<=now-old[1]<=.75 else now
            self.pending[tid]=(first,now)
            if now-first>=.2 or tid in self.confirmed:
                self.confirmed[tid]=now
                visible.add(tid)
        for tid,(_,last) in list(self.pending.items()):
            if now-last>.75:
                del self.pending[tid]
        for tid,last in list(self.confirmed.items()):
            if now-last>self.max_memory or now<last:
                del self.confirmed[tid]
        hidden=set(self.confirmed)-visible
        # The camera cannot establish vacancy or capacity beneath the roof.
        state="VISIBLE" if visible else "POSSIBLE HIDDEN" if hidden else "PARTIAL CANDIDATE" if candidate else "UNKNOWN"
        return state, sorted(visible), sorted(hidden)

class CoveredLog:
    def __init__(self,path):
        self.stream=open(Path(path),"w",encoding="utf-8-sig",newline="")
        self.writer=csv.writer(self.stream)
        self.writer.writerow(["cycle","frame","seconds","state","visible_ids","possible_hidden_ids"])
    def write(self,cycle,frame,now,status):
        self.writer.writerow([cycle,frame,round(now,3),status[0],
                              ";".join(map(str,status[1])),";".join(map(str,status[2]))])
    def close(self):
        self.stream.close()
