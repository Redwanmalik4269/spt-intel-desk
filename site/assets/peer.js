/* Peer analysis page. Reads data/peer.json written by `python -m pipeline.export`. Charts are plain SVG. */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d = 2) => v == null ? "-" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const pc = (v, d = 2) => v == null ? "-" : `${fmt(v, d)}%`;
  const pp = (v) => v == null ? "-" : `${v > 0 ? "+" : ""}${fmt(v, 2)} pp`;
  const cr = (mn) => mn == null ? "-" : fmt(mn / 10, 0); // BDT mn to crore
  const SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]; // validated categorical order
  const STATUS = { "Compliant": "ok", "Below buffer": "review", "Below minimum": "failed", "Negative capital": "critical" };
  const CORE_NBFI = ["DBH", "IPDC", "LANKABAFIN", "NHFIL", "UNITEDFIN"];
  const CORE_BANK = ["BRACBANK", "EBL", "CITYBANK", "PRIMEBANK", "UCB"];

  let D, ALL;
  const st = { sector: "NBFI", groups: new Set(), view: "reported", status: new Set(), pins: { NBFI: CORE_NBFI.slice(), Bank: CORE_BANK.slice() }, sort: ["car", -1], open: null };

  // ---------- helpers ----------
  const req = (r) => D.requirements[r.sector === "Bank" ? "bank" : "nbfi"];
  const VIEWS = { reported: "As reported", conso: "Consolidated where available", adjusted: "If deferred shortfall charged" };
  function car(r) {
    if (st.view === "conso" && r.other_basis === "Consolidated" && r.car_other_basis != null) return r.car_other_basis;
    if (st.view === "adjusted" && r.car_adjusted != null) return r.car_adjusted;
    return r.car;
  }
  function statusOf(r, v = car(r)) {
    const q = req(r);
    if (v == null) return "";
    if (v < 0) return "Negative capital";
    if (v < q.minimum_pct) return "Below minimum";
    if (v < q.required_pct) return "Below buffer";
    return "Compliant";
  }
  const badge = (s) => s ? `<span class="badge st-${STATUS[s] || "idle"}">${esc(s)}</span>` : "";
  const isIDLC = (r) => r.ticker === "IDLC";
  const sectorRows = () => ALL.filter((r) => r.sector === st.sector);
  function shown() {
    return sectorRows().filter((r) => (!st.groups.size || st.groups.has(r.peer_group)) && (!st.status.size || st.status.has(statusOf(r))));
  }
  const tipAttr = (lines) => ` data-tip="${esc(lines.join("\n"))}"`;
  const short = (n, k = 26) => n.length > k ? n.slice(0, k - 1) + "…" : n;

  // ---------- controls ----------
  function chips(name, options, active, multi) {
    return `<div class="ctl"><span class="ctl-label">${esc(name)}</span><div class="filters" role="group" aria-label="${esc(name)}">${options.map(([v, label]) =>
      `<button type="button" data-ctl="${esc(name)}" data-v="${esc(v)}" aria-pressed="${multi ? active.has(v) : active === v}">${esc(label)}</button>`).join("")}</div></div>`;
  }
  function renderControls() {
    const groups = [...new Set(sectorRows().map((r) => r.peer_group))].sort();
    const statuses = ["Compliant", "Below buffer", "Below minimum", "Negative capital"].filter((s) => st.sector === "Bank" || s !== "Below buffer");
    const pins = st.pins[st.sector];
    const pool = sectorRows().filter((r) => !isIDLC(r)).sort((a, b) => a.name.localeCompare(b.name));
    $("#controls").innerHTML =
      chips("Sector", [["NBFI", "NBFIs"], ["Bank", "Banks"]], st.sector, false) +
      chips("Ratio", Object.entries(VIEWS), st.view, false) +
      chips("Peer group", groups.map((g) => [g, g.replace(/^NBFI - /, "")]), st.groups, true) +
      chips("Status", statuses.map((s) => [s, s]), st.status, true) +
      `<details class="ctl pins"><summary>Compare with: ${pins.map((t) => esc(ALL.find((r) => r.ticker === t)?.name || t)).join(", ") || "none"}</summary>
        <div class="pin-list">${pool.map((r) => `<label><input type="checkbox" data-pin="${esc(r.ticker)}" ${pins.includes(r.ticker) ? "checked" : ""} ${!pins.includes(r.ticker) && pins.length >= 5 ? "disabled" : ""}> ${esc(r.name)}</label>`).join("")}</div></details>` +
      `<button type="button" class="reset" id="reset">Reset filters</button>`;
  }
  document.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-ctl]");
    if (b) {
      const v = b.dataset.v, c = b.dataset.ctl;
      if (c === "Sector") { st.sector = v; st.groups.clear(); st.status.clear(); st.open = null; }
      else if (c === "Ratio") st.view = v;
      else { const set = c === "Peer group" ? st.groups : st.status; set.has(v) ? set.delete(v) : set.add(v); }
      const keepOpen = document.querySelector(".pins")?.open; render(); if (keepOpen) document.querySelector(".pins").open = true;
      return;
    }
    if (e.target.id === "reset") { st.groups.clear(); st.status.clear(); st.view = "reported"; render(); return; }
    const th = e.target.closest("th[data-sort]");
    if (th) { const k = th.dataset.sort; st.sort = [k, st.sort[0] === k ? -st.sort[1] : (["name", "basis"].includes(k) ? 1 : -1)]; renderTable(); return; }
    const tr = e.target.closest("tr[data-t]");
    if (tr) { st.open = st.open === tr.dataset.t ? null : tr.dataset.t; renderTable(); }
  });
  document.addEventListener("keydown", (e) => {
    const tr = e.target.closest && e.target.closest("tr[data-t]");
    if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); st.open = st.open === tr.dataset.t ? null : tr.dataset.t; renderTable(); document.querySelector(`tr[data-t="${tr.dataset.t}"]`)?.focus(); }
  });
  document.addEventListener("change", (e) => {
    const t = e.target.dataset && e.target.dataset.pin;
    if (!t) return;
    const pins = st.pins[st.sector];
    if (e.target.checked && !pins.includes(t) && pins.length < 5) pins.push(t);
    if (!e.target.checked) pins.splice(pins.indexOf(t), 1);
    render(); document.querySelector(".pins").open = true;
  });

  // ---------- tooltip ----------
  const tip = $("#tip");
  document.addEventListener("mousemove", (e) => {
    const el = e.target.closest && e.target.closest("[data-tip]");
    if (!el) { tip.hidden = true; return; }
    tip.innerHTML = el.dataset.tip.split("\n").map((l, i) => i ? `<span>${esc(l)}</span>` : `<b>${esc(l)}</b>`).join("");
    tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = e.clientX + 14, y = e.clientY + 14;
    if (x + w > innerWidth - 8) x = e.clientX - w - 14;
    if (y + h > innerHeight - 8) y = e.clientY - h - 14;
    tip.style.left = x + "px"; tip.style.top = y + "px";
  });

  // ---------- charts ----------
  const W = 1000;
  function axisTicks(lo, hi, n = 6) {
    const span = hi - lo, raw = span / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= n) || 10 * mag;
    const out = [];
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(6));
    return out;
  }
  function empty(msg) { return `<p class="empty">${esc(msg)}</p>`; }

  function rankChart(rows) {
    rows = rows.filter((r) => car(r) != null).sort((a, b) => car(b) - car(a));
    if (!rows.length) return empty("No institution matches these filters.");
    const q = req(rows[0]);
    const vals = rows.map(car);
    const lo = Math.max(Math.min(0, ...vals), -25), hi = Math.max(...vals, q.required_pct) + 3;
    const L = 230, R = 70, top = 28, rh = 24, H = top + rows.length * rh + 30;
    const x = (v) => L + (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * (W - L - R);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Capital ratio by institution, ranked">`;
    for (const t of axisTicks(lo, hi)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${H - 26}"/><text class="tick" x="${x(t)}" y="${H - 10}" text-anchor="middle">${t}%</text>`;
    const lines = [[q.required_pct, `Required ${q.required_pct}%`]];
    if (q.minimum_pct !== q.required_pct) lines.push([q.minimum_pct, `Minimum ${q.minimum_pct}%`]);
    lines.forEach(([v, lab], i) => { s += `<line class="req" x1="${x(v)}" x2="${x(v)}" y1="${top - 8}" y2="${H - 26}"/><text class="req-l" x="${x(v) + 4}" y="${top - 12 - i * 0}" ${i ? 'text-anchor="end" dx="-8"' : ""}>${lab}</text>`; });
    s += `<line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${top - 6}" y2="${H - 26}"/>`;
    rows.forEach((r, i) => {
      const v = car(r), y = top + i * rh, st0 = statusOf(r), cls = STATUS[st0] || "idle";
      const x0 = x(0), x1 = x(v), clipped = v < lo || v > hi;
      const tipL = [r.name, `${VIEWS[st.view]}: ${pc(v)}`, `Basis: ${st.view === "conso" && r.other_basis === "Consolidated" ? "Consolidated" : r.basis}, FY${r.fy}`,
        `Status: ${st0}`, `Surplus vs requirement: Tk ${cr(r.surplus)} crore`, r.car_adjusted != null ? `If shortfall charged: ${pc(r.car_adjusted)}` : "", `Source: ${r.sources.capital}`].filter(Boolean);
      s += `<g class="row${isIDLC(r) ? " me" : ""}"${tipAttr(tipL)}><rect class="hit" x="0" y="${y}" width="${W}" height="${rh}"/>`;
      s += `<text class="lab" x="${L - 10}" y="${y + rh / 2 + 5}" text-anchor="end">${i + 1}. ${esc(short(r.name))}</text>`;
      s += `<rect class="bar b-${cls}" x="${Math.min(x0, x1)}" y="${y + 5}" width="${Math.max(1.5, Math.abs(x1 - x0))}" height="${rh - 10}" rx="3"/>`;
      if (clipped) s += `<path class="cut" d="M${x1 + 8} ${y + 3} l-6 6 l6 6 l-6 6" />`;
      const tx = v >= 0 ? x1 + 6 : Math.max(x1, 0) - 6;
      s += `<text class="val" x="${v >= 0 ? tx : x0 + 6}" y="${y + rh / 2 + 5}" ${v < 0 ? "" : ""}>${pc(v)}</text></g>`;
    });
    return s + `</svg><p class="key">${["Compliant", "Below buffer", "Below minimum", "Negative capital"].filter((k) => rows.some((r) => statusOf(r) === k)).map((k) => `<span class="k k-${STATUS[k]}">${k}</span>`).join("")}<span>Bars past the left edge are cut; the label gives the full value.</span></p>`;
  }

  function adjChart(rows) {
    rows = rows.filter((r) => r.car_adjusted != null && r.car != null).sort((a, b) => a.car_adjusted - b.car_adjusted);
    if (!rows.length) return empty("None of the institutions shown disclose an uncharged provision shortfall.");
    const q = req(rows[0]);
    const vals = rows.flatMap((r) => [r.car, r.car_adjusted]);
    const lo = Math.max(Math.min(...vals, 0), -100), hi = Math.max(...vals, q.required_pct) + 3;
    const L = 230, R = 30, top = 34, rh = 26, H = top + rows.length * rh + 30;
    const x = (v) => L + (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * (W - L - R);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Reported against adjusted capital ratio">`;
    s += `<g class="legend-svg"><circle cx="${L}" cy="12" r="6" class="dot-rep"/><text x="${L + 12}" y="17">As reported</text><circle cx="${L + 130}" cy="12" r="6" class="dot-adj"/><text x="${L + 142}" y="17">If shortfall charged</text></g>`;
    for (const t of axisTicks(lo, hi)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${H - 26}"/><text class="tick" x="${x(t)}" y="${H - 10}" text-anchor="middle">${t}%</text>`;
    s += `<line class="req" x1="${x(q.required_pct)}" x2="${x(q.required_pct)}" y1="${top - 8}" y2="${H - 26}"/>`;
    rows.forEach((r) => {
      const y = top + rows.indexOf(r) * rh + rh / 2;
      const short_ = r.prov_short_mn != null ? -r.prov_short_mn : r.deferral_mn;
      s += `<g class="row${isIDLC(r) ? " me" : ""}"${tipAttr([r.name, `Reported: ${pc(r.car)}`, `If charged: ${pc(r.car_adjusted)}${r.car_adjusted < lo ? " (beyond the frame)" : ""}`,
        `Uncharged shortfall: Tk ${cr(Math.abs(short_ || 0))} crore`, `Source: ${r.sources.asset_quality || r.sources.capital}`])}>`;
      s += `<rect class="hit" x="0" y="${y - rh / 2}" width="${W}" height="${rh}"/><text class="lab" x="${L - 10}" y="${y + 5}" text-anchor="end">${esc(short(r.name))}</text>`;
      s += `<line class="link" x1="${x(r.car)}" x2="${x(r.car_adjusted)}" y1="${y}" y2="${y}"/><circle class="dot-rep" cx="${x(r.car)}" cy="${y}" r="6"/><circle class="dot-adj" cx="${x(r.car_adjusted)}" cy="${y}" r="6"/>`;
      if (r.car_adjusted < lo) s += `<text class="val" x="${x(lo) + 10}" y="${y - 8}">${pc(r.car_adjusted, 1)}</text>`;
      s += `</g>`;
    });
    return s + "</svg>";
  }

  function scatter(rows) {
    rows = rows.filter((r) => r.npl != null && car(r) != null);
    if (!rows.length) return empty("No NPL figures for the institutions shown.");
    const q = req(rows[0]), pins = st.pins[st.sector];
    const xlo = 0, xhi = Math.min(100, Math.max(20, ...rows.map((r) => r.npl)) + 5);
    const ylo = Math.max(-40, Math.min(0, ...rows.map(car)) - 3), yhi = Math.max(...rows.map(car), q.required_pct) + 4;
    const L = 60, R = 30, T = 20, B = 50, H = 460;
    const x = (v) => L + (Math.min(xhi, Math.max(xlo, v)) - xlo) / (xhi - xlo) * (W - L - R);
    const y = (v) => T + (yhi - Math.min(yhi, Math.max(ylo, v))) / (yhi - ylo) * (H - T - B);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="NPL ratio against capital ratio">`;
    s += `<rect class="danger" x="${x(10)}" y="${y(q.required_pct)}" width="${x(xhi) - x(10)}" height="${y(ylo) - y(q.required_pct)}"/>`;
    for (const t of axisTicks(ylo, yhi)) s += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text class="tick" x="${L - 8}" y="${y(t) + 4}" text-anchor="end">${t}%</text>`;
    for (const t of axisTicks(xlo, xhi)) s += `<text class="tick" x="${x(t)}" y="${H - B + 18}" text-anchor="middle">${t}%</text>`;
    s += `<line class="req" x1="${L}" x2="${W - R}" y1="${y(q.required_pct)}" y2="${y(q.required_pct)}"/><text class="req-l" x="${W - R}" y="${y(q.required_pct) - 6}" text-anchor="end">Required ${q.required_pct}%</text>`;
    s += `<line class="req" x1="${x(10)}" x2="${x(10)}" y1="${T}" y2="${H - B}"/><text class="req-l" x="${x(10) + 4}" y="${T + 12}">NPL 10%</text>`;
    s += `<line class="zero" x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}"/>`;
    s += `<text class="axis-t" x="${(L + W - R) / 2}" y="${H - 8}" text-anchor="middle">Non-performing loans, % of loans</text><text class="axis-t" transform="translate(14 ${(T + H - B) / 2}) rotate(-90)" text-anchor="middle">Capital ratio</text>`;
    const order = rows.slice().sort((a, b) => (isIDLC(a) || pins.includes(a.ticker)) - (isIDLC(b) || pins.includes(b.ticker)));
    const boxes = [], labels = [], clippedOut = [];
    for (const r of order) {
      const v = car(r), cls = STATUS[statusOf(r)] || "idle", hl = isIDLC(r) || pins.includes(r.ticker);
      const cx = x(r.npl), cy = y(v);
      if (v < ylo || v > yhi || r.npl > xhi) clippedOut.push(r);
      s += `<g class="pt${isIDLC(r) ? " me" : ""}"${tipAttr([r.name, `NPL: ${pc(r.npl)}`, `Capital ratio: ${pc(v)}`, `Status: ${statusOf(r)}`, `NPL source: ${r.sources.asset_quality || "-"}`])}>`;
      s += `<circle class="hit" cx="${cx}" cy="${cy}" r="14"/><circle class="dot b-${cls}" cx="${cx}" cy="${cy}" r="${hl ? 8 : 6}"/></g>`;
      if (hl) labels.push([r, cx, cy]);
    }
    labels.sort((a, b) => isIDLC(b[0]) - isIDLC(a[0]));
    for (const [r, cx, cy] of labels) {
      const t = short(r.name), w = t.length * 6.9 + 4, h = 15;
      const cands = [[cx + 11, cy - 7], [cx - 11 - w, cy - 7], [cx - w / 2, cy - 26], [cx - w / 2, cy + 12], [cx + 11, cy - 24], [cx + 11, cy + 9], [cx - 11 - w, cy - 24], [cx - 11 - w, cy + 9]];
      const fit = cands.find(([bx, by]) => bx > L && bx + w < W - 4 && by > 2 && !boxes.some((o) => bx < o[0] + o[2] && bx + w > o[0] && by < o[1] + o[3] && by + h > o[1])) || cands[0];
      boxes.push([fit[0], fit[1], w, h]);
      s += `<text class="pt-l${isIDLC(r) ? " me" : ""}" x="${fit[0] + 2}" y="${fit[1] + 12}">${esc(t)}</text>`;
    }
    const note = clippedOut.length ? `<p class="hint">Pinned to the frame edge: ${clippedOut.map((r) => `${esc(r.name)} (capital ${pc(car(r), 0)}, NPL ${pc(r.npl, 0)})`).join("; ")}.</p>` : "";
    return s + `</svg><p class="key">${["Compliant", "Below buffer", "Below minimum", "Negative capital"].filter((k) => rows.some((r) => statusOf(r) === k)).map((k) => `<span class="k k-${STATUS[k]}">${k}</span>`).join("")}<span class="k k-zone">Danger zone</span><span>Labelled: ${st.sector === "NBFI" ? "IDLC and " : ""}the institutions chosen under Compare with. Hover any dot for its name.</span></p>${note}`;
  }

  function structure(rows) {
    rows = rows.filter((r) => r.tier1_ratio != null && car(r) != null && r.car > 0).sort((a, b) => (b.car || 0) - (a.car || 0));
    if (!rows.length) return empty("No institution shown discloses its Tier 1 ratio.");
    const hi = Math.max(...rows.map((r) => Math.max(r.car, r.tier1_ratio))) + 2;
    const W = 560, L = 175, R = 52, top = 34, rh = 24, H = top + rows.length * rh + 28;
    const x = (v) => L + v / hi * (W - L - R);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tier 1 and Tier 2 capital ratios">`;
    s += `<g class="legend-svg"><rect x="${L}" y="6" width="12" height="12" rx="2" fill="${SERIES[0]}"/><text x="${L + 18}" y="17">Tier 1</text><rect x="${L + 90}" y="6" width="12" height="12" rx="2" fill="${SERIES[1]}"/><text x="${L + 108}" y="17">Tier 2</text></g>`;
    for (const t of axisTicks(0, hi, 5)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${H - 24}"/><text class="tick" x="${x(t)}" y="${H - 8}" text-anchor="middle">${t}%</text>`;
    rows.forEach((r, i) => {
      const y = top + i * rh, t1 = Math.max(0, r.tier1_ratio), t2 = Math.max(0, r.car - r.tier1_ratio);
      s += `<g class="row${isIDLC(r) ? " me" : ""}"${tipAttr([r.name, `Tier 1: ${pc(r.tier1_ratio)}`, `Tier 2: ${pc(r.car - r.tier1_ratio)}`, `Tier 2 share of capital: ${pc(r.tier2_share, 1)}`, r.cet1_ratio != null ? `CET1: ${pc(r.cet1_ratio)}` : ""].filter(Boolean))}>`;
      s += `<rect class="hit" x="0" y="${y}" width="${W}" height="${rh}"/><text class="lab" x="${L - 10}" y="${y + rh / 2 + 5}" text-anchor="end">${esc(short(r.name, 21))}</text>`;
      s += `<rect x="${x(0)}" y="${y + 4}" width="${Math.max(0, x(t1) - x(0) - 1)}" height="${rh - 8}" fill="${SERIES[0]}" rx="2"/>`;
      if (t2 > 0.05) s += `<rect x="${x(t1) + 1}" y="${y + 4}" width="${Math.max(1, x(t1 + t2) - x(t1) - 1)}" height="${rh - 8}" fill="${SERIES[1]}" rx="2"/>`;
      s += `<text class="val" x="${x(t1 + t2) + 6}" y="${y + rh / 2 + 5}">${pc(r.car, 1)}</text></g>`;
    });
    return s + "</svg>";
  }

  function changeChart(rows) {
    rows = rows.filter((r) => r.car_change != null).sort((a, b) => b.car_change - a.car_change);
    if (!rows.length) return empty("No prior-year ratios for the institutions shown.");
    const m = Math.min(25, Math.max(2, ...rows.map((r) => Math.abs(r.car_change)))) * 1.1;
    const W = 560, L = 175, R = 20, top = 10, rh = 24, H = top + rows.length * rh + 28;
    const x = (v) => L + (Math.max(-m, Math.min(m, v)) + m) / (2 * m) * (W - L - R);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Change in capital ratio over the year">`;
    for (const t of axisTicks(-m, m, 6)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${H - 24}"/><text class="tick" x="${x(t)}" y="${H - 8}" text-anchor="middle">${t > 0 ? "+" : ""}${t}</text>`;
    s += `<line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${top}" y2="${H - 24}"/>`;
    rows.forEach((r, i) => {
      const y = top + i * rh, v = Math.abs(r.car_change) < 0.05 ? 0 : r.car_change, clipped = Math.abs(v) > m;
      s += `<g class="row${isIDLC(r) ? " me" : ""}"${tipAttr([r.name, `FY${r.fy - 1}: ${pc(r.car_prev)}`, `FY${r.fy}: ${pc(r.car)}`, `Change: ${pp(v)}`])}>`;
      s += `<rect class="hit" x="0" y="${y}" width="${W}" height="${rh}"/><text class="lab" x="${L - 10}" y="${y + rh / 2 + 5}" text-anchor="end">${esc(short(r.name, 21))}</text>`;
      s += `<rect class="bar ${v > 0 ? "b-up" : v < 0 ? "b-down" : "b-idle"}" x="${Math.min(x(0), x(v))}" y="${y + 4}" width="${Math.max(1.5, Math.abs(x(v) - x(0)))}" height="${rh - 8}" rx="2"/>`;
      s += `<text class="val" x="${v >= 0 ? x(v) + 5 : x(0) + 5}" y="${y + rh / 2 + 5}">${v > 0 ? "+" : ""}${fmt(v, 1)}${clipped ? " (beyond frame)" : ""}</text></g>`;
    });
    return s + `</svg><p class="key"><span class="k k-up">Improved</span><span class="k k-down">Weakened</span></p>`;
  }

  // ---------- latest quarter (Q3 2026) ----------
  const crs = (mn) => mn == null ? "-" : fmt(mn / 10, 1);
  const crsS = (mn) => mn == null ? "-" : `${mn > 0 ? "+" : ""}${fmt(mn / 10, 1)}`;
  function q3Shown() {
    const Q = (D.q3 && D.q3.institutions) || [];
    return Q.filter((r) => r.sector === st.sector && (!st.groups.size || st.groups.has(r.peer_group)));
  }
  function q3CapChart(rows) {
    rows = rows.filter((r) => r.car != null).sort((a, b) => b.car - a.car);
    if (!rows.length) return empty(st.sector === "NBFI" ? "No NBFI discloses its capital ratio in its Q3 2026 statements, IDLC included. The audited FY2025 ratios above remain the latest." : "None of the banks shown disclose a capital ratio at Q3.");
    const q = D.requirements[st.sector === "Bank" ? "bank" : "nbfi"];
    const vals = rows.flatMap((r) => [r.car, r.car_prior]).filter((v) => v != null);
    const lo = Math.min(0, ...vals), hi = Math.max(...vals, q.required_pct) + 3;
    const L = 230, R = 40, top = 34, rh = 28, H = top + rows.length * rh + 30;
    const x = (v) => L + (v - lo) / (hi - lo) * (W - L - R);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Capital ratio December 2025 and September 2026">`;
    s += `<g class="legend-svg"><circle cx="${L}" cy="12" r="6" class="dot-prior"/><text x="${L + 12}" y="17">31 Dec 2025</text><circle cx="${L + 120}" cy="12" r="6" fill="${SERIES[0]}" stroke="#fff" stroke-width="2"/><text x="${L + 132}" y="17">30 Sep 2026</text></g>`;
    for (const t of axisTicks(lo, hi)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${H - 26}"/><text class="tick" x="${x(t)}" y="${H - 10}" text-anchor="middle">${t}%</text>`;
    s += `<line class="req" x1="${x(q.required_pct)}" x2="${x(q.required_pct)}" y1="${top - 8}" y2="${H - 26}"/><text class="req-l" x="${x(q.required_pct) + 4}" y="${H - 30}">Required ${q.required_pct}%</text>`;
    rows.forEach((r, i) => {
      const y = top + i * rh + rh / 2;
      s += `<g class="row"${tipAttr([r.name + (r.basis_matches_fy ? "" : ` (${r.basis.toLowerCase()})`), `31 Dec 2025: ${pc(r.car_prior)}`, `30 Sep 2026: ${pc(r.car)}`, `Change: ${pp(r.car_change)}`, `Source: ${r.source}`])}>`;
      s += `<rect class="hit" x="0" y="${y - rh / 2}" width="${W}" height="${rh}"/><text class="lab" x="${L - 10}" y="${y + 5}" text-anchor="end">${esc(short(r.name))}</text>`;
      if (r.car_prior != null) s += `<line class="link" x1="${x(r.car_prior)}" x2="${x(r.car)}" y1="${y}" y2="${y}"/><circle class="dot-prior" cx="${x(r.car_prior)}" cy="${y}" r="6"/>`;
      s += `<circle cx="${x(r.car)}" cy="${y}" r="7" fill="${SERIES[0]}" stroke="#fff" stroke-width="2"/><text class="val" x="${Math.max(x(r.car), x(r.car_prior ?? r.car)) + 12}" y="${y + 4}">${pc(r.car)} (${pp(r.car_change)})</text></g>`;
    });
    return s + "</svg>";
  }
  function q3EqChart(rows) {
    const pos = rows.filter((r) => r.equity_change_pct != null).sort((a, b) => b.equity_change_pct - a.equity_change_pct);
    const neg = rows.filter((r) => r.equity_change_pct == null && r.equity != null && r.equity_prior != null);
    let s = "";
    if (pos.length) {
      const m = Math.min(60, Math.max(5, ...pos.map((r) => Math.abs(r.equity_change_pct)))) * 1.1;
      const W = 560, L = 175, R = 20, top = 10, rh = 24, H = top + pos.length * rh + 28;
      const x = (v) => L + (Math.max(-m, Math.min(m, v)) + m) / (2 * m) * (W - L - R);
      s += `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Change in equity since December 2025">`;
      for (const t of axisTicks(-m, m, 6)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top}" y2="${H - 24}"/><text class="tick" x="${x(t)}" y="${H - 8}" text-anchor="middle">${t > 0 ? "+" : ""}${t}%</text>`;
      s += `<line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${top}" y2="${H - 24}"/>`;
      pos.forEach((r, i) => {
        const y = top + i * rh, v = r.equity_change_pct, clipped = Math.abs(v) > m;
        s += `<g class="row${isIDLC(r) ? " me" : ""}"${tipAttr([r.name, `Equity ${r.comparison_date === "2026-06-30" ? "30 Jun 2026" : "31 Dec 2025"}: Tk ${cr(r.equity_prior)} crore`, `Equity 30 Sep 2026: Tk ${cr(r.equity)} crore`, `Change: ${v > 0 ? "+" : ""}${fmt(v, 1)}%`, `Source: ${r.source}`])}>`;
        s += `<rect class="hit" x="0" y="${y}" width="${W}" height="${rh}"/><text class="lab" x="${L - 10}" y="${y + rh / 2 + 5}" text-anchor="end">${esc(short(r.name, 21))}</text>`;
        s += `<rect class="bar ${v > 0 ? "b-up" : v < 0 ? "b-down" : "b-idle"}" x="${Math.min(x(0), x(v))}" y="${y + 4}" width="${Math.max(1.5, Math.abs(x(v) - x(0)))}" height="${rh - 8}" rx="2"/>`;
        s += `<text class="val" x="${v >= 0 ? x(v) + 5 : x(0) + 5}" y="${y + rh / 2 + 5}">${v > 0 ? "+" : ""}${fmt(v, 1)}%${clipped ? " (beyond frame)" : ""}</text></g>`;
      });
      s += "</svg>";
    }
    if (neg.length) s += `<p class="hint">Negative equity at the start of the period (change in Tk crore): ${neg.sort((a, b) => a.equity_change - b.equity_change).map((r) => `${esc(r.name)} ${crsS(r.equity_change)}${r.equity < 0 && r.equity_prior >= 0 ? " (turned negative)" : ""}`).join("; ")}.</p>`;
    return s || empty("No Q3 figures for the institutions shown.");
  }
  function q3RoeChart(rows) {
    rows = rows.filter((r) => r.roe_ann != null).sort((a, b) => b.roe_ann - a.roe_ann);
    if (!rows.length) return empty("No Q3 figures for the institutions shown.");
    const vals = rows.flatMap((r) => [r.roe_ann, r.fy_roe]).filter((v) => v != null);
    const lo = Math.max(-40, Math.min(0, ...vals)), hi = Math.min(40, Math.max(...vals)) + 2;
    const W = 560, L = 175, R = 50, top = 30, rh = 24, H = top + rows.length * rh + 28;
    const x = (v) => L + (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * (W - L - R);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Return on equity FY2025 and 9M 2026">`;
    s += `<g class="legend-svg"><circle cx="${L}" cy="12" r="6" class="dot-prior"/><text x="${L + 12}" y="17">FY2025</text><circle cx="${L + 85}" cy="12" r="6" fill="${SERIES[0]}" stroke="#fff" stroke-width="2"/><text x="${L + 97}" y="17">9M 2026, annualised</text></g>`;
    for (const t of axisTicks(lo, hi, 5)) s += `<line class="grid" x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${H - 24}"/><text class="tick" x="${x(t)}" y="${H - 8}" text-anchor="middle">${t}%</text>`;
    s += `<line class="zero" x1="${x(0)}" x2="${x(0)}" y1="${top - 6}" y2="${H - 24}"/>`;
    rows.forEach((r, i) => {
      const y = top + i * rh + rh / 2;
      s += `<g class="row${isIDLC(r) ? " me" : ""}"${tipAttr([r.name, `FY2025 ROE: ${pc(r.fy_roe)}`, `9M 2026 annualised: ${pc(r.roe_ann)}`, `9M profit: Tk ${crs(r.npat)} crore (9M 2025: ${crs(r.npat_prev)})`])}>`;
      s += `<rect class="hit" x="0" y="${y - rh / 2}" width="${W}" height="${rh}"/><text class="lab" x="${L - 10}" y="${y + 5}" text-anchor="end">${esc(short(r.name, 21))}</text>`;
      if (r.fy_roe != null) s += `<line class="link" x1="${x(r.fy_roe)}" x2="${x(r.roe_ann)}" y1="${y}" y2="${y}"/><circle class="dot-prior" cx="${x(r.fy_roe)}" cy="${y}" r="5"/>`;
      s += `<circle cx="${x(r.roe_ann)}" cy="${y}" r="6" fill="${SERIES[0]}" stroke="#fff" stroke-width="2"/><text class="val" x="${Math.max(x(r.roe_ann), x(r.fy_roe ?? r.roe_ann)) + 10}" y="${y + 4}">${pc(r.roe_ann, 1)}</text></g>`;
    });
    return s + "</svg>";
  }
  function renderQ3() {
    const all = (D.q3 && D.q3.institutions) || [];
    const sec = $("#q3-sec");
    if (!all.length) { sec.hidden = true; return; }
    const rows = q3Shown();
    const nB = all.filter((r) => r.sector === "Bank").length, nN = all.filter((r) => r.sector === "NBFI").length;
    $("#q3-hint").textContent = `Unaudited Q3 statements for ${nB} banks and ${nN} NBFIs (${rows.length} shown). Most do not disclose a capital ratio at Q3, so profit and the change in equity show whether capital is being built or eroded. The rankings above stay on the audited FY2025 figures.`;
    const prof = rows.filter((r) => r.npat != null), up = prof.filter((r) => /up|narrowed|Turned to profit/.test(r.profit_trend)).length;
    const loss = prof.filter((r) => r.npat < 0).length;
    const eqUp = rows.filter((r) => r.equity_change != null && r.equity_change > 0).length;
    const me = all.find(isIDLC);
    $("#q3-kpis").innerHTML = [
      st.sector === "NBFI" && me && ["c-ok", "IDLC 9M 2026 profit (solo)", `Tk ${crs(me.npat)} cr`, `${me.npat_growth >= 0 ? "+" : ""}${fmt(me.npat_growth, 1)}% on 9M 2025; ROE ${pc(me.roe_ann, 1)} annualised`],
      ["", "Profit improved on 9M 2025", `${up} of ${prof.length}`, "higher profit, smaller loss, or back to profit"],
      ["c-failed", "Loss-making in 9M 2026", `${loss} of ${prof.length}`, ""],
      ["c-review", "Equity up since year-end", `${eqUp} of ${rows.filter((r) => r.equity_change != null).length}`, ""],
    ].filter(Boolean).map(([c, t, v, s]) => `<div class="${c}"><dt>${esc(t)}</dt><dd>${v}</dd>${s ? `<dd class="kpi-sub">${esc(s)}</dd>` : ""}</div>`).join("");
    $("#q3-cap").innerHTML = q3CapChart(rows);
    $("#q3-eq").innerHTML = q3EqChart(rows);
    $("#q3-roe").innerHTML = q3RoeChart(rows);
    const sorted = rows.slice().sort((a, b) => (isIDLC(b) - isIDLC(a)) || ((b.npat ?? -1e12) - (a.npat ?? -1e12)));
    let h = `<thead><tr><th scope="col">Institution</th><th scope="col">Basis</th><th scope="col" class="num">9M 2026 profit (Tk cr)</th><th scope="col" class="num">9M 2025</th><th scope="col">Trend</th><th scope="col" class="num">ROE, annualised</th><th scope="col" class="num">Equity change since year-end</th><th scope="col" class="num">Asset growth</th><th scope="col" class="num">Capital ratio Sep 2026</th><th scope="col">Warnings</th></tr></thead><tbody>`;
    for (const r of sorted) {
      h += `<tr class="${isIDLC(r) ? "me" : ""}"><td><b>${esc(r.name)}</b>${r.months !== 9 ? `<span class="sub">${r.months} months (Jul-Sep 2026)</span>` : ""}</td><td>${esc(r.basis)}${r.basis_matches_fy ? "" : '<span class="sub">only basis published</span>'}</td>
        <td class="num">${crs(r.npat)}</td><td class="num">${crs(r.npat_prev)}</td><td>${esc(r.profit_trend)}${r.npat_growth != null ? ` (${r.npat_growth > 0 ? "+" : ""}${fmt(r.npat_growth, 0)}%)` : ""}</td>
        <td class="num">${pc(r.roe_ann, 1)}</td><td class="num">${r.equity_change_pct != null ? `${r.equity_change_pct > 0 ? "+" : ""}${fmt(r.equity_change_pct, 1)}%` : `${crsS(r.equity_change)} cr`}</td>
        <td class="num">${r.assets_growth != null ? `${r.assets_growth > 0 ? "+" : ""}${fmt(r.assets_growth, 1)}%` : "-"}</td>
        <td class="num">${r.car != null ? `${pc(r.car)}<span class="sub">Dec: ${pc(r.car_prior)}</span>` : '<span class="none">not disclosed</span>'}</td>
        <td class="warn-cell" title="${esc(r.source + (r.note ? " | " + r.note : ""))}">${r.flags.length ? r.flags.map(esc).join("<br>") : '<span class="none">None</span>'}</td></tr>`;
    }
    $("#q3-table").innerHTML = h + "</tbody>";
  }

  // ---------- compare + trend ----------
  function rankIn(rows, r, key, higher = true) {
    const vals = rows.map((x) => x[key]).filter((v) => v != null);
    if (r[key] == null) return "";
    return `${1 + vals.filter((v) => higher ? v > r[key] : v < r[key]).length} of ${vals.length}`;
  }
  function compareSet() {
    const pins = st.pins[st.sector];
    const head = st.sector === "NBFI" ? [ALL.find(isIDLC)] : [];
    return head.concat(pins.map((t) => ALL.find((r) => r.ticker === t)).filter(Boolean));
  }
  function renderCompare() {
    const set = compareSet(), pool = sectorRows();
    $("#compare-title").textContent = st.sector === "NBFI" ? "IDLC against chosen peers" : "Chosen banks side by side";
    if (!set.length) { $("#compare").innerHTML = `<tbody><tr><td>${empty("Choose peers in the filters above.")}</td></tr></tbody>`; $("#trend").innerHTML = ""; return; }
    const M = [
      ["Capital ratio", "car", (v) => pc(v), true], ["Capital ratio, other basis", "car_other_basis", (v) => pc(v), true],
      ["Tier 1 ratio", "tier1_ratio", (v) => pc(v), true], ["Tier 2 share of capital", "tier2_share", (v) => pc(v, 1), false],
      ...(st.sector === "Bank" ? [["CET1 ratio", "cet1_ratio", (v) => pc(v), true], ["Leverage ratio", "leverage", (v) => pc(v), true], ["LCR", "lcr", (v) => pc(v), true], ["NSFR", "nsfr", (v) => pc(v), true]] : []),
      ["Surplus over requirement (Tk crore)", "surplus", cr, true], ["If deferred shortfall charged", "car_adjusted", (v) => pc(v), true],
      ["NPL ratio", "npl", (v) => pc(v), false], ["ROE", "roe", (v) => pc(v), true], ["ROA", "roa", (v) => pc(v), true],
      ["RWA density (RWA / assets)", "rwa_density", (v) => pc(v, 1), null], ["Capital self-sufficiency (Tk crore)", "self_sufficiency", cr, true],
      ["Total assets (Tk crore)", "total_assets", cr, null],
    ];
    let h = `<thead><tr><th scope="col">Metric</th>${set.map((r) => `<th scope="col" class="num${isIDLC(r) ? " me-col" : ""}">${esc(r.name)}<span class="sub">${r.basis}, FY${r.fy}</span></th>`).join("")}</tr></thead><tbody>`;
    for (const [label, key, f, hi] of M) {
      h += `<tr><th scope="row">${esc(label)}</th>${set.map((r) => `<td class="num${isIDLC(r) ? " me-col" : ""}">${f(r[key])}${hi != null && r[key] != null ? `<span class="sub">rank ${rankIn(pool, r, key, hi)}</span>` : ""}</td>`).join("")}</tr>`;
    }
    const Q3R = [["9M 2026 profit (Tk crore)", (q) => crs(q.npat)], ["9M 2025 profit (Tk crore)", (q) => crs(q.npat_prev)],
      ["ROE, 9M 2026 annualised", (q) => pc(q.roe_ann, 1)], ["Equity change since year-end", (q) => q.equity_change_pct != null ? `${q.equity_change_pct > 0 ? "+" : ""}${fmt(q.equity_change_pct, 1)}%` : `${q.equity_change == null ? "-" : (q.equity_change > 0 ? "+" : "") + fmt(q.equity_change / 10, 1)} cr`],
      ["Capital ratio, 30 Sep 2026", (q) => q.car != null ? pc(q.car) : "not disclosed"]];
    if (set.some((r) => r.q3)) {
      h += `<tr class="grp"><th scope="row" colspan="${set.length + 1}">Q3 2026, unaudited</th></tr>`;
      for (const [label, f] of Q3R) h += `<tr><th scope="row">${esc(label)}</th>${set.map((r) => `<td class="num${isIDLC(r) ? " me-col" : ""}">${r.q3 ? f(r.q3) : "-"}</td>`).join("")}</tr>`;
    }
    h += `<tr><th scope="row">Warnings</th>${set.map((r) => `<td class="num warn-cell">${r.flags.length ? r.flags.map(esc).join("<br>") : '<span class="none">None</span>'}</td>`).join("")}</tr></tbody>`;
    $("#compare").innerHTML = h;

    // trend lines
    const years = ["2021", "2022", "2023", "2024", "2025", "2026", "Sep 2026"].filter((y) => set.some((r) => r.trend[y] != null));
    const withHist = set.filter((r) => Object.keys(r.trend).length >= 2);
    $("#trend-hint").textContent = `Year-end ratios on each institution's comparison basis; "Sep 2026" is the unaudited Q3 ratio where the bank discloses one. ${set.length - set.filter((r) => Object.keys(r.trend).length >= 3).length} of ${set.length} have only two years in the reports read so far; longer lines need older reports added.`;
    if (!withHist.length) { $("#trend").innerHTML = empty("No history for the institutions chosen."); return; }
    const vals = withHist.flatMap((r) => Object.values(r.trend));
    const q = req(set[0]);
    const lo = Math.max(-40, Math.min(0, ...vals)), hi = Math.max(...vals, q.required_pct) + 3;
    const L = 60, R = 190, T = 16, B = 34, H = 340;
    const x = (yr) => L + years.indexOf(yr) / Math.max(1, years.length - 1) * (W - L - R);
    const y = (v) => T + (hi - Math.max(lo, v)) / (hi - lo) * (H - T - B);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Capital ratio over time">`;
    for (const t of axisTicks(lo, hi, 5)) s += `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/><text class="tick" x="${L - 8}" y="${y(t) + 4}" text-anchor="end">${t}%</text>`;
    years.forEach((yr) => { s += `<text class="tick" x="${x(yr)}" y="${H - 10}" text-anchor="middle">${yr}</text>`; });
    s += `<line class="req" x1="${L}" x2="${W - R}" y1="${y(q.required_pct)}" y2="${y(q.required_pct)}"/><text class="req-l" x="${L + 4}" y="${y(q.required_pct) - 5}">Required ${q.required_pct}%</text>`;
    const ends = [];
    set.forEach((r, i) => {
      const pts = years.filter((yr) => r.trend[yr] != null).map((yr) => [x(yr), y(r.trend[yr]), yr, r.trend[yr]]);
      if (!pts.length) return;
      const c = SERIES[i % SERIES.length];
      s += `<polyline fill="none" stroke="${c}" stroke-width="${isIDLC(r) ? 3 : 2}" points="${pts.map((p) => p[0] + "," + p[1]).join(" ")}"/>`;
      pts.forEach((p) => { s += `<g${tipAttr([r.name, `FY${p[2]}: ${pc(p[3])}`])}><circle cx="${p[0]}" cy="${p[1]}" r="12" class="hit"/><circle cx="${p[0]}" cy="${p[1]}" r="4.5" fill="${c}" stroke="#fff" stroke-width="2"/></g>`; });
      const last = pts[pts.length - 1];
      ends.push({ y: last[1], x: last[0], name: r.name, c });
    });
    ends.sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 15) ends[i].y = ends[i - 1].y + 15;
    ends.forEach((e) => { s += `<text class="end-l" x="${W - R + 12}" y="${e.y + 4}"><tspan fill="${e.c}">●</tspan> ${esc(short(e.name))}</text>`; });
    $("#trend").innerHTML = s + "</svg>";
  }

  // ---------- risk map ----------
  function renderHeat(rows) {
    const bank = st.sector === "Bank", q = D.requirements[bank ? "bank" : "nbfi"];
    const tests = [
      [`Capital ≥ ${q.required_pct}%`, (r) => r.car == null ? null : r.car >= q.required_pct],
      [`Capital ≥ ${q.required_pct}% if shortfall charged`, (r) => r.car_adjusted == null ? (r.car == null ? null : r.car >= q.required_pct) : r.car_adjusted >= q.required_pct],
      ...(bank ? [[`CET1 ≥ ${q.cet1_pct}%`, (r) => r.cet1_ratio == null ? null : r.cet1_ratio >= q.cet1_pct],
        [`Leverage ≥ ${q.leverage_pct}%`, (r) => r.leverage == null ? null : r.leverage >= q.leverage_pct],
        ["LCR ≥ 100%", (r) => r.lcr == null ? null : r.lcr >= q.lcr_pct], ["NSFR ≥ 100%", (r) => r.nsfr == null ? null : r.nsfr >= q.nsfr_pct]]
        : [[`Tier 1 ≥ ${q.tier1_pct}%`, (r) => r.tier1_ratio == null ? null : r.tier1_ratio >= q.tier1_pct]]),
      ["NPL ≤ 10%", (r) => r.npl == null ? null : r.npl <= 10],
      ["No uncharged provision shortfall", (r) => !((r.prov_short_mn || 0) < 0 || (r.deferral_mn || 0) > 0)],
      ["Profitable", (r) => r.roe == null && r.npat == null ? null : (r.npat ?? r.roe) >= 0],
      ["Ratio up on the year", (r) => r.car_change == null ? null : r.car_change >= 0],
    ];
    const res = rows.map((r) => ({ r, cells: tests.map(([, f]) => f(r)) })).map((o) => ({ ...o, bad: o.cells.filter((c) => c === false).length }))
      .sort((a, b) => b.bad - a.bad || (a.r.car ?? 0) - (b.r.car ?? 0));
    let h = `<thead><tr><th scope="col">Institution</th>${tests.map(([t]) => `<th scope="col" class="c">${esc(t)}</th>`).join("")}<th scope="col" class="c">Failures</th></tr></thead><tbody>`;
    for (const { r, cells, bad } of res) {
      h += `<tr class="${isIDLC(r) ? "me" : ""}"><th scope="row">${esc(r.name)}</th>${cells.map((c, i) => `<td class="c ${c === null ? "h-na" : c ? "h-ok" : "h-bad"}" title="${esc(tests[i][0])}">${c === null ? "–" : c ? "✓" : "✕"}</td>`).join("")}<td class="c"><b>${bad}</b></td></tr>`;
    }
    $("#heat").innerHTML = h + "</tbody>";
  }

  // ---------- table + profile ----------
  const COLS = [
    ["name", "Institution"], ["basis", "Basis"], ["car", "Capital ratio"], ["car_change", "Change"], ["car_adjusted", "If charged"],
    ["tier1_ratio", "Tier 1"], ["npl", "NPL"], ["roe", "ROE"], ["surplus", "Surplus (Tk cr)"], ["status", "Status"],
  ];
  function cell(r, k) {
    switch (k) {
      case "name": return `<b>${esc(r.name)}</b>${r.coverage === "Partial" ? ' <span class="badge st-idle" title="' + esc(r.gaps) + '">Partial</span>' : ""}`;
      case "peer_group": return esc(r.peer_group.replace(/^NBFI - /, ""));
      case "basis": return `${esc(r.basis)}<span class="sub">FY${r.fy}</span>`;
      case "car": return pc(car(r));
      case "car_change": return pp(r.car_change);
      case "car_adjusted": return pc(r.car_adjusted);
      case "surplus": return cr(r.surplus);
      case "status": return badge(statusOf(r));
      case "tier1_ratio": case "npl": case "roe": return pc(r[k]);
    }
    return esc(r[k]);
  }
  function profile(r) {
    const q = req(r), bank = r.sector === "Bank";
    const kv = [
      ["Capital ratio (" + r.basis.toLowerCase() + ")", pc(r.car)], [`Capital ratio (${(r.other_basis || "other basis").toLowerCase()})`, pc(r.car_other_basis)],
      ["Prior year", pc(r.car_prev)], ["Required", pc(r.required_pct, 1)], ["Headroom", pp(r.headroom_pp)],
      ["Total capital (Tk crore)", cr(r.total_capital)], ["Tier 1 / Tier 2 (Tk crore)", `${cr(r.tier1)} / ${cr(r.tier2)}`], ["Risk-weighted assets (Tk crore)", cr(r.rwa)],
      ["Required capital (Tk crore)", cr(r.required_capital)], ["Surplus / shortfall (Tk crore)", cr(r.surplus)],
      ["Tier 1 ratio", pc(r.tier1_ratio)], ["Tier 2 share of capital", pc(r.tier2_share, 1)],
      ...(bank ? [["CET1 ratio", pc(r.cet1_ratio)], ["CET1 shortfall vs " + q.cet1_pct + "% (Tk crore)", cr(r.cet1_shortfall_mn)], ["Leverage ratio", pc(r.leverage)], ["LCR", pc(r.lcr)], ["NSFR", pc(r.nsfr)]] : []),
      ["NPL ratio (prior year)", `${pc(r.npl)} (${pc(r.npl_prev)})`], ["Uncharged provision shortfall (Tk crore)", cr(r.prov_short_mn != null ? -r.prov_short_mn : r.deferral_mn)],
      ["Ratio if charged", pc(r.car_adjusted)], ["Total assets (Tk crore)", cr(r.total_assets)], ["Book equity (Tk crore)", cr(r.equity)],
      ["Net profit after tax (Tk crore)", cr(r.npat)], ["ROE / ROA", `${pc(r.roe)} / ${pc(r.roa)}`], ["RWA density", pc(r.rwa_density, 1)],
      ["Equity to assets", pc(r.equity_to_assets)], ["RWA growth / Tier 1 growth", `${pc(r.rwa_growth, 1)} / ${pc(r.tier1_growth, 1)}`],
      ["Capital self-sufficiency (Tk crore)", cr(r.self_sufficiency)],
    ];
    const src = r.sources;
    return `<div class="profile"><dl class="kv">${kv.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd></div>`).join("")}</dl>
      <div class="prof-side"><h3>Warnings</h3>${r.flags.length ? `<ul>${r.flags.map((f) => `<li>${esc(f)}</li>`).join("")}</ul>` : "<p>None.</p>"}
      <h3>Sources</h3><ul class="src-list"><li>Capital: ${esc(src.capital)}${src.capital_note && src.capital_note !== "BDT mn" ? ` <span class="sub">${esc(src.capital_note)}</span>` : ""}</li>
      ${src.statements ? `<li>Statements: ${esc(src.statements)}</li>` : ""}${src.asset_quality ? `<li>Asset quality: ${esc(src.asset_quality)}${src.asset_quality_note ? ` <span class="sub">${esc(src.asset_quality_note)}</span>` : ""}</li>` : ""}</ul>
      <h3>Basis</h3><p>${esc(r.basis)}: ${esc(r.basis_reason || "only basis available")}</p>
      ${r.q3 ? `<h3>Q3 2026 (unaudited, ${esc(r.q3.basis.toLowerCase())})</h3><p>9M profit Tk ${crs(r.q3.npat)} crore (9M 2025: ${crs(r.q3.npat_prev)}); equity ${r.q3.equity_change_pct != null ? `${r.q3.equity_change_pct > 0 ? "+" : ""}${fmt(r.q3.equity_change_pct, 1)}%` : `${crs(r.q3.equity_change)} crore`} since the year-end${r.q3.car != null ? `; capital ratio ${pc(r.q3.car)} (Dec ${pc(r.q3.car_prior)})` : ""}. <span class="sub">${esc(r.q3.source)}</span></p>` : ""}
      <h3>Data checks</h3><p>${r.checks.pass} passed, ${r.checks.fail} failed, ${r.checks.na} not applicable.${r.gaps ? ` Missing: ${esc(r.gaps)}.` : ""}</p></div></div>`;
  }
  function renderTable() {
    const rows = shown();
    const [k, dir] = st.sort;
    const val = (r) => k === "car" ? car(r) : k === "status" ? ["Negative capital", "Below minimum", "Below buffer", "Compliant"].indexOf(statusOf(r)) : r[k];
    rows.sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va == null) return 1; if (vb == null) return -1;
      return typeof va === "string" ? dir * va.localeCompare(vb) : dir * (va - vb);
    });
    let h = `<thead><tr>${COLS.map(([c, l], i) => `<th scope="col" data-sort="${c}" class="sortable${i > 1 ? " num" : ""}" aria-sort="${k === c ? (dir > 0 ? "ascending" : "descending") : "none"}">${esc(l)}${k === c ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead><tbody>`;
    for (const r of rows) {
      h += `<tr data-t="${esc(r.ticker)}" tabindex="0" class="click${isIDLC(r) ? " me" : ""}" aria-expanded="${st.open === r.ticker}">${COLS.map(([c], i) => `<td class="${i > 1 ? "num" : ""}">${cell(r, c)}</td>`).join("")}</tr>`;
      if (st.open === r.ticker) h += `<tr class="detail"><td colspan="${COLS.length}">${profile(r)}</td></tr>`;
    }
    $("#table").innerHTML = h + "</tbody>";
  }

  // ---------- trust ----------
  function renderTrust() {
    const v = D.validation, c = D.coverage;
    let h = `<dl class="counts"><div class="c-ok"><dt>Checks passed</dt><dd>${v.pass} of ${v.checks}</dd></div><div class="c-failed"><dt>Checks failed</dt><dd>${v.fail}</dd></div>
      <div><dt>Fully covered</dt><dd>${c.Full || 0}</dd></div><div class="c-review"><dt>Partly covered</dt><dd>${c.Partial || 0}</dd></div><div class="c-stale"><dt>Not covered</dt><dd>${c["Not covered"] || 0}</dd></div></dl>`;
    h += `<p class="hint">Checks include: Tier 1 + Tier 2 = total capital; capital ratio = total capital ÷ risk-weighted assets; the balance sheet balances; Tier 1 is consistent with book equity; the ratio appears on the cited page.</p>`;
    if (v.fails.length) h += `<h3 class="sub-h">Failed checks and why</h3><div class="table-scroll"><table class="figures"><thead><tr><th>Institution</th><th>Check</th><th>Detail</th><th>Explanation</th></tr></thead><tbody>${v.fails.map((f) =>
      `<tr><td>${esc(ALL.find((r) => r.ticker === f.ticker)?.name || f.ticker)} (${esc(f.scope)})</td><td>${esc(f.check)}</td><td>${esc(f.detail)}</td><td>${esc(f.explanation || "-")}</td></tr>`).join("")}</tbody></table></div>`;
    if (D.older.length) h += `<h3 class="sub-h">Left out of the rankings: only older reports available</h3><ul>${D.older.map((o) => `<li>${esc(o.name)}: ${pc(o.car)} (FY${o.fy}, ${esc(o.basis.toLowerCase())}; ${esc(o.source)})</li>`).join("")}</ul>`;
    if (D.not_covered.length) h += `<h3 class="sub-h">Not covered</h3><ul>${D.not_covered.map((o) => `<li>${esc(o.name)}: ${esc(o.gaps)}</li>`).join("")}</ul>`;
    h += `<p class="download"><a href="${esc(D.workbook)}" download>Download the full workbook (Excel)</a>: every figure, formula and check, with editable requirements on the Assumptions sheet.</p>`;
    $("#trust-body").innerHTML = h;
  }

  // ---------- headline ----------
  function renderHead() {
    const banks = ALL.filter((r) => r.sector === "Bank"), nbfis = ALL.filter((r) => r.sector === "NBFI"), me = ALL.find(isIDLC);
    const qb = D.requirements.bank, qn = D.requirements.nbfi;
    const okB = banks.filter((r) => r.car >= qb.required_pct).length;
    const okBadj = banks.filter((r) => (r.car_adjusted ?? r.car) >= qb.required_pct).length;
    const okN = nbfis.filter((r) => r.car >= qn.required_pct).length;
    const npl = banks.map((r) => r.npl).filter((v) => v != null).sort((a, b) => a - b);
    const med = npl.length ? (npl.length % 2 ? npl[(npl.length - 1) / 2] : (npl[npl.length / 2 - 1] + npl[npl.length / 2]) / 2) : null;
    const rank = me ? 1 + nbfis.filter((r) => r.car > me.car).length : null;
    $("#lede").innerHTML = `How well capitalised are Bangladesh's listed banks and NBFIs, and how does IDLC compare? ${banks.length} banks and ${nbfis.length} NBFIs, latest audited year (mostly FY2025). Switch the ratio to <i>If deferred shortfall charged</i> to see capital after the provisions the regulator let them postpone.`;
    $("#kpis").innerHTML = [
      me && ["c-ok", "IDLC capital ratio, solo", `${pc(me.car)}`, `Rank ${rank} of ${nbfis.length} NBFIs`],
      me && ["", "IDLC group (consolidated)", pc(me.car_other_basis), `Surplus Tk ${cr(me.surplus)} crore`],
      ["c-review", `NBFIs meeting ${qn.required_pct}%`, `${okN} of ${nbfis.length}`, `${nbfis.filter((r) => r.car < 0).length} have negative capital`],
      ["c-review", `Banks meeting ${qb.required_pct}%`, `${okB} of ${banks.length}`, `${okBadj} if deferred shortfalls were charged`],
      ["c-failed", "Median bank NPL", pc(med, 1), `${npl.filter((v) => v > 10).length} of ${npl.length} banks above 10%`],
    ].filter(Boolean).map(([c, t, v, s]) => `<div class="${c}"><dt>${esc(t)}</dt><dd>${v}</dd><dd class="kpi-sub">${esc(s)}</dd></div>`).join("");
  }

  function render() {
    renderControls();
    const rows = shown();
    $("#rank-title").textContent = `${st.sector === "Bank" ? "Banks" : "NBFIs"}: capital ratio ranking`;
    $("#rank-hint").textContent = `${VIEWS[st.view]}. Colour shows status against the requirement; ${rows.length} of ${sectorRows().length} shown. Hover a bar for the source page.`;
    $("#rank").innerHTML = rankChart(rows);
    $("#adj").innerHTML = adjChart(rows);
    $("#scatter").innerHTML = scatter(rows);
    $("#structure").innerHTML = structure(rows);
    $("#change").innerHTML = changeChart(rows);
    renderQ3();
    renderCompare();
    renderHeat(rows);
    renderTable();
  }

  fetch("data/peer.json", { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }).then((d) => {
    D = d; ALL = d.institutions;
    if (/bank/i.test(location.hash)) st.sector = "Bank";
    const om = /open=([A-Z0-9]+)/i.exec(location.hash);
    if (om) { const r = ALL.find((x) => x.ticker === om[1].toUpperCase()); if (r) { st.sector = r.sector; st.open = r.ticker; } }
    if (!d.available) { $("#lede").textContent = "The peer analysis has not been built yet."; return; }
    renderHead(); renderTrust(); render();
    $("#source-note").textContent = d.source_note;
    $("#generated").textContent = "Page data built " + new Date(d.generated_at).toLocaleString("en-GB", { timeZone: "Asia/Dhaka" }) + " Dhaka time.";
  }).catch((e) => { $("#lede").textContent = "Could not load the data: " + e.message; });
})();
