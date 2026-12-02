"""Bangladesh Bank - Cost of Funds Index of NBFIs.

Checked 2026-12-03: wide table, months as columns ("Sep, 2025" ... "Sep, 2026"), rows
"Cost of funds" and "Adjusted Cost of funds". Unit not stated on the page (CoFI is described
as a weighted average rate, so values are treated as percent; noted on every row).
"""
from __future__ import annotations

from pipeline.periods import parse_month_year
from .base import Context, LayoutChanged, ParseResult, html_tables, num, row_cells


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"costofindex.html": resp.content})
    for t in html_tables(resp.content):
        header = list(t.columns)
        body = [row_cells(r) for r in t.itertuples(index=False)]
        periods = [parse_month_year(h) for h in header]
        if sum(p is not None for p in periods) < 2 and body:
            header, body = body[0], body[1:]          # header came through as a data row
            periods = [parse_month_year(h) for h in header]
        if sum(p is not None for p in periods) < 2:
            continue
        for cells in body:
            label = cells[0].lower() if cells else ""
            if "cost of fund" not in label:
                continue
            ind = "nbfi_cofi_adjusted" if "adjusted" in label else "nbfi_cofi"
            for p, c in zip(periods, cells):
                v = num(c)
                if p is not None and v is not None:
                    res.observations.append(ctx.obs(ind, p, v, "percent", notes="unit not stated by source; percent assumed"))
        if res.observations:
            return res
    raise LayoutChanged("CoFI table with month columns and 'Cost of funds' rows not found")
