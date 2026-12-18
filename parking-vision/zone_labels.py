"""画面上の区画番号。保存してある UID と四隅は変更しない。"""
import re


def short_label(uid, labels):
    value = str(labels.get(uid) or uid)
    return re.sub(r"^space[_ -]?0*(\d+)$", r"\1", value, flags=re.IGNORECASE)


def fitted_label(cv2, points, choices, occupied, width, height):
    """凸四角形の中央で読める文字だけを置く。occupied は描画済みの矩形。"""
    if len(points) < 3:
        return None
    cx = round(sum(x for x, _ in points) / len(points))
    cy = round(sum(y for _, y in points) / len(points))
    for text in choices:
        for scale in (.56, .46, .38):
            x0,y0,x1,y1 = jp_font(round(scale*32)).getbbox(text, stroke_width=1)
            w,h,baseline = x1-x0,y1-y0,1
            x, y = cx - w // 2, cy + h // 2
            left, top, right, bottom = x - 4, y - h - 4, x + w + 4, y + baseline + 3
            if left < 0 or top < 0 or right >= width or bottom >= height:
                continue
            if any(l < right and r > left and t < bottom and b > top for l, t, r, b in occupied):
                continue
            # 文字の四隅が各辺の内側にあることを、辺への投影で確かめる。
            rx, ry = max(cx-left, right-cx), max(cy-top, bottom-cy)
            for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
                nx, ny = ay - by, bx - ax
                if abs(nx*(cx-ax) + ny*(cy-ay)) <= abs(nx)*rx + abs(ny)*ry:
                    break
            else:
                occupied.append((left, top, right, bottom))
                return text, (x, y), scale
    return None


from functools import lru_cache


@lru_cache(maxsize=48)
def jp_font(size):
    from pathlib import Path
    from os import environ
    from PIL import ImageFont
    folder = Path(environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for path in (folder/"meiryo.ttc", folder/"YuGothM.ttc", folder/"msgothic.ttc",
                 "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                 "/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc"):
        try:
            return ImageFont.truetype(str(path), size)
        except OSError:
            continue
    raise RuntimeError("日本語フォントが見つかりません。日本語の追加フォントをインストールしてください。")


@lru_cache(maxsize=384)
def _tile(text, size, color, limit):
    import numpy as np
    from PIL import Image, ImageDraw
    font = jp_font(size)
    x, y, r, b = font.getbbox(text, stroke_width=1)
    tile = Image.new("RGBA", (max(1,r-x), max(1,b-y)))
    ImageDraw.Draw(tile).text((-x,-y), text, font=font, fill=color+(255,),
                              stroke_width=1, stroke_fill=(0,0,0,255))
    if tile.width > limit:
        tile = tile.resize((limit, max(1,round(tile.height*limit/tile.width))))
    return np.asarray(tile)


def jp_line(view, text, pos, size=18, color=(255,255,255)):
    """OpenCVのBGR画像に、文字のある部分だけを合成する。座標は左下。"""
    if not text:
        return
    h,w = view.shape[:2]
    x,y = map(int,pos)
    limit = max(1, w-2*min(max(0,x),12))
    tile = _tile(str(text),int(size),tuple(color),limit)
    th,tw = tile.shape[:2]
    x = max(0,min(x,w-tw))
    y = max(0,min(y-th,h-th))
    dst = view[y:y+th,x:x+tw]
    tile = tile[:dst.shape[0],:dst.shape[1]]
    alpha = tile[:,:,3:4].astype("uint16")
    dst[:] = (tile[:,:,:3]*alpha + dst*(255-alpha)+127)//255


def jp_title(cv2, key, title):
    """Windows版HighGUIの内部名はASCIIのまま、タイトルだけUnicodeで設定。"""
    import sys
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        api = ctypes.windll.user32
        find = api.FindWindowW
        find.argtypes = (wintypes.LPCWSTR,wintypes.LPCWSTR)
        find.restype = wintypes.HWND
        handle = find(None,key)
        if handle:
            set_title = api.SetWindowTextW
            set_title.argtypes = (wintypes.HWND,wintypes.LPCWSTR)
            if set_title(handle,title):
                return
    if hasattr(cv2,"setWindowTitle"):
        cv2.setWindowTitle(key,title)


def jp_show(cv2, key, title, image):
    cv2.imshow(key,image)
    if key not in _shown:
        jp_title(cv2,key,title)
        _shown.add(key)


_shown = set()
OBJECT_NAMES = {"car":"乗用車","truck":"トラック","bus":"バス","van":"バン",
                "vehicle":"車両","motorcycle":"バイク","bicycle":"自転車","person":"歩行者",
                "tricycle":"三輪車","awning_tricycle":"屋根付き三輪車",
                "traffic cone":"カラーコーン","traffic_cone":"カラーコーン","cone":"カラーコーン",
                "shopping_cart":"カート","shopping cart":"カート","cart":"カート","trolley":"カート",
                "barrier":"柵","barricade":"バリケード","bollard":"車止め"}
