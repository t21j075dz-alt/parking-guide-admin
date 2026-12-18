(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const screen = $("admin-login-screen"),
    form = $("admin-login-form"),
    message = $("admin-login-message"),
    workspace = $("admin-mode-workspace"),
    content = $("admin-mode-content");
  if (!screen || !form) return;
  const fields = $("admin-login-fields");
  for (const id of ["cloud-email", "cloud-password"]) {
    const node = $(id);
    if (node) {
      const label = document.querySelector('label[for="' + id + '"]');
      if (label) fields.append(label);
      fields.append(node);
    }
  }
  $("cloud-login-button").hidden = true;
  let ready = false;
  const sections = {
    camera: [
      "range-panel",
      "camera-monitor",
      "camera-map-alignment-tools",
      "vision-control-panel",
    ],
    monitor: [
      "live-monitor-panel",
      "vision-control-panel",
    ],
    upload: ["drive-recordings-panel"],
    experiment: ["drive-recordings-panel", "vision-control-panel", "recording-demo-panel"],
  };
  const nodes = new Map(),
    homes = new Map();
  for (const id of new Set(Object.values(sections).flat())) {
    const node = $(id);
    if (!node) continue;
    const marker = document.createComment(id + " original position");
    node.before(marker);
    nodes.set(id, node);
    homes.set(id, marker);
  }
  function locked(value) {
    document.body.dataset.adminLocked = String(value);
    screen.hidden = !value;
    for (const node of document.querySelectorAll(
      "body > header,body > main,body > nav,body > .admin-facility-strip,body > #admin-mode-workspace",
    ))
      node.inert = value || node.hidden === true;
    if (value) {
      document.querySelectorAll("dialog[open]").forEach((d) => d.close());
      $("cloud-email")?.focus();
    }
  }
  const recordingProfiles = new Set(["home_video", "nikko_video"]);
  const remembered = {live: "usb", recording: "home_video"};
  function configureVision(next) {
    const local = window.ParkingVisionWorkspace;
    if (local?.isTransferBusy() && next!==document.body.dataset.adminMode) {
      alert("動画転送の完了後にタブを切り替えてください。");
      return false;
    }
    if (next === "upload") {
      if (local && !local.canOpenUpload()) {
        alert("実行中の判定・校正を停止してから動画アップロードを開いてください。");
        return false;
      }
      // Upload target and queue are independent of the active YOLO profile/map.
      return true;
    }
    if (next === "map") return true;
    const recording = next === "experiment";
    const profile = $("vision-profile"), mode = $("vision-mode");
    if (local && !local.canSwitch(recording)) {
      alert("判定または録画転送を停止・完了してから、別の入力用タブへ切り替えてください。");
      return false;
    }
    const wasRecording = recordingProfiles.has(profile.value);
    const group = recording ? "recording" : "live";
    remembered[wasRecording ? "recording" : "live"] = profile.value;
    for (const opt of profile.options) {
      opt.disabled = opt.hidden = recordingProfiles.has(opt.value) !== recording;
    }
    const active = local?.activeProfile();
    if (active && recordingProfiles.has(active) === recording) {
      profile.value = active;
    } else if (wasRecording !== recording) {
      profile.value = remembered[group];
    }
    for (const opt of mode.options) {
      opt.disabled = opt.hidden = recording ? opt.value === "live" : opt.value !== "live";
    }
    if (wasRecording !== recording || (recording ? mode.value === "live" : mode.value !== "live")) {
      mode.value = recording ? "video" : "live";
      $("vision-publish").checked = false;
      $("vision-record-people").checked = false;
      $("vision-loop").checked = false;
      $("vision-media").value = "";
      $("vision-media").dispatchEvent(new Event("input"));
    }
    for (const node of document.querySelectorAll("[data-vision-recording-only]")) node.hidden = !recording;
    for (const node of document.querySelectorAll("[data-vision-live-only]")) node.hidden = recording;
    if (!local?.activeProfile()) {
      if (wasRecording !== recording) profile.dispatchEvent(new Event("change"));
      mode.dispatchEvent(new Event("change"));
    }
    return true;
  }
  function setMode(next) {
    if (!["map", "camera", "monitor", "upload", "experiment"].includes(next) || next===document.body.dataset.adminMode) return;
    if (!configureVision(next)) return;
    document.body.dataset.adminMode = next;
    const upload = next === "upload";
    for(const node of document.querySelectorAll("[data-drive-upload-only]")) node.hidden = !upload;
    for(const node of document.querySelectorAll("[data-drive-playback-only]")) node.hidden = next !== "experiment";
    $("drive-panel-title").textContent = upload ? "Google Driveへ動画を保存" : "Google Driveの録画一覧と再生";
    for (const [id, node] of nodes) {
      homes.get(id).after(node);
      node.open = false;
      node.hidden = false;
    }
    for (const button of document.querySelectorAll("[data-admin-mode]"))
      button.setAttribute(
        "aria-pressed",
        String(button.dataset.adminMode === next),
      );
    const map = document.querySelector(".admin-layout");
    workspace.hidden = next === "map";
    if (map) {
      map.hidden = next !== "map";
      map.inert = next !== "map";
    }
    workspace.inert = next === "map";
    if (next !== "map") {
      $("admin-mode-title").textContent =
        next === "camera" ? "カメラ管理" : next === "experiment" ? "実験録画判定" : next === "upload" ? "動画アップロード" : "空き状況";
      for (const id of sections[next]) {
        const node = nodes.get(id);
        if (node) {
          content.append(node);
          node.open =
            id !== "recording-demo-panel" &&
            (id !== "vision-control-panel" || !!window.ParkingLocalVision);
          node.hidden = false;
        }
      }
    }
    document
      .querySelectorAll(".vision-camera-settings")
      .forEach((node) =>
        node.classList.toggle("mode-monitor-settings", next === "monitor"),
      );
    const q = $("admin-tool-search");
    if (q) {
      q.value = "";
      q.dispatchEvent(new Event("input"));
    }
    for (const [id, node] of nodes)
      node.classList.toggle("mode-map-secondary", next === "map");
  }
  document
    .querySelectorAll("[data-admin-mode]")
    .forEach((b) =>
      b.addEventListener("click", () => setMode(b.dataset.adminMode)),
    );
  document
    .querySelector(".admin-camera-shortcuts")
    ?.addEventListener("click", (e) => {
      const a = e.target.closest("[data-action]")?.dataset.action;
      if (a === "camera") setMode("camera");
      if (a === "monitor") setMode("monitor");
    });
  const sync = () => {
    const status = $("cloud-sync-status")?.textContent || "";
    message.textContent = /設定済み|ログアウトしました/.test(status)
      ? ""
      : status;
    if (!state.remoteAccessToken && getRemoteConfig().enabled) {
      ready = false;
      locked(true);
    } else if (ready) locked(false);
  };
  new MutationObserver(sync).observe($("cloud-sync-status"), {
    childList: true,
    subtree: true,
    characterData: true,
  });
  document.addEventListener("parking:admin-auth", () => {
    ready = !!state.remoteAccessToken;
    locked(!ready && getRemoteConfig().enabled);
    sync();
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    $("admin-login-submit").disabled = true;
    try {
      await remoteLogin();
    } finally {
      $("admin-login-submit").disabled = false;
      sync();
    }
  });
  async function logout() {
    if (window.ParkingVisionWorkspace?.isTransferBusy()) {
      alert("動画転送・Google Drive操作の完了後にログアウトしてください。");
      return;
    }
    if (!confirm("ログアウトしますか？実行中の判定は停止を要求します。"))
      return;
    if (window.ParkingLocalVision)
      try {
        await window.ParkingLocalVision.stop();
      } catch (e) {
        alert("判定停止を確認できません。停止してからログアウトしてください。");
        return;
      }
    const c = getRemoteConfig(),
      token = state.remoteAccessToken;
    remoteLogout();
    if (token)
      fetch(c.url + "/auth/v1/logout?scope=local", {
        method: "POST",
        headers: { apikey: c.publishableKey, Authorization: "Bearer " + token },
      }).catch(() => {});
  }
  $("admin-session-logout").addEventListener("click", logout);
  $("admin-transfer-open").addEventListener("click", () => {
    $("admin-transfer-dialog").showModal();
    $("admin-transfer-download").disabled = !window.ParkingLocalVision;
    $("admin-transfer-status").textContent = window.ParkingLocalVision
      ? ""
      : "研究PCのローカル版から判定環境ZIPを作成できます。";
  });
  $("admin-transfer-close").addEventListener("click", () =>
    $("admin-transfer-dialog").close(),
  );
  $("admin-transfer-map-backup").addEventListener("click", () => {
    try {
      const raw = localStorage.getItem("parkingAdminBeforeCloudLoad");
      if (!raw) throw Error("同期前の端末バックアップはありません");
      const url = URL.createObjectURL(
        new Blob([raw], { type: "application/json" }),
      );
      const a = document.createElement("a");
      a.href = url;
      a.download = "parking-layout-before-cloud-load.json";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (e) {
      $("admin-transfer-status").textContent = e.message;
    }
  });
  $("admin-transfer-download").addEventListener("click", async () => {
    const b = $("admin-transfer-download"),
      m = $("admin-transfer-status");
    b.disabled = true;
    m.textContent = "判定環境をまとめています…";
    try {
      const blob = await window.ParkingLocalVision.download();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "parking-research-transfer.zip";
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      m.textContent =
        "ZIPを作成しました。移行チェックリストを確認してください。";
    } catch (e) {
      m.textContent = e.message;
    } finally {
      b.disabled = false;
    }
  });
  (async () => {
    setMode("map");
    if (!getRemoteConfig().enabled) {
      ready = true;
      locked(false);
      return;
    }
    locked(true);
    if (state.remoteAccessToken) {
      try {
        if (
          (await checkAdminPermission(state.remoteAccessToken)) &&
          (await loadRemoteLayouts())
        ) {
          ready = true;
          locked(false);
        } else {
          remoteLogout();
          updateCloudStatus(
            "認証または初期読込を確認できませんでした。再ログインしてください。",
          );
        }
      } catch {
        remoteLogout();
      }
    }
    sync();
    setInterval(async () => {
      if (ready && state.remoteAccessToken) {
        try {
          if (
            !state.remoteRefreshToken &&
            !(await checkAdminPermission(state.remoteAccessToken))
          ) {
            remoteLogout();
          } else await refreshAdminAccess();
        } catch {}
        sync();
      }
    }, 30000);
  })();
})();
