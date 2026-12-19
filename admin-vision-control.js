(() => {
  "use strict";
  const $ = id => document.getElementById("vision-" + id);
  if (!$("connection")) return;
  if (location.origin !== "http://127.0.0.1:8765") {
    $("connection").textContent = "判定の開始・停止は研究PCから操作してください。";
    const driveConnection=document.getElementById("drive-connection");
    if(driveConnection)driveConnection.textContent="動画アップロード・再生は研究PCのローカル管理者アプリ（http://127.0.0.1:8765）から操作してください。";
    return;
  }
  let token = "", previewUrl = "", busy = false, running = false, approvalId = null, profiles = {};
  let activeProfile = null, fastPreview = false, previewGeneration = 0;
  const screen = $("screen"), expand = $("expand"), toggle = $("detail-toggle");
  const full = () => document.fullscreenElement === screen;
  expand.hidden = !screen.requestFullscreen;
  expand.onclick = async () => {
    try {
      if (full()) await document.exitFullscreen();
      else await screen.requestFullscreen();
    } catch {
      $("action-error").textContent = "全画面に切り替えられません。ブラウザーの設定をご確認ください。";
    }
  };
  document.addEventListener("fullscreenchange", () => {
    expand.textContent = full() ? "全画面を終了" : "全画面表示";
  });
  function setDetails(open) {
    $("detail").hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    toggle.textContent = open ? "詳細を閉じる" : "判定詳細";
  }
  toggle.onclick = () => setDetails($("detail").hidden);
  function updateDetails(rows) {
    toggle.hidden = !Array.isArray(rows);
    const body = $("detail-rows");
    body.replaceChildren();
    if (toggle.hidden) {
      setDetails(false);
      return;
    }
    if (!rows.length) {
      const cell = body.insertRow().insertCell();
      cell.colSpan = 6;
      cell.textContent = "検出対象なし";
    }
    for (const values of rows) {
      const row = body.insertRow();
      for (const value of values) row.insertCell().textContent = value;
    }
  }
  function selectedVacancies() {
    return Array.from($("vacancy-list").querySelectorAll('button[aria-pressed="true"]'), b => b.dataset.uid);
  }
  function showVacancies(pending) {
    const box = $("vacancy"), list = $("vacancy-list");
    const options = pending?.emptyChoices || [];
    const key = options.length ? pending.id : "";
    if (box.dataset.sample === key) return;
    box.dataset.sample = key;
    box.hidden = !key;
    list.replaceChildren();
    list.scrollTop = 0;
    const count = () => {
      $("vacancy-count").textContent = "この場面で選択中　" + selectedVacancies().length + " 区画";
    };
    for (const item of options) {
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.uid = item.uid;
      button.style.cssText = "height:auto;display:grid;gap:4px;padding:5px;border-radius:8px;width:100%";
      const img = document.createElement("img");
      img.alt = "";
      img.style.cssText = "width:100%;height:74px;object-fit:contain;background:#0f172a";
      img.src = "data:image/jpeg;base64," + item.thumbnail;
      const label = document.createElement("span");
      button.append(img, label);
      const select = on => {
        button.setAttribute("aria-pressed", String(on));
        button.style.background = on ? "#00634b" : "#e2e8f0";
        button.style.color = on ? "white" : "#0f172a";
        label.textContent = (on ? "✓ " : "") + item.label;
      };
      select(!!item.checked);
      button.addEventListener("click", () => {
        if (busy) return;
        select(button.getAttribute("aria-pressed") !== "true");
        count();
      });
      list.append(button);
    }
    count();
  }
  function clearPreview() {
    approvalId = null;
    showVacancies(null);
    if (full()) document.exitFullscreen().catch(() => {});
    screen.hidden = true;
    updateDetails(null);
    previewGeneration++;
    $("preview").hidden = true;
    $("preview").removeAttribute("src");
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = "";
  }
  new MutationObserver(() => {
    if (document.body.dataset.adminLocked === "true") {
      fastPreview = false;
      clearPreview();
    }
  }).observe(document.body, {attributes:true, attributeFilter:["data-admin-locked"]});
  async function fetchPreview(generation) {
    const r = await fetch("/api/vision/preview", {headers:{"X-Parking-Admin":token,Authorization:"Bearer "+(await refreshAdminAccess()||"")},cache:"no-store",signal:AbortSignal.timeout(5000)});
    if (!r.ok) return false;
    const blob = await r.blob();
    if (generation !== previewGeneration || document.body.dataset.adminLocked === "true" || !state.remoteAccessToken) return false;
    const next = URL.createObjectURL(blob);
    screen.hidden = false;
    $("preview").src = next; $("preview").hidden = false;
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = next;
    return true;
  }
  async function previewPoll() {
    try {
      if (fastPreview && !busy && !document.hidden && state.remoteAccessToken &&
          document.body.dataset.adminLocked !== "true" && activeProfile === $("profile").value)
        await fetchPreview(previewGeneration);
    } catch (_) { /* Status polling remains independent of transient image errors. */ }
    finally { setTimeout(previewPoll, 125); }
  }
  let zoneChoiceKey="";
  let lastMode = "";
  let lastShownFailure = "";
  let gatePhotoUrl = "", gateStep = 0, gatePhotoReady = false, gatePhotoProfile = "";
  let cameraBusy=false, cameraScanning=false, cameraRows=[], rawId="", rawUrl="", rawGeneration=0;
  let cameraReady=false, cameraProfile="", cameraVisit=false, rawFrameSeen=false;
  let cameraBackends=["dshow","msmf","auto"], cameraDefault="dshow";
  const expected = {usb:"home-test-001",camo:"home-test-001",home_video:"home-test-001",nikko_video:"nikko-test-001"};
  async function api(action, body, timeout=10000) {
    const response = await fetch("/api/vision/" + action, {
      method: body ? "POST" : "GET",
      headers: {"X-Parking-Admin":token, Authorization:"Bearer "+(await refreshAdminAccess()||""), ...(body ? {"Content-Type":"application/json"} : {})},
      ...(body ? {body:JSON.stringify(body)} : {}), cache:"no-store",
      signal:AbortSignal.timeout(timeout)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
    return data;
  }
  function context(register=false) {
    const profile = $("profile").value;
    const layout = typeof getCurrentLayout === "function" ? getCurrentLayout() : null;
    if (!layout || layout.facilityId !== expected[profile]) throw new Error("先に管理マップで対象施設を選択してください");
    const defaults={usb:"home-camera-01",camo:"home-camo-01",home_video:"home-video-camera-01",nikko_video:"nikko-recording-01"};
    const source=profiles[profile]?.cameraId || defaults[profile];
    const range=layout.cameraRanges?.find(c=>c.id===source);
    if(register && layout.cameraRanges && !range?.spaces.length)throw new Error(source+" の監視範囲を設定してください。");
    const spaces = (layout.objects || []).filter(o => o.objectType === "parkingSpace"
      && o.cameraCoverage !== "outside" && (!register || (o.status!=="unavailable" && (!range||range.spaces.includes(o.uid)))));
    const ids = spaces.map(o => o.uid);
    const labels = Object.fromEntries(spaces.map(o => {
      const label = window.ParkingCameraLabels.name(o);
      return [o.uid, /^[A-Za-z0-9_-]{1,48}$/.test(label) ? label : o.uid];
    }));
    if (!ids.length) throw new Error("管理マップに駐車区画を登録してください");
    return {profile, facility:layout.facilityId, ids, labels};
  }
  function sync() {
    $("start-shared").disabled = $("mode").value === "image" || running || busy || driveBusy;
    $("initial-empty-box").hidden=$("profile").value!=="nikko_video"||$("mode").value!=="video";
    $("initial-empty").disabled=running||busy||driveBusy;
    if ($("mode").value !== "live") $("record-people").checked = false;
    $("record-people").disabled = $("mode").value !== "live" || running || busy;
    for (const id of ["start","register","calibrate","detection-area","profile","camera","external","media","mode","loop","gate-enabled","gate-a","gate-b","gate-inside","gate-save","gate-load"]) $(id).disabled = running || busy || driveBusy;
    $("stop").disabled = !running || busy || lastMode === "calibrate" || lastMode === "image";
    $("approve").disabled = busy || !approvalId;
    $("gate-photo").disabled = busy || !gatePhotoReady;
    driveSync();
    cameraSync();
  }
  const reportButton = $("download-report");
  reportButton.addEventListener("click", async () => {
    const id = reportButton.dataset.id;
    if (!id || running) return;
    reportButton.disabled = true;
    try {
      const response = await fetch("/api/vision/accuracy.csv?" + encodeURIComponent(id), {
        headers: {"X-Parking-Admin":token, Authorization:"Bearer "+(await refreshAdminAccess()||"")},
        cache:"no-store"
      });
      if (!response.ok) throw new Error("診断CSVを取得できません。接続状態と対象の判定を確認してください。");
      const data = await response.blob();
      if (id !== reportButton.dataset.id || !state.remoteAccessToken || document.body.dataset.adminLocked === "true") return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(data);
      link.download = "区画別_精度診断_" + id + ".csv";
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    } catch (error) {
      $("action-error").textContent = error.message;
    } finally {
      reportButton.disabled = false;
    }
  });
  async function refresh() {
    const status = await api("status");
    running = status.running;
    const csvId = !running && status.profile === $("profile").value && status.report;
    reportButton.dataset.id = csvId || "";
    $("report").hidden = !csvId;
    $("report-note").textContent = !csvId ? "" :
      (status.exit ? "途中終了までの記録です。" : "") +
      "次の判定・校正を始める前に保存してください。" +
      (status.mode === "image" ? "静止画では駐車を確定できません。" : "録画保存先にも同じCSVがあります。");
    activeProfile = running ? status.profile : null;
    lastMode = status.mode;
    profiles = status.profiles;
    gatePhotoReady = status.gate_preview && status.profile === $("profile").value;
    if (gatePhotoProfile && gatePhotoProfile !== $("profile").value) {
      $("gate-image").hidden = true;
      $("gate-image").style.display = "none";
      gatePhotoProfile = "";
    }
    const p = profiles[$("profile").value];
    initializeCameraProfile(p);
    const people = status.profile === $("profile").value ? status.pedestrian : null;
    $("pedestrian").textContent = people ? (people.recorded ? "録画・周回内" : !people.persistent ? "テスト（保存なし）" : people.business_open ? "営業中" : "営業時間外／未登録") + "｜入 " + people.entered + " / 退 " + people.exited + " / 確認済み歩行者 " + people.visible + (people.configured ? "" : "｜出入口未登録") + (running ? "" : "（最終結果）") : "歩行者集計：未実行";
    $("history").textContent = (p.history || []).length ? "営業日別・このカメラ（直近30記録日）\n" + p.history.map(r=>r.day+"：入 "+r.entered+" / 退 "+r.exited).join("\n") : "営業日別の保存記録なし";
    $("detection-area-status").textContent = p.detectionAreaPoints>=3?"判定範囲：設定済み（"+p.detectionAreaPoints+"点）／範囲外を除外":"判定範囲：未設定（全画面）";
    const choices=p.zoneChoices||[], key=$("profile").value+":"+JSON.stringify(choices);
    if(key!==zoneChoiceKey){
      zoneChoiceKey=key;
      $("initial-empty").replaceChildren(...choices.map(z=>new Option(z.label+" ("+z.uid+")",z.uid)));
    }
    const report=status.guidance;
    const guidanceText={
      waiting:"映像確認・初回送信待ち", local:"ローカル判定（利用者アプリへの反映なし）",
      active:"利用者側で反映確認済み", partial:"一部のみ反映 — カメラ監視範囲・クラウド保存を確認",
      hidden:"公開OFF — 利用者側には反映されません", unverified:"送信後に利用者側の取得を確認できません",
      error:"送信エラー — 認証・権限・通信を確認", stopped:"反映終了（公開OFF）",
      stop_error:"公開OFFを確認できません。空き状況タブで確認してください"
    };
    let summary=guidanceText[report?.state]||(status.publishRequested?(running?"初回送信待ち":"未確認・処理ログを確認"):"未開始");
    if(report&&["active","partial"].includes(report.state)){
      if(!running||Date.now()-Date.parse(report.updatedAt)>20000)summary="最新の利用者側反映を確認できません";
      else summary+="："+report.confirmed+"/"+report.total+"区画（空き "+report.available+"）";
    }
    $("guidance-status").textContent="利用者アプリへの反映："+summary;
    const missing = p.missingZones || [];
    let coverage = p.registered ? p.cameraId + "　校正済み " + p.zones + "／" + (p.targetCount ?? p.zones) + "区画" : "未登録";
    if (missing.length) coverage += "　未登録 " + missing.join("、") + "。「映像上の区画を登録・校正」でMキーを押すと未登録の枠へ移動します。";
    if (p.registered && p.targetIds) {
      try {
        const current = context(true);
        const unlinked = current.ids.filter(id=>!p.targetIds.includes(id));
        if (unlinked.length) coverage += "　カメラ未登録 " + unlinked.map(id=>current.labels[id]).join("、") + "。「選択施設の区画・入力を登録」を実行してください。";
      } catch (e) { coverage += "　" + e.message; }
    }
    $("profile-status").textContent = coverage;
    $("job").textContent = running ? (status.mode === "calibrate" ? "校正実行中：別ウィンドウで区画を登録し、Qで保存／Escで終了してください。" : "実行中：" + status.mode + " / " + status.profile) :
      status.exit === null ? "停止中" : "終了コード：" + status.exit + "（0はプロセス正常終了。公開成功は送信ログを確認）";
    const logText=status.log.join("\n");
    if($("log").textContent!==logText) $("log").textContent=logText;
    if (status.exit !== null && status.exit !== 0 && !running) {
      const failureKey=status.profile+":"+status.mode+":"+status.exit+":"+logText;
      if(failureKey!==lastShownFailure){
        lastShownFailure=failureKey;
        if(!$("action-error").textContent) $("action-error").textContent=
          (status.mode==="calibrate"?"校正":"判定")+"が異常終了しました。処理ログの末尾に原因が表示されています。";
        $("log").closest("details").open=true;
        $("log").scrollTop=$("log").scrollHeight;
      }
    } else lastShownFailure="";
    const nextApproval = status.approval || null;
    if (nextApproval?.id !== approvalId) approvalId = null;
    $("approve").hidden = !nextApproval;
    $("approval-message").textContent = nextApproval?.description || "";
    const eligible = status.preview && status.profile === $("profile").value;
    const nextFast = eligible && running && ["live","video"].includes(status.mode) && !nextApproval;
    if (nextFast !== fastPreview) previewGeneration++;
    fastPreview = nextFast;
    updateDetails(nextFast && state.remoteAccessToken && document.body.dataset.adminLocked !== "true"
      ? people?.monitorRows : null);
    if (eligible) {
      if (!fastPreview && await fetchPreview(previewGeneration))
        approvalId = nextApproval?.id || null;
    } else {
      approvalId = null;
      clearPreview();
    }
    showVacancies(approvalId ? nextApproval : null);
    sync();
  }
  async function act(action, build) {
    if (busy || driveBusy || cameraBusy || cameraScanning) return;
    busy = true; sync();
    $("action-error").textContent = "";
    try {
      const payload = build();
      if (action === "start") { await releaseRaw(false); await closeDrivePlayback(); }
      if (payload.mode === "calibrate") {
        $("log").closest("details").open = true;
        $("job").textContent = "校正画面を起動しています…";
      }
      await api(action, payload);
      await refresh();
    } catch (e) { $("action-error").textContent = e.message; }
    finally { busy = false; sync(); }
  }

  // Raw device preview is separate from YOLO output and never publishes to Supabase.
  function rawVisible() {
    return cameraReady && !!state.remoteAccessToken && document.body.dataset.adminLocked !== "true" &&
      document.body.dataset.adminMode === "camera" && !document.hidden &&
      $("profile").value !== "home_video" && $("profile").value !== "nikko_video" &&
      $("control-panel")?.open;
  }
  function initializeCameraProfile(p) {
    if (cameraProfile === $("profile").value || !cameraBackends.length) return;
    cameraProfile = $("profile").value;
    $("external").checked = false;
    const n = p?.camera;
    $("camera").value = Number.isInteger(n) && n >= 0 ? String(n) : "0";
    $("camera-backend").value = cameraBackends.includes(p?.backend) ? p.backend : cameraDefault;
    cameraRows = [];
    drawCameraRows();
  }
  function cameraSync() {
    const live = !["home_video","nikko_video"].includes($("profile").value);
    const locked = busy || driveBusy || running || cameraBusy || cameraScanning;
    for (const id of ["camera-scan","camera-show","camera-select","camera-backend","camera"])
      $(id).disabled = locked || !cameraReady;
    $("camera-stop").disabled = !rawId || cameraBusy;
    if(cameraBusy || cameraScanning) $("profile").disabled = true;
    $("external").disabled = locked || !rawFrameSeen;
    if (live && (cameraBusy || cameraScanning)) {
      $("register").disabled = $("calibrate").disabled = $("detection-area").disabled = $("start").disabled = $("start-shared").disabled = true;
    }
  }
  function drawCameraRows() {
    const select = $("camera-select");
    select.replaceChildren(new Option("カメラを選択", ""));
    for (const row of cameraRows) {
      select.add(new Option("カメラ "+row.number+" ｜ "+row.width+"×"+row.height+" ｜ "+row.backend.toUpperCase(), String(row.number)));
    }
    select.value = "";
  }
  function clearRawImage() {
    $("camera-frame").hidden = true;
    $("camera-frame").removeAttribute("src");
    $("camera-placeholder").hidden = false;
    if (rawUrl) URL.revokeObjectURL(rawUrl);
    rawUrl = "";
    rawFrameSeen = false;
    $("external").checked = false;
  }
  async function releaseRaw(clear=true) {
    const old = rawId;
    rawId = "";
    rawGeneration++;
    if (clear) clearRawImage();
    else {
      // Starting YOLO releases the source, even when the user's check is retained.
      $("camera-frame").hidden = true;
      $("camera-frame").removeAttribute("src");
      $("camera-placeholder").hidden = false;
      if (rawUrl) URL.revokeObjectURL(rawUrl);
      rawUrl = ""; rawFrameSeen = false;
    }
    if (old) {
      try { await api("cameras/stop", {id:old}, 5000); }
      catch (_) { /* The server releases the source when the lease expires. */ }
    }
  }
  async function doCameraScan() {
    if (cameraBusy || cameraScanning || running || busy || driveBusy || !rawVisible()) return;
    cameraBusy=true; sync();
    try {
      await releaseRaw();
      cameraRows=[]; drawCameraRows();
      $("camera-status").textContent="接続カメラを検索中…（最大40秒程度）";
      const n=Number($("camera").value);
      const result=await api("cameras/scan",{backend:$("camera-backend").value,extra:Number.isInteger(n)&&n>=0&&n<=99?n:0});
      cameraScanning=result.scanning;
    } catch(e) { $("camera-status").textContent=e.message; }
    finally { cameraBusy=false;sync(); }
  }
  async function showRaw() {
    if (cameraBusy || cameraScanning || running || busy || driveBusy || !rawVisible()) return;
    cameraBusy=true;sync();
    try {
      await releaseRaw();
      const generation=rawGeneration;
      const profile=$("profile").value, number=Number($("camera").value), backend=$("camera-backend").value;
      if (!$("camera").value.trim() || !Number.isInteger(number)||number<0||number>99) throw Error("0〜99のカメラ番号を選択してください");
      $("camera-status").textContent="カメラ "+number+" に接続中…";
      const result=await api("cameras/preview",{profile,number,backend});
      if (generation !== rawGeneration || !rawVisible() || profile!==$("profile").value) {
        await api("cameras/stop",{id:result.id});return;
      }
      rawId=result.id;
      rawLastFrame=Date.now();
    } catch(e) { $("camera-status").textContent=e.message; }
    finally { cameraBusy=false;sync(); }
  }
  let rawLastFrame=0;
  async function readRaw() {
    if (!rawId || !rawVisible()) return;
    const id=rawId, generation=rawGeneration;
    const response=await fetch("/api/vision/cameras/frame/"+id,{headers:{"X-Parking-Admin":token,Authorization:"Bearer "+(await refreshAdminAccess()||"")},cache:"no-store",signal:AbortSignal.timeout(4000)});
    if (id!==rawId || generation!==rawGeneration || !rawVisible()) return;
    if (response.ok) {
      const next=URL.createObjectURL(await response.blob());
      if (id!==rawId || generation!==rawGeneration || !rawVisible()) {URL.revokeObjectURL(next);return;}
      $("camera-frame").src=next; $("camera-frame").hidden=false; $("camera-placeholder").hidden=true;
      if(rawUrl) URL.revokeObjectURL(rawUrl);
      rawUrl=next;rawFrameSeen=true;rawLastFrame=Date.now();
      $("camera-status").textContent="リアルタイム映像 ｜ カメラ "+$("camera").value+" ｜ "+$("camera-backend").value.toUpperCase();
    } else if (rawFrameSeen || Date.now()-rawLastFrame>3000) {
      clearRawImage();
      const result=await api("cameras/status");
      if(id!==rawId) return;
      $("camera-status").textContent=result.error||"新しい映像を待機中…";
      if(result.preview?.id!==id) rawId="";
    }
    cameraSync();
  }
  async function cameraTick() {
    try {
      if (!rawVisible()) {
        cameraVisit=false;
        if (rawId) void releaseRaw();
      } else if (!cameraVisit) {
        cameraVisit=true;
        if(!running && !busy && !driveBusy && !cameraBusy && !cameraScanning) await doCameraScan();
      }
      if (cameraScanning && cameraReady && state.remoteAccessToken && document.body.dataset.adminLocked !== "true") {
        const result=await api("cameras/status");
        cameraRows=result.candidates;
        drawCameraRows();
        cameraScanning=result.scanning;
        $("camera-status").textContent=cameraScanning ? "検索中… "+cameraRows.length+"台検出" :
          cameraRows.length ? cameraRows.length+"台検出しました。映像を確認するカメラを選択してください。" : result.error;
        sync();
      }
      if(rawId && rawVisible()) await readRaw();
    } catch(e) {
      if(rawId && Date.now()-rawLastFrame>3000) {clearRawImage();$("camera-status").textContent="カメラとの通信エラー："+e.message;}
      else if(cameraScanning) $("camera-status").textContent="検索結果を取得中…";
    } finally { setTimeout(cameraTick,rawId?160:cameraScanning?700:350); }
  }
  async function initCameras() {
    const result=await api("cameras/status");
    cameraBackends=result.backends; cameraDefault=result.defaultBackend;
    for(const opt of $("camera-backend").options) opt.disabled=opt.hidden=!cameraBackends.includes(opt.value);
    cameraProfile="";
    initializeCameraProfile(profiles[$("profile").value]);
    cameraReady=true;cameraScanning=result.scanning;
    sync();cameraTick();
  }
  $("camera-scan").addEventListener("click",doCameraScan);
  $("camera-show").addEventListener("click",showRaw);
  $("camera-stop").addEventListener("click",async()=>{await releaseRaw();$("camera-status").textContent="プレビューを停止しました。";sync();});
  $("camera-select").addEventListener("change",()=>{
    if(!$("camera-select").value)return;
    $("camera").value=$("camera-select").value;
    showRaw();
  });
  $("camera").addEventListener("input",()=>{void releaseRaw();$("camera-select").value="";cameraSync();});
  $("camera-backend").addEventListener("change",()=>{void releaseRaw();cameraRows=[];drawCameraRows();$("camera-status").textContent="接続方式を変更しました。再検索してください。";cameraSync();});
  $("profile").addEventListener("change",()=>{void releaseRaw();cameraVisit=false;cameraProfile="";initializeCameraProfile(profiles[$("profile").value]);});
  document.addEventListener("visibilitychange",()=>{if(document.hidden)void releaseRaw();});
  document.addEventListener("parking:admin-auth",()=>{if(!state.remoteAccessToken)void releaseRaw();});
  function verifySelectedCamera() {
    if (["home_video","nikko_video"].includes($("profile").value)) return;
    const p=profiles[$("profile").value];
    if (!p?.registered || p.camera!==Number($("camera").value) || (p.backend||"auto")!==$("camera-backend").value)
      throw Error("選択したカメラと接続方式を先に登録してください");
  }

  // Drive actions reuse the loopback session and the existing Supabase admin token.
  const drive = id => document.getElementById("drive-"+id);
  let driveBusy=false, driveRows=[], cloudSelection=null;
  let driveFolder=null, drivePlaybackId="", drivePlaybackGeneration=0, driveDisplayedContext="";
  let driveQueue=[], driveProgressPrefix="", driveConnectionAction=false;
  let driveAutoLoaded=false, driveAuthRevision=0, driveActionRevision=0;
  let driveConnectionError="",driveCatalogReady=false,driveStatusChecked=false;
  const isUploadMode=()=>document.body.dataset.adminMode==="upload";
  const driveModeVisible=()=>["upload","experiment"].includes(document.body.dataset.adminMode);
  const isRecording = profile => ["home_video","nikko_video"].includes(profile);
  window.ParkingVisionWorkspace = {
    isTransferBusy() { return driveBusy; },
    canOpenUpload() { return !running && !busy && !driveBusy; },
    canSwitch(recording) {
      if (busy || driveBusy) return recording === isRecording($("profile").value);
      return !running || recording === isRecording(activeProfile || $("profile").value);
    },
    activeProfile() { return activeProfile; }
  };
  const driveActions=["credentials","connect","disconnect","pick","captured","upload","upload-target","upload-path","add-path","queue-clear","list","refresh","download","play","delete","clear-cache"];
  function driveContext(){
    const profile=isUploadMode()?drive("upload-target").value:$("profile").value;
    if (!isRecording(profile)) throw Error("録画用の施設を選択してください");
    const facility=expected[profile];
    if(!isUploadMode()){
      const layout=typeof getCurrentLayout==="function"?getCurrentLayout():null;
      if (!layout || layout.facilityId!==facility) throw Error("録画用の施設を選択してください");
    }
    const camera=profiles[profile]?.cameraId || (profile==="home_video"?"home-video-camera-01":"nikko-recording-01");
    // Upload does not change the map or the selected YOLO input.
    return {facility_id:facility,camera_id:camera};
  }
  function sameDriveContext(row,ctx){return row.facility_id===ctx.facility_id && row.camera_id===ctx.camera_id;}
  function driveSync(){
    if(!drive("list"))return;
    const locked=document.body.dataset.adminLocked==="true";
    const disabled=driveBusy||running||busy||locked||!token;
    for(const k of driveActions)drive(k).disabled=disabled;
    let ctxKey="";
    try{ctxKey=document.body.dataset.adminMode+":"+JSON.stringify(driveContext());}catch(_){}
    if(ctxKey!==driveDisplayedContext){
      driveDisplayedContext=ctxKey;
      void closeDrivePlayback();showDriveRows();
    }
    drive("upload").disabled=disabled||!isUploadMode()||!driveFolder||driveFolder.shared||!driveCatalogReady||!ctxKey||driveQueue.length===0;
    const block=drive("upload-blocked");
    let blocked="";
    if(driveConnectionError)blocked=driveConnectionError+" 上の「接続・一覧を更新」から再試行できます。";
    else if(driveFolder?.shared)blocked="保存先が共有されています。共有設定を確認してください。";
    else if(!driveFolder&&driveStatusChecked)blocked="Google Driveに接続されていません。上の接続設定から認証してください。";
    else if(!driveFolder||!driveCatalogReady)blocked="Google Driveの接続・録画一覧を確認してください。";
    block.textContent=blocked;block.hidden=!blocked;

    drive("queue-clear").disabled=disabled||driveQueue.length===0;
    drive("add-path").disabled=disabled||!drive("upload-path").value.trim();
    try{drive("upload-camera").textContent="保存先カメラID："+driveContext().camera_id;}
    catch(_){drive("upload-camera").textContent="保存先施設を選択してください。";}
    let selected=false;
    try{selected=!!selectedDriveRow();}catch(_){}
    for(const k of ["play","download","delete"])drive(k).disabled=disabled||!selected||isUploadMode();
    drive("view-link").hidden=locked||isUploadMode()||!selected||!drive("view-link").hasAttribute("href");
  }
  function setDriveLink(node,url,kind){
    const pattern=kind==="folder"?/^https:\/\/drive\.google\.com\/drive\/folders\/[A-Za-z0-9_-]+$/:/^https:\/\/drive\.google\.com\/file\/d\/[A-Za-z0-9_-]+\/view$/;
    const valid=typeof url==="string"&&pattern.test(url);
    if(valid)node.href=url;else node.removeAttribute("href");
    node.hidden=!valid;
  }
  async function closeDrivePlayback(){
    drivePlaybackGeneration++;
    const old=drivePlaybackId;drivePlaybackId="";
    const player=drive("player");
    if(player && (old||player.hasAttribute("src"))){player.pause();player.removeAttribute("src");player.load();}
    if(player){drive("player-box").hidden=true;drive("player-name").textContent="";}
    if(old && state.remoteAccessToken){try{await api("drive/playback-close",{id:old},5000);}catch(_){}}
  }
  function baseName(file){return String(file).split(/[\\/]/).pop();}
  function renderDriveQueue(){
    drive("queue-count").textContent="選択した動画："+driveQueue.length+"本";
    const list=drive("queue-list");
    list.replaceChildren();
    for(const file of driveQueue){
      const li=document.createElement("li");
      li.textContent=baseName(file);li.title=file;list.append(li);
    }
  }
  function addDrivePaths(paths){
    const valid=paths.filter(p=>typeof p==="string"&&p.trim());
    const next=[...new Set([...driveQueue,...valid])];
    if(next.length>100)throw Error("一度にアップロードできる動画は100本までです");
    driveQueue=next;renderDriveQueue();
  }
  function renderUploadHistory(rows){
    drive("upload-history-count").textContent=rows.length+"本";
    const list=drive("upload-history-list");
    list.replaceChildren();
    for(const row of rows.slice(0,10)){
      const li=document.createElement("li");
      li.textContent=row.file_name+" ｜ "+(Number(row.file_size)/1048576).toFixed(1)+" MB"+
        (row.captured_at?" ｜ 撮影 "+new Date(row.captured_at).toLocaleString("ja-JP"):"");
      list.append(li);
    }
  }
  function showDriveRows(){
    const select=drive("list"), old=select.value;
    select.replaceChildren(new Option("録画を選択",""));
    let ctx;
    setDriveLink(drive("view-link"),null,"file");
    try{ctx=driveContext();}catch(_){drive("meta").textContent="録画用の施設・入力設定を選択してください";renderUploadHistory([]);return;}
    const rows=driveRows.filter(row=>sameDriveContext(row,ctx));
    renderUploadHistory(rows);
    for(const row of rows)select.add(new Option(row.file_name+" / "+(Number(row.file_size)/1048576).toFixed(1)+" MB",row.id));
    if(rows.some(row=>row.id===old))select.value=old;
    else if(old)void closeDrivePlayback();
    drive("meta").textContent=rows.length+"件（この施設・カメラ）";
    if(select.value)driveMeta();
  }
  function selectedDriveRow(){
    const row=driveRows.find(r=>r.id===drive("list").value);
    if(!row||!sameDriveContext(row,driveContext()))throw Error("対象の録画を選択してください");
    return row;
  }
  function driveMeta(){
    const row=driveRows.find(r=>r.id===drive("list").value);
    drive("meta").textContent=row?row.camera_id+" / 撮影 "+(row.captured_at?new Date(row.captured_at).toLocaleString("ja-JP"):"未登録"):"録画を選択してください";
    setDriveLink(drive("view-link"),row?.view_url,"file");
  }
  async function driveCall(action,body={}){
    return api("drive/"+action,body,4*60*60*1000);
  }
  function showConnection(data){
    const q=data.quota||{};
    const gb=n=>(Number(n)/1e9).toFixed(1)+" GB";
    driveFolder=data.connected ? data.folder||null : null;
    driveStatusChecked=true;driveCatalogReady=false;driveConnectionError="";
    drive("connection-error").hidden=true;drive("connection-error").textContent="";
    if(!data.connected)drive("connect-settings").open=true;
    if(data.connected)drive("connect-message").textContent="Google Driveに接続済みです。";
    else if(!driveConnectionAction)drive("connect-message").textContent="未接続の場合は認証JSONを選択してください。";
    drive("folder-box").hidden=!driveFolder;
    drive("folder-name").textContent=driveFolder?.name||"";
    setDriveLink(drive("folder-link"),driveFolder?.url,"folder");
    drive("folder-warning").hidden=!driveFolder?.shared;
    drive("folder-warning").textContent="保存先は共有されています。研究動画の誤公開を防ぐため、共有設定を確認してから登録してください。";
    drive("connection").textContent=data.connected?"接続済み："+(data.email||"Googleアカウント")+(q.usage?" / 使用 "+gb(q.usage)+(q.limit?" / "+gb(q.limit):""):""):"未接続";
  }
  function showDriveError(error,keepFolder=false){
    if(!keepFolder)showConnection({connected:false});
    driveCatalogReady=false;
    driveConnectionError=error.message||"Google Driveの状態を確認できません";
    const node=drive("connection-error");
    node.textContent=driveConnectionError;node.hidden=false;
    drive("connection").textContent=keepFolder?"Google Drive接続済み／録画一覧の取得失敗":"Google Drive接続確認エラー";
    drive("connect-message").textContent=driveConnectionError;
  }
  async function reloadDrive(){
    let status;
    try{status=await driveCall("status");}
    catch(e){driveRows=[];showDriveError(e);showDriveRows();await closeDrivePlayback();throw e;}
    showConnection(status);
    try{driveRows=status.connected?(await driveCall("list")).rows:[];}
    catch(e){driveRows=[];showDriveError(e,true);showDriveRows();await closeDrivePlayback();throw Error("Driveは接続済みですが録画一覧の取得に失敗しました："+e.message);}
    driveCatalogReady=status.connected===true;
    showDriveRows();
    return status;
  }
  async function driveAct(fn,connectionAction=false){
    if(driveBusy||running||busy||!token||document.body.dataset.adminLocked==="true")return;
    driveBusy=true;driveConnectionAction=connectionAction;
    const actionRevision=++driveActionRevision;sync();
    const progress=drive("progress");
    progress.hidden=false;progress.removeAttribute("value");
    drive("message").textContent="処理中…";
    if(connectionAction)drive("connect-message").textContent="Google認証画面を準備しています…";
    let polling=false;
    const timer=setInterval(async()=>{
      if(polling)return;
      polling=true;
      try{
        const p=await api("drive/progress",{},5000);
        if(!driveBusy||actionRevision!==driveActionRevision)return;
        if(p.percent===null)progress.removeAttribute("value");else progress.value=p.percent;
        if(p.message!=="待機中"){
          const status=driveProgressPrefix+p.message+(p.percent===null?"":" "+p.percent+"%");
          drive("message").textContent=status;
          if(connectionAction)drive("connect-message").textContent=status;
        }
      }catch(_){}finally{polling=false;}
    },1500);
    try{const message=await fn();drive("message").textContent=message||"完了";
        if(connectionAction)drive("connect-message").textContent=message||"完了";}
    catch(e){drive("message").textContent=e.message;if(connectionAction)drive("connect-message").textContent=e.message;}
    finally{clearInterval(timer);driveBusy=false;driveConnectionAction=false;driveProgressPrefix="";progress.hidden=true;sync();}
  }
  if(drive("list")){
    drive("connect").addEventListener("click",()=>driveAct(async()=>{
      const file=drive("credentials").files[0];
      if(!file||file.size>50000)throw Error("デスクトップ用のOAuth認証JSONを選択してください");
      let credentials;
      try{credentials=JSON.parse(await file.text());}catch(_){throw Error("認証JSONを読み込めません");}
      try{showConnection(await driveCall("connect",{credentials}));}
      catch(e){driveRows=[];showDriveError(e);showDriveRows();throw e;}
      drive("credentials").value="";
      await reloadDrive();return "Google Driveに接続しました";
    },true));
    drive("disconnect").addEventListener("click",()=>driveAct(async()=>{
      await closeDrivePlayback();await driveCall("disconnect");driveRows=[];showDriveRows();showConnection({connected:false});
      if(cloudSelection){$("media").value="";cloudSelection=null;}
      return "このPCの接続を解除しました（クラウドの録画は保持）";
    }));
    drive("refresh").addEventListener("click",()=>driveAct(async()=>{const result=await reloadDrive();return result.connected?"一覧を更新しました":"未接続です。Google Drive接続設定から認証してください。";}));
    drive("pick").addEventListener("click",()=>driveAct(async()=>{
      if(!isUploadMode())throw Error("動画アップロードタブを開いてください");
      driveContext();const r=await driveCall("pick",{multiple:true});
      const paths=Array.isArray(r.paths)?r.paths:(r.path?[r.path]:[]);
      addDrivePaths(paths);
      return paths.length?paths.length+"本の動画を選択しました":"選択を取り消しました";
    }));
    drive("upload-path").addEventListener("input",driveSync);
    drive("add-path").addEventListener("click",()=>{
      try{const p=drive("upload-path").value.trim();if(!p)return;addDrivePaths([p]);drive("upload-path").value="";driveSync();}
      catch(e){drive("message").textContent=e.message;}
    });
    drive("queue-clear").addEventListener("click",()=>{
      driveQueue=[];renderDriveQueue();driveSync();
    });
    drive("upload-target").addEventListener("change",()=>{
      showDriveRows();driveSync();
    });
    drive("upload").addEventListener("click",()=>driveAct(async()=>{
      if(!isUploadMode())throw Error("動画アップロードタブを開いてください");
      if(!driveFolder||driveFolder.shared||!driveCatalogReady)throw Error("非公開のGoogle Drive保存先と録画一覧を確認してください");
      const ctx=driveContext(),value=drive("captured").value,files=[...driveQueue];
      if(!files.length)throw Error("アップロードする動画を選択してください");
      const target=drive("upload-target").value==="home_video"?"自宅・録画専用":"道の駅日光・録画専用";
      if(!confirm(target+"へ "+files.length+"本の録画をアップロードしますか？"))return "アップロードを取り消しました";
      let completed=0;const authRevision=driveAuthRevision;
      for(const file of files){
        if(authRevision!==driveAuthRevision||!state.remoteAccessToken)throw Error("管理者の認証状態が変更されたため転送を停止しました");
        driveProgressPrefix=(completed+1)+"/"+files.length+"本目 "+baseName(file)+"｜";
        drive("message").textContent=driveProgressPrefix+"アップロード準備中…";
        try{
          const result=await driveCall("upload",{...ctx,path:file,captured_at:value?new Date(value).toISOString():null});
          if(authRevision!==driveAuthRevision)throw Error("認証状態が変更されました。再ログイン後に登録状況を確認してください");
          if(!result.row?.id)throw Error("登録結果を確認できません");
          completed++;
          // Remove only successfully registered items; the failed and remaining items can be retried.
          driveQueue=driveQueue.filter(p=>p!==file);renderDriveQueue();
          driveRows=[result.row,...driveRows.filter(row=>row.id!==result.row.id)];
          showDriveRows();
        }catch(e){
          throw Error(completed+"/"+files.length+"本を登録。 "+baseName(file)+" の登録に失敗："+e.message+"。未完了の動画は選択リストに残しています。");
        }
      }
      driveProgressPrefix="";
      try{await reloadDrive();}catch(e){return completed+"本の登録を確認しました。一覧更新エラー："+e.message;}
      return completed+"本の動画をGoogle Driveに登録しました";
    }));
    drive("play").addEventListener("click",()=>driveAct(async()=>{
      const row=selectedDriveRow(),ctx=driveContext();
      await closeDrivePlayback();
      const generation=drivePlaybackGeneration;
      const result=await driveCall("playback",{...ctx,id:row.id});
      let contextMatches=false;
      try{contextMatches=sameDriveContext(row,driveContext());}catch(_){}
      if(generation!==drivePlaybackGeneration||!contextMatches||drive("list").value!==row.id){
        await api("drive/playback-close",{id:result.id});throw Error("施設・録画が変更されました。再選択してください");
      }
      if(!/^[A-Za-z0-9_-]{43}$/.test(result.id)||result.url!=="/api/vision/drive/media/"+result.id)
        throw Error("再生URLを確認できません");
      drivePlaybackId=result.id;
      drive("player-name").textContent=row.file_name;
      drive("player-message").textContent="再生・シークが可能です。動画は研究PC内で再生されます。";
      drive("player").src=result.url;drive("player-box").hidden=false;
      return "再生の準備ができました。再生ボタンを押してください。";
    }));
    drive("player-close").addEventListener("click",()=>{void closeDrivePlayback();});
    drive("player").addEventListener("error",()=>{
      if(drivePlaybackId)drive("player-message").textContent="再生できません。ブラウザが動画形式に対応していない場合は「Google Driveで動画を開く」を使ってください。認証期限切れの場合は再選択してください。";
    });
    drive("download").addEventListener("click",()=>driveAct(async()=>{
      const row=selectedDriveRow(),ctx=driveContext();
      const r=await driveCall("download",{...ctx,id:row.id});
      if(!sameDriveContext(row,driveContext()))throw Error("施設・カメラが変更されました。再選択してください");
      $("media").value=r.path;cloudSelection={...ctx,path:r.path};
      for(const option of Array.from($("initial-empty").options||[]))option.selected=false;
      $("mode").value="video";$("mode").dispatchEvent(new Event("change"));
      return "動画を取得しました。画角・校正を確認し、判定を開始してください";
    }));
    drive("delete").addEventListener("click",()=>driveAct(async()=>{
      const row=selectedDriveRow();if(!confirm(row.file_name+" をGoogle Driveのゴミ箱に移し、登録を削除しますか？"))return "削除を取り消しました";
      await closeDrivePlayback();await driveCall("delete",{id:row.id});
      if(cloudSelection){$("media").value="";cloudSelection=null;}
      await reloadDrive();return "録画の登録を削除しました（元のPC内ファイルは削除していません）";
    }));
    drive("clear-cache").addEventListener("click",()=>driveAct(async()=>{
      if(!confirm("このPCのダウンロード済み動画だけを削除しますか？クラウドの録画は保持します。"))return "取り消しました";
      await closeDrivePlayback();await driveCall("clear-cache");if(cloudSelection){$("media").value="";cloudSelection=null;}
      return "キャッシュを削除しました";
    }));
    document.addEventListener("parking:admin-auth",()=>{
      driveAuthRevision++;void closeDrivePlayback();driveRows=[];driveQueue=[];renderDriveQueue();driveAutoLoaded=false;showConnection({connected:false});showDriveRows();
      if(cloudSelection){$("media").value="";cloudSelection=null;}
      drive("message").textContent="接続状態・録画一覧を更新してください";
    });
    drive("list").addEventListener("change",()=>{void closeDrivePlayback();driveMeta();driveSync();});
    $("media").addEventListener("input",()=>{cloudSelection=null;for(const option of Array.from($("initial-empty").options||[]))option.selected=false;});
    $("profile").addEventListener("change",()=>{void closeDrivePlayback();if(cloudSelection){$("media").value="";cloudSelection=null;}showDriveRows();});
    function maybeLoadDrive(){
      if(!driveModeVisible()||!drive("recordings-panel").open||!state.remoteAccessToken||
         document.body.dataset.adminLocked==="true"||!token||driveBusy||running||busy||driveAutoLoaded)return;
      driveAutoLoaded=true;
      return driveAct(async()=>{const status=await reloadDrive();return !status.connected?"未接続です。Google Drive接続設定から認証してください。":isUploadMode()?"アップロードする動画を選択してください":"録画一覧を確認できます";});
    }
    function driveModeChanged(){
      driveAutoLoaded=false;
      if(document.body.dataset.adminMode!=="experiment"||document.body.dataset.adminLocked==="true")void closeDrivePlayback();
      driveSync();void maybeLoadDrive();
    }
    drive("recordings-panel").addEventListener("toggle",()=>{
      if(drive("recordings-panel").open){void maybeLoadDrive();}
      else{driveAutoLoaded=false;void closeDrivePlayback();}
    });
    let lastDriveMode=document.body.dataset.adminMode+":"+document.body.dataset.adminLocked;
    new MutationObserver(()=>{
      const currentMode=document.body.dataset.adminMode+":"+document.body.dataset.adminLocked;
      if(lastDriveMode===currentMode)return;
      lastDriveMode=currentMode;driveModeChanged();
    }).observe(document.body,{attributes:true,attributeFilter:["data-admin-mode","data-admin-locked"]});
    // Covers the async session initialization if the Drive tab was opened first.
    window.ParkingDriveReady=maybeLoadDrive;
  }
  function validatedMedia(){
    if(cloudSelection && !sameDriveContext(cloudSelection,driveContext()))throw Error("録画と施設・カメラが一致しません。録画を再選択してください");
    return $("media").value.trim();
  }

  $("register").addEventListener("click", () => {
    if (!confirm("選択施設の区画IDを設定に登録します。入力変更時は再校正が必要です。続行しますか？")) return;
    act("register", () => ({...context(true),camera:Number($("camera").value),backend:$("camera-backend").value,external:$("external").checked && rawFrameSeen}));
  });
  function gateValue() {
    if (!$("gate-enabled").checked) return {enabled:false};
    function pair(id) {
      const raw = $(id).value.trim().split(",");
      if (raw.length !== 2 || raw.some(v=>!v.trim() || !Number.isFinite(Number(v)) || Number(v)<0 || Number(v)>1)) throw new Error("出入口座標は0〜1のx,yで入力してください");
      return raw.map(Number);
    }
    return {enabled:true,a:pair("gate-a"),b:pair("gate-b"),inside:pair("gate-inside")};
  }
  $("gate-photo").addEventListener("click",async()=>{
    try {
      const r=await fetch("/api/vision/gate-preview",{headers:{"X-Parking-Admin":token,Authorization:"Bearer "+(await refreshAdminAccess()||"")},cache:"no-store",signal:AbortSignal.timeout(5000)});
      if(!r.ok) throw new Error("元映像がありません");
      const next=URL.createObjectURL(await r.blob());
      if(gatePhotoUrl) URL.revokeObjectURL(gatePhotoUrl);
      gatePhotoUrl=next; gateStep=0; gatePhotoProfile=$("profile").value;
      $("gate-image").src=next; $("gate-image").hidden=false; $("gate-image").style.display="block";
      $("gate-guide").textContent="1/3：出入口ラインの始点をクリック";
    } catch(e) { $("gate-guide").textContent=e.message; }
  });
  $("gate-image").addEventListener("click",event=>{
    if(gateStep>=3 || !gatePhotoProfile || gatePhotoProfile!==$("profile").value) return;
    const rect=$("gate-image").getBoundingClientRect();
    if(!rect.width || !rect.height) return;
    const coord=[(event.clientX-rect.left)/rect.width,(event.clientY-rect.top)/rect.height].map(x=>Math.max(0,Math.min(1,x)).toFixed(5));
    $("gate-"+["a","b","inside"][gateStep]).value=coord.join(",");
    gateStep++;
    $("gate-guide").textContent=["","2/3：ライン終点をクリック","3/3：施設内側の点をクリック","3点登録済み：停止後に「出入口と営業時間を登録」を押してください"][gateStep];
    if(gateStep===3) $("gate-enabled").checked=true;
  });
  $("gate-load").addEventListener("click",()=>{
    const g=profiles[$("profile").value]?.gate || {};
    $("gate-enabled").checked=g.enabled===true;
    for (const k of ["a","b","inside"]) $("gate-"+k).value=Array.isArray(g[k])?g[k].join(","):"";
  });
  $("gate-save").addEventListener("click",()=>act("register",()=>{
    const layout=getCurrentLayout();
    const ops=layout?.operations || (typeof getCurrentFacilityRecord==="function" ? getCurrentFacilityRecord()?.operations : null) || {};
    const profile=profiles[$("profile").value];
    if (!profile?.registered) throw new Error("先に区画と入力を登録してください");
    return {...context(),camera:profile.camera,external:true,gate:gateValue(),operations:ops};
  }));
  $("calibrate").addEventListener("click", () => act("start", () => {verifySelectedCamera();return {...context(true),mode:"calibrate",media:validatedMedia()};}));
  $("detection-area").addEventListener("click", () => act("start", () => {verifySelectedCamera();return {...context(true),mode:"calibrate",detectionAreaOnly:true,media:validatedMedia()};}));
  function startDetection(publish){
    const recording=isRecording($("profile").value), mode=$("mode").value;
    if(recording !== (mode!=="live") || (publish&&mode==="image")){
      $("job").textContent="入力設定と判定モードを確認してください。";return;
    }
    if(publish && !confirm(recording
      ?"録画実験用施設に判定結果を逐次公開し、利用者アプリで案内します。現在の空き状況ではありません。開始しますか？"
      :"実カメラの研究用施設に判定結果を公開し、利用者アプリで案内します。開始しますか？"))return;
    if($("record-people").checked&&!confirm("出入口ラインと内側方向は実映像で確認済みですか？営業中の通過を日別統計に保存します。"))return;
    const verifiedEmpty=$("profile").value==="nikko_video"&&mode==="video"?
      Array.from($("initial-empty").selectedOptions||[]).map(o=>o.value):[];
    if(verifiedEmpty.length&&!confirm("録画冒頭で空きと目視確認した "+verifiedEmpty.length+"区画だけを初期空きとして登録します。正しいですか？"))return;
    return act("start",()=>{verifySelectedCamera();return {...context(),mode,media:validatedMedia(),publish,
      recordPeople:$("record-people").checked,loop:$("loop").checked,verifiedEmpty};});
  }
  $("start").addEventListener("click",()=>startDetection(false));
  $("start-shared").addEventListener("click",()=>startDetection(true));
  $("stop").addEventListener("click", () => act("stop", () => ({})));
  $("approve").addEventListener("click", () => act("approve", () => ({id:approvalId, emptyIds:selectedVacancies()})));
  $("mode").addEventListener("change", sync);
  $("profile").addEventListener("change", () => { fastPreview=false; clearPreview(); $("report").hidden=true; reportButton.dataset.id=""; refresh().catch(e => $("job").textContent=e.message); });
  async function poll() {
    try { if (!busy && state.remoteAccessToken && document.body.dataset.adminLocked !== "true") { await refresh(); if(!cameraReady) await initCameras(); void window.ParkingDriveReady?.(); $("connection").textContent="研究PC接続済み（ローカル専用）"; } }
    catch (e) { $("connection").textContent = "研究PCとの通信エラー：" + e.message; }
    finally { setTimeout(poll, 2000); }
  }
  (async () => {
    try {
      token = (await api("session")).token;
      $("connection").textContent = "研究PC接続済み（ローカル専用）";
      $("controls").hidden = false;
      drive("controls").hidden=false;
      drive("connection").textContent="Google Driveの接続状態を確認してください。";
      window.ParkingLocalVision={async download(){const access=await refreshAdminAccess(); const r=await fetch("/api/vision/bundle",{headers:{"X-Parking-Admin":token,Authorization:"Bearer "+(access||"")},cache:"no-store"});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.error||"ZIP作成失敗");}return r.blob();},async stop(){await closeDrivePlayback();return api("stop",{});}};
      void previewPoll();
      await poll();
    } catch (e) { $("connection").textContent = "接続できません：" + e.message;drive("connection").textContent="研究PCに接続できません："+e.message; }
  })();
})();
