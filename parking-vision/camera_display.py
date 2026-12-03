"""Shared camera overlay; display only, no changes to detection or occupancy."""
from collections import Counter
import math

BG=(24,29,38)
WHITE=(245,245,245)
MUTED=(185,195,205)
CAR=(235,205,65)
HELD=(0,180,255)
GRAY=(160,165,175)
STATES={"available":(75,205,95),"occupied":(35,155,255),"blocked":(80,85,245),"unknown":GRAY}
FOOTER=176

def intersects(a,b,gap=3):
    return a[0]<b[2]+gap and a[2]+gap>b[0] and a[1]<b[3]+gap and a[3]+gap>b[1]

def place_label(anchor,size,image_size,used):
    x1,y1,x2,y2=anchor
    w,h=size
    W,H=image_size
    if w>W-4 or h>H-4:
        return None
    for x,y in ((x1,y1-h-4),(x2-w,y1-h-4),(x1,y2+4),(x2-w,y2+4),
                (x2+4,y1),(x1-w-4,y1),(x1+3,y1+3),(x2-w-3,y2-h-3)):
        x=max(2,min(W-w-2,int(x)))
        y=max(2,min(H-h-2,int(y)))
        rect=(x,y,x+w,y+h)
        if not any(intersects(rect,r) for r in used):
            return rect
    return None

def clip_box(box,w,h):
    if box is None or len(box)!=4 or not all(math.isfinite(float(v)) for v in box):
        return None
    a,b,c,d=map(int,box)
    a,c=max(0,min(w-1,a)),max(0,min(w-1,c))
    b,d=max(0,min(h-1,b)),max(0,min(h-1,d))
    return (a,b,c,d) if c>a and d>b else None

def group(name):
    name=str(name).lower()
    if name in {"car","truck","bus","van","vehicle"}:
        return "CAR"
    if name in {"bicycle","motorcycle","tricycle","awning_tricycle"}:
        return "BIKE"
    if name in {"person","pedestrian","people"}:
        return "PERSON"
    return "OBJECT"

