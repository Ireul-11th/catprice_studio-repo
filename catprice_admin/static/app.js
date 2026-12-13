/* Tiện ích dùng chung: gọi API, định dạng số, toast, theme, đếm số, và bộ vẽ biểu đồ SVG tự viết */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const nf = new Intl.NumberFormat("vi-VN");
const vnd = n => n == null || isNaN(n) ? "—" : nf.format(Math.round(n)) + " ₫";
const tr = n => (n / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 2 }) + " tr";
const shortVnd = n => Math.abs(n) >= 1e6 ? (n / 1e6).toLocaleString("vi-VN", { maximumFractionDigits: 2 }) + " tr" : Math.abs(n) >= 1000 ? Math.round(n / 1000) + "k" : "0";
const f1 = (n, d = 1) => n == null || isNaN(n) ? "—" : Number(n).toLocaleString("vi-VN", { minimumFractionDigits: d, maximumFractionDigits: d });
const icons = () => window.lucide && lucide.createIcons();
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function api(url, opt = {}) {
  const o = { ...opt };
  if (o.body && !(o.body instanceof FormData)) { o.headers = { "Content-Type": "application/json" }; o.body = JSON.stringify(o.body); }
  const r = await fetch(url, o); const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || "Có lỗi xảy ra");
  return j;
}
function toast(msg, err) {
  const t = document.createElement("div"); t.className = "toast" + (err ? " err" : ""); t.textContent = msg;
  $("#toasts").append(t); setTimeout(() => { t.style.transition = "opacity .2s"; t.style.opacity = 0; setTimeout(() => t.remove(), 220); }, 3200);
}
function countUp(el, to, fmt = vnd, ms = 700) {            // số chạy lên khi dữ liệu về
  if (matchMedia("(prefers-reduced-motion:reduce)").matches) { el.textContent = fmt(to); return; }
  const t0 = performance.now();
  (function step(t) { const p = Math.min(1, (t - t0) / ms), e = 1 - Math.pow(1 - p, 3); el.textContent = fmt(to * e); if (p < 1) requestAnimationFrame(step); })(t0);
}
/* theme */
(function () {
  const s = localStorage.getItem("cp-theme") || (matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light");
  document.documentElement.dataset.theme = s;
})();
function toggleTheme() { const d = document.documentElement; d.dataset.theme = d.dataset.theme === "dark" ? "light" : "dark"; localStorage.setItem("cp-theme", d.dataset.theme); }
document.addEventListener("DOMContentLoaded", () => {
  $("#themeBtn")?.addEventListener("click", toggleTheme);
  $("#burger")?.addEventListener("click", () => $(".side").classList.toggle("open"));
  icons();
});
/* tooltip dùng chung */
const tip = (() => { const t = document.createElement("div"); t.className = "tip"; document.addEventListener("DOMContentLoaded", () => document.body.append(t));
  document.addEventListener("mousemove", e => { const a = e.target.closest("[data-tip]"); if (!a) { t.style.opacity = 0; return; } t.innerHTML = a.dataset.tip; t.style.opacity = 1; t.style.left = Math.min(e.clientX + 14, innerWidth - 250) + "px"; t.style.top = e.clientY + 14 + "px"; }); return t; })();

/* ============ Bộ vẽ biểu đồ SVG ============ */
const COLORS = ["var(--c1)", "var(--c4)", "var(--c3)", "var(--c5)", "var(--c2)", "var(--c6)"];
function niceTicks(lo, hi, n = 5) {
  if (lo === hi) { hi = lo + 1; }
  const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw);
  const a = Math.floor(lo / step) * step, out = []; for (let v = a; v <= hi + step * .5; v += step) out.push(+v.toFixed(10)); return out;
}
function chartFrame(W, H, m, xd, yd, o = {}) {
  const x = v => m.l + (v - xd[0]) / (xd[1] - xd[0] || 1) * (W - m.l - m.r), y = v => H - m.b - (v - yd[0]) / (yd[1] - yd[0] || 1) * (H - m.t - m.b);
  const yt = niceTicks(yd[0], yd[1], 5).filter(v => v >= yd[0] - 1e-9 && v <= yd[1] + 1e-9), fy = o.fy || (v => v);
  let s = `<g class="grid">${yt.map(v => `<line x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}"/>`).join("")}</g>`;
  s += yt.map(v => `<text x="${m.l - 8}" y="${y(v) + 4}" text-anchor="end">${fy(v)}</text>`).join("");
  s += `<line class="axis" x1="${m.l}" x2="${W - m.r}" y1="${H - m.b}" y2="${H - m.b}"/>`;
  if (o.xl) s += `<text x="${(m.l + W - m.r) / 2}" y="${H - 4}" text-anchor="middle">${o.xl}</text>`;
  if (o.yl) s += `<text transform="rotate(-90)" x="${-(m.t + H - m.b) / 2}" y="12" text-anchor="middle">${o.yl}</text>`;
  return { x, y, yt, s };
}
/* đường: series=[{name,color,dash,pts:[[x,y]],marker}] */
function lineChart(el, series, o = {}) {
  const W = 640, H = o.h || 280, m = { l: 62, r: 16, t: 14, b: 40 }, all = series.flatMap(s => s.pts);
  const xd = o.xd || [Math.min(...all.map(p => p[0])), Math.max(...all.map(p => p[0]))], ymin = o.ymin ?? Math.min(0, ...all.map(p => p[1])), ymax = Math.max(...all.map(p => p[1]), o.hline || 0) * 1.08;
  const yd = o.yd || [ymin, ymax || 1], f = chartFrame(W, H, m, xd, yd, o);
  let s = f.s;
  const xt = niceTicks(xd[0], xd[1], 6).filter(v => v >= xd[0] && v <= xd[1]); s += xt.map(v => `<text x="${f.x(v)}" y="${H - m.b + 16}" text-anchor="middle">${o.fx ? o.fx(v) : v}</text>`).join("");
  if (o.hline != null) s += `<line x1="${m.l}" x2="${W - m.r}" y1="${f.y(o.hline)}" y2="${f.y(o.hline)}" stroke="var(--c3)" stroke-width="2"/><text x="${m.l + 8}" y="${f.y(o.hline) - 7}" style="fill:var(--c3);font-weight:600">${o.hlabel || ""}</text>`;
  series.forEach((sr, i) => {
    const c = sr.color || COLORS[i], d = sr.pts.map((p, j) => (j ? "L" : "M") + f.x(p[0]).toFixed(1) + " " + f.y(p[1]).toFixed(1)).join("");
    s += `<path d="${d}" fill="none" stroke="${c}" stroke-width="2.4" stroke-linejoin="round" ${sr.dash ? `stroke-dasharray="${sr.dash}"` : ""} ${o.anim ? `class="draw" style="--len:3000" pathLength="3000"` : ""}/>`;
    if (sr.marker && sr.pts.length) { const p = sr.pts[sr.pts.length - 1]; s += sr.marker === "square" ? `<rect x="${f.x(p[0]) - 4}" y="${f.y(p[1]) - 4}" width="8" height="8" fill="${c}"/>` : `<circle cx="${f.x(p[0])}" cy="${f.y(p[1])}" r="4.5" fill="${c}"/>`; }
  });
  if (o.vline != null) s += `<line x1="${f.x(o.vline)}" x2="${f.x(o.vline)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--c4)" stroke-dasharray="4 4" stroke-width="2"/><circle cx="${f.x(o.vline)}" cy="${f.y(o.hline)}" r="6" fill="var(--c4)" stroke="var(--surface)" stroke-width="2"/><text x="${f.x(o.vline) + 8}" y="${m.t + 12}" style="fill:var(--c4);font-weight:600">${o.vlabel || ""}</text>`;
  if (o.cursor != null) s += `<line x1="${f.x(o.cursor)}" x2="${f.x(o.cursor)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--muted)" stroke-dasharray="2 3"/>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img">${s}</svg>`;
}
function histChart(el, h) {
  const W = 640, H = 300, m = { l: 44, r: 16, t: 14, b: 40 }, mx = Math.max(...h.counts) * 1.12, xd = [h.edges[0], h.edges.at(-1)], f = chartFrame(W, H, m, xd, [0, mx], { fy: v => v });
  let s = f.s; const bw = (W - m.l - m.r) / h.counts.length;
  h.counts.forEach((c, i) => { const x = f.x(h.edges[i]), y = f.y(c); s += `<rect class="grow" style="animation-delay:${i * 35}ms" data-tip="${vnd(h.edges[i])} – ${vnd(h.edges[i + 1])}<br><b>${c} mèo</b>" x="${x + 2}" y="${y}" width="${bw - 4}" height="${H - m.b - y}" rx="4" fill="var(--primary)" opacity=".85"/>`; });
  [0, 3, 6, 9, 12].forEach(i => { if (i < h.edges.length) s += `<text x="${f.x(h.edges[i])}" y="${H - m.b + 16}" text-anchor="middle">${tr(h.edges[i])}</text>`; });
  s += `<line x1="${f.x(h.median)}" x2="${f.x(h.median)}" y1="${m.t}" y2="${H - m.b}" stroke="var(--c4)" stroke-width="2" stroke-dasharray="5 4"/><text x="${f.x(h.median) + 6}" y="${m.t + 10}" style="fill:var(--c4);font-weight:600">Trung vị ${tr(h.median)}</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
function boxChart(el, boxes) {
  const W = 640, H = 300, m = { l: 62, r: 16, t: 14, b: 54 }, all = boxes.flatMap(b => [b.lo, b.hi, ...b.out]), yd = [0, Math.max(...all) * 1.08], f = chartFrame(W, H, m, [0, boxes.length], yd, { fy: tr });
  let s = f.s; const bw = (W - m.l - m.r) / boxes.length;
  boxes.forEach((b, i) => {
    const cx = m.l + bw * (i + .5), w = bw * .42, c = COLORS[i % 6];
    s += `<g class="fadein" style="animation-delay:${i * 80}ms" data-tip="<b>${esc(b.label)}</b> (${b.n} mèo)<br>Q1 ${vnd(b.q1)}<br>Trung vị ${vnd(b.med)}<br>Q3 ${vnd(b.q3)}"><line x1="${cx}" x2="${cx}" y1="${f.y(b.lo)}" y2="${f.y(b.hi)}" stroke="${c}" stroke-width="2"/><line x1="${cx - w / 4}" x2="${cx + w / 4}" y1="${f.y(b.lo)}" y2="${f.y(b.lo)}" stroke="${c}" stroke-width="2"/><line x1="${cx - w / 4}" x2="${cx + w / 4}" y1="${f.y(b.hi)}" y2="${f.y(b.hi)}" stroke="${c}" stroke-width="2"/>
      <rect x="${cx - w / 2}" y="${f.y(b.q3)}" width="${w}" height="${f.y(b.q1) - f.y(b.q3)}" rx="4" fill="${c}" fill-opacity=".25" stroke="${c}" stroke-width="2"/><line x1="${cx - w / 2}" x2="${cx + w / 2}" y1="${f.y(b.med)}" y2="${f.y(b.med)}" stroke="${c}" stroke-width="3"/></g>`;
    b.out.forEach(o => s += `<path d="M${cx} ${f.y(o) - 5}l5 5-5 5-5-5z" fill="${c}"/>`);
    const words = b.label.split(" "), mid = Math.ceil(words.length / 2);
    s += `<text x="${cx}" y="${H - m.b + 16}" text-anchor="middle">${esc(words.slice(0, mid).join(" "))}</text><text x="${cx}" y="${H - m.b + 29}" text-anchor="middle">${esc(words.slice(mid).join(" "))}</text>`;
  });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
function heatChart(el, c) {
  const n = c.labels.length, cell = 76, L = 108, T = 8, W = L + n * cell + 8, H = T + n * cell + 46;
  const col = v => { const a = Math.abs(v); return v >= 0 ? `color-mix(in srgb,var(--c1) ${a * 85}%,var(--surface))` : `color-mix(in srgb,var(--c4) ${a * 85}%,var(--surface))`; };
  let s = "";
  c.m.forEach((row, i) => { s += `<text x="${L - 8}" y="${T + i * cell + cell / 2 + 4}" text-anchor="end">${esc(c.labels[i])}</text>`;
    row.forEach((v, j) => s += `<g class="fadein" style="animation-delay:${(i + j) * 40}ms"><rect x="${L + j * cell + 2}" y="${T + i * cell + 2}" width="${cell - 4}" height="${cell - 4}" rx="8" fill="${col(v)}"/><text x="${L + j * cell + cell / 2}" y="${T + i * cell + cell / 2 + 4}" text-anchor="middle" style="fill:var(--fg);font-weight:600;font-size:12px">${(v > 0 ? "+" : "") + f1(v, 2)}</text></g>`); });
  c.labels.forEach((l, j) => { const w = l.split(" "), k = Math.ceil(w.length / 2); s += `<text x="${L + j * cell + cell / 2}" y="${T + n * cell + 18}" text-anchor="middle">${esc(w.slice(0, k).join(" "))}</text><text x="${L + j * cell + cell / 2}" y="${T + n * cell + 32}" text-anchor="middle">${esc(w.slice(k).join(" "))}</text>`; });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
/* thác nước: steps=[{label,value,kind:total|delta}] */
function waterfall(el, steps) {
  const W = 640, H = 300, m = { l: 62, r: 16, t: 24, b: 52 }; let run = 0; const bars = steps.map(s => { const a = s.kind === "total" ? 0 : run, b = s.kind === "total" ? s.value : run + s.value; run = b; return { ...s, a, b }; });
  const f = chartFrame(W, H, m, [0, bars.length], [0, Math.max(...bars.map(b => Math.max(b.a, b.b))) * 1.1], { fy: tr }), bw = (W - m.l - m.r) / bars.length; let s = f.s;
  bars.forEach((b, i) => { const x = m.l + bw * i + bw * .16, w = bw * .68, y1 = f.y(Math.max(b.a, b.b)), y2 = f.y(Math.min(b.a, b.b)), c = b.kind === "total" ? "var(--primary)" : b.value >= 0 ? "var(--c3)" : "var(--c4)";
    s += `<rect class="grow" style="animation-delay:${i * 110}ms" x="${x}" y="${y1}" width="${w}" height="${Math.max(2, y2 - y1)}" rx="5" fill="${c}"/><text class="fadein" x="${x + w / 2}" y="${y1 - 6}" text-anchor="middle" style="animation-delay:${i * 110 + 200}ms;fill:var(--fg);font-weight:600">${b.kind === "delta" && b.value > 0 ? "+" : ""}${shortVnd(b.value)}</text>`;
    const wd = b.label.split(" "), mid = Math.ceil(wd.length / 2); s += `<text x="${x + w / 2}" y="${H - m.b + 16}" text-anchor="middle">${esc(wd.slice(0, mid).join(" "))}</text><text x="${x + w / 2}" y="${H - m.b + 29}" text-anchor="middle">${esc(wd.slice(mid).join(" "))}</text>`;
    if (i < bars.length - 1) s += `<line x1="${x + w}" x2="${x + bw}" y1="${f.y(b.b)}" y2="${f.y(b.b)}" stroke="var(--muted)" stroke-dasharray="3 3"/>`; });
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`;
}
/* scatter dự đoán vs thực tế, kèm đường hồi quy xoay */
function scatterFit(el, actual, pred, o = {}) {
  const W = 640, H = 340, m = { l: 62, r: 16, t: 14, b: 44 }, mx = o.max || Math.max(...actual) * 1.05, f = chartFrame(W, H, m, [0, mx], [0, mx], { fy: tr, xl: "Giá thực tế", yl: "Giá mô hình dự đoán" });
  const xt = niceTicks(0, mx, 5).filter(v => v <= mx); let s = f.s + xt.map(v => `<text x="${f.x(v)}" y="${H - m.b + 16}" text-anchor="middle">${tr(v)}</text>`).join("");
  s += `<line x1="${f.x(0)}" y1="${f.y(0)}" x2="${f.x(mx)}" y2="${f.y(mx)}" stroke="var(--muted)" stroke-dasharray="5 5"/><text x="${f.x(mx) - 6}" y="${f.y(mx) + 14}" text-anchor="end">Dự đoán hoàn hảo</text>`;
  actual.forEach((a, i) => s += `<circle cx="${f.x(a)}" cy="${f.y(Math.min(Math.max(pred[i], 0), mx))}" r="3.6" fill="var(--c1)" fill-opacity=".6"/>`);
  const n = actual.length, ma = actual.reduce((p, c) => p + c, 0) / n, mp = pred.reduce((p, c) => p + c, 0) / n; let sxy = 0, sxx = 0; actual.forEach((a, i) => { sxy += (a - ma) * (pred[i] - mp); sxx += (a - ma) ** 2; });
  const k = sxy / (sxx || 1), b = mp - k * ma; s += `<line x1="${f.x(0)}" y1="${f.y(Math.min(Math.max(b, 0), mx))}" x2="${f.x(mx)}" y2="${f.y(Math.min(Math.max(k * mx + b, 0), mx))}" stroke="var(--c4)" stroke-width="3" stroke-linecap="round"/>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${s}</svg>`; return k;
}
