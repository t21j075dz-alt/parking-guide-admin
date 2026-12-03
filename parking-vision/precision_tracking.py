"""Optional sliced inference for the fixed-camera recorded-video experiment.

The separate detector never shares the stateful TrackTrack predictor.
Only current-frame tile observations are merged; no cached boxes are detections.
"""
import math
from recall_tracking import iou, same_group, secondary_records, roi_crop

def tile_windows(width,height,grid=2,overlap=.25):
    if width<2 or height<2 or grid<1 or not 0<=overlap<.5:
        raise ValueError("invalid tile geometry")
    tw=min(width,math.ceil(width/(grid-(grid-1)*overlap)))
    th=min(height,math.ceil(height/(grid-(grid-1)*overlap)))
    xs=[round(i*(width-tw)/max(1,grid-1)) for i in range(grid)]
    ys=[round(i*(height-th)/max(1,grid-1)) for i in range(grid)]
    return list(dict.fromkeys((x,y,x+tw,y+th) for y in ys for x in xs))

def append_tiles(base,tiles):
    out=[dict(d) for d in base]
    for candidate in sorted(tiles,key=lambda x:x["confidence"],reverse=True):
        # Prefer existing tracked observations and preserve trained masks.
        # Do not fuse two nearby cars merely by center distance.
        matches=[old for old in out if same_group(candidate["name"],old["name"]) and
                 iou(candidate["bbox"],old["bbox"])>=.50]
        if matches:
            if len(matches)==1 and matches[0].get("track_id") is None and float(candidate["confidence"])>=.55:
                matches[0]["recall_seed"]=True
            continue
        out.append(dict(candidate, detection_source="tile", recall_seed=True))
    return out

def detect_tiles(model,frame,roi,imgsz=960,grid=2):
    cropped,offset=roi_crop(frame,roi)
    h,w=cropped.shape[:2]
    windows=tile_windows(w,h,grid)
    patches=[cropped[y1:y2,x1:x2] for x1,y1,x2,y2 in windows]
    results=model.predict(patches,imgsz=imgsz,conf=.20,iou=.65,
                          max_det=300,verbose=False)
    output=[]
    for (x1,y1,x2,y2),result in zip(windows,results):
        for record in secondary_records(result,frame.shape,(x1+offset[0],y1+offset[1]),
                                        include_people=True):
            a,b,c,d=record["bbox"]
            # Ignore clipped boxes along internal seams; overlapping tiles
            # can provide the complete object instead.
            if ((x1>0 and a<=x1+offset[0]+2) or
                (y1>0 and b<=y1+offset[1]+2) or
                (x2<w and c>=x2+offset[0]-2) or
                (y2<h and d>=y2+offset[1]-2)):
                continue
            record["track_id"]=None
            output.append(record)
    return output
