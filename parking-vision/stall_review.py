"""固定カメラの全登録区画を拡大して再検査する。未検出を空きの根拠にはしない。"""
from math import hypot
from concurrent.futures import ThreadPoolExecutor
from detection_area import mask_frame, filter_detections
from vehicle_zone import sensor_matches, lower_band, _sensor_options
from stable_ids import box_iou


def review_windows(zones, width, height):
    """各センサーを一つのタイルに割り振り、車体が切れにくい余白を付ける。"""
    groups = {}
    for uid, polygon in zones.items():
        x,y = (sum(p[k] for p in polygon)/len(polygon) for k in (0,1))
        key = min(3,int(4*x)), min(2,int(3*y))
        groups.setdefault(key,[]).append(uid)
    windows = []
    for (col,row), ids in sorted(groups.items()):
        xs,ys = zip(*(point for uid in ids for point in zones[uid]))
        x0 = max(0,int((min(col/4,min(xs))-.085)*width))
        y0 = max(0,int((min(row/3,min(ys))-.15)*height))
        x1 = min(width,round((max((col+1)/4,max(xs))+.085)*width))
        y1 = min(height,round((max((row+1)/3,max(ys))+.09)*height))
        windows.append(((x0,y0,x1,y1),ids))
    return windows


def focused_window(poly,w,h):
    """Keep enough context for tall vehicles, even in a shallow projected bay."""
    xs,ys = zip(*poly)
    cx,cy = (max(xs)+min(xs))*w/2,(max(ys)+min(ys))*h/2
    side = max(96,(max(xs)-min(xs))*w*2.7,(max(ys)-min(ys))*h*3.4)
    return (max(0,int(cx-.5*side)),max(0,int(cy-.63*side)),
            min(w,round(cx+.5*side)),min(h,round(cy+.37*side)))


def nikko_groups(zones, labels):
    from zone_labels import short_label
    names = {k:short_label(k,labels or {}).upper().replace("-","").replace(" ","") for k in zones}
    return tuple(tuple(k for k in zones if names[k] in group)
                 for group in ({"A8","A9","A10","A11"},{"A14"},{"B18","A5","A8"}))


def detail_grid(frame,zones,ids):
    """Four non-overlapping views in one 832px inference. Use only masked pixels."""
    import cv2
    import numpy as np
    h,w = frame.shape[:2]
    canvas = np.full((832,832,3),114,np.uint8)
    slots = []
    for i,key in enumerate(ids[:4]):
        xs,ys = zip(*zones[key])
        cx,cy = (min(xs)+max(xs))*w/2,(min(ys)+max(ys))*h/2
        side = max(64,round(max(2.0*(max(xs)-min(xs))*w,3.2*(max(ys)-min(ys))*h)))
        x,y = max(0,round(cx-side*.5)),max(0,round(cy-side*.63))
        r,b = min(w,round(cx+side*.5)),min(h,round(cy+side*.37))
        if min(r-x,b-y)<8:
            continue
        scale = 396/max(r-x,b-y)
        dw,dh = max(1,round((r-x)*scale)),max(1,round((b-y)*scale))
        left,top = i%2*416+(416-dw)//2,i//2*416+(416-dh)//2
        canvas[top:top+dh,left:left+dw] = cv2.resize(frame[y:b,x:r],(dw,dh))
        slots.append((key,(x,y,r,b),(left,top,dw,dh)))
    return canvas,slots


def project_details(items,slots,w,h):
    """Discard seams and clipped vehicles. The crop label is not an assignment."""
    for item in items:
        l,t,right,bottom = item["bbox"]
        for key,source,(a,c,dw,dh) in slots:
            if not (a+3<l<right<a+dw-3 and c+3<t<bottom<c+dh-3):
                continue
            x,y,r,b = source
            x1,x2 = (x+(v-a)*(r-x)/dw for v in (l,right))
            y1,y2 = (y+(v-c)*(b-y)/dh for v in (t,bottom))
            points = [((x1+u*(x2-x1))/w,y2/h) for u in (.25,.5,.75)]
            yield dict(item,bbox=[x1,y1,x2,y2],point=points[1],bottom_points=points,
                       image_size=(w,h),_view=source,detail_key=key,focused=True)
            break


