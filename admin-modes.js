(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  const screen=$("admin-login-screen"), form=$("admin-login-form"), message=$("admin-login-message"), workspace=$("admin-mode-workspace"), content=$("admin-mode-content");
  if(!screen||!form)return;
  const fields=$("admin-login-fields");
  for(const id of ["cloud-email","cloud-password"]){const node=$(id);if(node){const label=document.querySelector('label[for="'+id+'"]');if(label)fields.append(label);fields.append(node);}}
  $("cloud-login-button").hidden=true;
  let ready=false;
  const sections={camera:["vision-control-panel","camera-monitor","camera-map-alignment-tools","recording-demo-panel"],monitor:["vision-control-panel","live-monitor-panel","recording-demo-panel"]};
  const nodes=new Map(), homes=new Map();
  for(const id of new Set([...sections.camera,...sections.monitor])){
    const node=$(id);if(!node)continue;
    const marker=document.createComment(id+" original position");node.before(marker);nodes.set(id,node);homes.set(id,marker);
  }
  let source="live", sourceLocked=false, sourceInitialized=false;
  const profile=$("vision-profile"), method=$("vision-mode");
  const profileOptions=Array.from(profile.options).map(o=>({value:o.value,label:o.textContent}));
  const methodOptions=Array.from(method.options).map(o=>({value:o.value,label:o.textContent}));
  const sourceOf=p=>["usb","camo"].includes(p)?"live":"recorded";
  const remembered={live:{profile:"usb",method:"live",media:""},recorded:{profile:"home_video",method:"video",media:""}};
  const replaceOptions=(select,options,value)=>{select.replaceChildren(...options.map(o=>{const n=document.createElement("option");n.value=o.value;n.textContent=o.label;return n;}));select.value=options.some(o=>o.value===value)?value:options[0].value;};
  function updateStartLabel(){
    $("vision-start").textContent=source==="live"?"リアルタイム判定を開始":method.value==="image"?"静止画判定を開始":"録画判定を開始";
  }
  function applySource(next,forceProfile=null){
    if(!["live","recorded"].includes(next)||sourceLocked&&!forceProfile&&next!==source)return;
    const changed=next!==source;
    if(sourceInitialized&&!changed&&!forceProfile)return;
    if(changed){remembered[source]={profile:profile.value,method:method.value,media:$("vision-media").value};}
    source=next;document.body.dataset.cameraSource=next;sourceInitialized=true;
    const wanted=forceProfile||remembered[next].profile, old=profile.value;
    replaceOptions(profile,profileOptions.filter(o=>sourceOf(o.value)===next),wanted);
    replaceOptions(method,methodOptions.filter(o=>next==="live"?o.value==="live":o.value!=="live"),remembered[next].method);
    if(changed){$("vision-media").value=remembered[next].media;$("vision-publish").checked=false;$("vision-record-people").checked=false;$("vision-loop").checked=false;}
    document.querySelectorAll("[data-camera-source]").forEach(b=>{b.setAttribute("aria-pressed",String(b.dataset.cameraSource===next));b.disabled=sourceLocked;});
    $("vision-panel-title").textContent=next==="live"?"リアルタイムカメラの管理":"録画・静止画の管理";
    $("vision-source-note").textContent=next==="live"?"現在のカメラ映像を判定します。営業集計・利用者への公開は明示操作のみ。":"録画は現在の空き状況ではありません。録画専用施設にのみ送信でき、静止画はローカル判定のみです。";
    $("admin-source-description").textContent=next==="live"?"外付けUSB・Camoの登録、カメラ写真、区画校正、リアルタイム監視。":"保存した映像・画像の指定、録画専用区画校正、再生・実験データの確認。";
    $("vision-mode-field").hidden=next==="live";
    updateStartLabel();
    if(old!==profile.value)profile.dispatchEvent(new Event("change"));
    method.dispatchEvent(new Event("change"));
  }
  document.querySelectorAll("[data-camera-source]").forEach(b=>b.addEventListener("click",()=>applySource(b.dataset.cameraSource)));
  method.addEventListener("change",updateStartLabel);
  document.addEventListener("parking:vision-active",e=>{
    sourceLocked=!!e.detail.locked;const activeProfile=e.detail.profile;
    if(sourceLocked&&activeProfile&&profileOptions.some(o=>o.value===activeProfile)){
      const next=sourceOf(activeProfile);
      if(next!==source||profile.value!==activeProfile)applySource(next,activeProfile);
      if(e.detail.mode==="image"||e.detail.mode==="video"||e.detail.mode==="live"){method.value=e.detail.mode;updateStartLabel();}
    }
    document.querySelectorAll("[data-camera-source]").forEach(b=>b.disabled=sourceLocked);
  });
  function locked(value){
    document.body.dataset.adminLocked=String(value);
    screen.hidden=!value;
    for(const node of document.querySelectorAll("body > header,body > main,body > nav,body > .admin-facility-strip,body > #admin-mode-workspace"))node.inert=value||(node.hidden===true);
    if(value) $("cloud-email")?.focus();
  }
  function setMode(next){
    if(!["map","camera","monitor"].includes(next))return;
    document.body.dataset.adminMode=next;
    for(const [id,node] of nodes){homes.get(id).after(node);node.hidden=false;}
    for(const button of document.querySelectorAll("[data-admin-mode]"))button.setAttribute("aria-pressed",String(button.dataset.adminMode===next));
    const map=document.querySelector(".admin-layout");
    workspace.hidden=next==="map";
    $("admin-source-nav").hidden=next==="map";
    $("admin-source-description").hidden=next==="map";
    if(map){map.hidden=next!=="map";map.inert=next!=="map";}
    workspace.inert=next==="map";
    if(next!=="map"){
      $("admin-mode-title").textContent=next==="camera"?"カメラ管理":"駐車場監視";
      $("admin-mode-description").textContent=next==="camera"?"入力設定・カメラ写真・区画校正・出入口登録":"判定の開始・停止、プレビュー、満空情報、歩行者集計";
      for(const id of sections[next]){const node=nodes.get(id);if(node){content.append(node);node.open=true;node.hidden=false;}}
    }
    document.querySelectorAll(".vision-camera-settings").forEach(node=>node.classList.toggle("mode-monitor-settings",next==="monitor"));
    const q=$("admin-tool-search");if(q){q.value="";q.dispatchEvent(new Event("input"));}
    for(const [id,node] of nodes) node.classList.toggle("mode-map-secondary",next==="map");
  }
  document.querySelectorAll("[data-admin-mode]").forEach(b=>b.addEventListener("click",()=>setMode(b.dataset.adminMode)));
  document.querySelector(".admin-camera-shortcuts")?.addEventListener("click",e=>{
    const a=e.target.closest("[data-action]")?.dataset.action;
    if(a==="camera"){applySource("live");setMode("camera");}
    if(a==="monitor"){applySource("live");setMode("monitor");}
  });
  const sync=()=>{message.textContent=$("cloud-sync-status")?.textContent||"";if(!state.remoteAccessToken&&getRemoteConfig().enabled){ready=false;locked(true);}else if(ready)locked(false);};
  new MutationObserver(sync).observe($("cloud-sync-status"),{childList:true,subtree:true,characterData:true});
  document.addEventListener("parking:admin-auth",()=>{ready=!!state.remoteAccessToken;locked(!ready&&getRemoteConfig().enabled);sync();});
  form.addEventListener("submit",async e=>{
    e.preventDefault();$("admin-login-submit").disabled=true;
    try{await remoteLogin();}finally{$("admin-login-submit").disabled=false;sync();}
  });
  async function logout(){
    if(!confirm("ログアウトしますか？実行中の判定は停止を要求します。"))return;
    if(window.ParkingLocalVision)try{await window.ParkingLocalVision.stop();}catch(e){alert("判定停止を確認できません。停止してからログアウトしてください。");return;}
    const c=getRemoteConfig(),token=state.remoteAccessToken;
    remoteLogout();
    if(token)fetch(c.url+"/auth/v1/logout?scope=local",{method:"POST",headers:{apikey:c.publishableKey,Authorization:"Bearer "+token}}).catch(()=>{});
  }
  $("admin-session-logout").addEventListener("click",logout);
  $("admin-transfer-open").addEventListener("click",()=>{$("admin-transfer-dialog").showModal();$("admin-transfer-download").disabled=!window.ParkingLocalVision;$("admin-transfer-status").textContent=window.ParkingLocalVision?"":"研究PCのローカル版から判定環境ZIPを作成できます。";});
  $("admin-transfer-close").addEventListener("click",()=>$("admin-transfer-dialog").close());
  $("admin-transfer-map-backup").addEventListener("click",()=>{try{const raw=localStorage.getItem("parkingAdminBeforeCloudLoad");if(!raw)throw Error("同期前の端末バックアップはありません");const url=URL.createObjectURL(new Blob([raw],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="parking-layout-before-cloud-load.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}catch(e){$("admin-transfer-status").textContent=e.message;}});
  $("admin-transfer-download").addEventListener("click",async()=>{
    const b=$("admin-transfer-download"),m=$("admin-transfer-status");b.disabled=true;m.textContent="判定環境をまとめています…";
    try{const blob=await window.ParkingLocalVision.download();const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="parking-research-transfer.zip";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);m.textContent="ZIPを作成しました。移行チェックリストを確認してください。";}catch(e){m.textContent=e.message;}finally{b.disabled=false;}
  });
  (async()=>{
    applySource("live");setMode("map");
    if(!getRemoteConfig().enabled){ready=true;locked(false);return;}
    locked(true);
    if(state.remoteAccessToken){
      try{if(await checkAdminPermission(state.remoteAccessToken)&&await loadRemoteLayouts()){ready=true;locked(false);}else {remoteLogout();updateCloudStatus("認証または初期読込を確認できませんでした。再ログインしてください。");}}catch{remoteLogout();}
    }
    sync();
    setInterval(async()=>{if(ready&&state.remoteAccessToken){try{if(!state.remoteRefreshToken&&!await checkAdminPermission(state.remoteAccessToken)){remoteLogout();}else await refreshAdminAccess();}catch{}sync();}},30000);
  })();
})();
