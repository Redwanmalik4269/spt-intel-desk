"""Bangladesh Bank - Wage Earners' Remittance page (HTML), monthly in USD million and BDT billion.

Page: econdata/wageremitance. Checked 2026-12-04 from a GitHub runner: Year/Month | In million US
dollar | In billion Taka, months listed newest first under fiscal-year rows ("2026-2027").
USD values feed the curated remittance_monthly (after the provisional PDF); BDT values are stored as
remittance_monthly_bdt.
"""
from __future__ import annotations

from pipeline.periods import fy_month_year, fy_start_from_label, month_end
from .base import Context, LayoutChanged, ParseResult, is_month_label, num, soup_tables


def run(ctx: Context) -> ParseResult:
    resp = ctx.http.get(ctx.source["url"])
    res = ParseResult(raw={"page.html": resp.content})
    for rows in soup_tables(resp.content):
        if not rows or "Year" not in rows[0][0]:
            continue
        fy = None
        for r in rows[1:]:
            f = fy_start_from_label(r[0]) if r else None
            if f is not None and all(c == r[0] for c in r if c):
                fy = f
                continue
            m = is_month_label(r[0]) if r else None
            if m is None or fy is None or len(r) < 3:
                continue
            d = month_end(fy_month_year(fy, m), m)
            usd, bdt = num(r[1]), num(r[2])
            if usd is not None:
                res.observations.append(ctx.obs("remittance_monthly", d, usd, "million_usd"))
            if bdt is not None:
                res.observations.append(ctx.obs("remittance_monthly_bdt", d, bdt, "BDT billion",
                                                indicator_name="Workers' remittance inflow (BDT bn, month)",
                                                category="external", frequency="monthly"))
    if not res.observations:
        raise LayoutChanged("Year/Month remittance table with fiscal-year rows not found")
    return res