def render(frame,zones,statuses,vehicles,obstacles,*,phases=None,demo_phases=None,
           title="YOLO ANALYSIS",subtitle="",cuboids=(),mode="compact",cv2=None,
           parking_timers=None,display_clock=0.,held_vehicles=()):
    if cv2 is None:
        import cv2
    if mode not in ("compact","detail","clean"):
        raise ValueError("unknown display mode")
    h,w=frame.shape[:2]
    ui_scale=max(1.,min(2.4,w/960.))
    def dy(offset):
        return h+round(offset*ui_scale)
    footer=round(FOOTER*ui_scale)
    view=cv2.copyMakeBorder(frame.copy(),0,footer,0,0,cv2.BORDER_CONSTANT,value=BG)
    from japanese_display import OverlayText
    painter=OverlayText(cv2,frame,w,ui_scale=ui_scale)
    aa=cv2.LINE_AA
    phases=phases or {}
    demo_phases=demo_phases or {}
    parking_timers=parking_timers or {}
    used=[]
    labels=[]
    rows=[]
    omitted=0
    def text(s,x,y,color=WHITE,max_width=None,translated=False):
        s=str(s) if translated else painter.translate(s)
        limit=w-x-5 if max_width is None else max_width
        if limit<=0:
            return
        if painter.measure(s)[0]>limit:
            while s and painter.measure(s+"...",)[0]>limit:
                s=s[:-1]
            s=s+"..." if s else ""
        if s:
            painter.draw(view,s,x,y,color)
    def bracket(box,color):
        x1,y1,x2,y2=box
        dx=max(1,min(16,(x2-x1)//3))
        dy=max(1,min(16,(y2-y1)//3))
        for x,y,sx,sy in ((x1,y1,1,1),(x2,y1,-1,1),(x2,y2,-1,-1),(x1,y2,1,-1)):
            cv2.line(view,(x,y),(x+sx*dx,y),color,2,aa)
            cv2.line(view,(x,y),(x,y+sy*dy),color,2,aa)
    for uid,polygon in sorted(zones.items()):
        pts=[(int(x*w),int(y*h)) for x,y in polygon]
        if len(pts)<3:
            continue
        color=STATES.get(statuses.get(uid,"unknown"),GRAY)
        for a,b in zip(pts,pts[1:]+pts[:1]):
            cv2.line(view,a,b,color,1,aa)
        if mode!="clean":
            xs,ys=zip(*pts)
            name=str(uid).removeprefix("space_")
            if mode=="detail":
                state={"available":"FREE","parking_in":"IN","stopped":"STOP","exiting":"OUT","unknown":"?"}.get(demo_phases.get(uid),"")
                if state:
                    name+=" "+state
            labels.append((2,name,(min(xs),min(ys),max(xs),max(ys)),color))
    cuboid_by_id={c["track_id"]:c for c in cuboids}
    seen=set()
    for is_vehicle,items in ((True,list(vehicles)+list(held_vehicles)),(False,obstacles)):
        for d in items:
            box=clip_box(d.get("display_bbox") or d.get("bbox"),w,h)
            if box is None:
                continue
            cat=group(d.get("name",""))
            ident=d.get("track_id")
            color={"CAR":CAR,"BIKE":(220,135,210),"PERSON":(65,220,255),"OBJECT":(85,95,245)}[cat]
            uncertain=(is_vehicle and (d.get("monitored") is False or d.get("night_verified") is False)) or d.get("near_vehicle")
            if uncertain:
                color=GRAY
            if d.get("tracking_held"):
                color=HELD
            c=cuboid_by_id.get(ident) if is_vehicle and ident is not None else None
            if c is not None:
                seen.add(ident)
                geometry="HELD" if c["kind"].startswith("held") else "3D EST" if c["kind"]=="calibrated-estimate" else "3D ILL"
                color=HELD if geometry=="HELD" else color
            else:
                geometry=""
                if mode!="clean":
                    bracket(box,color)
            prefix={"CAR":"V","BIKE":"B","PERSON":"P","OBJECT":"O"}[cat]
            short=prefix+str(ident) if ident is not None else cat
            if cat=="PERSON" and not is_vehicle and not d.get("person_confirmed"):
                short="P?"
            conf=d.get("confidence")
            confidence=f"{float(conf):.0%}" if conf is not None else "-"
            zone=d.get("demo_zone") or d.get("zone_candidate") or d.get("zone_smoothed") or "-"
            phase=str(phases.get(ident,"-")).upper()
            note=geometry or ("LOCK?" if d.get("parking_position_held") else "HELD" if d.get("tracking_held") else "CHECK" if uncertain else "-")
            if uncertain and geometry:
                note+="?"
            timer=parking_timers.get(ident) if is_vehicle and cat=="CAR" and not uncertain else None
            if timer:
                phase="STOPPED" if demo_phases else "PARKED"
            if mode!="clean":
                label=short+(" "+timer if timer else "")+(" "+geometry if geometry else "")+(" LOCK?" if d.get("parking_position_held") else " HELD" if d.get("tracking_held") else "")+(" ?" if uncertain else "")
                if mode=="detail":
                    label+=" "+confidence
                labels.append((0 if cat in ("PERSON","BIKE") else 1,label,box,color))
            rows.append((short,cat,confidence,str(zone).removeprefix("space_"),phase,timer or "-",note,color))
    for ident,c in cuboid_by_id.items():
        if ident in seen:
            continue
        pts=c["points"]
        box=clip_box([min(p[0] for p in pts)*w,min(p[1] for p in pts)*h,
                      max(p[0] for p in pts)*w,max(p[1] for p in pts)*h],w,h)
        timer=parking_timers.get(ident)
        if box and mode!="clean":
            labels.append((1,f"V{ident}"+(" "+timer if timer else "")+" HELD",box,HELD))
        rows.append((f"V{ident}","CAR","-","-","HELD",timer or "-","HELD",HELD))
    for priority,label,anchor,color in sorted(labels,key=lambda t:(t[0],t[2][1],t[2][0],t[1])):
        label=painter.translate(label)
        tw,th,baseline=painter.measure(label)
        rect=place_label(anchor,(tw+12,th+baseline+8),(w,h),used)
        if rect is None:
            omitted+=1
            continue
        used.append(rect)
        x,y,r,b=rect
        cv2.rectangle(view,(x,y),(r-1,b-1),BG,-1,aa)
        cv2.rectangle(view,(x,y),(r-1,b-1),color,1,aa)
        text(label,x+5,y+th+4,max_width=r-x-8,translated=True)
    text(title,8,dy(17))
    text(subtitle,8,dy(34),MUTED)
    if zones:
        counts=Counter(statuses.get(uid,"unknown") for uid in zones)
        for i,(name,key) in enumerate((("FREE","available"),("OCC","occupied"),("BLOCK","blocked"),("CHECK","unknown"))):
            x=4+i*(w-8)//4
            right=4+(i+1)*(w-8)//4-3
            if right>x:
                cv2.rectangle(view,(x,dy(41)),(right,dy(63)),(42,49,60),-1,aa)
                text(f"{name} {counts[key]}",x+4,dy(56),STATES[key],right-x-7)
    else:
        counts=Counter(group(d.get("name","")) for d in vehicles+obstacles)
        text(" | ".join(f"{k} {counts[k]}" for k in ("CAR","BIKE","PERSON","OBJECT")),8,dy(56))
    text(f"DETECTED {len(vehicles)+len(obstacles)} | HELD {len(held_vehicles)} | 3D {len(cuboids)} | LABELS HIDDEN {omitted}",8,dy(78),MUTED)
    # Timed vehicles first; rotate pages of the fixed-height footer by source time.
    rows.sort(key=lambda row:(row[5]=="-",row[0]))
    pages=max(1,(len(rows)+2)//3)
    page=int(max(0.,display_clock)//4)%pages
    cols=(.015,.13,.24,.35,.46,.60,.81,.99)
    for j,row in enumerate([("ID","TYPE","CONF","ZONE","STATE","PARK TIME","NOTE")]+[r[:7] for r in rows[page*3:page*3+3]]):
        for i,value in enumerate(row):
            x=int(w*cols[i]); right=int(w*cols[i+1])
            text(value,x,dy(96+j*17),MUTED if j==0 else WHITE,right-x-4)
    text((f"PAGE {page+1}/{pages} | " if pages>1 else "")+"~ = observed time | HELD/LOCK? = unobserved",8,dy(168),MUTED)
    return view
