/* 表示・導線のみ。既存要素のID、認証、保存、公開条件を維持する。 */
(() => {
  "use strict";
  const tools = document.querySelector("#admin-tools-panel");
  if (!tools) return;
  const en = () => document.documentElement.lang.startsWith("en");
  const t = (ja, english) => (en() ? english : ja);
  const closeButtons = [];
  for (const [panelId, toggleId] of [
    ["admin-tools-panel", "admin-tools-toggle"],
    ["admin-settings-panel", "admin-settings-toggle"],
  ]) {
    const panel = document.getElementById(panelId);
    if (!panel) continue;
    const close = document.createElement("button");
    close.type = "button";
    close.className = "workspace-panel-close";
    close.id = panelId + "-close";
    close.addEventListener("click", () => {
      const toggle = document.getElementById(toggleId);
      toggle.click();
      toggle.focus();
    });
    panel.prepend(close);
    closeButtons.push(close);
  }
  const search = document.createElement("input");
  search.type = "search";
  search.id = "admin-tool-search";
  const label = document.createElement("label");
  label.htmlFor = search.id;
  const empty = document.createElement("p");
  empty.hidden = true;
  empty.setAttribute("role", "status");
  const box = document.createElement("div");
  box.className = "tool-search";
  box.append(label, search, empty);
  tools.querySelector(".admin-tool-controls").after(box);
  const sections = [...tools.querySelectorAll(":scope > details")];
  const previous = new Map();
  function filter() {
    const query = search.value.trim().toLocaleLowerCase();
    for (const section of sections) {
      if (query && !previous.has(section)) previous.set(section, section.open);
      section.hidden =
        !!query && !section.textContent.toLocaleLowerCase().includes(query);
      if (query && !section.hidden) section.open = true;
      if (!query && previous.has(section)) {
        section.open = previous.get(section);
        previous.delete(section);
      }
    }
    empty.hidden = !query || sections.some((section) => !section.hidden);
  }
  search.addEventListener("input", filter);
  search.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && search.value) {
      event.preventDefault();
      event.stopPropagation();
      search.value = "";
      filter();
    }
  });
  // ショートカットは検索結果にかかわらず目的の設定を表示する。
  document.querySelector(".admin-camera-shortcuts")?.addEventListener(
    "click",
    () => {
      search.value = "";
      filter();
    },
    true,
  );
  // 操作中は見出しと状態だけを残し、選択した作業の説明をダイアログで開く。
  const help = document.getElementById("help-dialog");
  const topics = {
    map: [
      [
        "配置図を編集する",
        "施設を選び、駐車枠の種類を選んで「＋ 追加」を押します。枠を選ぶと、区画設定で番号や寸法を変更できます。",
        "Edit the map",
        "Choose a facility and space type, then press + Add. Select a space to change its number or size.",
      ],
      [
        "駐車枠を並べる",
        "枠を選んで「＋ 追加」または Ctrl+D で隣に並べます。区画設定で数と方向も指定できます。移動やサイズ変更では赤い線がそろった位置を示します。Alt を押すと一時的に自由に動かせます。",
        "Arrange parking spaces",
        "Select a space and use + Add or Ctrl+D for a neighbor. Choose a count and direction in settings. Red guides mark alignment when moving or resizing. Hold Alt to move freely.",
      ],
      [
        "カメラを割り当てる",
        "「監視範囲を設定」でカメラごとに区画を選びます。画像上の位置は「位置合わせ」で調整します。",
        "Assign cameras",
        "Choose Camera coverage to assign spaces. Align map adjusts their position in the camera image.",
      ],
      [
        "保存と公開",
        "通常の編集は自動保存されます。空き状況を公開するには、監視範囲を保存し、「空き状況」で公開をオンにします。",
        "Save and publish",
        "Map edits save automatically. Save coverage and turn on publishing in Availability to share live information.",
      ],
    ],
    ranges: [
      [
        "カメラを選ぶ",
        "表示名は管理用です。送信元のカメラIDは判定用の設定ファイルの camera_id と同じにします。USBの機器番号とは別です。",
        "Choose a camera",
        "Names are for administration. Match the source ID to camera_id in the detection configuration, separate from the USB device number.",
      ],
      [
        "区画を選ぶ",
        "ドラッグした四角の中に中心がある区画を追加します。細かい区画は「番号で選ぶ」から選択できます。画角外や利用不可の区画は選べません。",
        "Select spaces",
        "Drag to include spaces whose centers fall inside the rectangle, or choose by number. Unavailable and out-of-frame spaces cannot be assigned.",
      ],
      [
        "利用者に見える範囲",
        "「案内に使う」がオンの区画を合計します。重複は1区画と数えます。公開中の施設では保存後に範囲が変わります。判定の設定やカメラの向きは変わりません。",
        "User visibility",
        "Enabled cameras contribute unique spaces. Saving changes the scope for published facilities. This does not modify camera calibration.",
      ],
    ],
    camera: [
      [
        "位置合わせ",
        "写真と配置図で同じ場所を4組指定するか、写真上で直接枠を描きます。確認後に書き出し、判定用の設定に取り込みます。",
        "Map alignment",
        "Mark four matching points or draw spaces on the photo. Review, export and import the settings for detection.",
      ],
      [
        "研究PCでの操作",
        "「駐車場_管理者アプリを開始.cmd」を実行して、実カメラの入力を登録します。管理用の写真は5秒ごとに更新します。",
        "On the processing PC",
        "Run 駐車場_管理者アプリを開始.cmd to register a live camera. Administrator photos refresh every five seconds.",
      ],
    ],
    experiment: [
      ["録画の判定", "対象施設と録画専用入力を選び、PC内またはGoogle Driveの動画を指定します。区画を登録・校正し、送信OFFで判定を開始してください。", "Recording detection", "Select the facility and recording profile, choose a local or Drive video, register and calibrate spaces, then run without publishing."],
      ["録画デモ", "解析済みCSVから過去の区画状態を再生するリンクを作成できます。録画は現在の空き状況ではありません。", "Recording demo", "Create a playback link from an analyzed CSV. Recordings do not represent current availability."],
    ],
    monitor: [
      [
        "公開する前に",
        "区画管理で監視範囲と送信元IDを確認してください。公開するのは範囲内の区画情報です。カメラ写真や車両の履歴は含みません。",
        "Before publishing",
        "Verify coverage and source IDs. Only covered spaces are shared, excluding images and vehicle history.",
      ],
      [
        "判定の見方",
        "4秒ごとに確認し、20秒を超えた判定は未確認とします。駐車の検知だけでは車の所有者はわかりません。",
        "Status updates",
        "Refreshes every four seconds. Results older than 20 seconds are unknown. A detected vehicle does not identify the owner.",
      ],
    ],
  };
  function showHelp(key, title) {
    document.getElementById("help-title").textContent = title;
    const content = document.getElementById("help-content");
    content.replaceChildren();
    for (const [ja, body, english, description] of (topics[key] || topics.map)) {
      const h = document.createElement("h3"),
        p = document.createElement("p");
      h.textContent = t(ja, english);
      p.textContent = t(body, description);
      content.append(h, p);
    }
    help.showModal();
  }
  help.onkeydown = (e) => e.stopPropagation();
  document.getElementById("admin-help").onclick = () =>
    showHelp(document.body.dataset.adminMode, t("この画面の使い方", "Help"));
  document.getElementById("range-help").onclick = () =>
    showHelp("ranges", t("監視範囲の設定", "Camera coverage"));
  for (const id of [
    "camera-monitor",
    "live-monitor-panel",
    "camera-map-alignment-tools",
    "range-panel",
    "vision-control-panel",
    "recording-demo-panel",
  ]) {
    const panel = document.getElementById(id);
    if (!panel) continue;
    const summary = panel.querySelector("summary");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "help-button";
    button.textContent = "?";
    button.setAttribute(
      "aria-label",
      summary.textContent + t("の使い方", " help"),
    );
    button.onclick = (e) => {
      e.preventDefault();
      showHelp(
        id === "range-panel"
          ? "ranges"
          : id === "live-monitor-panel"
            ? "monitor"
            : id === "recording-demo-panel" || (id === "vision-control-panel" && document.body.dataset.adminMode === "experiment")
              ? "experiment"
              : "camera",
        summary.textContent.replace("?", ""),
      );
    };
    summary.append(button);
    if (id !== "recording-demo-panel")
      panel
        .querySelectorAll(":scope > p:not([id]):not([role])")
        .forEach((p) => {
          if (!p.querySelector("strong")) p.remove();
        });
  }
  const cloud = document.getElementById("admin-cloud-summary");
  if (cloud) {
    cloud.tabIndex = 0;
    cloud.setAttribute("role", "button");
    const open = () => {
      search.value = "";
      filter();
      if (document.body.dataset.adminToolsOpen !== "true")
        document.getElementById("admin-tools-toggle").click();
      const target = document
        .getElementById("cloud-sync-status")
        ?.closest("details");
      if (target) {
        target.open = true;
        target.scrollIntoView({ block: "nearest" });
        target.querySelector("summary").focus();
      }
    };
    cloud.addEventListener("click", open);
    cloud.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
      }
    });
  }
  function language() {
    closeButtons.forEach(
      (button) => (button.textContent = t("閉じる", "Close")),
    );
    label.textContent = t("機能を探す", "Find a tool");
    search.placeholder = t(
      "区画・営業時間・カメラなど",
      "Spaces, opening hours, camera…",
    );
    empty.textContent = t(
      "該当する機能がありません。検索語を変えてください。",
      "No matching tools. Try another search.",
    );
    filter();
  }
  new MutationObserver(language).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["lang"],
  });
  language();
})();
