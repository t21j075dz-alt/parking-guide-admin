"""Japanese overlay text with real glyph measurements and bounded caching.

Only the text patch is blended, not the full camera frame. English fallback
keeps recordings readable if a Japanese system font or Pillow is missing.
"""
from functools import lru_cache
from pathlib import Path
import os
import re
import warnings

TERMS = {
    "RECORDED VIDEO / NOT LIVE": "録画映像（ライブではありません）",
    "YOLO ANALYSIS AT": "YOLO解析",
    "YOLO ANALYSIS": "YOLO解析",
    "SEG TRACK / DRY RUN": "輪郭追跡・検証",
    "SEG TRACK": "輪郭追跡",
    "DRY RUN": "検証",
    "MASK PREVIEW": "輪郭確認",
    "DETECTION": "検出",
    "NO ZONES": "区画設定なし",
    "POSSIBLE HIDDEN": "遮蔽の可能性",
    "PARTIAL CANDIDATE": "車体候補・未確定",
    "ENTRY CANDIDATES": "進入候補",
    "EXIT CANDIDATES": "退出候補",
    "COVERED:": "屋根付き：",
    "VISIBLE": "車両確認",
    "UNKNOWN": "未確認",
    "SEEN": "確認",
    "POSSIBLE": "推定",
    "LABELS HIDDEN": "省略ラベル",
    "PARK TIME": "駐車時間",
    "3D EST": "立体推定",
    "3D ILL": "疑似立体",
    "LOCK?": "位置保持",
    "HELD": "補完中",
    "PARKING_IN": "入庫中",
    "PARKED": "駐車中",
    "STOPPED": "停車中",
    "ENTERING": "進入中",
    "EXITING": "出庫中",
    "EXITED": "退出済",
    "MOVING": "走行中",
    "UNTRACKED": "ID未確定",
    "LOST": "見失い",
    "AVAILABLE": "空き",
    "OCCUPIED": "駐車中",
    "BLOCKED": "障害物",
    "FREE": "空き",
    "OCC": "駐車中",
    "BLOCK": "障害物",
    "CHECK": "確認中",
    "CAR": "車両",
    "BIKE": "二輪",
    "PERSON": "歩行者",
    "OBJECT": "障害物",
    "DETECTED": "検出",
    "TIME": "映像時刻",
    "LOOP": "周回",
    "PAGE": "ページ",
    "TYPE": "種別",
    "CONF": "信頼度",
    "ZONE": "区画",
    "STATE": "状態",
    "NOTE": "補足",
    "IN": "入庫",
    "STOP": "停車",
    "OUT": "出庫",
    "P?": "歩行者?",
    "~ = observed time | HELD/LOCK? = unobserved": "~：観測時間のみ　補完・位置保持：未観測",
    "~ = observed time only | HELD = predicted": "~：観測時間のみ　補完：推定表示",
}
PATTERN=re.compile(r"(?<![A-Za-z0-9_])(?:"+"|".join(re.escape(k) for k in sorted(TERMS,key=len,reverse=True))+r")(?![A-Za-z0-9_])")

def japanese(text):
    return PATTERN.sub(lambda match: TERMS[match.group()],str(text))

@lru_cache(maxsize=8)
def japanese_font(size):
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    windir=Path(os.environ.get("WINDIR",r"C:\Windows"))
    paths=[os.environ.get("PARKING_JAPANESE_FONT",""),
           *(str(windir/"Fonts"/name) for name in ("meiryo.ttc","YuGothM.ttc","msgothic.ttc")),
           "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
           "/usr/share/fonts/opentype/noto/NotoSansCJKjp-Regular.otf",
           "/usr/share/fonts/truetype/takao-gothic/TakaoPGothic.ttf",
           "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc"]
    for path in paths:
        if not path or not Path(path).is_file():
            continue
        try:
            f=ImageFont.truetype(path,size)
            # Reject fonts that draw two distinct kanji as the same tofu glyph.
            if bytes(f.getmask("駐")) != bytes(f.getmask("車")):
                return f
        except (OSError,ValueError):
            continue
    return None

@lru_cache(maxsize=2048)
def glyph_mask(size,text):
    from PIL import Image,ImageDraw
    import numpy as np
    font=japanese_font(size)
    left,top,right,bottom=font.getbbox(text,anchor="ls")
    width=max(1,right-left)
    height=max(1,bottom-top)
    mask=Image.new("L",(width,height))
    ImageDraw.Draw(mask).text((-left,-top),text,font=font,anchor="ls",fill=255)
    return np.asarray(mask),left,top

class OverlayText:
    def __init__(self,cv2,frame,width,ui_scale=1.):
        self.cv2=cv2
        self.scale=(.43 if width<900 else .52)*ui_scale
        self.size=round((13 if width<900 else 15)*ui_scale)
        self.font=(japanese_font(self.size) if hasattr(frame,"dtype") else None)
        if hasattr(frame,"dtype") and self.font is None:
            warnings.warn("日本語フォントが見つかりません。英語表示に切り替えます。",RuntimeWarning,stacklevel=2)
    def translate(self,text):
        return japanese(text) if self.font is not None else str(text)
    def measure(self,text):
        if self.font is None:
            (w,h),baseline=self.cv2.getTextSize(text,self.cv2.FONT_HERSHEY_SIMPLEX,self.scale,1)
            return w,h,baseline
        left,top,right,bottom=self.font.getbbox(text,anchor="ls")
        return max(0,right)-min(0,left),max(0,-top),max(0,bottom)
    def draw(self,frame,text,x,y,color):
        if self.font is None:
            self.cv2.putText(frame,text,(int(x),int(y)),self.cv2.FONT_HERSHEY_SIMPLEX,
                             self.scale,color,1,self.cv2.LINE_AA)
            return
        import numpy as np
        mask,left,top=glyph_mask(self.size,text)
        x=int(x)+left
        y=int(y)+top
        h,w=frame.shape[:2]
        x0,y0=max(0,x),max(0,y)
        x1,y1=min(w,x+mask.shape[1]),min(h,y+mask.shape[0])
        if x1<=x0 or y1<=y0:
            return
        alpha=mask[y0-y:y1-y,x0-x:x1-x].astype(np.float32)[...,None]/255.
        patch=frame[y0:y1,x0:x1]
        patch[:]=(patch*(1-alpha)+np.asarray(color,dtype=np.float32)*alpha).astype(np.uint8)
