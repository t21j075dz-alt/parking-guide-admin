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


def surface(frame,poly,*,vehicle=False,scale=.82):
    patch,points = region(frame,poly)
    h,w = patch.shape[:2]
    if min(h,w)<10:
        return None
    mask = np.zeros((h,w),np.uint8)
    inset = points*scale + points.mean(axis=0)*(1-scale)
    cv2.fillPoly(mask,[np.rint(inset).astype(np.int32)],1)
    inner = cv2.resize(mask,(32,32),interpolation=cv2.INTER_NEAREST).astype(bool)
    if inner.sum()<120:
        return None
    samples = cv2.resize(patch,(32,32),interpolation=cv2.INTER_AREA)[inner].astype("float32")
    if not vehicle and not 30 < samples.mean() < 235:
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
    # Preserve the spatial distribution. Shaded and sunlit aisles can be
    # quite different even in a single camera frame.
    bgr = small.astype(np.int16)
    neutral = ((mask!=0) & (np.ptp(bgr,axis=2)<25)
               & (bgr.min(axis=2)>55) & (bgr.max(axis=2)<212))
    if neutral.sum()<max(280,.40*len(pixels)):
        return None
    return bgr,mask,neutral


def pavement_check(poly, sample, lane):
    """Return an empty string only for positive, nearby road evidence."""
    if sample is None:
        return "区画の画素不足・明暗の範囲外"
    if lane is None:
        return "通路の基準画像を取得できず"
    bgr,mask,neutral = lane
    h,w = mask.shape
    pts = np.asarray(poly)*[w-1,h-1]
    x,y = np.floor(pts.min(axis=0)).astype(int)
    r,b = np.ceil(pts.max(axis=0)).astype(int)+1
    if min(r-x,b-y)<4:
        return "区画の画素不足"
    # Select a reference independently of the stall colour. Require a
    # substantial patch of this tone right beside the stall, not across it.
    window = np.s_[max(0,y-16):b+16,max(0,x-16):r+16]
    local = bgr[window][neutral[window]]
    if len(local)<max(60,.40*mask[window].sum()):
        return "付近の通路が見えない"
    tone = np.median(local,axis=0)
    near = np.s_[max(0,y-6):b+6,max(0,x-6):r+6]
    adjacent = neutral[near] & (np.abs(bgr[near]-tone).max(axis=2)<=17)
    if adjacent.sum()<25 or (np.abs(local-tone).max(axis=1)<=17).mean()<.55:
        return "付近の通路の明るさが不安定"
    delta = np.max(np.abs(sample-tone),axis=1)
    if (delta<=20).mean()<.92 or (delta>42).mean()>=.025:
        return "区画と付近の通路の色が不一致"
    if sample.std(axis=0).max()>=13 or np.ptp(sample,axis=0).max()<2:
        return "区画内の模様・画質を確認中"
    # A nearly flat patch needs closer agreement to rule out a solid panel.
    if np.ptp(sample,axis=0).max()<5 and np.median(delta)>6:
        return "平坦な区画の路面色を確認中"
    return ""


def replaced_vehicle(previous, current):
    if previous is None or current is None or previous.shape != current.shape:
        return False
    diff = current - previous
    # A whole-frame exposure shift is not an exit. Require both a large
    # change and a change of structure in the original parking footprint.
    return ((np.abs(diff).max(axis=1)>32).mean()>=.25 and
            (np.abs(diff-np.median(diff,axis=0)).max(axis=1)>24).mean()>=.12)


def covered_fraction(poly, box, shape):
    h,w = shape[:2]
    l,t,r,b = box
    corners = np.float32([[l/w,t/h],[r/w,t/h],[r/w,b/h],[l/w,b/h]])
    points = np.float32(poly)
    return cv2.intersectConvexConvex(points,corners)[0]/max(1e-9,cv2.contourArea(points))


def pavement_view(poly,objects,shape,phases):
    """Use a smaller interior only for a confirmed neighbour along one edge."""
    edge_owner = None
    points = np.float32(poly)
    core = .65*points+.35*points.mean(axis=0)
    for obj in objects:
        box = obj.get("bbox")
        if not box:
            continue
        fraction = covered_fraction(poly,box,shape)
        if fraction<=.10:
            continue
        other = obj.get("zone_candidate")
        if (fraction>.17 or phases.get(other)!="stopped" or edge_owner not in (None,other)
                or obj.get("confidence",0)<.48 or obj.get("demo_moving")
                or obj.get("night_verified") is False
                or covered_fraction(core,box,shape)>.005):
            return None
        edge_owner = other
    return .65 if edge_owner else .82


