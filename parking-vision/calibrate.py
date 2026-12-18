#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外付けWebカメラのライブ映像で駐車枠を登録する。

明るすぎる画像を「暗く加工しただけ」で正しい映像だと誤認しないよう、
露出操作は実際のUSBカメラに対して試みる。カメラが未対応なら明示する。
座標は画面幅・高さの比率で保存するため、元動画とプレビューの解像度が
異なっても一致する。駐車枠が見えなければ保存せず終了できる。
"""
from __future__ import annotations
from zone_labels import jp_title, jp_line

import argparse
import json
from pathlib import Path
import time

import cv2

from camera_exposure import is_valid_manual_exposure, step_manual_exposure
from camera_recording import open_camera
from camera_profiles import capture_preferences
from zone_geometry import normalize_corners
from zone_labels import fitted_label, short_label
from detection_area import validate_area, validate_coverage, display_area


WINDOW = "SlotEditor"


def is_live_source(source):
    """保存動画・静止画は従来の1コマ方式、WebカメラとRTSPはライブ表示。"""
    if isinstance(source, int):
        return True
    if isinstance(source, str):
        return source.isdecimal() or source.lower().startswith(("rtsp://", "rtsps://"))
    return False


def preview_dimensions(width, height, max_width=1200, max_height=740):
    """ウィンドウが画面からはみ出さないよう、縦横比を保って縮小する。"""
    factor = min(1.0, max_width / width, max_height / height)
    return max(1, round(width * factor)), max(1, round(height * factor))


def scale_frame(frame):
    h, w = frame.shape[:2]
    new_w, new_h = preview_dimensions(w, h)
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA) if (new_w, new_h) != (w, h) else frame


def whiteout_ratio(frame):
    """ほぼ全白の画素割合。画像の品質警告に使い、自動補正はしない。"""
    # RGB値が全て250以上の画素は元の細部がほぼ残っていない。
    return float((frame.min(axis=2) >= 250).mean())


def labeled_line(image, label, position, scale=.58):
    """白飛びした背景でも文字が読めるよう、文字の縁を黒で表示する。"""
    jp_line(image,label,position,round(scale*32))


def edit_detection_area(camera, initial, raw_dimensions, live, config, path):
    """Independently edit a camera's polygon without writing slot coordinates."""
    import shutil
    import os
    from datetime import datetime
    from camera_profiles import assert_calibrated_view

    zones={uid:normalize_corners(poly) if len(poly)==4 else poly
           for uid,poly in (config.get("space_zones") or {}).items()}
    if config.get("facility_id")=="nikko-test-001" and config.get("recorded_calibration"):
        from nikko_video_config import assert_shared_view
        assert_shared_view(config,*raw_dimensions)
    elif live:
        assert_calibrated_view(config,*raw_dimensions)
    area=validate_area(config.get("detection_area"))
    frame=initial
    clicked=[]
    frozen=not live
    window="AreaEditor"
    print("【カメラ判定範囲】道路を含まないよう、駐車場の外周を順番にクリック（3〜64点）。")
    print("【Enter】範囲を確定、【Q】保存、【Backspace】1点戻す、【R】解除、【Esc】保存せず中止")
    print("全登録区画を範囲内に含めてください。範囲外は映像の暗い部分になります。")
    def mark(event,x,y,flags,param):
        nonlocal frozen
        if event==cv2.EVENT_LBUTTONDOWN and frame is not None and 0<=x<frame.shape[1] and 0<=y<frame.shape[0] and len(clicked)<64:
            frozen=True
            clicked.append([round(x/max(1,frame.shape[1]-1),5),round(y/max(1,frame.shape[0]-1),5)])

    cv2.namedWindow(window,cv2.WINDOW_AUTOSIZE)
    jp_title(cv2,window,"カメラの判定範囲を設定")
    cv2.setMouseCallback(window,mark)
    while True:
        if live and not frozen:
            ok,newest=camera.read()
            if not ok or newest is None:
                raise ValueError("カメラ映像が途切れたため未保存です")
            if (newest.shape[1],newest.shape[0])!=raw_dimensions:
                raise ValueError("編集中に映像サイズが変わったため未保存です")
            frame=scale_frame(newest)
        h,w=frame.shape[:2]
        view=display_area(frame,area if not clicked else []).copy()
        for uid,polygon in zones.items():
            points=[(round(x*(w-1)),round(y*(h-1))) for x,y in polygon]
            for a,b in zip(points,points[1:]+points[:1]):
                cv2.line(view,a,b,(0,160,255),2,cv2.LINE_AA)
        pts=[(round(x*(w-1)),round(y*(h-1))) for x,y in clicked]
        for a,b in zip(pts,pts[1:]):
            cv2.line(view,a,b,(255,215,0),2,cv2.LINE_AA)
        for n,p in enumerate(pts):
            cv2.circle(view,p,5,(255,215,0),-1)
            labeled_line(view,str(n+1),(p[0]+8,p[1]-8),.45)
        view=cv2.copyMakeBorder(view,0,76,0,0,cv2.BORDER_CONSTANT,value=(24,24,24))
        jp_line(view,f"判定範囲　選択中 {len(clicked)}点 ／ 確定済み {len(area)}点　道路を除き、全区画を囲んでください",(10,h+22))
        jp_line(view,"外周を順にクリック（3〜64点）　Enter 確定　Q 保存して終了　Esc 取消",(10,h+45),16)
        jp_line(view,"Backspace 1点戻す　R 範囲を解除" + ("　スペース 静止・再開" if live else ""),(10,h+68),16)
        cv2.imshow(window,view)
        key=cv2.waitKey(30)&0xFF
        if key==27 or cv2.getWindowProperty(window,cv2.WND_PROP_VISIBLE)<1:
            print("【中止】判定範囲は変更していません")
            return
        if key in (8,127) and clicked:
            clicked.pop()
        if key==ord(" ") and live:
            frozen=not frozen
            if not frozen:clicked.clear()
        if key in (ord("r"),ord("R")):
            clicked.clear()
            area=[]
            print("【範囲解除】Qで保存すると全画面判定に戻ります。Escなら変更しません。")
        if key in (13,10,ord("q"),ord("Q")):
            if clicked:
                try:
                    new=validate_area(clicked)
                    validate_coverage(new,zones)
                except ValueError as exc:
                    print(f"【範囲を修正してください】{exc}")
                    continue
                area=new
                clicked.clear()
                print(f"【設定】判定範囲 {len(area)}点。Qで保存。")
            if key not in (ord("q"),ord("Q")):
                continue
            if area==config.get("detection_area",[]):
                print("【変更なし】判定範囲はそのままです")
                return
            validate_coverage(area,zones)
            # Write only the area; retain calibration metadata and every slot.
            backup=path.with_name("config_backup_detection_area_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f")+".json")
            shutil.copy2(path,backup)
            updated=dict(config,detection_area=area)
            temp=path.with_suffix(".roi.tmp")
            try:
                temp.write_text(json.dumps(updated,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
                os.replace(temp,path)
            finally:
                temp.unlink(missing_ok=True)
            print(f"【保存】判定範囲 {len(area)}点（0点は全画面）。区画設定は変更していません。")
            return


def main():
    parser = argparse.ArgumentParser(description="ライブ映像を見ながら駐車枠を登録")
    parser.add_argument("--config", default="config.json")
    parser.add_argument("--source", help="設定ファイルより優先する動画/カメラ入力")
    parser.add_argument("--detection-area-only", action="store_true", help="既存の駐車枠を変更せず判定範囲のみ設定")
    args = parser.parse_args()
    path = Path(args.config)
    config = json.loads(path.read_text(encoding="utf-8"))
    source = args.source if args.source is not None else config.get("source", 0)
    if isinstance(source, str) and source.isdecimal():
        source = int(source)
    names = [str(uid) for uid in config.get("space_uids", [])]
    space_labels = config.get("space_labels") or {}
    def display_label(uid):
        return {"entry_zone":"入口","exit_zone":"出口","complete":"指定完了"}.get(uid,short_label(uid, space_labels))
    if not names:
        raise SystemExit("【中止】登録する駐車枠IDがありません")

    requested_width, requested_height, requested_fps = capture_preferences(config)
    camera = open_camera(
        cv2, source, config.get("camera_backend", "auto"),
        config.get("camera_manual_exposure"),
        requested_width, requested_height, requested_fps,
    )
    if not camera.isOpened():
        camera.release()
        raise SystemExit("【エラー】外付けWebカメラを開けません。選択した番号を確認してください")

    live = is_live_source(source)
    areas = dict(config.get("space_zones") or {})
    original = dict(areas)
    hide_old = False
    confirm_clear = False
    mode = next((i for i,uid in enumerate(names) if uid not in areas),0)
    phase = "spaces"
    clicked = []
    frame = None
    raw_dimensions = None  # 保存するのは縮小前の実際の映像サイズ
    frozen = not live
    changed = False
    manual = config.get("camera_manual_exposure")
    if not is_valid_manual_exposure(manual):
        manual = None

    # ログは日本語で明示する。OpenCVのputTextは日本語に非対応。
    print("")
    print("========== 駐車区画の設定 ==========")
    if live:
        print("【カメラ】スペースで静止・再開、クリックでも静止します。Pで詳細設定、−／＋で露出調整、Aで自動露出（対応機種のみ）。")
    print("【左クリック4回】四隅を登録（クリックの順番は自由） / 【Backspace】1点戻す / 【R】対象枠を削除")
    print("【Enter / S】次の区画 / 【E】入口範囲 / 【X】出口範囲")
    print("【Q】保存して終了 / 【Esc】今回の変更を保存せず終了")
    print("【注意】画像の見かけだけを暗くしても、白飛びした細部は戻りません。")
    print("")

    def current_name():
        return names[mode] if phase == "spaces" and mode < len(names) else phase

    def mark(event, x, y, flags, param):
        nonlocal frozen
        if confirm_clear or event != cv2.EVENT_LBUTTONDOWN or frame is None:
            return
        if not 0 <= x < frame.shape[1] or not 0 <= y < frame.shape[0]:
            return  # 操作説明の黒帯は区画ではない
        if current_name() == "complete":
            return
        if live and not frozen:
            frozen = True
            print("【映像を静止】4か所をクリックして区画を指定してください。")
        if len(clicked) < 4:
            clicked.append([round(x / frame.shape[1], 5), round(y / frame.shape[0], 5)])

    try:
        # USBカメラの最初の不安定な自動露出を使わない。動画では先頭を使う。
        if live:
            end_warmup = time.monotonic() + .7
            while time.monotonic() < end_warmup:
                ok, newest = camera.read()
                if ok and newest is not None:
                    raw_dimensions = (newest.shape[1], newest.shape[0])
                    frame = scale_frame(newest)
        if frame is None:
            ok, newest = camera.read()
            if not ok or newest is None:
                raise RuntimeError("カメラの映像を取得できません")
            raw_dimensions = (newest.shape[1], newest.shape[0])
            frame = scale_frame(newest)

        if args.detection_area_only:
            edit_detection_area(camera,frame,raw_dimensions,live,config,path)
            return
        cv2.namedWindow(WINDOW, cv2.WINDOW_AUTOSIZE)
        jp_title(cv2,WINDOW,"駐車区画と出入口を登録")
        cv2.setMouseCallback(WINDOW, mark)
        while True:
            if live and not frozen:
                ok, newest = camera.read()
                if not ok or newest is None:
                    raise RuntimeError("【エラー】Webカメラの映像が途切れました。枠の変更は保存していません。")
                raw_dimensions = (newest.shape[1], newest.shape[0])
                frame = scale_frame(newest)

            h, w = frame.shape[:2]
            view = frame.copy()
            positions = [(round(p[0] * w), round(p[1] * h)) for p in clicked]
            occupied = [(x-12, y-34, x+34, y+12) for x, y in positions]
            for uid, polygon in areas.items():
                if (hide_old and polygon is original.get(uid)) or (clicked and uid == current_name()):
                    continue
                if len(polygon) < 3:
                    continue
                points = [(round(p[0] * w), round(p[1] * h)) for p in polygon]
                for a, b in zip(points, points[1:] + points[:1]):
                    cv2.line(view, a, b, (0, 160, 255), 3, cv2.LINE_AA)
                label = fitted_label(cv2, points, [display_label(uid)], occupied, w, h)
                if label:
                    labeled_line(view, *label)

            if clicked:
                for n, p in enumerate(positions):
                    cv2.circle(view, p, 8, (0, 0, 0), 5)
                    cv2.circle(view, p, 6, (0, 225, 255), -1)
                    labeled_line(view, str(n + 1), (p[0] + 12, p[1] - 12), .57)
                for a, b in zip(positions, positions[1:]):
                    cv2.line(view, a, b, (0, 240, 255), 2, cv2.LINE_AA)

            # 画面内を白い文字で埋めない。読みやすい黒い操作帯を下に設置。
            view = cv2.copyMakeBorder(view, 0, 130, 0, 0, cv2.BORDER_CONSTANT, value=(24, 24, 24))
            state = ("静止中" if frozen else "映像表示中") if live else "録画・画像"
            target = display_label(current_name())
            if phase == "spaces":
                target = f"区画 {target}（{mode+1}／{len(names)}）"
            guide = "指定完了　Qで保存してください" if phase == "complete" else f"{target}　四隅をクリック　{len(clicked)}／4点"
            jp_line(view,f"{state}　{guide}",(12,h+26),21)
            jp_line(view,"Backspace 1点戻す　R 対象を削除　Enter 次へ　E 入口　X 出口",(12,h+50),17)
            jp_line(view,"Q 保存して終了　Esc 保存せずに終了" + ("　スペース 静止・再開" if live else ""),(12,h+74),17)
            if live:
                white = whiteout_ratio(frame)
                exposure = "自動・不明" if manual is None else str(manual)
                jp_line(view,f"露出 {exposure}　−／＋ 暗く・明るく　A 自動　P 詳細設定　白飛び {white:.0%}",
                        (12,h+97),16,(0,145,255) if white>.25 else (185,225,190))
            else:
                jp_line(view,"4点を指定すると次へ進みます。変更を残すには最後にQを押してください。",(12,h+97),16)
            count = sum(uid in areas for uid in names)
            toggle = "旧枠を表示" if hide_old else "旧枠を隠す"
            jp_line(view,f"登録済み {count}／{len(names)}　M 次の未登録　H {toggle}　B 前へ　C 全消去",(12,h+122),17)
            if confirm_clear:
                view[h:]=(23,28,65)
                jp_line(view,f"駐車枠を全消去しますか？　登録済み {count}区画",(12,h+33),22)
                jp_line(view,"Enter で先頭から描き直す　Esc で戻る",(12,h+70),20)
                jp_line(view,"区画番号・出入口・判定範囲は残ります。Qで保存するまで元の設定は変わりません。",(12,h+108),16)
            cv2.imshow(WINDOW, view)

            key = cv2.waitKey(30) & 0xFF
            if confirm_clear:
                if key in (13,10):
                    for uid in names:
                        areas.pop(uid,None)
                    clicked.clear()
                    changed = True
                    phase,mode = "spaces",0
                    hide_old = False
                    confirm_clear = False
                elif key == 27:
                    confirm_clear = False
                continue
            if key in (ord("c"),ord("C")):
                confirm_clear = True
                continue
            if key in (ord("h"),ord("H")):
                hide_old = not hide_old
            if key in (ord("m"),ord("M")):
                start = mode+1 if phase=="spaces" else 0
                missing = [(start+k)%len(names) for k in range(len(names))
                           if names[(start+k)%len(names)] not in areas]
                if missing:
                    clicked.clear()
                    mode,phase = missing[0],"spaces"
                else:
                    print("【登録済み】すべての駐車区画に枠があります。")
                continue
            if key in (ord("b"),ord("B")):
                clicked.clear()
                mode = max(0,mode-1) if phase=="spaces" else min(mode,len(names)-1)
                phase = "spaces"
                continue
            if len(clicked) == 4:
                label = current_name()
                try:
                    ordered = normalize_corners(clicked)
                except ValueError as exc:
                    print(f"【登録し直してください】{label}：{exc}")
                    clicked.clear()
                    continue
                areas[label] = ordered
                changed = True
                clicked.clear()
                print(f"【登録】{display_label(label)} [{label}]（四隅を自動で正しい順序に並べました）")
                if phase == "spaces":
                    mode += 1
                    if any(uid not in areas for uid in names):
                        mode = next((mode+k)%len(names) for k in range(len(names))
                                    if names[(mode+k)%len(names)] not in areas)
                    elif mode >= len(names):
                        phase = "entry_zone"
                elif phase == "entry_zone":
                    phase = "exit_zone"
                else:
                    phase = "complete"

            if key in (27,):  # Esc: no save (also no exposure setting save)
                print("【中止】区画と露出の変更は設定ファイルに保存していません")
                return
            if key in (ord("q"), ord("Q")):
                break
            if key == ord(" "):
                if live:
                    frozen = not frozen
                    if not frozen:
                        clicked.clear()  # 違うフレームの点を混ぜない
            if key in (ord("-"), ord("_"), ord("+"), ord("="), ord("["), ord("]")):
                if not live:
                    print("【注意】録画ファイルにはカメラの露出設定を適用できません")
                    continue
                direction = -1 if key in (ord("-"), ord("_"), ord("[")) else 1
                success, value = step_manual_exposure(camera, cv2, manual, direction)
                if success:
                    manual = value
                    config["camera_manual_exposure"] = manual
                    changed = True
                    frozen = False
                    clicked.clear()
                    print(f"【露出変更】カメラの露出 = {manual}（小さい値ほど暗い）")
                else:
                    print("【未対応】このカメラでは露出を直接変更できません。"
                          "Pキーのカメラ詳細設定または付属ソフトで自動露出をOFFにしてください")
            if key in (ord("a"), ord("A")) and live:
                try:
                    accepted = camera.set(cv2.CAP_PROP_AUTO_EXPOSURE, .75)
                except (AttributeError, OSError):
                    accepted = False
                if accepted:
                    manual = None
                    config.pop("camera_manual_exposure", None)
                    changed = True
                    frozen = False
                    clicked.clear()
                    print("【自動露出】カメラに自動露出を要求しました（機器により反映されない場合あり）")
                else:
                    print("【未対応】自動露出を変更できません。Pキーか付属ソフトで操作してください")
            if key in (ord("p"), ord("P")) and live:
                if config.get("camera_backend") == "dshow":
                    print("【詳細設定】カメラのExposure/露出を下げ、AutoをOFFにしてください")
                    try:
                        camera.set(cv2.CAP_PROP_SETTINGS, 0)
                    except (AttributeError, OSError):
                        print("【未対応】詳細設定画面を開けませんでした")
                    frozen = False
                    clicked.clear()
                else:
                    print("【未対応】詳細設定はDirectShowカメラ向けです。"
                          "外付けカメラの付属ソフトまたはWindowsカメラ設定から露出を調整してください")
            if key in (8, 127) and clicked:
                clicked.pop()
            if key in (ord("r"), ord("R")):
                clicked.clear()
                if current_name() in areas:
                    areas.pop(current_name())
                    changed = True
                    print("【削除】対象区画の登録を解除しました")
            if key in (ord("s"), ord("S"), 13):
                clicked.clear()
                if phase == "spaces":
                    mode += 1
                    if mode >= len(names):
                        phase = "entry_zone"
                elif phase == "entry_zone":
                    phase = "exit_zone"
                else:
                    phase = "complete"
            if key in (ord("e"), ord("E")):
                clicked.clear()
                phase = "entry_zone"
            if key in (ord("x"), ord("X")):
                clicked.clear()
                phase = "exit_zone"

        if changed:
            # Range validation happens before touching the config or backup.
            validate_coverage(validate_area(config.get("detection_area")),
                              {uid:poly for uid,poly in areas.items() if uid in names})
            # 上書き前にバックアップ。キャンセル時は一切書き込まない。
            import shutil
            from datetime import datetime
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            backup = path.with_name("config_backup_calibrate_" + stamp + ".json")
            shutil.copy2(path, backup)
            config["space_zones"] = {
                uid: poly for uid, poly in areas.items() if uid in names
            }
            if original != config["space_zones"]:
                config["initially_confirmed_empty_uids"] = [
                    uid for uid in config.get("initially_confirmed_empty_uids",[])
                    if uid in original and original[uid] == config["space_zones"].get(uid)]
                config.pop("initial_empty_verified_at",None)
            for key in ("entry_zone", "exit_zone"):
                if key in areas:
                    config[key] = areas[key]
            # Camo/USB別の正規化座標に、登録時の実画像サイズと入力を記録。
            # 解像度が変わっても縦横比が同じなら利用可能。
            if live and raw_dimensions:
                config["calibration_capture"] = {
                    "width": raw_dimensions[0],
                    "height": raw_dimensions[1],
                    "source": str(source),
                    "kind": str(config.get("camera_kind", "usb")).lower(),
                }
            # 日光の録画専用設定は同じ固定カメラの全動画で共通。
            # 元画像のサイズと校正元の記録を保存する。
            if not live and config.get("facility_id") == "nikko-test-001":
                from nikko_video_config import record_video_calibration
                record_video_calibration(config, source, *raw_dimensions)
            # config.jsonはPythonが読めるUTF-8 BOMなしで保存。
            path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n",
                            encoding="utf-8")
            print(f"【保存】{path} （バックアップ：{backup.name}）")
        else:
            print("【変更なし】既存の区画設定はそのままです")
        print(f"【登録済み】{len(config.get('space_zones', {}))}区画")
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
