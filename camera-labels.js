"use strict";
// 監視範囲・位置合わせで同じ番号を表示する。保存・判定のキーは常に元の UID。
window.ParkingCameraLabels = (() => {
  function name(item) {
    const number = String(mapDisplay.spaceNumber(item) || item.uid || "");
    const short = number.replace(/^space[_ -]?0*(\d+)$/i, "$1");
    const group = String(item.spaceGroup || "").normalize("NFKC").trim().replace(/(?:区画|列)$/u, "");
    return [group, short].filter(Boolean).join("-");
  }

  function create(svg, shape, item, corners, selected = false) {
    const title = document.createElementNS(svg.namespaceURI, "title");
    title.textContent = name(item);
    shape.append(title);
    const text = document.createElementNS(svg.namespaceURI, "text");
    text.setAttribute("class", "camera-slot-label");
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("dominant-baseline", "central");
    text.setAttribute("pointer-events", "none");
    text.setAttribute("font-size", "14");
    text.setAttribute("visibility", "hidden");
    text.textContent = title.textContent;
    svg.append(text);
    return {text, title, corners, selected};
  }

  // 写真のSVGは縦横倍率が違うため、画面上のピクセルで文字の収まりを判定する。
  function fit(svg, entries) {
    const matrix = svg.getScreenCTM();
    if (!matrix || !matrix.a || !matrix.d || !svg.clientWidth) return;
    const {a, d} = matrix;
    const occupied = [...svg.querySelectorAll("circle, text:not(.camera-slot-label)")].map(node => node.getBoundingClientRect());
    // Re-measure at the original font size after every viewport change.
    for(const entry of entries){entry.text.removeAttribute("transform");entry.text.setAttribute("visibility","hidden");}
    const viewport=svg.getBoundingClientRect();
    const measured = [...entries].sort((p,q) => Number(q.selected)-Number(p.selected))
      .map(entry => ({...entry, width:entry.text.getComputedTextLength() || 1}));
    for (const {text, corners, width} of measured) {
      const x = corners.reduce((sum,p) => sum+p[0],0)/corners.length;
      const y = corners.reduce((sum,p) => sum+p[1],0)/corners.length;
      // 四辺の内側に、余白込みの水平なラベルが収まる最大倍率。
      let scale = 1;
      corners.forEach(([px,py],i) => {
        const [qx,qy] = corners[(i+1)%corners.length];
        const nx = (py-qy)*d, ny = (qx-px)*a;
        const distance = Math.abs(nx*(x-px)*a + ny*(y-py)*d);
        const required = Math.abs(nx)*(width/2+3) + Math.abs(ny)*10;
        if (required) scale = Math.min(scale, distance/required);
      });
      const cx = a*x + matrix.e, cy = d*y + matrix.f;
      const w = (width/2+2)*scale, h = 9*scale;
      const box = {left:cx-w,right:cx+w,top:cy-h,bottom:cy+h};
      const visible = scale >= .7 && box.left >= viewport.left && box.right <= viewport.right &&
        box.top >= viewport.top && box.bottom <= viewport.bottom && !occupied.some(r => r.left < box.right && box.left < r.right &&
        r.top < box.bottom && box.top < r.bottom);
      text.setAttribute("visibility", visible ? "visible" : "hidden");
      if (!visible) continue;
      occupied.push(box);
      text.setAttribute("transform", "translate("+x+" "+y+") scale("+scale/a+" "+scale/d+")");
    }
  }
  return {name, create, fit};
})();
