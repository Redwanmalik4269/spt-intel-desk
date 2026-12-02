"""Bangladesh Bank - Call Money Market (daily).

Checked 2026-12-03: date heading "01 December, 2026" then a table
  Product | Maturity | Amount (Crore Taka) | Interest rate (%) Highest | Lowest | Average | Number of Deals
  Overnight | 1 Day(/s) | 4382.93 | 11.00 | 9.10 | 9.25 | 58
The page has no download or history, so history accumulates from the first run.
"""
from __future__ import annotations

import re

from pipeline.periods import parse_date_any
from .base import Context, LayoutChanged, ParseResult, find_col, html_tables, html_text, num, row_cells

LONG_DATE = r"\d{1,2}\s+[A-Z][a-z]+,?\s+\d{4}"


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"call_money.html": resp.content})

    for t in html_tables(resp.content):
        cols = list(t.columns)
        high, low, avg = find_col(cols, "highest"), find_col(cols, "lowest"), find_col(cols, "average")
        amt = find_col(cols, "amount")
        if not (high and low and avg):
            continue
        d = None
        for r in t.itertuples(index=False):           # date may sit in a row of its own
            for c in row_cells(r):
                if re.search(LONG_DATE, c):
                    d = parse_date_any(c)
                    break
            if d:
                break
        if d is None:
            m = re.search(LONG_DATE, html_text(resp.content))
            d = parse_date_any(m.group(0)) if m else None
        if d is None:
            raise LayoutChanged("call money table found but no date heading")
        prod_col = cols[0]
        for _, row in t.iterrows():
            if "overnight" in str(row[prod_col]).lower():
                vals = {"call_on_high": num(row[high]), "call_on_low": num(row[low]), "call_on_avg": num(row[avg])}
                for ind, v in vals.items():
                    if v is not None:
                        res.observations.append(ctx.obs(ind, d, v, "percent", release_date=d))
                if amt and num(row[amt]) is not None:
                    res.observations.append(ctx.obs("call_on_volume", d, num(row[amt]), "crore_bdt", release_date=d))
                break
        if res.observations:
            return res
    raise LayoutChanged("no table with Highest/Lowest/Average columns and an 'Overnight' row")