class VacancyReference:
    def __init__(self,zones,area=None):
        self.area = area
        self.zones = zones
        self.samples = {}
        self.outside = set()
        if area:
            # Do not infer vacancy outside the detector mask.
            contour = np.float32(area)
            for uid,poly in zones.items():
                pts = np.float32(poly)
                inner = .82*pts+.18*pts.mean(axis=0)
                if any(cv2.pointPolygonTest(contour,tuple(map(float,pt)),False)<0 for pt in inner):
                    self.outside.add(uid)
        self.reset()

    def reset(self):
        self.history = {}
        self.trials = {}
        self.previously_parked = set()
        self.parked_surfaces = {}
        self.parked_checks = {}
        self.decisions = {}

    def register(self,frame,ids):
        for uid in ids:
            sample = surface(frame,self.zones[uid])
            if sample is not None:
                self.samples.setdefault(uid,[]).append(sample)

    def remember_vehicle(self,uid,frame,now):
        # Never learn a parked reference from a latched state alone.
        sample = surface(frame,self.zones[uid],vehicle=True)
        if sample is None:
            return
        first,last,base = self.parked_checks.get(uid,(now,now,sample))
        if not 0<=now-last<=2.5 or not matches(base,sample):
            self.parked_surfaces.pop(uid,None)
            first,base = now,sample
        self.parked_checks[uid] = first,now,base
        if now-first>=1:
            self.parked_surfaces[uid] = base

    def apply(self,frame,now,states,phases,vehicles,blockers,review,dark,machine=None):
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
        objects = [*vehicles,*blockers,*(review.visible if review else ())]
        observed = {v.get("demo_zone") or v.get("zone_candidate") for v in vehicles
                    if (v.get("demo_stopped") and not v.get("demo_moving")
                        and v.get("night_verified") is not False and v.get("confidence",0)>=.48)}
        if review:
            observed.update(review.confirmed & getattr(review,"last_hits",set()))
        fresh = bool(review and not review.warning and review.last is not None
                     and 0<=now-review.last<=2.5)
        lane = None
        sampled = False
        source_phases = phases.copy()
        for uid,poly in self.zones.items():
            refs = self.samples.get(uid)
            if not refs and self.area is None:
                continue
            occupied = states[uid]=="occupied"
            if occupied:
                self.previously_parked.add(uid)
                if not dark and uid in observed and phases[uid]=="stopped":
                    self.remember_vehicle(uid,frame,now)
            # An operator's empty reference still works after a fleeting
            # review-only hit that never established a parked reference.
            recovering = uid in self.previously_parked and (not refs or occupied or
                                                           uid in self.parked_surfaces)
            if states[uid]=="blocked" or phases[uid]=="exiting":
                self.history.pop(uid,None)
                self.trials.pop(uid,None)
                continue
            obstructed = uid in blocked or any(self.overlap(uid,ob,frame.shape) for ob in blockers)
            tracked_exit = states[uid]=="available"
            if tracked_exit:
                self.forget_vehicle(uid)
                recovering = False
            scale = .82
            note = ""
            if dark:
                note = "暗所のため保留"
            elif obstructed:
                note = "車両・障害物候補あり"
            elif uid in self.outside:
                note = "監視範囲外のため保留"
            elif (refs or tracked_exit) and any(obj.get("bbox") and
                    covered_fraction(poly,obj["bbox"],frame.shape)>.30 for obj in objects):
                note = "車体等による遮蔽"
            elif tracked_exit and not refs:
                self.trials.pop(uid,None)
                self.decisions[uid] = "追跡による出庫確認"
                continue
            elif (not refs or review is not None or recovering) and (not fresh or uid not in review.checked):
                note = "拡大確認待ち"
            elif not refs and (scale := pavement_view(poly,objects,frame.shape,source_phases)) is None:
                note = "車体等による遮蔽"
            elif recovering and uid not in self.parked_surfaces:
                note = "駐車履歴あり・出庫未確認"
            else:
                footprint = sample = surface(frame,poly)
                if refs:
                    if not any(matches(ref,sample) for ref in refs):
                        note = "空き時の路面と不一致"
                else:
                    if not sampled:
                        lane = lane_reference(frame,self.zones,self.area,objects)
                        sampled = True
                    if scale!=.82:
                        sample = surface(frame,poly,scale=scale)
                    note = pavement_check(poly,sample,lane)
                if not note and recovering and not replaced_vehicle(
                        self.parked_surfaces.get(uid),footprint):
                    note = "駐車時からの画像変化を確認できず"
            if note:
                self.history.pop(uid,None)
                self.trials.pop(uid,None)
            elif refs and not recovering:
                first,last,n = self.history.get(uid,(now,now,0))
                if not 0<=now-last<=1.5:
                    first,n = now,0
                self.history[uid] = (first,now,n+1)
                if now-first<3 or n+1<4:
                    note = "空き路面の継続確認中"
            else:
                first,last,scan,count,base = self.trials.get(uid,(now,now,None,0,sample))
                if not 0<=now-last<=2.5 or not matches(base,sample):
                    first,scan,count,base = now,None,0,sample
                if scan is not None and review.last<scan:
                    first,count,base = now,0,sample
                if scan!=review.last and review.last>=first:
                    count+=1
                self.trials[uid] = first,now,review.last,count,base
                seconds,checks = (10,7) if recovering else (8,6)
                if now-first<seconds or count<checks:
                    kind = "出庫後の路面" if recovering else "空き路面"
                    note = f"{kind}を確認中（{now-first:.1f}秒・拡大{count}回）"
            if note:
                self.decisions[uid] = note
                if not occupied:
                    states[uid] = phases[uid] = "unknown"
                continue
            if recovering:
                if machine is not None:
                    machine.clear_verified_departure(uid,now)
                self.forget_vehicle(uid)
                if review:
                    review.clear_verified_departure(uid)
                self.decisions[uid] = "駐車時からの画像変化と空き路面を確認"
                if refs:
                    self.history[uid] = (first,now,count)
            else:
                if refs:
                    self.forget_vehicle(uid)
                    self.decisions[uid] = "目視確認済みの路面と一致"
                else:
                    self.decisions[uid] = ("隣接車の端を除外して路面を自動確認" if scale!=.82
                                           else "付近の通路と一致する路面を自動確認")
            states[uid] = phases[uid] = "available"

    def forget_vehicle(self,uid):
        self.previously_parked.discard(uid)
        self.parked_surfaces.pop(uid,None)
        self.parked_checks.pop(uid,None)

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
