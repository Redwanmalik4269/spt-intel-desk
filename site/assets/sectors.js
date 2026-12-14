/* Market and sectors page. Reads data/sectors.json written by `python -m pipeline.export`. */
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (v, d) => v == null ? "-" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const day = (iso) => iso ? new Date(iso + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "-";
  const pct = (v) => v == null ? "-" : Math.abs(v) < 0.05 ? "0.0%" : `${v > 0 ? "+" : ""}${fmt(v, 1)}%`;
  const share = (v) => v == null ? "-" : `${fmt(v, 1)}%`;
  const link = (url, text) => /^https?:\/\//.test(url || "") ? `<a href="${esc(url)}" rel="noopener" target="_blank">${esc(text)}</a>` : esc(text);
  const stale = (...cells) => cells.some((c) => c && c.status === "STALE") ? ' <span class="badge s-STALE">Stale</span>' : "";

  function table(title, hint, head, rows) {
    if (!rows.length) return "";
    return `<section><div class="section-head"><h2>${esc(title)}</h2><p class="hint">${hint}</p></div><div class="table-scroll"><table class="figures">
      <thead><tr>${head.map((h, i) => `<th scope="col"${i ? ' class="num"' : ""}>${esc(h)}</th>`).join("")}</tr></thead>
      <tbody>${rows.map((r) => `<tr><td>${r[0]}</td>${r.slice(1).map((c) => `<td class="num">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div></section>`;
  }
  const size = (c) => c ? fmt(c.crore, 0) : "-";
  const lend = (r) => [esc(r.name) + stale(r.bank, r.nbfi), size(r.bank), share(r.bank?.share), pct(r.bank?.qoq), pct(r.bank?.yoy),
    size(r.nbfi), share(r.nbfi?.share), pct(r.nbfi?.qoq), pct(r.nbfi?.yoy)];

  fetch("data/sectors.json", { cache: "no-store" }).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }).then((d) => {
    const p = d.periods;
    $("#lede").innerHTML = p.bank || p.nbfi
      ? `Loans and deposits in BDT crore. Banks: ${link(d.sources.bank, "quarter to " + day(p.bank))}. NBFCs: ${link(d.sources.nbfi, "quarter to " + day(p.nbfi))}. The two publications can be a quarter apart.`
      : "No quarterly sector data collected yet.";
    const head = ["Sector", "Banks", "Share", "Quarter", "Year", "NBFCs", "Share", "Quarter", "Year"];
    let html = table("Lending by sector", "Size in BDT crore, share of all loans, and growth over the quarter and the year.",
      head.concat(d.common_period ? [`NBFC part, ${day(d.common_period)}`] : []),
      d.lending.filter((r) => r.bank || r.nbfi).map((r) => lend(r).concat(d.common_period ? [share(r.nbfi_share_of_both)] : [])));
    const one = (kind) => (r) => [esc(r.name) + stale(r[kind]), size(r[kind]), share(r[kind]?.share), pct(r[kind]?.qoq), pct(r[kind]?.yoy)];
    const short = ["Line of lending", "BDT crore", "Share of all loans", "Quarter", "Year"];
    html += table("Bank lending in detail", `Selected lines, quarter to ${day(p.bank)}. Lines overlap, so do not add them up.`, short, d.detail_bank.filter((r) => r.bank).map(one("bank")));
    html += table("NBFC lending in detail", `Selected lines, quarter to ${day(p.nbfi)}.`, short, d.detail_nbfi.filter((r) => r.nbfi).map(one("nbfi")));
    for (const [kind, title] of [["bank", "Bank deposits by type"], ["nbfi", "NBFC deposits by type"]]) {
      const x = d.deposits[kind];
      html += table(title, `Quarter to ${day(x.period)}.`, ["Type", "BDT crore", "Share", "Quarter", "Year"],
        x.rows.map((r) => [esc(r.name) + stale(r), fmt(r.crore, 0), share(r.share), pct(r.qoq), pct(r.yoy)]));
    }
    const trade = (x) => `July to ${day(x.period)}: USD ${fmt(x.total_usd_mn, 0)} million in total (${pct(x.total_yoy)} on a year earlier). ${x.status === "STALE" ? "These figures are stale." : ""}`;
    if (d.exports) html += table("Export earnings by product", trade(d.exports) + " " + link(d.sources.exports, "Source"),
      ["Product", "USD million", "Share of exports", "Year"], d.exports.rows.map((r) => [esc(r.name), fmt(r.usd_mn, 0), share(r.share), pct(r.yoy)]));
    if (d.imports) html += table("Import bill and world prices", trade(d.imports) + " " + link(d.sources.imports, "Source"),
      ["Import", "USD million", "Share of imports", "Year", "World price, same months"],
      d.imports.rows.map((r) => [esc(r.name), fmt(r.usd_mn, 0), share(r.share), pct(r.yoy),
        r.price_change == null ? "-" : `${pct(r.price_change)}<span class="sub">${esc(r.price_series.replace(/ \(monthly average\)$/, ""))}</span>`]));
    $("#content").innerHTML = html;
    $("#generated").textContent = "Page data built " + new Date(d.generated_at).toLocaleString("en-GB", { timeZone: "Asia/Dhaka" }) + " Dhaka time.";
  }).catch((e) => { $("#lede").textContent = "Could not load the data: " + e.message; });
})();
