"""Verify that the public user app can read this job's actual status rows.
No new privileges, no public access to video or credentials.
"""
import json
import os
from datetime import datetime,timezone
from pathlib import Path
from urllib import parse,request

ALLOWED={"home-test-001","home-video-demo-001","nikko-test-001"}


def public_status(writer, rows):
    if not rows:
        raise ValueError("送信する区画がありません")
    facility=rows[0]["facility_id"]
    if facility not in ALLOWED or any(row["facility_id"]!=facility for row in rows):
        raise ValueError("案内反映対象施設が不正です")
    def read(table, query):
        req=request.Request(writer.url+"/rest/v1/"+table+"?"+parse.urlencode(query),
                            headers={"apikey":writer.key,"Cache-Control":"no-cache"})
        with request.urlopen(req,timeout=4) as res:
            data=json.load(res)
        if not isinstance(data,list):
            raise ValueError("利用者側の応答が不正です")
        return data
    visible=bool(read("parking_live_visibility",{"facility_id":"eq."+facility,
                                                  "is_published":"eq.true","select":"facility_id","limit":1}))
    if not visible:
        return {"visible":False,"confirmed":0,"available":0,"total":len(rows)}
    actual=read("parking_live_status",{"facility_id":"eq."+facility,
                 "select":"space_uid,status,source,camera_id,occupancy_phase,checked_at"})
    by_uid={r.get("space_uid"):r for r in actual}
    count=free=0
    for row in rows:
        got=by_uid.get(row["space_uid"],{})
        fields=["status","source","camera_id"]
        if "occupancy_phase" in row:
            fields.append("occupancy_phase")
        if any(got.get(k)!=row.get(k) for k in fields): continue
        try:
            if datetime.fromisoformat(got["checked_at"].replace("Z","+00:00")) != datetime.fromisoformat(row["checked_at"].replace("Z","+00:00")):
                continue
        except (KeyError,TypeError,ValueError,AttributeError):
            continue
        count+=1
        free+=row["status"]=="available"
    return {"visible":True,"confirmed":count,"available":free,"total":len(rows)}


def set_live_visibility(writer, published, facility):
    """The admin-started actual-camera job controls only the home test site."""
    if facility!="home-test-001":
        raise ValueError("ライブ公開先が研究用施設と一致しません")
    writer._ensure_token()
    req=request.Request(writer.url+"/rest/v1/parking_live_visibility?"+
       parse.urlencode({"facility_id":"eq."+facility}),
       data=json.dumps({"is_published":bool(published)}).encode(),method="PATCH",
       headers={"apikey":writer.key,"Authorization":"Bearer "+writer.access_token,
                "Content-Type":"application/json","Prefer":"return=representation"})
    with request.urlopen(req,timeout=8) as res:
        rows=json.load(res)
    if len(rows)!=1 or rows[0].get("facility_id")!=facility or rows[0].get("is_published")!=bool(published):
        raise ValueError("ライブ案内の公開設定を更新できません。管理者権限を確認してください")


def write_guidance_state(directory,state,**values):
    if directory is None:return
    path=Path(directory)/"guidance.json"
    temp=path.with_suffix(".tmp")
    data={"state":state,"updatedAt":datetime.now(timezone.utc).isoformat(),**values}
    try:
        temp.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        os.replace(temp,path)
    except OSError:
        # The controller may concurrently read on Windows. Next heartbeat retries.
        pass
    finally:
        try:temp.unlink(missing_ok=True)
        except OSError:pass
