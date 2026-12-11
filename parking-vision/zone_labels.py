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
            (w, h), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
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
