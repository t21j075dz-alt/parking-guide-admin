"""Anonymous gate crossings and local, per-camera daily totals. No face matching.
A finite directed segment plus two stable sides is required; appearance/disappearance
is not an entry or exit. Recorded replays never write live totals.
"""
from datetime import datetime, timedelta, timezone
from math import hypot, isfinite
from pathlib import Path
import json
import os
import re
import sqlite3
from zoneinfo import ZoneInfo

JST = timezone(timedelta(hours=9))
def point(value):
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(type(x) not in (int,float) or not isfinite(x) or not 0 <= x <= 1 for x in value)):
        raise ValueError("出入口座標は0〜1の2点座標で指定してください")
    return tuple(value)

def gate_settings(value):
    if not isinstance(value, dict) or value.get("enabled") is not True:
        return None
    a,b,inside = (point(value.get(k)) for k in ("a","b","inside"))
    dx,dy = b[0]-a[0],b[1]-a[1]
    length = hypot(dx,dy)
    if length < .05:
        raise ValueError("出入口ラインが短すぎます")
    sign = (dx*(inside[1]-a[1])-dy*(inside[0]-a[0]))/length
    if abs(sign) < .025:
        raise ValueError("施設内側の点をラインから離してください")
    return {"a":a,"b":b,"inside":inside,"sign":1 if sign>0 else -1}

def parse_time(value):
    if not isinstance(value,str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value):
        return None
    h,m=map(int,value.split(":"))
    return h*60+m

def business_open(operations, now):
    """Follow the admin weekly schedule and explicit closures; unknown is not open."""
    if not isinstance(operations,dict) or operations.get("closed") is True:
        return False
    try:
        zone = JST if operations.get("timeZone","Asia/Tokyo") == "Asia/Tokyo" else ZoneInfo(operations["timeZone"])
        local = now.astimezone(zone)
    except (ValueError, KeyError, TypeError):
        return False
    if local.strftime("%m-%d") in (operations.get("annualClosedDates") or []):
        return False
    for item in operations.get("specialClosures") or []:
        try:
            start=datetime.fromisoformat(item["start"].replace("Z","+00:00"))
            end=datetime.fromisoformat(item["end"].replace("Z","+00:00"))
            if start <= now < end:
                return False
        except (TypeError,ValueError,KeyError,AttributeError):
            continue
    hours = operations.get("weeklyHours")
    if not isinstance(hours,dict):
        return False
    minute=local.hour*60+local.minute+local.second/60
    day=(local.weekday()+1)%7
    for offset in (-1,0):
        for interval in hours.get(str((day+offset)%7),[]) or []:
            if not isinstance(interval,list) or len(interval)!=2:
                continue
            start,end=map(parse_time,interval)
            if start is None or end is None:
                continue
            if end<=start:
                end+=1440
            if start+offset*1440 <= minute < end+offset*1440:
                return True
    return False

class CrossingCounter:
    def __init__(self, gate, deadband=.012, max_gap=2.5):
        self.gate=gate
        self.deadband=deadband
        self.max_gap=max_gap
        self.tracks={}
        self.entered=self.exited=0
        self.current=0

    def signed(self,p):
        a,b=self.gate["a"],self.gate["b"]
        dx,dy=b[0]-a[0],b[1]-a[1]
        return (dx*(p[1]-a[1])-dy*(p[0]-a[0]))/hypot(dx,dy)*self.gate["sign"]

    def crosses_segment(self,p,q):
        s,t=self.signed(p),self.signed(q)
        if s*t>=0:
            return False
        f=s/(s-t)
        x,y=p[0]+f*(q[0]-p[0]),p[1]+f*(q[1]-p[1])
        a,b=self.gate["a"],self.gate["b"]
        dx,dy=b[0]-a[0],b[1]-a[1]
        along=((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)
        return 0 <= along <= 1

    def observe(self, detections, clock, enabled=True):
        events=[]
        confirmed={}
        for d in detections:
            if d.get("name")=="person" and d.get("person_confirmed") and d.get("track_id") is not None and not d.get("near_vehicle"):
                try:
                    confirmed[d["track_id"]]=point(d.get("point"))
                except ValueError:
                    pass
        self.current=len(confirmed)
        if not self.gate or not enabled:
            self.tracks.clear()
            return events
        self.tracks={sid:v for sid,v in self.tracks.items() if 0<=clock-v["last"]<=self.max_gap}
        for sid,p in confirmed.items():
            signed=self.signed(p)
            side=1 if signed>self.deadband else -1 if signed< -self.deadband else 0
            state=self.tracks.setdefault(sid,{"last":clock,"side":0,"point":None,"candidate":0,"n":0,"first":None})
            state["last"]=clock
            if side==0:
                state["candidate"]=0
                state["n"]=0
                continue
            if side==state["side"]:
                state.update(point=p,candidate=0,n=0)
                continue
            if state["candidate"]!=side:
                state.update(candidate=side,n=1,first=p)
                continue
            state["n"]+=1
            if state["n"]<2:
                continue
            if state["side"] and self.crosses_segment(state["point"],state["first"]):
                event="entry" if side==1 else "exit"
                events.append(event)
                if event=="entry": self.entered+=1
                else: self.exited+=1
            state.update(side=side,point=p,candidate=0,n=0)
        return events

DB_PATH=Path(__file__).with_name("reports")/"pedestrian_daily.sqlite3"

def connection(path):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=3)
    db.execute("CREATE TABLE IF NOT EXISTS daily_flow (day TEXT, facility TEXT, camera TEXT, entered INTEGER NOT NULL, exited INTEGER NOT NULL, PRIMARY KEY(day,facility,camera))")
    return db

def save_counts(facility,camera,events,now,path=DB_PATH):
    if not events:
        return
    day=now.astimezone(JST).date().isoformat()
    db=connection(path)
    try:
        with db:
            db.execute("INSERT INTO daily_flow VALUES (?,?,?,?,?) ON CONFLICT(day,facility,camera) DO UPDATE SET entered=entered+excluded.entered,exited=exited+excluded.exited",
                       (day,facility,camera,events.count("entry"),events.count("exit")))
    finally:
        db.close()

def daily_history(facility,camera,path=DB_PATH,days=30):
    if not Path(path).is_file():
        return []
    db=connection(path)
    try:
        return [dict(day=d,entered=i,exited=o) for d,i,o in db.execute(
            "SELECT day,entered,exited FROM daily_flow WHERE facility=? AND camera=? ORDER BY day DESC LIMIT ?",(facility,camera,days))]
    finally:
        db.close()

def write_summary(directory,summary):
    if directory is None:
        return
    path=Path(directory)/"pedestrian.json"
    temp=path.with_suffix(".tmp")
    temp.write_text(json.dumps(summary,ensure_ascii=False),encoding="utf-8")
    try:
        os.replace(temp,path)
    except PermissionError:
        pass

def draw_gate(frame,gate,cv2):
    if not gate:
        return frame
    frame=frame.copy()
    h,w=frame.shape[:2]
    px=lambda p:(int(p[0]*(w-1)),int(p[1]*(h-1)))
    a,b,inner=map(px,(gate["a"],gate["b"],gate["inside"]))
    middle=((a[0]+b[0])//2,(a[1]+b[1])//2)
    cv2.line(frame,a,b,(255,255,255),3,cv2.LINE_AA)
    cv2.arrowedLine(frame,middle,inner,(255,255,255),2,cv2.LINE_AA)
    cv2.putText(frame,"IN",inner,cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2,cv2.LINE_AA)
    return frame
