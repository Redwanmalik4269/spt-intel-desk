/* Global and commodities page. Reads data/global.json written by `python -m pipeline.export`. */
(function () {
  "use strict";
  const UNIT = { percent: "%", index: "", usd_per_bbl: "per barrel", usd_per_gal: "per US gallon", usd_per_mmbtu: "per MMBtu",
    usd_per_mt: "per tonne", usd_per_kg: "per kg", usd_per_troy_oz: "per troy ounce" };
  const STATUS = { VERIFIED: "Verified", REVISED: "Revised", FLAGGED: "Flagged", STALE: "Stale", MANUAL: "Manual", NO_DATA: "No data yet" };
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d) => Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
  const day = (iso, monthly) => new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB",
    monthly ? { month: "short", year: "numeric", timeZone: "UTC" } : { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const change = (v, unit) => v == null ? "-" : `${v > 0 ? "+" : ""}${fmt(v, unit === "percent" ? 2 : 1)}${unit === "percent" ? " pts" : "%"}`;
  const link = (url, text) => /^https?:\/\//.test(url) ? `<a href="${esc(url)}" rel="noopener" target="_blank">${esc(text)}</a>` : esc(text);

  function spark(a) {
    if (!a || a.length < 2) return "";
    const lo = Math.min(...a), hi = Math.max(...a), span = hi - lo || 1;
    const pts = a.map((v, i) => `${(i / (a.length - 1) * 108 + 1).toFixed(1)},${(24 - (v - lo) / span * 22).toFixed(1)}`).join(" ");
    return `<svg viewBox="0 0 110 26" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="1.4"/></svg>`;
  }

  function row(r) {
    if (r.status === "NO_DATA") return `<tr><td>${esc(r.name)}</td><td colspan="7"><span class="badge s-NO_DATA">No data yet</span></td></tr>`;
    const monthly = r.frequency === "monthly";
    const isCpi = r.inflation_yoy !== undefined;
    const value = isCpi ? (r.inflation_yoy == null ? "-" : `${fmt(r.inflation_yoy, 1)}%`) : `${fmt(r.value, r.decimals)}${r.unit === "percent" ? "%" : ""}`;
    const sub = isCpi ? `inflation, year on year${r.inflation_period ? ", " + day(r.inflation_period, true) : ""} (index ${fmt(r.value, 1)})` : (r.unit.startsWith("usd") ? `USD ${UNIT[r.unit]}` : "");
    return `<tr>
      <td>${esc(r.name.replace(/ \((daily|monthly average)\)$/, ""))}${sub ? `<span class="sub">${esc(sub)}</span>` : ""}</td>
      <td class="num val">${value}</td>
      <td class="num">${r.bdt_value == null ? "-" : fmt(r.bdt_value, r.bdt_value < 1000 ? 2 : 0)}</td>
      <td class="num">${isCpi ? "-" : change(r.change_1m, r.unit)}</td>
      <td class="num">${isCpi ? "-" : change(r.change_12m, r.unit)}${r.bdt_change_12m == null ? "" : `<span class="sub">BDT ${change(r.bdt_change_12m, "")}</span>`}</td>
      <td>${spark(r.spark)}</td>
      <td>${link(r.source_url, day(r.period_date, monthly))}</td>
      <td><span class="badge s-${esc(r.status)}">${esc(STATUS[r.status] || r.status)}</span></td></tr>`;
  }

  fetch("data/global.json", { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }).then((d) => {
    $("#fxline").innerHTML = d.fx
      ? `BDT figures use ${link(d.fx.source_url, `1 USD = ${fmt(d.fx.value, 2)} BDT`)} (Bangladesh Bank inter-bank rate, ${day(d.fx.period_date)}${d.fx.status === "STALE" ? ", stale" : ""}).`
      : "No exchange rate available, so BDT figures are blank.";
    $("#pump").innerHTML = d.bd_fuel.map((p) => `<div><dt>${esc(p.name.split(",")[0])}</dt><dd>${fmt(p.value, 0)} <span class="unit">BDT/litre</span></dd>
      <span class="sub">${link(p.source_url, `in force ${day(p.period_date)}`)}</span></div>`).join("");
    if (d.bd_fuel.some((p) => p.check_for_new_notice)) $("#pumpnote").innerHTML = '<span class="warnline">These prices are more than five weeks old. Check for a newer Energy Division notice.</span>';
    $("#groups").innerHTML = d.groups.map((g) => `<section><h2>${esc(g.title)}</h2><div class="table-scroll"><table class="figures global">
      <thead><tr><th scope="col">Series</th><th scope="col" class="num">Latest</th><th scope="col" class="num">In BDT</th><th scope="col" class="num">1 month</th>
      <th scope="col" class="num">12 months</th><th scope="col">Trend</th><th scope="col">Period, source</th><th scope="col">Status</th></tr></thead>
      <tbody>${g.rows.map(row).join("")}</tbody></table></div></section>`).join("");
    $("#generated").textContent = "Page data built " + new Date(d.generated_at).toLocaleString("en-GB", { timeZone: "Asia/Dhaka" }) + " Dhaka time.";
  }).catch((e) => { $("#fxline").textContent = "Could not load the data: " + e.message; });
})();
