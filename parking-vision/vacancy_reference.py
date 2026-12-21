"""日光録画の路面を通路または目視登録画像と照合。参照は実行中だけ使用する。"""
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


def lane_reference(frame, zones, area, objects):
    """Estimate pavement from visible, unoccupied driving lanes, within the mask."""
    h,w = frame.shape[:2]
    size = (256,max(48,round(h*256/w)))
    small = cv2.resize(frame,size,interpolation=cv2.INTER_AREA)
    mask = np.zeros(small.shape[:2],np.uint8)
    def paint(poly,value):
        cv2.fillPoly(mask,[np.rint(np.asarray(poly)*(np.array(size)-1)).astype(np.int32)],value)
    if area:
        paint(area,1)
    else:
        mask.fill(1)
    for poly in zones.values():
        paint(poly,0)
    for item in objects:
        if item.get("bbox"):
            l,t,r,b = item["bbox"]
            cv2.rectangle(mask,(int(l*size[0]/w),int(t*size[1]/h)),
                          (int(r*size[0]/w),int(b*size[1]/h)),0,-1)
    mask = cv2.erode(mask,np.ones((3,3),np.uint8))
    pixels = small[mask!=0].astype(np.int16)
    if len(pixels)<350 or pixels.std(axis=0).max()<3:
        return None
    neutral = pixels[(np.ptp(pixels,axis=1)<25) & (pixels.min(axis=1)>55) & (pixels.max(axis=1)<212)]
    if len(neutral)<max(280,.40*len(pixels)):
        return None
    tone = np.median(neutral,axis=0)
    adjacent = (np.max(np.abs(small.astype(np.int16)-tone),axis=2)<=18) & (mask!=0)
    if adjacent.sum()<max(220,.3*len(pixels)):
        return None
    return tone,adjacent


def exposed_pavement(poly, sample, lane):
    if sample is None or lane is None:
        return False
    tone,adjacent = lane
    h,w = adjacent.shape
    pts = np.asarray(poly)*[w,h]
    x,y = pts.min(axis=0).astype(int)
    r,b = pts.max(axis=0).astype(int)
    if min(r-x,b-y)<4 or adjacent[max(0,y-16):b+16,max(0,x-16):r+16].sum()<40:
        return False
    # Require a visible continuation of the driving surface. Reject deep
    # shadows, high-contrast edges, coloured panels, signs and bright roofs.
    delta = np.max(np.abs(sample-tone),axis=1)
    return ((delta<=20).mean()>=.92 and (delta>42).mean()<.025
            and sample.std(axis=0).max()<13 and np.ptp(sample,axis=0).max()>=5)


def covered_fraction(poly, box, shape):
    h,w = shape[:2]
    l,t,r,b = box
    corners = np.float32([[l/w,t/h],[r/w,t/h],[r/w,b/h],[l/w,b/h]])
    points = np.float32(poly)
    return cv2.intersectConvexConvex(points,corners)[0]/max(1e-9,cv2.contourArea(points))


class VacancyReference:
    def __init__(self,zones,area=None):
        self.area = area
        self.zones = zones
        self.samples = {}
        self.reset()

    def reset(self):
        self.history = {}
        self.trials = {}
        self.previously_parked = set()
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
        if self.area is not None:
            self.automatic(frame,now,states,phases,vehicles,blockers,review,dark,blocked)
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
            elif any(v.get("bbox") and covered_fraction(self.zones[uid],v["bbox"],frame.shape)>.30
                     for v in (*vehicles,*(review.visible if review else ()))):
                note = "手前の車両による遮蔽"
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

    def automatic(self,frame,now,states,phases,vehicles,blockers,review,dark,blocked):
        objects = [*vehicles,*blockers,*(review.visible if review else ())]
        lane = None
        sampled = False
        for uid,poly in self.zones.items():
            if uid in self.samples:
                continue
            if states[uid]=="occupied":
                self.previously_parked.add(uid)
            if states[uid]=="available":
                self.previously_parked.discard(uid)
                # A tracked exit is positive evidence, but never ignore a
                # pedestrian, a new vehicle or an obstructed view after it.
                if (dark or uid in blocked or any(self.overlap(uid,ob,frame.shape) for ob in blockers)
                        or any(obj.get("bbox") and covered_fraction(poly,obj["bbox"],frame.shape)>.30
                               for obj in objects)):
                    self.trials.pop(uid,None)
                    self.decisions[uid] = "出庫後の視界・障害物を確認中"
                    states[uid] = phases[uid] = "unknown"
                    continue
            if states[uid]!="unknown":
                self.trials.pop(uid,None)
                continue
            note = ""
            if uid in self.previously_parked:
                note = "駐車履歴あり・出庫未確認"
            elif dark or not review or review.warning or uid not in review.checked or (
                    review.last is None or not 0<=now-review.last<=2.5):
                note = "暗所・拡大確認待ち"
            elif uid in blocked or any(self.overlap(uid,ob,frame.shape) for ob in blockers):
                note = "車両・障害物候補あり"
            elif any(obj.get("bbox") and covered_fraction(poly,obj["bbox"],frame.shape)>.10
                     for obj in objects):
                note = "車体等による遮蔽"
            else:
                if not sampled:
                    lane = lane_reference(frame,self.zones,self.area,objects)
                    sampled = True
                sample = surface(frame,poly)
                if not exposed_pavement(poly,sample,lane):
                    note = "通路と連続する路面を確認できず"
            if note:
                self.trials.pop(uid,None)
                self.decisions[uid] = note
                continue
            first,last,scan,count,base = self.trials.get(uid,(now,now,None,0,sample))
            if not 0<=now-last<=1.5 or not matches(base,sample):
                first,scan,count,base = now,None,0,sample
            if scan!=review.last:
                count+=1
            self.trials[uid] = first,now,review.last,count,base
            if now-first>=8 and count>=6:
                states[uid] = phases[uid] = "available"
                self.decisions[uid] = "通路と連続する路面を自動確認"
            else:
                self.decisions[uid] = "路面の自動確認中"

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
