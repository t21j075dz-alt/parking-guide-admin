"use strict";
(() => {
  const $ = (id) => document.getElementById("range-" + id);
  const dialog = $("dialog"),
    map = $("map"),
    picker = $("camera");
  const en = () => document.documentElement.lang === "en";
  const t = (ja, english) => (en() ? english : ja);
  const sources = {
    "home-test-001": [
      "home-camera-01",
      "home-camo-01",
      "home-video-camera-01",
      "home-video-demo-camera",
    ],
    "nikko-test-001": ["nikko-recording-01"],
  };
  let layout, slots, cameras, index, drag;
  const current = () => cameras[index];
  const label = (s) => mapDisplay.spaceName(s) || s.name || s.uid;
  const eligible = (s) =>
    s.cameraCoverage !== "outside" && s.status !== "unavailable";
  const center = (s) => ({ x: s.x + s.width / 2, y: s.y + s.height / 2 });
  const boxes = new Map();
  function svg(tag, attrs) {
    const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
    map.append(node);
    return node;
  }
  function draw() {
    boxes.clear();
    map.replaceChildren();
    $("list").replaceChildren();
    if (!slots.length) return;
    const extents = slots.map((s) => ({
      ...center(s),
      r: Math.hypot(s.width, s.height) * 0.62,
    }));
    const x = Math.min(...extents.map((p) => p.x - p.r)),
      y = Math.min(...extents.map((p) => p.y - p.r));
    const w = Math.max(...extents.map((p) => p.x + p.r)) - x,
      h = Math.max(...extents.map((p) => p.y + p.r)) - y;
    map.setAttribute("viewBox", [x, y, w, h].join(" "));
    for (const s of slots) {
      const p = center(s);
      const rect = svg("rect", {
        x: s.x,
        y: s.y,
        width: s.width,
        height: s.height,
        transform: `rotate(${s.rotation || 0} ${p.x} ${p.y})`,
        "data-uid": s.uid,
      });
      const title = document.createElementNS(map.namespaceURI, "title");
      rect.append(title);
      const value =
        [s.spaceGroup, s.spaceNumber].filter(Boolean).join("-") || label(s);
      const text = svg("text", {
        x: p.x,
        y: p.y,
        "font-size": Math.min(
          s.height * 0.4,
          (s.width * 1.35) / (value.length + 1),
        ),
      });
      text.textContent = value;
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label(s);
      button.disabled = !eligible(s);
      button.onclick = () => toggle(s);
      $("list").append(button);
      boxes.set(s, { rect, title, button, text });
    }
  }
  function toggle(s) {
    if (!s || !eligible(s)) return;
    const cam = current();
    cam.spaces = cam.spaces.includes(s.uid)
      ? cam.spaces.filter((uid) => uid !== s.uid)
      : [...cam.spaces, s.uid];
    paint();
  }
  function paint() {
    const selected = new Set(current().spaces);
    const covered = new Set(
      cameras.filter((c) => c.enabled).flatMap((c) => c.spaces),
    );
    for (const [s, { rect, button, title, text }] of boxes) {
      const checked = selected.has(s.uid);
      const owners = cameras
        .filter((c) => c.spaces.includes(s.uid))
        .map((c) => c.name);
      const kind = !eligible(s)
        ? "outside"
        : checked
          ? "selected"
          : owners.length
            ? "other"
            : "none";
      rect.dataset.kind = button.dataset.kind = text.dataset.kind = kind;
      button.setAttribute("aria-pressed", String(checked));
      title.textContent = button.title = [label(s), ...owners].join(" · ");
    }
    $("count").textContent = t(
      `選択中 ${selected.size}区画`,
      `${selected.size} selected`,
    );
    $("total").textContent = t(
      `案内対象 ${covered.size} / ${slots.length}区画`,
      `Included: ${covered.size} / ${slots.length}`,
    );
    $("status").textContent = slots.length
      ? ""
      : t(
          "先に配置図に駐車枠を追加してください。",
          "Add parking spaces to the map first.",
        );
    $("save").disabled = !slots.length;
    map.hidden = !slots.length;
    map.style.display = slots.length ? "block" : "none";
  }
  function choose(i) {
    index = i;
    picker.replaceChildren(
      ...cameras.map(
        (c, j) => new Option(c.name || t("名称未設定", "Unnamed"), String(j)),
      ),
    );
    picker.selectedIndex = i;
    $("name").value = current().name;
    $("id").value = current().id;
    $("enabled").checked = current().enabled;
    $("remove").disabled = cameras.length === 1;
    paint();
  }
  function add() {
    let n = 1;
    while (cameras.some((c) => c.name === t("カメラ", "Camera ") + n)) n++;
    const id = (sources[layout.facilityId] || []).find(
      (id) => !cameras.some((c) => c.id === id),
    );
    cameras.push({
      id: id || "camera-" + n,
      name: t("カメラ", "Camera ") + n,
      enabled: true,
      spaces: [],
    });
    choose(cameras.length - 1);
  }
  function open() {
    layout = getCurrentLayout();
    if (!layout) {
      alert(t("施設を選んでください。", "Choose a facility."));
      return;
    }
    slots = layout.objects.filter(
      (s) =>
        s.objectType === "parkingSpace" &&
        s.uid &&
        [s.x, s.y, s.width, s.height].every(Number.isFinite) &&
        s.width > 0 &&
        s.height > 0,
    );
    const valid = new Set(slots.filter(eligible).map((s) => s.uid));
    cameras = (layout.cameraRanges || []).map((c) => ({
      ...c,
      spaces: [...new Set(c.spaces.filter((uid) => valid.has(uid)))],
    }));
    $("facility").textContent =
      document.getElementById(
        "facility-select",
      ).selectedOptions[0]?.textContent;
    $("sources").replaceChildren(
      ...(sources[layout.facilityId] || []).map((id) => new Option(id, id)),
    );
    $("detail").open = false;
    draw();
    if (cameras.length) choose(0);
    else add();
    dialog.showModal();
    dialog.querySelector(".range-body").scrollTop = 0;
  }
  document
    .querySelectorAll("[data-open-ranges]")
    .forEach((b) => (b.onclick = open));
  picker.onchange = () => choose(picker.selectedIndex);
  $("name").oninput = (e) => {
    current().name = e.target.value;
    picker.options[index].textContent = e.target.value;
  };
  $("id").oninput = (e) => {
    current().id = e.target.value.trim();
  };
  $("enabled").onchange = (e) => {
    current().enabled = e.target.checked;
    paint();
  };
  $("add").onclick = add;
  $("remove").onclick = () => {
    if (
      !confirm(
        t(
          "このカメラの割り当てを削除しますか？",
          "Remove this camera assignment?",
        ),
      )
    )
      return;
    cameras.splice(index, 1);
    choose(Math.max(0, index - 1));
  };
  $("all").onclick = () => {
    current().spaces = slots.filter(eligible).map((s) => s.uid);
    paint();
  };
  $("clear").onclick = () => {
    current().spaces = [];
    paint();
  };
  const point = (e) =>
    new DOMPoint(e.clientX, e.clientY).matrixTransform(
      map.getScreenCTM().inverse(),
    );
  map.onpointerdown = (e) => {
    if (drag || e.button !== 0) return;
    map.setPointerCapture(e.pointerId);
    drag = {
      id: e.pointerId,
      start: point(e),
      x: e.clientX,
      y: e.clientY,
      uid: e.target.dataset.uid,
      rect: svg("rect", { class: "range-drag" }),
    };
  };
  function bounds(e) {
    const a = drag.start,
      b = point(e);
    return {
      x: Math.min(a.x, b.x),
      y: Math.min(a.y, b.y),
      width: Math.abs(a.x - b.x),
      height: Math.abs(a.y - b.y),
    };
  }
  map.onpointermove = (e) => {
    if (drag?.id !== e.pointerId) return;
    Object.entries(bounds(e)).forEach(([k, v]) => drag.rect.setAttribute(k, v));
  };
  function end() {
    drag?.rect.remove();
    drag = null;
  }
  map.onpointercancel = map.onlostpointercapture = (e) => {
    if (drag?.id === e.pointerId) end();
  };
  map.onpointerup = (e) => {
    if (drag?.id !== e.pointerId) return;
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 5)
      toggle(slots.find((s) => s.uid === drag.uid));
    else {
      const b = bounds(e),
        uids = new Set(current().spaces);
      for (const s of slots) {
        const p = center(s);
        if (
          eligible(s) &&
          p.x >= b.x &&
          p.x <= b.x + b.width &&
          p.y >= b.y &&
          p.y <= b.y + b.height
        )
          uids.add(s.uid);
      }
      current().spaces = [...uids];
      paint();
    }
    end();
  };
  dialog.onclose = end;
  dialog.onkeydown = (e) => e.stopPropagation();
  $("cancel").onclick = () => dialog.close();
  $("save").onclick = async () => {
    const invalid = cameras.findIndex(
      (c, i) =>
        !c.name.trim() ||
        !/^[a-zA-Z0-9_-]{1,64}$/.test(c.id) ||
        cameras.some(
          (o, j) =>
            j !== i && (o.id === c.id || o.name.trim() === c.name.trim()),
        ),
    );
    if (invalid >= 0) {
      choose(invalid);
      $("status").textContent = t(
        "名前とIDは重複できません。IDは半角英数字・ハイフン・下線で入力してください。",
        "Use unique names and IDs. IDs accept A–Z, 0–9, - and _.",
      );
      return;
    }
    if (getCurrentLayout() !== layout) {
      $("status").textContent = t(
        "施設が変わりました。開き直してください。",
        "Reopen for the current facility.",
      );
      return;
    }
    if (
      !cameras.some((c) => c.enabled && c.spaces.length) &&
      !confirm(
        t(
          "案内対象が0区画になります。保存しますか？",
          "No spaces will be offered. Save?",
        ),
      )
    )
      return;
    const pending = { ...layout, cameraRanges: structuredClone(cameras) };
    const id = layout.facilityId;
    const remote = getRemoteConfig().enabled;
    if (remote) {
      $("save").disabled = true;
      dialog.querySelector(".range-body").inert = true;
      $("cancel").disabled = true;
      dialog.oncancel = (e) => e.preventDefault();
      $("status").textContent = t("保存中…", "Saving…");
      clearTimeout(state.remoteSyncTimers.get(id));
      state.remoteSyncTimers.delete(id);
      const success = await syncLayoutByFacilityId(id, pending);
      dialog.oncancel = null;
      $("save").disabled =
        $("cancel").disabled =
        dialog.querySelector(".range-body").inert =
          false;
      if (!success || layout !== getCurrentLayout()) {
        $("status").textContent = t(
          "保存を確認できません。接続を確認して再度お試しください。",
          "Save could not be verified. Check your connection and retry.",
        );
        return;
      }
    }
    layout.cameraRanges = pending.cameraRanges;
    window.ParkingEditor?.record();
    persistLocalLayouts();
    document.dispatchEvent(new Event("parking:ranges-saved"));
    dialog.close();
  };
})();
