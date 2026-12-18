"""固定カメラの全登録区画を拡大して再検査する。未検出を空きの根拠にはしない。"""
from math import hypot
from concurrent.futures import ThreadPoolExecutor
from detection_area import mask_frame, filter_detections
from vehicle_zone import sensor_matches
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


class StallReview:
    def __init__(self, zones, model, area, inside, boxes, minimum=.35):
        self.zones, self.model, self.area = zones, model, area
        self.inside, self.boxes = inside, boxes
        self.minimum = max(.35,minimum)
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

    def scan(self, frame):
        h,w = frame.shape[:2]
        masked = mask_frame(frame,self.area)
        tiles = review_windows(self.zones,w,h)
        # Tiled views can split a bus or an entire truck at both ends. Check
        # the whole masked image independently of tracking and stall locations.
        classes = {"car","vehicle","van","truck","bus"}
        wide = self.model.predict([masked],imgsz=1280,conf=.23,verbose=False)[0]
        detections = [dict(d,image_size=(w,h)) for d in
                      self.boxes(wide,w,h,classes,(0,0))]
        detections = filter_detections(detections,self.area)
        checked = set()
        for start in range(0,len(tiles),2):
            batch = tiles[start:start+2]
            crops = [masked[y:b,x:r].copy() for (x,y,r,b),_ in batch]
            results = self.model.predict(crops,imgsz=832,conf=.23,verbose=False)
            for result,((x,y,r,b),ids) in zip(results,batch):
                checked.update(ids)
                found = self.boxes(result,w,h,{"car","vehicle","van","truck","bus"},(x,y))
                for d in filter_detections([dict(d,image_size=(w,h)) for d in found],self.area):
                    left,top,right,bottom = d["bbox"]
                    if ((x and left <= x+2) or (y and top <= y+2)
                            or (r<w and right >= r-2) or (b<h and bottom >= b-2)):
                        continue
                    detections.append(d)
        if checked != set(self.zones):
            raise ValueError("全区画の拡大結果がそろいません")
        # 重複タイルの同じ車体をまとめてから、全区画を対象に一対一で照合。
        unique = []
        for d in sorted(detections,key=lambda v:v["confidence"],reverse=True):
            duplicate = next((s for s in unique if (box_iou(d["bbox"],s["bbox"]) or 0) >= .50),None)
            if duplicate is None:
                unique.append(d)
            elif (d.get("name") in {"bus","truck"} and duplicate.get("name") not in {"bus","truck"}
                  and d["confidence"] >= max(.45,duplicate["confidence"]-.12)):
                duplicate.update(name=d["name"],confidence=d["confidence"])
        return unique

    def observe(self, detections, now, main, statuses):
        self.checked = set(self.zones)
        self.visible = []
        # Low-score proposals may be displayed, but never grant occupancy.
        for d in detections:
            if d["confidence"] < self.minimum:
                self.visible.append(dict(d,zone_candidate=None))
        detections = [d for d in detections if d["confidence"] >= self.minimum]
        matches = sensor_matches(detections,self.zones,self.inside)
        hits = {}
        touched = set()
        for d,(uid,contact,_) in zip(detections,matches):
            self.visible.append(dict(d,zone_candidate=uid))
            touched.update(contact)
            if not uid or statuses[uid] in ("occupied","blocked"):
                continue
            # 全景で別の区画を占有中の同一車両を二重計上しない。
            if any(v.get("zone_candidate") not in (None,uid) and
                   (box_iou(d["bbox"],v.get("bbox")) or 0) >= .40 for v in main):
                continue
            if any(v.get("zone_candidate")==uid and (v.get("night_verified") is False
                    or v.get("demo_moving") or v.get("departing_space")) for v in main):
                continue
            hits[uid] = d["bbox"]
        self.last_hits = set(hits)
        self.confirmed.clear()
        for uid,box in hits.items():
            previous = self.pending.get(uid)
            if not previous or now-previous[1]>2.5 or not self.stable(previous[3],box):
                self.pending[uid] = (now,now,1,box)
                continue
            first,_,count,anchor = previous
            self.pending[uid] = (first,now,count+1,anchor)
            if now-first >= 5 and count+1 >= 4:
                self.confirmed.add(uid)
        for uid in set(self.pending)-set(hits):
            if now-self.pending[uid][1]>2.5:
                del self.pending[uid]
        self.uncertain.update(touched)
        self.last = now

    @staticmethod
    def stable(a,b):
        dx = (a[0]+a[2]-b[0]-b[2])/2
        dy = (a[1]+a[3]-b[1]-b[3])/2
        return ((box_iou(a,b) or 0) >= .60
                and hypot(dx/(a[2]-a[0]),dy/(a[3]-a[1])) <= .16)

    def for_display(self, main, statuses, now):
        """Overlay recent rechecks without injecting synthetic tracks into occupancy."""
        if self.last is None or not 0 <= now-self.last <= 2.5 or self.warning:
            return main
        output = [dict(v) for v in main]
        for d in self.visible:
            uid = d.get("zone_candidate")
            parked = uid in self.confirmed and statuses.get(uid)=="occupied"
            if not parked and now-self.last > 1.25:
                continue
            overlap,match = max(((box_iou(d["bbox"],v.get("bbox")) or 0,v)
                                 for v in output), key=lambda item:item[0],default=(0,None))
            if overlap >= .45:
                if (d.get("name") in {"bus","truck"} and match.get("name") not in {"bus","truck"}
                        and d["confidence"] >= max(.45,match.get("confidence",0)-.12)):
                    match.update(name=d["name"],confidence=d["confidence"])
                if parked and match.get("zone_candidate") in (None,uid) and not match.get("demo_moving"):
                    match.update(zone_candidate=uid,zone_basis="sensor-overlap",recorded_display_phase="stopped")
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
            self.warning = "拡大判定が遅延"
            self.checked.clear()
        if self.last is None or now-self.last >= 1.0:
            self.job = self.executor.submit(self.scan,frame.copy()),now
        return None

    def apply(self, frame, now, main, statuses, phases, dark=False, departures=()):
        if self.last is not None and now < self.last:
            self.reset()
        if self.last is not None and now-self.last > 2.5:
            self.confirmed.clear()
            self.checked.clear()
        if dark:
            if self.job:
                self.job[0].cancel()
                self.job = None
            self.pending.clear()
            self.confirmed.clear()
            self.last_hits.clear()
            self.visible.clear()
            self.last = None
        elif self.executor:
            result = self._poll(frame,now)
            if result is not None:
                self.observe(*result,main,statuses)
        elif self.last is None or now-self.last >= 1.0:
            self.observe(self.scan(frame),now,main,statuses)
        for v in main:
            if v.get("departing_space") or v.get("demo_moving"):
                uid = v.get("zone_candidate")
                self.pending.pop(uid,None)
                self.confirmed.discard(uid)
        for uid in self.zones:
            phase = phases.get(uid) if phases is not None else None
            if uid in departures or phase=="exiting" or statuses[uid] in ("occupied","blocked"):
                self.pending.pop(uid,None)
                self.confirmed.discard(uid)
                if statuses[uid]=="occupied" or uid in departures:
                    self.uncertain.discard(uid)
                continue
            if uid in self.confirmed:
                statuses[uid] = "occupied"
                if phases is not None:
                    phases[uid] = "stopped"
            elif uid in self.uncertain:
                statuses[uid] = "unknown"
                if phases is not None:
                    phases[uid] = "unknown"
