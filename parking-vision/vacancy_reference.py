"""固定録画の目視確認済み路面との照合。参照はこの動画の実行中だけ使用する。"""
import base64
import cv2
import numpy as np
from zone_labels import short_label


def region(frame, polygon):
    h,w = frame.shape[:2]
    pts = np.rint(np.asarray(polygon)*[w-1,h-1]).astype(np.int32)
    x,y,width,height = cv2.boundingRect(pts)
    return frame[y:y+height,x:x+width], pts-[x,y]


def choices(frame, zones, labels, selected):
    options = []
    for uid,poly in zones.items():
        patch,points = region(frame,poly)
        preview = patch.copy()
        cv2.polylines(preview,[points.astype(np.int32)],True,(75,235,220),1)
        scale = min(140/preview.shape[1],82/preview.shape[0])
        preview = cv2.resize(preview,(max(1,round(scale*preview.shape[1])),max(1,round(scale*preview.shape[0]))))
        ok,jpg = cv2.imencode(".jpg",preview,[cv2.IMWRITE_JPEG_QUALITY,82])
        options.append(dict(uid=uid,label=short_label(uid,labels or {}),checked=uid in selected,
                            thumbnail=base64.b64encode(jpg).decode("ascii") if ok else ""))
    return options


def surface(frame,poly):
    patch,points = region(frame,poly)
    h,w = patch.shape[:2]
    if min(h,w)<10:
        return None
    mask = np.zeros((h,w),np.uint8)
    inset = points*.82 + points.mean(axis=0)*.18
    cv2.fillPoly(mask,[np.rint(inset).astype(np.int32)],1)
    inner = cv2.resize(mask,(32,32),interpolation=cv2.INTER_NEAREST).astype(bool)
    if inner.sum()<120:
        return None
    samples = cv2.resize(patch,(32,32),interpolation=cv2.INTER_AREA)[inner].astype("float32")
    if not 30 < samples.mean() < 235:
        return None
    return samples


def matches(reference,current):
    if current is None or current.shape!=reference.shape:
        return False
    delta = current-reference
    shift = float(np.median(delta))
    # Allow slight exposure changes but reject a changed corner or new object.
    diff = np.max(np.abs(delta-shift),axis=1)
    return abs(shift)<=14 and diff.mean()<=9 and (diff>24).mean()<=.045


class VacancyReference:
    def __init__(self,zones):
        self.zones = zones
        self.samples = {}
        self.reset()

    def reset(self):
        self.history = {}
        self.decisions = {}

    def register(self,frame,ids):
        for uid in ids:
            sample = surface(frame,self.zones[uid])
            if sample is not None:
                self.samples.setdefault(uid,[]).append(sample)

    def apply(self,frame,now,states,phases,vehicles,blockers,review,dark):
        self.decisions = {}
        blocked = set()
        for v in vehicles:
            blocked.add(v.get("zone_candidate"))
            blocked.add(v.get("demo_zone"))
            if (not v.get("zone_candidate") or not v.get("demo_stopped")
                    or v.get("demo_moving") or v.get("night_verified") is False
                    or v.get("confidence",0) < .35):
                blocked.update(v.get("zone_touched") or ())
        if review:
            blocked.update(review.pending)
            blocked.update(review.confirmed)
            blocked.update(review.visual_hold)
            for uid,contacts in review.contacts.items():
                if uid in contacts or None in contacts:
                    blocked.add(uid)
            for v in review.visible:
                blocked.add(v.get("zone_candidate"))
                if not v.get("zone_candidate"):
                    blocked.add(v.get("lower_uid"))
        for uid,refs in self.samples.items():
            if states[uid] in ("occupied","blocked"):
                self.history.pop(uid,None)
                continue
            note = ""
            if dark or (review and (review.warning or uid not in review.checked or
                    review.last is None or not 0<=now-review.last<=2.5)):
                note = "暗所・拡大確認待ち"
            elif uid in blocked:
                note = "車両候補あり"
            elif any(self.overlap(uid,ob,frame.shape) for ob in blockers):
                note = "歩行者・障害物あり"
            else:
                current = surface(frame,self.zones[uid])
                if not any(matches(ref,current) for ref in refs):
                    note = "空き時の路面と不一致"
            if note:
                self.history.pop(uid,None)
            else:
                first,last,n = self.history.get(uid,(now,now,0))
                if now-last>1.5 or now<last:
                    first,n = now,0
                self.history[uid] = (first,now,n+1)
                if now-first<3 or n+1<4:
                    note = "空き路面の継続確認中"
            self.decisions[uid] = note or "目視確認済みの路面と一致"
            if note:
                states[uid] = phases[uid] = "unknown"
            else:
                states[uid] = phases[uid] = "available"

    def overlap(self,uid,item,shape):
        from detection_area import contains
        poly = self.zones[uid]
        if item.get("point") and contains(item["point"],poly):
            return True
        if not item.get("bbox"):
            return False
        h,w = shape[:2]
        x,y,r,b = item["bbox"]
        box = np.float32([[x/w,y/h],[r/w,y/h],[r/w,b/h],[x/w,b/h]])
        return cv2.intersectConvexConvex(np.float32(poly),box)[0]>0
