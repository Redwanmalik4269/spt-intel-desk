"""Bangladesh Bank - Money Market Reference Rates (DOMMR and BOFR), daily.

Page: monetaryactivity/money_market_ref_rate. Checked 2026-12-04 from a GitHub runner: two tables,
Product | Amount (Crore Taka) | DOMMR (%) | Number of Deals, and the same for BOFR, each under a date
row ("03 December, 2026"). The overnight row is stored (rate, amount, deals).
"""
from __future__ import annotations

from pipeline.periods import parse_date_any
from .base import Context, LayoutChanged, ParseResult, num, soup_tables


def run(ctx: Context) -> ParseResult:
    resp = ctx.http.get(ctx.source["url"])
    res = ParseResult(raw={"page.html": resp.content})
    for rows in soup_tables(resp.content):
        if not rows:
            continue
        hdr = rows[0]
        rate_col = next((i for i, c in enumerate(hdr) if "(%)" in c), None)
        if rate_col is None:
            continue
        ref = "dommr" if "DOMMR" in hdr[rate_col] else "bofr" if "BOFR" in hdr[rate_col] else None
        if ref is None:
            continue
        amt_col = next((i for i, c in enumerate(hdr) if "Amount" in c), None)
        deal_col = next((i for i, c in enumerate(hdr) if "Deals" in c), None)
        d = None
        for r in rows[1:]:
            dd = parse_date_any(r[0]) if r else None
            if dd and all(c == r[0] for c in r if c):
                d = dd
                continue
            if d and r and r[0].lower().startswith("overnight"):
                for key, col, unit, label in (("rate", rate_col, "percent", f"{ref.upper()} overnight rate (%)"),
                                              ("amount", amt_col, "BDT crore", f"{ref.upper()} overnight volume"),
                                              ("deals", deal_col, "number", f"{ref.upper()} overnight deals")):
                    if col is not None and col < len(r) and num(r[col]) is not None:
                        res.observations.append(ctx.obs(f"mmrr_{ref}_on_{key}", d, num(r[col]), unit,
                                                        indicator_name=label, category="money_market",
                                                        frequency="daily", release_date=d))
    if not res.observations:
        raise LayoutChanged("DOMMR/BOFR tables with an Overnight row and a date row not found")
    return res
