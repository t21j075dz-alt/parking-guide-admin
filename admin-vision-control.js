(() => {
  "use strict";
  const $ = id => document.getElementById("vision-" + id);
  if (!$("connection")) return;
  if (location.origin !== "http://127.0.0.1:8765") {
    $("connection").textContent = "判定操作には研究PCのローカル管理者アプリが必要です。駐車場_管理者アプリを開始.cmd を実行してください。GitHub Pagesでは映像解析を起動できません。";
    return;
  }
  let token = "", previewUrl = "", busy = false, running = false, approvalId = null, profiles = {};
  let activeJobProfile=null, activeJobMode=null, loadedProfile=null;
  let gatePhotoUrl = "", gateStep = 0, gatePhotoReady = false, gatePhotoProfile = "";
  const expected = {usb:"home-test-001",camo:"home-test-001",home_video:"home-test-001",nikko_video:"nikko-test-001"};
  async function api(action, body) {
    const response = await fetch("/api/vision/" + action, {
      method: body ? "POST" : "GET",
      headers: {"X-Parking-Admin":token, Authorization:"Bearer "+(await refreshAdminAccess()||""), ...(body ? {"Content-Type":"application/json"} : {})},
      ...(body ? {body:JSON.stringify(body)} : {}), cache:"no-store",
      signal:AbortSignal.timeout(10000)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "HTTP " + response.status);
    return data;
  }
  function context() {
    const profile = $("profile").value;
    if((["usb","camo"].includes(profile))!==($("mode").value==="live"))throw new Error("入力の種類と判定方法が一致しません");
    const layout = typeof getCurrentLayout === "function" ? getCurrentLayout() : null;
    if (!layout || layout.facilityId !== expected[profile]) throw new Error("先に管理マップで対象施設を選択してください");
    const ids = (layout.objects || []).filter(o => o.objectType === "parkingSpace" && o.cameraCoverage !== "outside").map(o => o.uid);
    if (!ids.length) throw new Error("管理マップに駐車区画を登録してください");
    return {profile, facility:layout.facilityId, ids};
  }
  function sync() {
    const isLive=["usb","camo"].includes($("profile").value);
    if(isLive||$("mode").value!=="video")$("loop").checked=false;
    if ($("mode").value === "image") $("publish").checked = false;
    document.dispatchEvent(new CustomEvent("parking:vision-active",{detail:{locked:running||busy,profile:running?activeJobProfile:null,mode:activeJobMode}}));
    $("publish").disabled = $("mode").value === "image" || running;
    if ($("mode").value !== "live") $("record-people").checked = false;
    $("record-people").disabled = $("mode").value !== "live" || running || busy;
    $("auth").hidden = !$("publish").checked;
    for (const id of ["start","register","calibrate","profile","camera","external","media","mode","loop","quality","gate-enabled","gate-a","gate-b","gate-inside","gate-save","gate-load"]) $(id).disabled = running || busy;
    $("loop").disabled = isLive || $("mode").value!=="video" || running || busy;
    $("stop").disabled = !running || busy;
    $("approve").disabled = busy || !approvalId;
    $("gate-photo").disabled = busy || !gatePhotoReady;
  }
  async function refresh() {
    const status = await api("status");
    running = status.running;
    activeJobProfile=running?status.profile:null;activeJobMode=running?status.mode:null;
    profiles = status.profiles;
    document.dispatchEvent(new CustomEvent("parking:vision-active",{detail:{locked:running||busy,profile:activeJobProfile,mode:activeJobMode}}));
    gatePhotoReady = status.gate_preview && status.profile === $("profile").value;
    if (gatePhotoProfile && gatePhotoProfile !== $("profile").value) {
      $("gate-image").hidden = true;
      $("gate-image").style.display = "none";
      gatePhotoProfile = "";
    }
    const p = profiles[$("profile").value] || {};
    if(loadedProfile!==$("profile").value){loadProfileFields();}
    const people = status.profile === $("profile").value ? status.pedestrian : null;
    $("pedestrian").textContent = people ? (people.recorded ? "録画・周回内" : !people.persistent ? "テスト（保存なし）" : people.business_open ? "営業中" : "営業時間外／未登録") + "｜入 " + people.entered + " / 退 " + people.exited + " / 確認済み歩行者 " + people.visible + (people.configured ? "" : "｜出入口未登録") + (running ? "" : "（最終結果）") : "歩行者集計：未実行";
    $("history").textContent = (p.history || []).length ? "営業日別・このカメラ（直近30記録日）\n" + p.history.map(r=>r.day+"：入 "+r.entered+" / 退 "+r.exited).join("\n") : "営業日別の保存記録なし";
    $("profile-status").textContent = p.registered ? "設定済み / 校正 " + p.zones + " 区画 / 入力 " + p.camera + " / 範囲 " + (p.scope ? "登録済み" : "区画のみ") + " / 精度 " + (p.quality||"high") : "未登録";
    $("job").textContent = running ? "実行中：" + status.mode + " / " + status.profile :
      status.exit === null ? "停止中" : "終了コード：" + status.exit + "（0はプロセス正常終了。公開成功は送信ログを確認）";
    $("log").textContent = status.profile===$("profile").value ? status.log.join("\n") : "";
    const nextApproval = status.profile===$("profile").value ? status.approval || null : null;
    if (nextApproval?.id !== approvalId) approvalId = null;
    $("approve").hidden = !nextApproval;
    $("approval-message").textContent = nextApproval?.description || "";
    if (status.preview && status.profile===$("profile").value) {
      const requestedProfile=$("profile").value;
      const r = await fetch("/api/vision/preview", {headers:{"X-Parking-Admin":token,Authorization:"Bearer "+(await refreshAdminAccess()||"")},cache:"no-store",signal:AbortSignal.timeout(5000)});
      if (r.ok) {
        const blob=await r.blob();
        if(requestedProfile!==$("profile").value)return;
        const next = URL.createObjectURL(blob);
        $("preview").src = next; $("preview").hidden = false;
        if (previewUrl) URL.revokeObjectURL(previewUrl);
        previewUrl = next;
        approvalId = nextApproval?.id || null;
      }
    } else {
      approvalId = null;
      $("preview").hidden = true;
      $("preview").removeAttribute("src");
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      previewUrl = "";
    }
    sync();
  }
  async function act(action, build) {
    if (busy) return;
    busy = true; sync();
    try {
      await api(action, build());
      await refresh();
    } catch (e) { $("job").textContent = e.message; }
    finally { busy = false; sync(); }
  }
  $("register").addEventListener("click", () => {
    if (!confirm("選択施設の区画IDを設定に登録します。入力変更時は再校正が必要です。続行しますか？")) return;
    act("register", () => ({...context(),camera:Number($("camera").value),external:$("external").checked,quality:$("quality").value}));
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
  $("calibrate").addEventListener("click", () => act("start", () => ({...context(),mode:"calibrate",media:$("media").value.trim()})));
  $("start").addEventListener("click", () => {
    if ($("publish").checked && !confirm($("mode").value==="video"?"録画専用施設に実験データを送信します。現在の空き状況ではありません。開始しますか？":"現在のカメラの判定データを送信します。開始しますか？")) return;
    if ($("record-people").checked && !confirm("出入口ラインと内側方向は実映像で確認済みですか？営業中の通過を日別統計に保存します。")) return;
    act("start", () => ({...context(),mode:$("mode").value,media:$("media").value.trim(),publish:$("publish").checked,recordPeople:$("record-people").checked,loop:$("loop").checked}));
  });
  $("stop").addEventListener("click", () => act("stop", () => ({})));
  $("approve").addEventListener("click", () => act("approve", () => ({id:approvalId})));
  $("mode").addEventListener("change", sync);
  $("publish").addEventListener("change", sync);
  function loadProfileFields(){
    const id=$("profile").value,p=profiles[id];
    if(!p)return;
    loadedProfile=id;
    $("quality").value=p.quality||"high";
    $("gate-enabled").checked=p.gate?.enabled===true;
    for(const k of ["a","b","inside"])$("gate-"+k).value=Array.isArray(p.gate?.[k])?p.gate[k].join(","):"";
    if(["usb","camo"].includes(id)){$("camera").value=p.registered&&Number.isInteger(p.camera)?p.camera:0;$("external").checked=false;}
  }
  $("profile").addEventListener("change", () => {
    loadedProfile=null;loadProfileFields();
    $("publish").checked=false;$("record-people").checked=false;
    $("preview").hidden=true;$("approve").hidden=true;approvalId=null;$("approval-message").textContent="";$("log").textContent="";
    if(state.remoteAccessToken&&token&&!busy&&!running)refresh().catch(e => $("job").textContent=e.message);
  });
  async function poll() {
    try { if (!busy && state.remoteAccessToken && document.body.dataset.adminLocked !== "true") { await refresh(); $("connection").textContent="研究PC接続済み（ローカル専用）"; } }
    catch (e) { $("connection").textContent = "研究PCとの通信エラー：" + e.message; }
    finally { setTimeout(poll, 2000); }
  }
  (async () => {
    try {
      token = (await api("session")).token;
      $("connection").textContent = "研究PC接続済み（ローカル専用）";
      $("controls").hidden = false;
      window.ParkingLocalVision={async download(){const access=await refreshAdminAccess(); const r=await fetch("/api/vision/bundle",{headers:{"X-Parking-Admin":token,Authorization:"Bearer "+(access||"")},cache:"no-store"});if(!r.ok){const d=await r.json().catch(()=>({}));throw Error(d.error||"ZIP作成失敗");}return r.blob();},async stop(){return api("stop",{});}};
      await poll();
    } catch (e) { $("connection").textContent = "接続できません：" + e.message; }
  })();
})();
