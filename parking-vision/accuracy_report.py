"""区画別の照合用CSV。画像、ナンバー、認証情報は含めない。"""
import csv
from datetime import datetime
import os
from pathlib import Path
import shutil

from zone_labels import short_label, OBJECT_NAMES

FILE = "accuracy.csv"
STATUS = {"occupied":"駐車中", "available":"空き", "blocked":"障害物", "unknown":"未確認"}
PHASE = {"parking_in":"入庫中","exiting":"出庫中","stopped":"停車中","available":"空き","unknown":"未確認"}
HEADER = ("記録日時","入力","カメラ","周回","経過秒","記録区分","区画ID","区画名","判定結果","録画動作",
          "判定の内訳","検出候補","候補信頼度","拡大確認回数","位置安定秒","目視正解","調査メモ","区画照合の詳細","最終照合からの秒数（拡大処理時点）","センサー接触候補数","接触候補の割当先","個別拡大の対象","空き判定の根拠","照合画像数","検出枠（左 上 右 下）","重点区画の個別照合")


def safe(value):
    text = str(value)
    return "'"+text if text.lstrip().startswith(("=", "+", "-", "@")) else text


class AccuracyReport:
    def __init__(self, folder, control, config, zones, source):
        self.control = Path(control) if control else None
        self.path = Path(folder)/"区画別_精度診断.csv"
        self.zones = zones
        self.ids = list(dict.fromkeys([*zones,*config.get("space_uids",[])]))
        self.names = config.get("space_labels") or {}
        self.camera = safe(config.get("camera_id",""))
        self.source = source
        self.last = self.latest = None
        self.stream = self.path.open("w", encoding="utf-8-sig", newline="")
        self.writer = csv.writer(self.stream)
        self.writer.writerow(HEADER)

    def observe(self, seconds, cycle, statuses, phases, vehicles, review, dark=False, vacancy=None):
        self.vacancy_notes = dict(vacancy.decisions) if vacancy is not None else None
        held = (review.confirmed - review.last_hits) | review.visual_hold if review else set()
        signature = (cycle,tuple((statuses.get(k), (phases or {}).get(k), k in held) for k in self.ids))
        key = (seconds,signature)
        # Keep the last observation for the final record even on a short run.
        self.latest = (key,dict(statuses),dict(phases or {}),vehicles,review,dark)
        if not self.last or self.last[1]!=signature or seconds-self.last[0]>=1:
            self.emit("開始" if not self.last else "変化" if self.last[1]!=signature else "定期")

    def emit(self, event):
        key,states,phases,vehicles,review,dark = self.latest
        seconds,(cycle,_) = key
        prefix = [datetime.now().astimezone().isoformat(timespec="seconds"),self.source,
                  self.camera,cycle,f"{seconds:.3f}",event]
        candidates = {}
        for d in vehicles:
            uid = d.get("zone_candidate") or d.get("zone_smoothed")
            if uid and d.get("confidence",0) >= candidates.get(uid,{}).get("confidence",0):
                candidates[uid] = d
        supplemental = {d["zone_candidate"]:d for d in review.visible if d.get("zone_candidate")} if review and not review.warning and review.checked else {}
        for uid in self.ids:
            state = states.get(uid,"unknown")
            result = STATUS.get(state,"未確認") if uid in self.zones else "未登録"
            pending = review.pending.get(uid) if review and not review.warning and (uid in review.last_hits or uid in review.confirmed) and uid in review.checked else None
            item = candidates.get(uid,{})
            if review and uid in review.views and uid in supplemental:
                item = supplemental[uid]
            count = duration = ""
            if pending:
                item = supplemental.get(uid,item)
                count,duration = pending[2],round(pending[1]-pending[0],3)
            evidence = ""
            if self.vacancy_notes is not None and uid in self.zones:
                evidence = self.vacancy_notes.get(uid, "空き基準未設定" if state=="unknown" else "")
            if uid not in self.zones:
                reason = "区画座標なし"
            elif state == "blocked":
                reason = "障害物"
            elif review and uid in review.visual_hold:
                reason = review.notes.get(uid) or "車体画像が一致・一時保持"
            elif pending and uid in review.confirmed:
                reason = "部分検出" if pending[4] else "拡大検出"
                if uid not in review.last_hits:
                    reason += "・一時保持"
                if state != "occupied":
                    reason += "・最終判定待ち"
            elif state == "occupied":
                reason = "通常判定・状態保持を含む"
            elif state=="available":
                reason = evidence or ("既知の空き・出庫後" if self.source=="録画" else "空き確認済み")
            elif self.source == "静止画":
                reason = "静止画のため未確定"
            elif review and (dark or review.warning):
                reason = "暗所のため拡大保留" if dark else review.warning
            elif pending:
                reason = "部分検出・継続確認中" if pending[4] else "拡大検出・継続確認中"
            elif evidence and state=="unknown":
                reason = evidence
            elif item:
                reason = "区画候補あり・未確定"
            elif review and uid in review.uncertain:
                reason = "接触履歴あり・現在未確定"
            else:
                reason = "区画に対応する候補なし"
            note = ""
            contact_count = assigned = focused = ""
            if review and not dark and not review.warning and uid in review.checked:
                note = review.notes.get(uid,"")
                focused = "対象" if uid in review.focused_last else ""
                contacts = review.contacts.get(uid,[])
                contact_count = len(contacts)
                assigned = "、".join(sorted(short_label(k,self.names) if k else "未割当" for k in contacts))
            if note.startswith("低信頼・") and state=="unknown":
                reason = "低信頼・継続確認中" if pending else "低信頼・判定保留"
            elif note.startswith("低信頼・") and pending and uid in review.confirmed:
                reason = "複数検出で確認"
            age = round(max(0,review.last-pending[1]),3) if pending and review.last is not None else ""
            views = review.views.get(uid,"") if review and uid in review.checked and not review.warning else ""
            box = " ".join(str(round(x)) for x in item.get("bbox",()))
            detail = ""
            if review and uid in getattr(review,"detail_keys",()) and uid in review.checked and not review.warning and not dark:
                detail = "車体下部が一致" if uid in review.detail_hits else "車体下部の一致なし"
            self.writer.writerow(prefix+[safe(uid),safe(short_label(uid,self.names)),result,
                PHASE.get(phases.get(uid),""),safe(reason),OBJECT_NAMES.get(item.get("name"),""),
                item.get("confidence",""),count,duration,"","",safe(note),age,contact_count,safe(assigned),focused,safe(evidence),views,safe(box),detail])
        self.stream.flush()
        self.last = key

    def close(self):
        try:
            if self.latest and self.latest[0]!=self.last:
                self.emit("終了")
        finally:
            self.stream.close()
        if self.last and self.control:
            target = self.control/FILE
            try:
                os.link(self.path,target)
            except OSError:
                temp = target.with_suffix(".tmp")
                shutil.copyfile(self.path,temp)
                temp.replace(target)
        if self.last:
            print(f"【区画別の診断CSV】{self.path}",flush=True)
