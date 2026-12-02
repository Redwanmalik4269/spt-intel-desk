"""Bangladesh Bank - Interest Rates (monthly).

Checked 2026-12-03: monthly rows under year headings, e.g.
  2026
  January | 4.00 | 9.94 | 9.94 | 6.37 | 12.02 | 5.64
  = bank rate | call money WA borrowing | lending | banks' WA deposit | WA advances | spread
The last three numbers are always deposit, advances, spread; the row is accepted only if
spread = advances - deposit (within 0.06), which catches any column shift.
"""
from __future__ import annotations

import re

from pipeline.periods import fy_month_year, fy_start_from_label, month_end
from .base import Context, LayoutChanged, ParseResult, html_tables, is_label_row, is_month_label, num, row_cells


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"intrate.html": resp.content})
    rejected = 0
    for t in html_tables(resp.content):
        header = " ".join(t.columns).lower()
        if not ("deposit" in header or "spread" in header or "bank rate" in header):
            continue
        year = fy = None
        for r in t.itertuples(index=False):
            cells = row_cells(r)
            first = cells[0] if cells else ""
            label_row = is_label_row(cells)                      # colspan rows repeat the label
            nums = [] if label_row else [n for n in (num(c) for c in cells[1:]) if n is not None]
            if re.fullmatch(r"(19|20)\d{2}", first) and label_row:
                year, fy = int(first), None
                continue
            if fy_start_from_label(first) is not None and label_row and "-" in first:
                fy, year = fy_start_from_label(first), None
                continue
            m = is_month_label(first)
            if m is None or len(nums) < 5:
                continue
            y = year if year is not None else (fy_month_year(fy, m) if fy is not None else None)
            if y is None:
                continue
            deposit, lending, spread = nums[-3], nums[-2], nums[-1]
            if abs((lending - deposit) - spread) > 0.06:
                rejected += 1
                res.warnings.append(f"{first} {y}: spread check failed ({lending}-{deposit}!={spread}); row skipped")
                continue
            d = month_end(y, m)
            res.observations += [
                ctx.obs("deposit_rate_wavg_banks", d, deposit, "percent"),
                ctx.obs("lending_rate_wavg_banks", d, lending, "percent"),
                ctx.obs("spread_banks", d, spread, "percent"),
                ctx.obs("call_money_wavg_m", d, nums[1], "percent", notes="call money WA (borrowing column)"),
            ]
    if not res.observations:
        raise LayoutChanged(f"no monthly interest-rate rows recognised ({rejected} rejected by the spread check)")
    if rejected:
        res.needs_review = True
    return res
