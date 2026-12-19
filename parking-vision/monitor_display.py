"""監視用の表示。判定結果、元画像、校正座標には書き込まない。"""
from datetime import datetime
from functools import lru_cache

from detection_area import display_area
from tracking_display import display_state
from zone_labels import OBJECT_NAMES, jp_font, jp_line, short_label

NAVY, PANEL, WHITE, MUTED = (37, 25, 15), (54, 40, 28), (255, 251, 244), (218, 202, 185)
MINT, RED, BLUE, GOLD, GRAY, PURPLE = (176, 232, 76), (106, 101, 255), (255, 178, 68), (86, 203, 255), (205, 197, 187), (255, 161, 218)
STATES = {"available": ("空き", MINT), "occupied": ("駐車中", RED),
          "blocked": ("障害物", PURPLE), "unknown": ("未確認", GRAY)}
MOTION = {"PARKED": ("駐車中", RED), "DRIVING": ("走行中", BLUE),
          "EXITING": ("出庫中", GOLD), "PARKING IN": ("入庫中", GOLD),
          "PARKING IN / CHECKING": ("入庫確認中", GOLD),
          "TWO WHEEL": ("二輪", MINT), "PEDESTRIAN": ("歩行者", WHITE)}


def describe(item, phases, obstacle):
    ident = item.get("track_id")
    if obstacle:
        return ("歩行者", WHITE) if item.get("name") == "person" else ("障害物", PURPLE)
    if item.get("monitored") is False:
        return "範囲外", GRAY
    phase = phases.get(int(ident), "") if ident is not None else ""
    _, state = display_state(item, phase, item.get("recorded_display_phase"))
    if item.get("review_only") and state != "PARKED":
        return "再検出", (245, 226, 105)
    if state == "DRIVING" and (item.get("stationary") or item.get("demo_stopped")
                               or item.get("zone_basis") == "ambiguous-sensor"):
        return "区画確認中", GRAY
    return MOTION.get(state, ("未確認", GRAY))


def details(vehicles, obstacles, phases, labels):
    rows = []
    for obstacle, items in ((False, vehicles), (True, obstacles)):
        for item in items:
            state, _ = describe(item, phases, obstacle)
            uid = item.get("zone_candidate") or item.get("zone_smoothed")
            reason = {"ambiguous-sensor": "候補が重複", "no-sensor-contact": "センサー外"}.get(item.get("zone_basis"))
            space = short_label(uid, labels) if uid and not reason else "—"
            notes = [reason] if reason else []
            for flag, note in (("review_only", "再検出"), ("near_vehicle", "車両付近"),
                               ("id_mask_bridged", "輪郭で補完")):
                if item.get(flag):
                    notes.append(note)
            if item.get("zone_basis") == "partial-body":
                notes.append("部分検出")
            if item.get("night_verified") is False:
                notes.append("夜間未確認")
            if item.get("stationary") or item.get("demo_stopped"):
                notes.append("静止")
            score = item.get("confidence")
            ident = item.get("track_id")
            if item.get("name") == "person" and not item.get("person_confirmed"):
                ident = None
            kind = OBJECT_NAMES.get(item.get("name"), "障害物" if obstacle else "車両")
            rows.append([space, kind, state, str(ident) if ident is not None else "—",
                         f"{float(score):.0%}" if score is not None else "—", "・".join(notes) or "—"])
    return sorted(rows, key=lambda row: (row[0] == "—", row[0], row[3]))


@lru_cache(maxsize=1024)
def measure(text, size):
    x, y, r, b = jp_font(size).getbbox(text, stroke_width=1)
    return r-x, b-y


