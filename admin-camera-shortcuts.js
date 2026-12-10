// 区画管理から直接、選択した施設の監視範囲と位置合わせを開く。
(() => {
  const heading = document.querySelector(".workspace-head");
  if (!heading) return;
  const bar = document.createElement("div");
  bar.id = "admin-camera-shortcuts";
  bar.className = "admin-camera-shortcuts";
  bar.innerHTML = `<span id="admin-camera-space-count"></span>
    <button type="button" data-open-ranges></button>
    <button type="button" data-action="alignment"></button>
    <button type="button" data-action="monitor"></button>`;
  heading.after(bar);
  bar.querySelector("[data-action=alignment]").onclick = () =>
    document.dispatchEvent(new Event("parking:open-camera-alignment"));
  const count = document.getElementById("admin-camera-space-count");
  function update() {
    const layout = getCurrentLayout();
    const spaces = (layout?.objects || []).filter(
      (o) => o.objectType === "parkingSpace",
    );
    const covered = new Set(
      (layout?.cameraRanges || [])
        .filter((c) => c.enabled)
        .flatMap((c) => c.spaces),
    );
    const n = spaces.filter(
      (s) =>
        s.cameraCoverage !== "outside" &&
        s.status !== "unavailable" &&
        covered.has(s.uid),
    ).length;
    const en = document.documentElement.lang === "en";
    count.textContent = en
      ? `${spaces.length} spaces · ${n} assigned`
      : `${spaces.length}区画 ・ 監視対象 ${n}`;
    document.getElementById("range-overview").textContent = count.textContent;
    bar.querySelector("[data-open-ranges]").textContent = en
      ? "Camera coverage"
      : "監視範囲を設定";
    bar.querySelector("[data-action=alignment]").textContent = en
      ? "Align map"
      : "位置合わせ";
    bar.querySelector("[data-action=monitor]").textContent = en
      ? "Check status"
      : "監視を確認";
  }
  new MutationObserver(update).observe(document.getElementById("map-canvas"), {
    childList: true,
  });
  new MutationObserver(update).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["lang"],
  });
  document.addEventListener("parking:ranges-saved", update);
  update();
})();
