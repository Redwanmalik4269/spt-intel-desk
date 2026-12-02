"""Bangladesh Bank - Foreign Exchange Reserve (monthly, USD million).

Checked 2026-12-03: Period | Foreign Exchange Reserves(Gross) | Foreign Exchange Reserves(as per BPM6)
rows grouped under fiscal-year labels ("2026-2027"), e.g. September | 36014.8 | 31198.9
"""
from __future__ import annotations

from pipeline.periods import fy_month_year, fy_start_from_label, month_end
from .base import Context, LayoutChanged, ParseResult, html_tables, is_label_row, is_month_label, num, row_cells


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"intreserve.html": resp.content})
    for t in html_tables(resp.content):
        if "reserve" not in " ".join(t.columns).lower():
            continue
        fy = None
        for r in t.itertuples(index=False):
            cells = row_cells(r)
            if not cells:
                continue
            f = fy_start_from_label(cells[0])
            nums = [num(c) for c in cells[1:]]
            if f is not None and (is_label_row(cells) or all(n is None for n in nums)):
                fy = f
                continue
            m = is_month_label(cells[0])
            if m is None or fy is None:
                continue
            d = month_end(fy_month_year(fy, m), m)
            if len(nums) > 0 and nums[0] is not None:
                res.observations.append(ctx.obs("reserves_gross", d, nums[0], "million_usd"))
            if len(nums) > 1 and nums[1] is not None:
                res.observations.append(ctx.obs("reserves_bpm6", d, nums[1], "million_usd"))
        if res.observations:
            return res
    raise LayoutChanged("reserve table with fiscal-year groups and month rows not found")
