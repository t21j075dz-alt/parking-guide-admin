"""Persist normalized ROI for repeatable recorded-video comparisons."""
import json
import math
from pathlib import Path

def validated_polygon(value):
    if value is None:
        return None
    if not isinstance(value,list) or len(value)<3:
        raise ValueError("監視範囲の頂点が不正です")
    points=[]
    for pt in value:
        if not isinstance(pt,(list,tuple)) or len(pt)!=2:
            raise ValueError("監視範囲の座標が不正です")
        x,y=map(float,pt)
        if not all(math.isfinite(v) and 0<=v<=1 for v in (x,y)):
            raise ValueError("監視範囲が画像外です")
        points.append((x,y))
    signed=sum(x*b-y*a for (x,y),(a,b) in zip(points,points[1:]+points[:1]))
    if abs(signed)<1e-6:
        raise ValueError("監視範囲の面積が不足しています")
    return points

def identity(source,shape):
    source=Path(source)
    return {"name":source.name,"bytes":source.stat().st_size,
            "width":int(shape[1]),"height":int(shape[0])}

def load_roi(path,source,shape):
    path=Path(path)
    if not path.is_file():
        return None
    data=json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("source")!=identity(source,shape):
        raise ValueError("保存済み監視範囲は別の動画用です。-RedrawRoiで再設定してください。")
    result={k:validated_polygon(data.get(k)) for k in ("parking","covered")}
    if data.get("approach") is not None:
        result["approach"]=validated_polygon(data["approach"])
    return result

def save_roi(path,source,shape,parking,covered,approach=None):
    path=Path(path)
    data={"source":identity(source,shape),
          "parking":validated_polygon(parking),"covered":validated_polygon(covered)}
    if approach is not None:
        data["approach"]=validated_polygon(approach)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+".tmp")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(path)
