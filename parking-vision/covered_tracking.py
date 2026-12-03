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

def covered_candidates(model,frame,polygon,imgsz=960):
    crop,offset=target_crop(frame,polygon)
    result=model.predict(crop,imgsz=imgsz,conf=.25,iou=.65,max_det=100,verbose=False)[0]
    return [dict(d,track_id=None) for d in secondary_records(result,frame.shape,offset)
            if d["name"] in FOUR and in_roi(d["point"],polygon)]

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
    def __init__(self,polygon):
        self.polygon=polygon
        self.pending={}
        self.confirmed={}
        self.max_memory=120.
    def update(self,observations,now):
        visible=set()
        for d in observations:
            tid=d.get("track_id")
            if tid is None or d.get("name") not in FOUR or d.get("tracking_held"):
                continue
            if not in_roi(d["point"],self.polygon):
                self.pending.pop(tid,None)
                self.confirmed.pop(tid,None)
                continue
            if float(d.get("confidence") or 0)<.40:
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
        state="VISIBLE" if visible else "POSSIBLE HIDDEN" if hidden else "UNKNOWN"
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