def sample_body(frame, box):
    """Small in-memory descriptor of the central body; never save an image."""
    if frame is None:
        return None
    import cv2
    x,y,r,b = map(round,box)
    dx,dy = (r-x)//5,(b-y)//5
    patch = frame[max(0,y+dy):b-dy,max(0,x+dx):r-dx]
    if min(patch.shape[:2])<12:
        return None
    gray = cv2.cvtColor(cv2.resize(patch,(16,16),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY)
    return gray.astype("float32") if gray.std()>=16 else None


def unchanged(frame, box, reference):
    if reference is None:
        return False
    patch = sample_body(frame,box)
    if patch is None:
        return False
    diff = abs(patch-reference)
    return diff.mean()<=8 and (diff>20).mean()<=.06


def visible_remainder(frame, box, reference, foreground):
    """Compare only unobstructed textured pixels of the previously confirmed car."""
    import numpy as np
    current = sample_body(frame,box)
    if current is None or reference is None:
        return False
    x,y,r,b = map(round,box)
    dx,dy = (r-x)//5,(b-y)//5
    xx = x+dx+(np.arange(16)+.5)*(r-x-2*dx)/16
    yy = y+dy+(np.arange(16)+.5)*(b-y-2*dy)/16
    visible = np.ones((16,16),bool)
    for l,t,right,bottom in foreground:
        if bottom<=b+.12*(b-y):
            continue
        visible &= ~(((xx>=l-3)&(xx<=right+3))[None,:] & ((yy>=t-3)&(yy<=bottom+3))[:,None])
    if not .22<=visible.mean()<=.90 or reference[visible].std()<14:
        return False
    diff = abs(current[visible]-reference[visible])
    return diff.mean()<=9 and (diff>22).mean()<=.08


def same_body(a, b):
    """A visible fragment can be inside another box even when IoU is small."""
    if not a or not b:
        return False
    area = min((r-x)*(s-y) for x,y,r,s in (a,b))
    overlap = max(0,min(a[2],b[2])-max(a[0],b[0])) * max(0,min(a[3],b[3])-max(a[1],b[1]))
    return area > 0 and overlap >= .65*area


def lower_zone(item, zones, inside):
    """Only accept a clearly localized lower edge, including foreshortened stalls."""
    if not item.get("image_size") or not item.get("bbox"):
        return None
    w,h = item["image_size"]
    x,y,r,b = item["bbox"]
    if min(w,h) <= 0 or min(r-x,b-y) < 6:
        return None
    points = [((x+u*(r-x))/w,(y+v*(b-y))/h)
              for v in (.76,.92) for u in (.14,.32,.5,.68,.86)]
    scores = []
    for uid,poly in zones.items():
        xs,ys = zip(*poly)
        if r/w <= min(xs) or x/w >= max(xs) or b/h <= min(ys) or points[0][1] >= max(ys):
            continue
        votes = [inside(p,poly) for p in points]
        if any(votes):
            scores.append((sum(votes),uid,votes[7],(max(xs)-min(xs))*w,(max(ys)-min(ys))*h))
    scores.sort(reverse=True)
    if not scores or (len(scores)>1 and scores[1][0] >= 3):
        return None
    n,uid,center,sw,sh = scores[0]
    if center and n >= 6 and .12*sw <= r-x <= 1.65*sw and .12*sh <= b-y <= 3.5*sh:
        return uid
    return None


def distinct(a,b):
    """Separated bottom centres in two distinct stalls can belong to overlapping cars."""
    first,second = a.get("lower_uid"),b.get("lower_uid")
    if not first or not second or first == second:
        return False
    x,y,r,s = a["bbox"]
    u,v,m,n = b["bbox"]
    return (abs(x+r-u-m) >= .54*max(r-x,m-u) or abs(s-n) >= .27*max(s-y,n-v))


def fragment_zone(item, zones, inside):
    """Test the visible body against calibrated polygons, not an extrapolated tyre."""
    w,h = item["image_size"]
    x,y,r,b = item["bbox"]
    if min(r-x,b-y) < 6 or item.get("night_verified") is False:
        return None
    points = [((x+u*(r-x))/w,(y+v*(b-y))/h)
              for v in (.34,.53,.72,.91) for u in (.1,.3,.5,.7,.9)]
    ranked = []
    for uid, poly in zones.items():
        xs,ys = zip(*poly)
        if x/w >= max(xs) or r/w <= min(xs) or y/h >= max(ys) or b/h <= min(ys):
            continue
        n = sum(inside(p,poly) for p in points)
        if n:
            ranked.append((n,uid))
    ranked.sort(reverse=True)
    if not ranked or ranked[0][0] < 10 or (len(ranked)>1 and ranked[1][0] >= 4):
        return None
    uid = ranked[0][1]
    poly = zones[uid]
    area = abs(sum(a*d-b*c for (a,b),(c,d) in zip(poly,list(poly[1:])+[poly[0]])))*w*h/2
    if area <= 0 or not .045 <= (r-x)*(b-y)/area <= 1.6:
        return None
    return uid if any(inside(points[i],poly) for i in (7,12,17)) else None


def edge_fragment(item, zones, inside):
    """A narrow sliver can miss the sensor. Require an unambiguous visible strip."""
    x,y,r,b = item["bbox"]
    w,h = item["image_size"]
    if min(r-x,b-y)<4 or item.get("confidence",0)<.30 or item.get("night_verified") is False:
        return None
    points = [((x+u*(r-x))/w,(y+v*(b-y))/h)
              for v in (.60,.77,.94) for u in (.20,.35,.50,.65,.80)]
    choices = []
    for uid,poly in zones.items():
        xs,ys = zip(*poly)
        if r/w <= min(xs) or x/w >= max(xs) or b/h <= min(ys) or points[0][1] >= max(ys):
            continue
        votes = [inside(p,poly) for p in points]
        if sum(votes) >= 3:
            choices.append((uid,votes,(max(xs)-min(xs))*w,(max(ys)-min(ys))*h))
    if len(choices) != 1:
        return None
    uid,votes,sw,sh = choices[0]
    small = min(sw,sh)<=40 and item["confidence"]>=.35
    if not small and min(r-x,b-y)<6:
        return None
    if not (.08*sw <= r-x <= 1.5*sw and .08*sh <= b-y <= 3*sh):
        return None
    if sum(votes)>=9 and votes[7] and votes[12]:
        return uid
    return None


def anchored_track(v,uid,anchor):
    """Use an unchanged tracked box when the sensor vote alone becomes ambiguous."""
    if v.get("zone_candidate") or v.get("lower_uid"):
        return False
    if uid not in (v.get("zone_touched") or ()):
        return False
    if v.get("zone_smoothed") not in (None,uid):
        return False
    return (box_iou(anchor,v.get("bbox")) or 0)>=.75


# Only an already confirmed full-body observation can bridge a missed scan.
# Never advance the evidence clock while holding the previous state.
def evidence_limit(entry, confirmed):
    return 3.5 if confirmed and not entry[4] else 2.5


class StallReview:
    def __init__(self, zones, model, area, inside, boxes, minimum=.35, nikko_labels=None):
        self.zones, self.model, self.area = zones, model, area
        self.inside, self.boxes = inside, boxes
        self.minimum = max(.35,minimum)
        self.nikko = nikko_labels is not None
        self.groups = nikko_groups(zones, nikko_labels) if self.nikko else ((),(),())
        self.detail_keys = frozenset(self.groups[2])
        self.memory_keys = self.detail_keys.union(self.groups[0])
        self.executor = None
        self.job = None
        self.reset()

    def background(self):
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stall-review")
        return self

    def close(self):
        if self.executor:
            self.executor.shutdown(wait=False,cancel_futures=True)

    def reset(self):
        if self.job:
            self.job[0].cancel()
            self.job = None
        self.warning = ""
        self.last = None
        self.pending = {}
        self.confirmed = set()
        self.uncertain = set()
        self.last_hits = set()
        self.visible = []
        self.checked = set()
        self.notes = {}
        self.contacts = {}

        self.focus = ()
        self.focus_cursor = 0
        self.scan_index = 0
        self.views = {}
        self.focused_last = ()
        self.detail_hits = set()
        self.appearance = {}
        self.row_memory = {}
        self.visual_hold = set()
        self.occupied_history = set()
        self.clear_checks = {}
        self.last_clear_scan = None

    def contact_location(self,item):
        if self.nikko and item.get("bbox") and item.get("image_size"):
            touched = item.get("zone_touched")
            if touched is None:
                _,touched,_ = _sensor_options(item,self.zones,self.inside)
            if len(touched)>1:
                uid = lower_band(item,touched,self.zones,self.inside)
                if uid:
                    return uid
        return lower_zone(item,self.zones,self.inside)

    def focus_plan(self):
        row,far,details = self.groups
        if details:
            # Keep the row in context. The fourth pane rotates among the
            # adaptive queue and A-14, without starving A-5/A-8/B-18.
            others = far+tuple(k for k in self.focus if k not in row+details+far)
            extra = (others[self.scan_index%len(others)],) if others else ()
            groups = ([row] if row else [])+[details+extra]
            return groups,len(groups)
        groups = [g for g in (row,far) if g]
        priority = len(groups)
        groups.extend((k,) for k in self.focus if k not in row+far)
        return groups[:2],priority

    def scan(self, frame):
        h,w = frame.shape[:2]
        masked = mask_frame(frame,self.area)
        tiles = review_windows(self.zones,w,h)
        base = len(tiles)
        groups,priority = self.focus_plan()
        priority_end = base+priority
        grid_index = priority_end-1 if self.detail_keys else -1
        if self.detail_keys:
            grid,slots = detail_grid(masked,self.zones,groups[-1])
        for group in groups:
            if len(tiles)==grid_index:
                tiles.append(((0,0,w,h),group))
                continue
            poly = [p for key in group for p in self.zones[key]]
            tiles.append((focused_window(poly,w,h),group))
        # Tiled views can split a bus or an entire truck at both ends. Check
        # the whole masked image independently of tracking and stall locations.
        classes = {"car","vehicle","van","truck","bus"}
        wide = self.model.predict([masked],imgsz=1280,conf=.20,verbose=False)[0]
        detections = [dict(d,image_size=(w,h),_view="wide") for d in
                      self.boxes(wide,w,h,classes,(0,0))]
        detections = filter_detections(detections,self.area)
        checked = set()
        for start in range(0,len(tiles),2):
            batch = tiles[start:start+2]
            crops = [grid if index==grid_index else masked[y:b,x:r].copy()
                     for index,((x,y,r,b),_) in enumerate(batch,start)]
            results = self.model.predict(crops,imgsz=832,conf=.20,verbose=False)
            for idx,(result,((x,y,r,b),ids)) in enumerate(zip(results,batch),start):
                if idx==grid_index:
                    found = self.boxes(result,832,832,classes,(0,0))
                    for d in filter_detections(list(project_details(found,slots,w,h)),self.area):
                        key = d["detail_key"]
                        # Merely seeing the roof of a nearer car in the crop
                        # cannot corroborate the rear stall.
                        lower = self.contact_location(d)
                        if lower==key or (not lower and fragment_zone(d,self.zones,self.inside)==key):
                            detections.append(d)
                    continue
                checked.update(ids)
                found = self.boxes(result,w,h,{"car","vehicle","van","truck","bus"},(x,y))
                for d in filter_detections([dict(d,image_size=(w,h)) for d in found],self.area):
                    left,top,right,bottom = d["bbox"]
                    if ((x and left <= x+2) or (y and top <= y+2)
                            or (r<w and right >= r-2) or (b<h and bottom >= b-2)):
                        continue
                    d["_view"] = (x,y,r,b)
                    if base<=idx<priority_end:
                        _,contacts,_ = _sensor_options(d,self.zones,self.inside)
                        if not contacts.intersection(ids) and lower_zone(d,self.zones,self.inside) not in ids and fragment_zone(d,self.zones,self.inside) not in ids:
                            continue
                        d["focused"] = True
                    elif idx>=base:
                        # The crop itself never decides ownership.
                        if lower_zone(d,self.zones,self.inside)!=ids[0] and fragment_zone(d,self.zones,self.inside)!=ids[0]:
                            continue
                        d["focused"] = True
                    detections.append(d)
        if checked != set(self.zones):
            raise ValueError("全区画の拡大結果がそろいません")
        # 重複タイルの同じ車体をまとめてから、全区画を対象に一対一で照合。
        unique = []
        for d in sorted(detections,key=lambda v:v["confidence"],reverse=True):
            d["lower_uid"] = self.contact_location(d)
            duplicate = next((s for s in unique if (box_iou(d["bbox"],s["bbox"]) or 0) >= .50
                              and not distinct(d,s)),None)
            # A crop only corroborates a car if the same lower edge is
            # supported by its own pixels, independent of the sensor winner.
            detail = d.get("detail_key")
            detail_vote = detail and detail==d.get("lower_uid") and d["confidence"]>=.35
            if duplicate is None:
                d["detail_votes"] = {detail} if detail_vote else set()
                d["views"] = {d["_view"]}
                d["ground_views"] = {d["_view"]} if d["confidence"]>=.30 and d["lower_uid"] else set()
                unique.append(d)
            else:
                duplicate["views"].add(d["_view"])
                if d["confidence"]>=.30 and d["lower_uid"] and d["lower_uid"]==duplicate["lower_uid"]:
                    duplicate["ground_views"].add(d["_view"])
                if detail_vote:
                    duplicate["detail_votes"].add(detail)
                if d.get("focused"):
                    duplicate["focused"] = True
            if (duplicate is not None and d.get("name") in {"bus","truck"} and duplicate.get("name") not in {"bus","truck"}
                  and d["confidence"] >= max(.45,duplicate["confidence"]-.12)):
                duplicate.update(name=d["name"],confidence=d["confidence"])
        for d in unique:
            d["view_count"] = len(d.pop("views"))
            d["ground_count"] = len(d.pop("ground_views"))
            d["detail_votes"] = tuple(sorted(d["detail_votes"]))
            d.pop("_view")
            d["_signature"] = sample_body(frame,d["bbox"])
        return unique

    def observe(self, detections, now, main, statuses):
        self.checked = set(self.zones)
        self.visible = []
        self.notes = {}
        self.contacts = {}
        self.views = {}
        detections = [dict(d) for d in detections]
        for d in detections:
            if self.nikko:
                d["stacked_row"] = True
            if "lower_uid" not in d:
                d["lower_uid"] = self.contact_location(d)
        main = [dict(v,lower_uid=self.contact_location(v)) for v in main]
        # Weak proposals require a separate location and persistence check.
        for d in detections:
            if d["confidence"] < self.minimum:
                self.visible.append(dict(d,zone_candidate=None))
        detections = [d for d in detections if d["confidence"] >= self.minimum]
        joint = set()
        matches = sensor_matches(detections,self.zones,self.inside,joint)
        hits = {}
        touched = set()
        for d,(uid,contact,_) in zip(detections,matches):
            self.visible.append(dict(d,zone_candidate=uid,zone_touched=contact))
            touched.update(contact)
            for key in contact:
                if not uid or uid != key:
                    self.notes.setdefault(key,"区画候補が競合" if not uid and len(contact)>1
                                          else "センサー接触・割当なし" if not uid else "隣接区画に割当")
            if not uid or statuses[uid] in ("occupied","blocked"):
                continue
            # 全景で別の区画を占有中の同一車両を二重計上しない。
            if any(v.get("zone_candidate") not in (None,uid) and
                   (box_iou(d["bbox"],v.get("bbox")) or 0) >= .40 and not distinct(d,v) for v in main):
                self.notes[uid] = "全景と区画が不一致"
                continue
            if any(v.get("zone_candidate")==uid and (v.get("night_verified") is False
                    or v.get("demo_moving") or v.get("departing_space")) for v in main):
                continue
            hits[uid] = d["bbox"]
            self.notes[uid] = "複数車両の一対一照合" if uid in joint else "センサーで照合"
        # Only use fragments where the ordinary sensor has no decisive assignment.
        requests = {}
        reserved = {uid for uid,_,_ in matches if uid}
        for d in self.visible:
            if d["zone_candidate"] or d["confidence"] < max(.20,self.minimum*.55):
                continue
            uid = fragment_zone(d,self.zones,self.inside)
            lower = d["lower_uid"]
            if uid and lower and uid != lower:
                self.notes[uid] = "車体と下部の区画が不一致"
                continue
            if not uid and lower and d["confidence"] >= .30:
                uid = lower
                d["lower_only"] = True
            if not uid:
                uid = edge_fragment(d,self.zones,self.inside)
                if uid:
                    d["edge_only"] = True
            if not uid or uid in reserved or statuses[uid] in ("occupied","blocked"):
                continue
            if any(same_body(d["bbox"],other.get("bbox")) and other.get("zone_candidate") not in (None,uid)
                   and not distinct(d,other) for other in (*main,*self.visible)):
                self.notes[uid] = "同一車両の重複候補"
                continue
            if any(same_body(d["bbox"],v.get("bbox")) and not distinct(d,v) and (v.get("demo_moving")
                   or v.get("departing_space") or v.get("night_verified") is False
                   or v.get("monitored") is False) for v in main):
                continue
            requests.setdefault(uid,[]).append(d)
        partial = set()
        for uid,items in requests.items():
            touched.add(uid)
            if len(items) != 1:
                self.notes[uid] = "同一区画に複数候補"
                continue
            d = items[0]
            d.update(zone_candidate=uid,zone_basis="partial-body")
            hits[uid] = d["bbox"]
            self.notes[uid] = ("車体端で照合" if d.get("edge_only") else
                               "車体下部で照合" if d.get("lower_only") else "部分車体で照合")
            partial.add(uid)
        corroborated_gap = set()
        # Several boxes from one inference do not count as independent views.
        # A weak single-view artefact must not accumulate stationary time.
        for d in self.visible:
            key = d.get("zone_candidate")
            if self.nikko and key in hits and hits[key]==d["bbox"]:
                n = d.get("view_count",1)
                self.views[key] = n
                if d["confidence"] < .48:
                    supported = any(v.get("zone_candidate")==key and v.get("confidence",0)>=.35
                                    and (v.get("stationary") or v.get("demo_stopped"))
                                    and not v.get("departing_space") and not v.get("demo_moving") and v.get("night_verified") is not False
                                    and self.stable(d["bbox"],v["bbox"]) for v in main)
                    # Use a third agreeing crop for a small distant vehicle
                    # only with clear lower-body location and real texture.
                    detail = (key in self.detail_keys and key in d.get("detail_votes",())
                              and d.get("lower_uid")==key and d.get("_signature") is not None
                              and n>=3 and d.get("ground_count",0)>=3 and d["confidence"]>=.35)
                    if not supported and not detail and (n<2 or d["confidence"]<.40):
                        hits.pop(key)
                        prior = self.pending.get(key)
                        if (key in self.detail_keys and prior and d.get("lower_uid")==key
                                and self.stable(prior[3],d["bbox"])
                                and not any(v.get("zone_candidate")==key and
                                            (v.get("demo_moving") or v.get("departing_space")) for v in main)):
                            # Do not count, refresh or relocate a track on this scan.
                            corroborated_gap.add(key)
                        self.notes[key] = "低信頼・追跡の裏付け待ち" if n>=2 else "低信頼・別画像での裏付けなし"
                        touched.add(key)
                    else:
                        partial.add(key)
                        self.notes[key] = "個別拡大を含む3画像で照合" if detail else "低信頼・複数の検出で照合"
            for key in d.get("zone_touched",()):
                self.contacts.setdefault(key,[]).append(d.get("zone_candidate"))
        # Recheck a missed scan against a stationary, independently tracked vehicle.
        # A previously confirmed anchor is required. A stale box alone never counts.
        used_tracks = set()
        for uid in sorted(self.confirmed - hits.keys()):
            if uid not in self.pending or statuses[uid] in ("occupied","blocked"):
                continue
            entry = self.pending[uid]
            if now-entry[1] > evidence_limit(entry,True):
                continue
            candidates = [v for v in main if v.get("zone_candidate") in (None,uid)
                          and v["lower_uid"] in (None,uid)
                          and (v.get("zone_candidate")==uid or v["lower_uid"]==uid
                               or anchored_track(v,uid,entry[3]))
                          and v.get("track_id") not in used_tracks
                          and v.get("track_id") is not None and v.get("confidence",0)>=self.minimum
                          and (v.get("demo_stopped") or v.get("stationary"))
                          and not v.get("demo_moving") and not v.get("departing_space")
                          and v.get("night_verified") is not False and v.get("monitored",True)
                          and self.stable(entry[3],v["bbox"],not entry[4])]
            if len(candidates) != 1:
                continue
            current = candidates[0]
            if anchored_track(current,uid,entry[3]) and any(
                    other != uid and other in self.pending and anchored_track(current,other,self.pending[other][3])
                    for other in self.confirmed):
                continue
            def duplicates_hit(box):
                if not same_body(current["bbox"],box):
                    return False
                other = dict(bbox=box,image_size=current.get("image_size"))
                other["lower_uid"] = lower_zone(other,self.zones,self.inside)
                return not distinct(current,other)
            if not any(duplicates_hit(box) for box in hits.values()):
                used_tracks.add(current["track_id"])
                hits[uid] = current["bbox"]
                self.notes[uid] = "全景の静止車両で再確認"
        groups,_ = self.focus_plan()
        self.focused_last = tuple(dict.fromkeys(k for group in groups for k in group))
        self.detail_hits = {k for d in self.visible for k in d.get("detail_votes",())
                            if d.get("zone_candidate")==k}
        self.scan_index += 1
        # Give a zoom-only detection time to pass the stationary test. Keep
        # one place for other disputed stalls instead of starving the queue.
        repeat = [d["zone_candidate"] for d in self.visible if d.get("focused")
                  and d.get("zone_candidate") in hits]
        dedicated = {k for group in self.groups for k in group}
        repeat = [k for k in repeat if k not in dedicated]
        targets = [k for k in self.zones if k not in dedicated and statuses[k] not in ("occupied","blocked") and
                   (k in self.contacts or k in self.pending or k in repeat) and
                   (k not in hits or k in repeat) and k not in repeat[:1]]
        focus = repeat[:1]
        if targets:
            offset = self.focus_cursor % len(targets)
            slots = 2-len(focus)
            focus.extend((targets[offset:]+targets[:offset])[:slots])
            self.focus_cursor = offset+slots
        self.focus = tuple(focus)
        self.last_hits = set(hits)
        old_confirmed = self.confirmed.copy()
        self.confirmed.clear()
        for uid,box in hits.items():
            previous = self.pending.get(uid)
            parked = uid in old_confirmed
            if (not previous or now-previous[1] > evidence_limit(previous,parked)
                    or not self.stable(previous[3],box,parked and not previous[4])):
                self.pending[uid] = (now,now,1,box,uid in partial)
                continue
            first,_,count,anchor,weak = previous
            weak = weak or uid in partial
            self.pending[uid] = (first,now,count+1,anchor,weak)
            if parked or (now-first >= (7 if weak else 5) and count+1 >= (5 if weak else 4)):
                self.confirmed.add(uid)
        for uid in set(self.pending)-set(hits):
            _,last,_,anchor,weak = self.pending[uid]
            parked = uid in old_confirmed
            reassigned = False
            for other,box in hits.items():
                if (box_iou(anchor,box) or 0) < .45:
                    continue
                if any(d.get("zone_candidate")==other and d.get("lower_uid")==other
                       and distinct(dict(bbox=anchor,lower_uid=uid),d)
                       for d in self.visible):
                    continue
                reassigned = True
                break
            if reassigned:
                self.appearance.pop(uid,None)
            if reassigned or now-last > evidence_limit(self.pending[uid],parked) or (weak and uid in touched and uid not in corroborated_gap):
                del self.pending[uid]
            elif parked:
                self.confirmed.add(uid)
        for d in self.visible:
            key = d.get("zone_candidate")
            signature = d.pop("_signature",None)
            if key in hits and d["bbox"] == hits[key]:
                if d.get("focused"):
                    self.notes[key] = "個別拡大・" + self.notes.get(key,"照合")
                if key in self.confirmed and signature is not None:
                    self.appearance[key] = (now,d["bbox"],signature)
        self.uncertain.update(touched)
        self.last = now

    @staticmethod
    def stable(a,b,parked=False):
        dx = (a[0]+a[2]-b[0]-b[2])/2
        dy = (a[1]+a[3]-b[1]-b[3])/2
        # Compare to the original anchor, never to a drifting frame-to-frame box.
        if min(a[2]-a[0],a[3]-a[1]) <= 20 and hypot(dx,dy) <= 1.5:
            return (box_iou(a,b) or 0) >= .40
        return ((box_iou(a,b) or 0) >= (.50 if parked else .60)
                and hypot(dx/(a[2]-a[0]),dy/(a[3]-a[1])) <= (.20 if parked else .16))

    def for_display(self, main, statuses, now):
        """Overlay recent rechecks without injecting synthetic tracks into occupancy."""
        if self.last is None or not 0 <= now-self.last <= 2.5 or self.warning:
            return main
        output = [dict(v) for v in main]
        # Match the live box, not an old image, during a missed scan.
        for uid in self.confirmed:
            if uid in self.last_hits and self.notes.get(uid) != "全景の静止車両で再確認":
                continue
            if statuses.get(uid) != "occupied":
                continue
            anchor = self.pending[uid][3]
            nearby = [d for d in output if d.get("zone_candidate") in (None,uid)
                      and d.get("monitored",True) and d.get("night_verified") is not False
                      and not d.get("departing_space") and not d.get("demo_moving")
                      and d.get("recorded_display_phase") not in ("parking_in","exiting")
                      and d.get("bbox") and self.stable(anchor,d["bbox"],True)]
            if len(nearby)==1:
                nearby[0].update(zone_candidate=uid,zone_basis="held",recorded_display_phase="stopped")
        for d in self.visible:
            uid = d.get("zone_candidate")
            parked = uid in self.confirmed and statuses.get(uid)=="occupied"
            if self.nikko and not parked and (not uid or uid not in self.last_hits or d["confidence"] < .48):
                continue
            if not parked and now-self.last > 1.25:
                continue
            overlap,match = max(((box_iou(d["bbox"],v.get("bbox")) or 0,v)
                                 for v in output), key=lambda item:item[0],default=(0,None))
            if overlap >= .45 and uid and match.get("zone_candidate") not in (None,uid):
                if distinct(d,dict(match,lower_uid=lower_zone(match,self.zones,self.inside))):
                    overlap = 0
            if overlap >= .45:
                if (d.get("name") in {"bus","truck"} and match.get("name") not in {"bus","truck"}
                        and d["confidence"] >= max(.45,match.get("confidence",0)-.12)):
                    match.update(name=d["name"],confidence=d["confidence"])
                if parked and match.get("zone_candidate") in (None,uid) and not match.get("demo_moving"):
                    match.update(zone_candidate=uid,zone_basis=d.get("zone_basis","sensor-overlap"),recorded_display_phase="stopped")
                continue
            if uid and any(v.get("zone_candidate")==uid for v in output):
                continue
            output.append(dict(d,track_id=None,review_only=True,stationary=parked,
                               recorded_display_phase="stopped" if parked else None))
        return output

    def _poll(self, frame, now):
        # Keep only one in-flight image. Results are timed by the original frame.
        if self.job:
            future,stamp = self.job
            if not future.done():
                return None
            self.job = None
            try:
                hits = future.result()
            except Exception as exc:
                self.warning = "拡大判定エラー"
                self.checked.clear()
                self.confirmed.clear()
                print(f"【拡大判定失敗】{exc}",flush=True)
                return None
            if 0 <= now-stamp <= 2.5:
                self.warning = ""
                return hits,stamp
            self.confirmed.clear()
            self.focus = ()
            self.warning = "拡大判定が遅延"
            self.checked.clear()
        if self.last is None or now-self.last >= 1.0:
            self.job = self.executor.submit(self.scan,frame.copy()),now
        return None

    def clear_verified_departure(self,uid):
        self.occupied_history.discard(uid)
        self.uncertain.discard(uid)
        self.appearance.pop(uid,None)
        self.row_memory.pop(uid,None)
        self.clear_checks.pop(uid,None)

    def check_row(self, uid, frame, now, main, states, phase, dark):
        if uid not in self.memory_keys:
            return
        if (dark or self.warning or uid not in self.checked or self.last is None
                or not 0<=now-self.last<=2.5 or phase in ("parking_in","exiting")
                or states[uid]=="blocked" or any(v.get("zone_candidate")==uid and
                    (v.get("demo_moving") or v.get("departing_space")) for v in main)):
            self.row_memory.pop(uid,None)
            return
        if uid in self.confirmed and uid in self.last_hits and uid in self.appearance:
            self.row_memory[uid] = self.appearance[uid]
        if states[uid]=="occupied" or uid in self.confirmed or uid not in self.row_memory:
            return
        stamp,box,ref = self.row_memory[uid]
        if now-stamp>25 or now<stamp:
            self.row_memory.pop(uid,None)
            return
        front = [v["bbox"] for v in (*main,*self.visible) if v.get("bbox")
                 and v.get("zone_candidate") not in (None,uid)
                 and v.get("confidence",0)>=.35 and v.get("night_verified") is not False]
        # A shifted assignment of the very same box is not occlusion.
        if any(self.stable(box,other) for other in front):
            self.row_memory.pop(uid,None)
            self.appearance.pop(uid,None)
            return
        if uid in self.detail_keys and unchanged(frame,box,ref):
            self.visual_hold.add(uid)
            self.notes[uid] = "個別拡大・直前の車体画像が一致"
        elif visible_remainder(frame,box,ref,front):
            self.visual_hold.add(uid)
            self.notes[uid] = "手前の車両を除き、奥の車体と一致"
        elif not unchanged(frame,box,ref):
            self.row_memory.pop(uid,None)
            self.appearance.pop(uid,None)

    def apply(self, frame, now, main, statuses, phases, dark=False, departures=()):
        if self.last is not None and now < self.last:
            self.reset()
        if self.last is not None and now-self.last > 3.5:
            self.confirmed.clear()
            self.checked.clear()
        if dark:
            if self.job:
                self.job[0].cancel()
                self.job = None
            self.pending.clear()
            self.checked.clear()
            self.confirmed.clear()
            self.last_hits.clear()
            self.visible.clear()
            self.notes.clear()
            self.contacts.clear()
            self.appearance.clear()
            self.clear_checks.clear()
            self.focus = ()
            self.focused_last = ()
            self.last = None
        elif self.executor:
            result = self._poll(frame,now)
            if result is not None:
                self.observe(*result,main,statuses)
        elif self.last is None or now-self.last >= 1.0:
            self.observe(self.scan(frame),now,main,statuses)
        self.visual_hold.clear()
        if self.warning or not self.checked:
            self.appearance.clear()
            self.clear_checks.clear()
        for uid,entry in list(self.pending.items()):
            expired = now-entry[1] > evidence_limit(entry,uid in self.confirmed)
            conflict = False
            for v in main:
                target = v.get("zone_candidate")
                moving = v.get("departing_space") or v.get("demo_moving")
                if moving and target == uid:
                    conflict = True
                    break
                overlaps = (same_body(entry[3],v.get("bbox")) if entry[4] else
                            (box_iou(entry[3],v.get("bbox")) or 0) >= .40)
                if not overlaps:
                    continue
                if target not in (None,uid) and v.get("image_size"):
                    old = dict(bbox=entry[3],image_size=v["image_size"])
                    old["lower_uid"] = self.contact_location(old)
                    if old["lower_uid"] == uid and distinct(old,dict(v,lower_uid=self.contact_location(v))):
                        continue
                if moving or v.get("night_verified") is False or target not in (None,uid):
                    conflict = True
                    break
            if conflict:
                self.appearance.pop(uid,None)
            if expired or conflict:
                self.notes[uid] = "確認期限超過" if expired else "移動・区画競合"
                self.pending.pop(uid,None)
                self.confirmed.discard(uid)
        fresh_scan = self.last is not None and self.last != self.last_clear_scan
        self.last_clear_scan = self.last
        for uid in self.zones:
            phase = phases.get(uid) if phases is not None else None
            if uid in departures:
                self.row_memory.pop(uid,None)
            else:
                self.check_row(uid,frame,now,main,statuses,phase,dark)
            if uid in departures or phase=="exiting" or statuses[uid] in ("occupied","blocked"):
                self.pending.pop(uid,None)
                self.confirmed.discard(uid)
                self.appearance.pop(uid,None)
                self.clear_checks.pop(uid,None)
                if uid in departures or phase=="exiting":
                    self.occupied_history.discard(uid)
                if statuses[uid]=="occupied" or uid in departures:
                    self.uncertain.discard(uid)
                continue
            if uid in self.appearance and uid not in self.visual_hold:
                stamp,box,ref = self.appearance[uid]
                # Never refresh the deadline from pixel similarity alone.
                if (now-stamp>8 or (uid in self.pending and not self.stable(box,self.pending[uid][3],True))
                        or any((v.get("demo_moving") or v.get("departing_space")
                        or v.get("night_verified") is False or v.get("zone_candidate") not in (None,uid))
                        and (v.get("zone_candidate")==uid or same_body(box,v.get("bbox"))) for v in main)
                        or (uid not in self.confirmed and not unchanged(frame,box,ref))):
                    self.appearance.pop(uid,None)
                elif uid not in self.confirmed:
                    self.visual_hold.add(uid)
                    self.notes[uid] = "車体画像が一致・一時保持"
            # A transient contact cannot permanently suppress a verified vacancy.
            # Never create a vacancy from missing detections or erase a parked car.
            clear = (statuses[uid]=="available" and uid in self.uncertain
                     and uid not in self.occupied_history and uid in self.checked
                     and uid not in self.pending and uid not in self.contacts
                     and not any(v.get("zone_candidate")==uid or uid in (v.get("zone_touched") or ())
                                 for v in main))
            if not clear:
                self.clear_checks.pop(uid,None)
            elif fresh_scan:
                first,last,n = self.clear_checks.get(uid,(self.last,self.last,0))
                if self.last-last>2.5:
                    first,n = self.last,0
                self.clear_checks[uid] = (first,self.last,n+1)
                if n+1>=3 and self.last-first>=2:
                    self.uncertain.discard(uid)
                    self.notes[uid] = "既知の空きを再確認"
                    self.clear_checks.pop(uid,None)
            if uid in self.confirmed or uid in self.visual_hold:
                self.occupied_history.add(uid)
                self.uncertain.add(uid)
                statuses[uid] = "occupied"
                if phases is not None:
                    phases[uid] = "stopped"
            elif uid in self.uncertain:
                statuses[uid] = "unknown"
                if phases is not None:
                    phases[uid] = "unknown"
