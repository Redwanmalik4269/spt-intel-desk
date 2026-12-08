/* Data Refresh Centre. Reads the JSON written by `python -m pipeline.export`. No build step. */
(function () {
  "use strict";

  const HEALTH = {
    OK: "Up to date",
    NEEDS_REVIEW: "Needs review",
    FAILED: "Failed, last values kept",
    STALE: "Stale",
    NEVER_RUN: "Not run yet",
  };
  const STATUS = { VERIFIED: "Verified", REVISED: "Revised", FLAGGED: "Flagged", STALE: "Stale", MANUAL: "Manual", PROVISIONAL: "News report", NO_DATA: "No data yet" };
  const UNIT = { percent: "%", bdt_per_usd: "BDT", bdt_per_unit: "BDT", usd_bn: "USD bn", usd_mn: "USD mn", bdt_bn: "BDT bn", index: "", usd_per_bbl: "USD/bbl", usd_per_gal: "USD/gal", usd_per_mmbtu: "USD/MMBtu", usd_per_mt: "USD/t", usd_per_kg: "USD/kg", usd_per_troy_oz: "USD/oz", bdt_per_litre: "BDT/litre" };
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function dhaka(iso) {
    if (!iso) return "never";
    const d = new Date(iso);
    return d.toLocaleString("en-GB", { timeZone: "Asia/Dhaka", day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) + " Dhaka";
  }
  function ago(iso) {
    if (!iso) return "never";
    const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins} min ago`;
    const h = Math.round(mins / 60);
    if (h < 48) return `${h} h ago`;
    return `${Math.round(h / 24)} days ago`;
  }
  function dayDate(iso) {
    if (!iso) return "-";
    const [y, m, d] = iso.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  }
  function periodLabel(iso, freq) {
    if (!iso) return "-";
    if (freq === "monthly") {
      const [y, m] = iso.split("-").map(Number);
      return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
    }
    return dayDate(iso);
  }
  function daysSince(iso) {
    if (!iso) return null;
    const [y, m, d] = iso.split("-").map(Number);
    const today = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Dhaka" }));
    return Math.max(0, Math.floor((Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()) - Date.UTC(y, m - 1, d)) / 86400000));
  }
  function fmt(v, dec) {
    return Number(v).toLocaleString("en-US", { minimumFractionDigits: dec, maximumFractionDigits: dec });
  }
  function host(url) { try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; } }

  async function load(path) {
    const r = await fetch(path, { cache: "no-store" });
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
    return r.json();
  }

  function renderSummary(ref) {
    const c = ref.counts;
    const good = c.ok;
    const attention = c.failed + c.stale + c.needs_review;
    $("#headline").textContent = c.never_run === c.connected
      ? "No data collected yet"
      : attention === 0 ? `All ${c.connected} connected sources are up to date`
      : `${good} of ${c.connected} sources up to date, ${attention} need attention`;
    $("#subline").textContent = ref.last_run_finished_at
      ? `Last collection run finished ${dhaka(ref.last_run_finished_at)} (${ago(ref.last_run_finished_at)}).`
      : "The scheduled workflow has not run yet.";
    const items = [
      ["Connected", c.connected, ""], ["Up to date", c.ok, "c-ok"], ["Need review", c.needs_review, "c-review"],
      ["Failed", c.failed, "c-failed"], ["Stale", c.stale, "c-stale"], ["Not run yet", c.never_run, ""],
    ];
    $("#counts").innerHTML = items.map(([k, v, cls]) => `<div class="${cls}"><dt>${k}</dt><dd>${v}</dd></div>`).join("");
  }

  function renderLedger(ref) {
    const conn = ref.sources.filter((s) => s.connected);
    const order = { FAILED: 0, STALE: 1, NEEDS_REVIEW: 2, NEVER_RUN: 3, OK: 4 };
    conn.sort((a, b) => order[a.health] - order[b.health] || a.source_id.localeCompare(b.source_id));
    const SCALE = 1.5; // the bar spans 1.5x the allowed age; the tick marks 1x
    $("#ledger").innerHTML = conn.map((s, i) => {
      const age = daysSince(s.latest_period);
      const max = s.max_age_days || 30;
      const w = age == null ? 0 : Math.min(age / max, SCALE) / SCALE * 100;
      const ageText = age == null ? "no data yet" : `newest figure ${age} day${age === 1 ? "" : "s"} old, stale after ${max}`;
      const det = [
        ["Publisher", s.publisher], ["Dataset", s.dataset],
        ["Source page", `<a href="${esc(s.url)}" rel="noopener" target="_blank">${esc(host(s.url))}</a>`],
        ["Newest period", dayDate(s.latest_period)], ["Next release expected", s.next_expected_release ? `around ${dayDate(s.next_expected_release)}` : "on change / not scheduled"],
        ["Last success", dhaka(s.last_success_at)], ["Last attempt", dhaka(s.last_attempt_at)],
        ["Checks", s.schedule], ["Runs on", s.runner === "desktop" ? "Desktop fallback" : "GitHub Actions"],
        ["Rows stored", s.rows_stored.toLocaleString()], ["Feasibility", s.feasibility],
      ].map(([k, v]) => `<div><dt>${k}</dt><dd>${k === "Source page" ? v : esc(v ?? "-")}</dd></div>`).join("");
      const err = s.error ? `<p class="err"><b>Error (${s.consecutive_failures} run${s.consecutive_failures === 1 ? "" : "s"} in a row):</b> ${esc(s.error)}</p>` : "";
      const warn = s.warnings && s.warnings.length ? `<div class="warn">Notes from the last run:<ul>${s.warnings.slice(0, 6).map((w) => `<li>${esc(w)}</li>`).join("")}</ul></div>` : "";
      return `<div class="src h-${s.health}" role="listitem">
        <button type="button" aria-expanded="false" aria-controls="d${i}">
          <span class="src-name"><b>${esc(s.dataset.split(" (")[0])}</b><span>${esc(s.publisher)} - ${esc(s.source_id)}</span></span>
          <span class="bar-cell"><span class="bar" role="img" aria-label="${esc(ageText)}"><i style="width:${w.toFixed(1)}%"></i><span class="limit" style="left:${(100 / SCALE).toFixed(1)}%"></span></span>
            <span class="bar-label">${esc(ageText)}</span></span>
          <span class="health">${HEALTH[s.health] || s.health}</span>
          <span class="when">Checked <b>${ago(s.last_attempt_at)}</b></span>
        </button>
        <dl class="src-detail" id="d${i}" hidden>${err}${det}${warn}</dl>
      </div>`;
    }).join("");
    $("#ledger").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      const open = b.getAttribute("aria-expanded") === "true";
      b.setAttribute("aria-expanded", String(!open));
      document.getElementById(b.getAttribute("aria-controls")).hidden = open;
    }));
    const nb = ref.sources.filter((s) => !s.connected);
    $("#notbuilt-summary").textContent = `${nb.length} registered sources not connected yet`;
    $("#notbuilt").innerHTML = `<ul>${nb.map((s) => `<li><b>${esc(s.publisher)}</b>: ${esc(s.dataset)}. ${esc(s.feasibility)}. ${esc(s.feasibility_reason)}</li>`).join("")}</ul>`;
  }

  let FIG = [], CATS = {}, current = "all";
  function renderFigures() {
    const rows = FIG.filter((f) => current === "all" || f.category === current);
    const byCat = {};
    rows.forEach((f) => (byCat[f.category] = byCat[f.category] || []).push(f));
    const body = Object.keys(byCat).map((cat) => {
      const head = current === "all" ? `<tr class="cat"><td colspan="7">${esc(CATS[cat] || cat)}</td></tr>` : "";
      return head + byCat[cat].map((f) => {
        if (f.status === "NO_DATA") {
          return `<tr><td>${esc(f.name)}</td><td class="num">-</td><td>-</td><td class="num">-</td><td><span class="badge s-NO_DATA">${STATUS.NO_DATA}</span></td><td>${esc((f.sources || []).join(", "))}</td><td>-</td></tr>`;
        }
        const u = UNIT[f.unit] ?? f.unit;
        const ch = f.change == null ? "-" : (f.unit === "percent" ? `${f.change > 0 ? "+" : ""}${fmt(f.change * 100, 0)} bp` : `${f.change > 0 ? "+" : ""}${fmt(f.change, f.decimals)}`);
        const newer = f.newer_unconfirmed ? `<span class="newer">Newer unconfirmed: ${fmt(f.newer_unconfirmed.value, f.decimals)} for ${periodLabel(f.newer_unconfirmed.period_date, f.frequency)} (${esc(f.newer_unconfirmed.source_id)})</span>` : "";
        const note = f.notes ? ` title="${esc(f.notes)}"` : "";
        return `<tr>
          <td>${esc(f.name)}${newer}</td>
          <td class="num val"${note}>${fmt(f.value, f.decimals)} <span class="unit">${esc(u)}</span></td>
          <td>${periodLabel(f.period_date, f.frequency)}${f.gaps && f.gaps.length ? `<span class="sub">${f.gaps.length} missing month${f.gaps.length > 1 ? "s" : ""} in history</span>` : ""}</td>
          <td class="num">${ch}</td>
          <td><span class="badge s-${esc(f.status)}">${STATUS[f.status] || esc(f.status)}</span></td>
          <td><a href="${esc(f.source_url)}" rel="noopener" target="_blank">${esc(host(f.source_url))}</a><span class="sub">${esc(f.source_id)}${f.release_date ? `, released ${dayDate(f.release_date)}` : ""}</span></td>
          <td>${dhaka(f.retrieved_at)}</td>
        </tr>`;
      }).join("");
    }).join("");
    $("#figtable tbody").innerHTML = body || `<tr><td colspan="7">No figures in this category yet.</td></tr>`;
  }
  function renderFilters() {
    const used = [...new Set(FIG.map((f) => f.category))];
    const btn = (k, label) => `<button type="button" data-cat="${esc(k)}" aria-pressed="${current === k}">${esc(label)}</button>`;
    $("#filters").innerHTML = btn("all", "All") + used.map((k) => btn(k, CATS[k] || k)).join("");
    $("#filters").querySelectorAll("button").forEach((b) => b.addEventListener("click", () => {
      current = b.dataset.cat; renderFilters(); renderFigures();
    }));
  }

  function renderLog(ref) {
    const rows = (ref.log_tail || []).slice(-25).reverse();
    $("#logtable tbody").innerHTML = rows.map((r) => `<tr><td>${dhaka(r.run_time)}<span class="sub">${esc(r.runner)}</span></td><td>${esc(r.source_id)}</td>
      <td>${esc(r.status)}</td><td class="num">${esc(r.rows_added)}</td><td class="num">${esc(r.rows_revised)}</td><td class="num">${esc(r.rows_flagged)}</td><td>${esc(r.error)}</td></tr>`).join("")
      || `<tr><td colspan="7">No runs logged yet.</td></tr>`;
  }

  function renderEmpty(err) {
    $("#headline").textContent = "No data collected yet";
    $("#subline").innerHTML = "This page fills in after the first collection run. To start it now, open the repository on GitHub, choose <b>Actions</b>, then <b>Collect data</b>, then <b>Run workflow</b>.";
    $("#ledger").innerHTML = `<p class="empty">Waiting for the first run. (${esc(err.message)})</p>`;
  }

  Promise.all([load("data/refresh_status.json"), load("data/latest.json"), load("data/catalog.json")])
    .then(([ref, latest, catalog]) => {
      CATS = catalog.categories || {};
      renderSummary(ref); renderLedger(ref); renderLog(ref);
      FIG = latest.indicators; renderFilters(); renderFigures();
      $("#generated").textContent = `Page data generated ${dhaka(ref.generated_at)}.`;
    })
    .catch(renderEmpty);
})();

/* ---------- Data library ---------- */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v) => { const a = Math.abs(v); const d = a >= 1000 ? 0 : a >= 100 ? 1 : 2; return Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }); };
  const per = (iso, f) => { if (!iso) return "-"; const [y, m, d] = iso.split("-").map(Number);
    if (f === "monthly" || f === "fytd") return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" }) + (f === "fytd" ? " (FY to date)" : "");
    if (f === "quarterly") return `${y} Q${Math.ceil(m / 3)}`;
    if (f === "fiscal_year") return `FY${String(y - 1).slice(2)}-${String(y).slice(2)}`;
    if (f === "annual") return String(y);
    return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); };
  const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return u; } };
  let LIB = [], shown = 100;

  function filtered() {
    const words = ($("#lib-q").value || "").toLowerCase().split(/\s+/).filter(Boolean);
    const ds = $("#lib-ds").value;
    return LIB.filter((s) => (!ds || s.source_id === ds) && words.every((w) => s._hay.includes(w)));
  }
  function render() {
    const rows = filtered();
    $("#lib-count").textContent = `${rows.length.toLocaleString()} of ${LIB.length.toLocaleString()} series` + (rows.length > shown ? ` (showing the first ${shown})` : "");
    $("#libtable tbody").innerHTML = rows.slice(0, shown).map((s) => `<tr class="lib-row" tabindex="0" data-id="${esc(s.indicator_id)}" aria-expanded="false">
      <td>${esc(s.name)}<span class="sub">${esc(s.dataset || s.source_id)}</span></td>
      <td class="num val">${fmt(s.value)} <span class="unit">${esc(s.unit)}</span></td>
      <td>${per(s.period_date, s.frequency)}</td>
      <td>${s.n_points} pts from ${per(s.first_period, s.frequency)}</td>
      <td><a href="${esc(s.source_url)}" target="_blank" rel="noopener">${esc(host(s.source_url))}</a></td></tr>`).join("")
      + (rows.length > shown ? `<tr><td colspan="5" class="lib-more"><button type="button" id="lib-more">Show 100 more</button></td></tr>` : "");
    const more = $("#lib-more"); if (more) more.addEventListener("click", () => { shown += 100; render(); });
    document.querySelectorAll("#libtable tr.lib-row").forEach((tr) => {
      const go = () => toggle(tr);
      tr.addEventListener("click", (e) => { if (e.target.tagName !== "A") go(); });
      tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
    });
  }
  async function toggle(tr) {
    const next = tr.nextElementSibling;
    if (next && next.classList.contains("lib-detail")) { next.remove(); tr.setAttribute("aria-expanded", "false"); return; }
    tr.setAttribute("aria-expanded", "true");
    const id = tr.dataset.id;
    const det = document.createElement("tr"); det.className = "lib-detail";
    det.innerHTML = `<td colspan="5">Loading…</td>`; tr.after(det);
    try {
      const s = await fetch(`data/series/${id}.json`, { cache: "no-store" }).then((r) => r.json());
      const pts = s.points;
      const last = pts.slice(-12).reverse();
      const vals = pts.slice(-60).map((p) => p[1]);
      const mn = Math.min(...vals), mx = Math.max(...vals), w = 300, h = 90;
      const path = vals.map((v, i) => `${i ? "L" : "M"}${(i / Math.max(vals.length - 1, 1) * w).toFixed(1)},${(h - 6 - (mx === mn ? 0.5 : (v - mn) / (mx - mn)) * (h - 12)).toFixed(1)}`).join("");
      const csv = "period,value,status,source\n" + pts.map((p) => p.join(",")).join("\n");
      const href = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
      det.innerHTML = `<td colspan="5"><div class="lib-detail-inner">
        <table><thead><tr><th>Period</th><th class="num">Value (${esc(s.unit)})</th><th>Status</th></tr></thead>
        <tbody>${last.map((p) => `<tr><td>${per(p[0], s.frequency)}</td><td class="num">${fmt(p[1])}</td><td>${esc(p[2])}</td></tr>`).join("")}</tbody></table>
        <div><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="Last ${vals.length} values, from ${fmt(vals[0])} to ${fmt(vals[vals.length - 1])}"><path d="${path}" fill="none" stroke="var(--brand)" stroke-width="2"/></svg>
        <p class="hint">Last ${vals.length} values. Low ${fmt(mn)}, high ${fmt(mx)}.</p>
        <p><a href="${href}" download="${esc(id)}.csv">Download full history (CSV, ${pts.length} rows)</a></p></div></div></td>`;
    } catch (e) { det.innerHTML = `<td colspan="5">Could not load this series (${esc(e.message)}).</td>`; }
  }
  fetch("data/library.json", { cache: "no-store" }).then((r) => r.json()).then((lib) => {
    LIB = lib.series.map((s) => ({ ...s, _hay: `${s.name} ${s.indicator_id} ${s.dataset || ""} ${s.source_id}`.toLowerCase() }));
    const sel = $("#lib-ds");
    sel.innerHTML += lib.datasets.sort((a, b) => (a.dataset || "").localeCompare(b.dataset || ""))
      .map((d) => `<option value="${esc(d.source_id)}">${esc(d.dataset || d.source_id)} (${d.series})</option>`).join("");
    let t; $("#lib-q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { shown = 100; render(); }, 150); });
    sel.addEventListener("change", () => { shown = 100; render(); });
    render();
  }).catch(() => { $("#lib-count").textContent = "The data library fills in after the next collection run."; });
})();
