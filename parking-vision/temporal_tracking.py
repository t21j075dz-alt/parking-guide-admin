"""Additional observation evidence for precision preview only.
No synthetic observations are inserted. All records are current detections.
"""
from recall_tracking import iou,same_group,FOUR,in_roi
from math import dist

class TemporalCandidates:
    def __init__(self,min_conf=.25,max_gap=.6,min_hits=3,min_span=.12):
        self.min_conf=min_conf
        self.max_gap=max_gap
        self.min_hits=min_hits
        self.min_span=min_span
        self.previous=[]
        self.last_time=None

    def update(self,records,now):
        if self.last_time is not None and now<self.last_time:
            self.previous=[]
        self.last_time=now
        out=[dict(d) for d in records]
        eligible=[i for i,d in enumerate(out) if d.get("recall_seed")
                  and d.get("track_id") is None
                  and float(d.get("confidence") or 0.)>=self.min_conf]
        old=[x for x in self.previous if 0<now-x["last"]<=self.max_gap]
        edges={}
        reverse={}
        for i in eligible:
            d=out[i]
            for k,v in enumerate(old):
                if not same_group(d["name"],v["record"]["name"]):
                    continue
                score=iou(d["bbox"],v["record"]["bbox"])
                if score>=.60 and dist(d["point"],v["record"]["point"])<=.018:
                    edges.setdefault(i,[]).append(k)
                    reverse.setdefault(k,[]).append(i)
        current=[]
        consumed=set()
        for i in eligible:
            d=out[i]
            matches=edges.get(i,[])
            k=matches[0] if len(matches)==1 and len(reverse[matches[0]])==1 else None
            prior=old[k] if k is not None else None
            if k is not None:
                consumed.add(k)
            hits=prior["hits"]+1 if prior else 1
            start=prior["first"] if prior else now
            # Never promote a lower-confidence duplicate of an observed raw ID.
            conflict=any(v.get("track_id") is not None and
                         same_group(d["name"],v["name"]) and
                         iou(d["bbox"],v["bbox"])>=.45 for v in out)
            if conflict or (matches and prior is None):
                hits,start=1,now
            if not conflict and hits>=self.min_hits and now-start>=self.min_span:
                d["recall_confirmed"]=True
            current.append(dict(record=d,first=start,last=now,hits=hits))
        self.previous=current+[v for k,v in enumerate(old) if k not in consumed
                               and not reverse.get(k)]
        return out

class CoveredTransitions:
    """Two nonoverlapping user-drawn regions; record transitions, not occupancy."""
    def __init__(self,covered,approach,max_gap=2.):
        self.covered=covered
        self.approach=approach
        self.max_gap=max_gap
        self.history={}
        self.entries=0
        self.exits=0

    def update(self,observations,now):
        events=[]
        for tid,state in list(self.history.items()):
            if not 0<=now-state[1]<=self.max_gap:
                del self.history[tid]
        for d in observations:
            tid=d.get("track_id")
            if (tid is None or d.get("name") not in FOUR or d.get("tracking_held")
                or float(d.get("confidence") or 0.)<.40):
                continue
            inside=in_roi(d["point"],self.covered)
            approach=in_roi(d["point"],self.approach)
            if inside==approach:
                continue
            region="covered" if inside else "approach"
            prior=self.history.get(tid)
            if prior is not None and prior[0]!=region:
                direction="entry_candidate" if inside else "exit_candidate"
                events.append((tid,direction))
                if inside:
                    self.entries+=1
                else:
                    self.exits+=1
            self.history[tid]=(region,now)
        return events