def label(view, text, x, cy, size, color, limit):
    text = str(text)
    if measure(text, size)[0] > limit:
        text = text[:max(1, int(limit/size*2))]
        while text and measure(text+"…", size)[0] > limit:
            text = text[:-1]
        text += "…"
    jp_line(view, text, (x, cy+measure(text, size)[1]//2), size, color)


def chip_layout(chips, width, height, px):
    """Reserve the original centres first, then offset crowded labels in short steps."""
    placed, retry, anchors = [], [], set()
    d = px(14)
    def place(x,y,a,chip):
        x = min(width-a-1, max(a,x))
        y = min(height-d-1, max(d,y))
        if any(abs(x-u) < a+c+px(3) and abs(y-v) < 2*d+px(3) for u,v,c,_ in placed):
            return False
        placed.append((x,y,a,chip))
        return True
    for chip in chips:
        x,y,text,color = chip
        a = measure(text,px(17))[0]//2+px(10)
        if a > px(64) or height < 2*d or (x,y) in anchors:
            continue
        anchors.add((x,y))
        if not place(x,y,a,chip):
            retry.append((a,chip))
    for a,chip in retry:
        x,y = chip[:2]
        for dx,dy in ((0,-33),(0,33),(-36,-33),(36,33),(36,-33),(-36,33),
                      (-66,0),(66,0),(0,-66),(0,66),(-66,-33),(66,33)):
            if place(x+px(dx),y+px(dy),a,chip):
                break
    return placed


def render(frame, zones, statuses, vehicles, obstacles, phases, labels, area,
           seconds=None, missing=0, review=None, dark=False, still=False):
    import cv2
    h, w = frame.shape[:2]
    width = max(1080, w)
    scale = width/w
    height = round(h*scale)
    def px(n):
        return round(n*width/1280)
    top, bottom = px(84), px(52)
    scene = display_area(frame, area)
    if width != w:
        scene = cv2.resize(scene, (width, height))
    out = cv2.copyMakeBorder(scene, top, bottom, 0, 0, cv2.BORDER_CONSTANT, value=NAVY)
    view = out[top:top+height]
    chips = []
    for obstacle, items in ((False, vehicles), (True, obstacles)):
        for item in items:
            box = item.get("display_bbox") or item.get("bbox")
            if not box or len(box) != 4:
                continue
            x, y, r, b = [max(0, min(end-1, round(v*scale))) for v, end in zip(box, (width,height,width,height))]
            if r <= x or b <= y:
                continue
            _, color = describe(item, phases, obstacle)
            length = min(px(22), (r-x)//4, (b-y)//4)
            pen_width = px(2 if length < px(16) else 3)
            for cx, dx in ((x, length), (r, -length)):
                for cy, dy in ((y, length), (b, -length)):
                    for ink, pen in ((NAVY, pen_width+2), (color, pen_width)):
                        cv2.line(view, (cx,cy), (cx+dx,cy), ink, pen, cv2.LINE_AA)
                        cv2.line(view, (cx,cy), (cx,cy+dy), ink, pen, cv2.LINE_AA)
            if item.get("name") in ("bus", "truck"):
                chips.append(((x+r)//2, y+px(16), OBJECT_NAMES[item["name"]], color))
    vehicle_chips, chips = chips, []
    counts = dict.fromkeys(STATES, 0)
    for uid, poly in zones.items():
        state = statuses.get(uid)
        if state not in STATES:
            state = "unknown"
        counts[state] += 1
        if poly:
            x, y = (round(sum(p[i] for p in poly)*extent/len(poly)) for i, extent in enumerate((width,height)))
            chips.append((x, y, short_label(uid, labels), STATES[state][1]))
    layout = chip_layout(chips+vehicle_chips,width,height,px)
    size, d = px(17), px(14)
    for x,y,a,(cx,cy,_,color) in layout:
        if abs(cx-x)>a or abs(cy-y)>d:
            for ink,weight in ((NAVY,3),(color,1)):
                cv2.line(view,(cx,cy),(x,y),ink,px(weight),cv2.LINE_AA)
            cv2.circle(view,(cx,cy),px(3),color,-1,cv2.LINE_AA)
    for x,y,a,(_,_,text,color) in layout:
        tw, th = measure(text,size)
        cv2.rectangle(view, (x-a,y-d), (x+a,y+d), NAVY, -1)
        cv2.rectangle(view, (x-a,y-d), (x-a+px(4),y+d), color, -1)
        jp_line(view, text, (x-tw//2+px(2), y+th//2), size, WHITE)
    def line(s, x, y, n, color, span):
        label(out, s, px(x), y, px(n), color, px(span))
    recorded = seconds is not None
    accent = GOLD if recorded else MINT
    out[:top, :px(6)] = accent
    source = "静止画" if still else "録画映像" if recorded else "ライブ映像"
    line(source, 24, px(27), 23, accent, 142)
    clock = str(datetime.now().strftime("%H:%M:%S"))
    if recorded:
        t = int(seconds)
        clock = f"{t//3600:02}:{t//60%60:02}:{t%60:02}"
    line(clock, 174, px(27), 21, WHITE, 140)
    note = "駐車・空きの確定なし" if still else "現在の空き状況ではありません" if recorded else "駐車場モニター"
    line(note, 24, px(59), 17, MUTED, 288)
    for i, (key, (title, color)) in enumerate(STATES.items()):
        x = 333+i*150
        out[px(18):px(66), px(x):px(x)+2] = PANEL
        line(title, x+16, px(41), 18, MUTED, 63)
        line(counts[key], x+83, px(40), 32, color, 65)
    line(f"登録 {len(zones)} / {len(zones)+missing} 区画", 950, px(26), 19, WHITE, 318)
    note = f"未登録 {missing} 区画" if missing else "登録済みの区画を集計"
    if review is not None:
        note = review.warning or ("暗所のため拡大確認を保留" if dark else
               f"拡大確認 {len(review.checked)}　追加判定 {len(review.confirmed)}")
        if missing:
            note = f"未登録 {missing}　" + note
    line(note, 950, px(58), 16, GOLD if missing or (review and review.warning) else MUTED, 314)
    cy = top+height+bottom//2
    for x, title, color in [(24,"駐車中",RED),(142,"走行中",BLUE),(260,"入出庫",GOLD),
                            (378,"確認中",GRAY),(496,"再検出",(245,226,105)),(614,"歩行者",WHITE)]:
        cv2.circle(out, (px(x+6), cy), px(6), color, -1, cv2.LINE_AA)
        line(title, x+22, cy, 18, WHITE, 93)
    line("検出候補", 800, cy, 17, MUTED, 95)
    for x, name in [(908,"car"),(1034,"bus"),(1140,"truck")]:
        line(f"{OBJECT_NAMES[name]} {sum(v.get('name') == name for v in vehicles)}", x, cy, 18, WHITE, 128)
    return out


def table(rows, shape, page, recorded):
    import numpy as np
    h, w = shape[:2]
    step = max(30, round(w*.036))
    count = max(1, h//step-2)
    pages = max(1, (len(rows)+count-1)//count)
    page %= pages
    view = np.full(shape, NAVY, dtype=np.uint8)
    title = "録画映像　現在の空き状況ではありません" if recorded else "ライブ映像"
    label(view, f"{title}　　判定詳細　{page+1} / {pages}　　N 次のページ　D 映像に戻る　Q 終了",
          18, step//2, round(w*.016), WHITE, w-36)
    data = [["区画候補","種類","状態","番号","信頼度","判定メモ"]] + rows[page*count:(page+1)*count]
    for i, row in enumerate(data, 1):
        if i%2:
            view[i*step:(i+1)*step] = PANEL
        for text, x, end in zip(row, (2,16,32,49,60,71), (16,32,49,60,71,100)):
            label(view, text, w*x//100, round((i+.5)*step), round(w*.016),
                  MINT if i == 1 else WHITE, w*(end-x-1)//100)
    if not rows:
        label(view, "検出対象なし", 18, round(2.5*step), 20, MUTED, w-36)
    return view
