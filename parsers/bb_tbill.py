"""Bangladesh Bank - Treasury Bill/Bond auction results.

Checked 2026-12-03: columns include "Issue date", "Tenor and name", "Remaining Maturity (aprx)",
bids received/accepted (count, face value, sale value, Cr.Tk.) and "Cut off yield (%)". Rows e.g.
  30/11/2026 | 91 days T.Bill | 91 days | ... | 8.1193
  02/12/2026 | 10yr T.Bond (re-issuance: 1.78 Yr) | 2yr | ... | 8.3499
Bonds are bucketed by BB's own "remaining maturity" column so re-issues land on the right
part of the curve. Same-day auctions in one bucket are averaged, weighted by accepted face value.

Live page 2026-12-04 (GitHub runner): columns also include ISIN, two "Range of yields (%)" columns
and "Standard/ Devolvement Yield (%)"; the yield used is "Bids accepted | Cut off yield (%)".
A second table "Auction Tenor & Yield / Standard Tenor & Yield" gives BB's standard 2-20 year curve.
"""
from __future__ import annotations

import re
from collections import defaultdict

from pipeline.periods import parse_date_any
from .base import Context, LayoutChanged, ParseResult, find_col, html_tables, num

TBILLS = {14, 91, 182, 364}
BONDS = {2, 5, 10, 15, 20}


def _indicator(tenor: str, remaining: str) -> str | None:
    t, rem = tenor.lower(), remaining.lower()
    if "bill" in t:
        m = re.search(r"(\d+)\s*day", t)
        if m and int(m.group(1)) in TBILLS:
            return f"tbill_{int(m.group(1))}d_cutoff"
        return None
    m = re.search(r"(\d+)\s*y", rem) or re.search(r"(\d+)\s*y", t)
    if not m:
        return None
    yrs = int(m.group(1))
    if "frt" in t or "floating" in t:
        return "frtb_3y_cutoff" if yrs == 3 else None
    if "bond" in t or "bgtb" in t:
        return f"bgtb_{yrs}y_cutoff" if yrs in BONDS else None
    return None


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"treasury.html": resp.content})
    for t in html_tables(resp.content):
        cols = list(t.columns)
        c_yield = find_col(cols, "cut off", "yield") or find_col(cols, "cut-off", "yield") \
            or find_col(cols, "yield", exclude=("range", "standard", "devolvement"))
        c_date = find_col(cols, "date")
        c_tenor = find_col(cols, "tenor")
        if not (c_yield and c_date and c_tenor):
            continue
        c_rem = find_col(cols, "remaining")
        c_face = find_col(cols, "accepted", "face") or find_col(cols, "accept", "face")
        groups: dict[tuple, list] = defaultdict(list)
        unmapped = set()
        for _, row in t.iterrows():
            d = parse_date_any(str(row[c_date]))
            y = num(row[c_yield])
            if d is None or y is None:
                continue
            tenor = str(row[c_tenor])
            ind = _indicator(tenor, str(row[c_rem]) if c_rem else "")
            if ind is None:
                unmapped.add(tenor)
                continue
            w = num(row[c_face]) if c_face else None
            groups[(ind, d)].append((y, w if w and w > 0 else None, tenor))
        for (ind, d), items in groups.items():
            if all(w is not None for _, w, _ in items):
                tot = sum(w for _, w, _ in items)
                val = sum(y * w for y, w, _ in items) / tot
            else:
                val = sum(y for y, _, _ in items) / len(items)
            names = "; ".join(sorted({n for _, _, n in items}))
            note = f"auction(s): {names}" + (f"; {len(items)} auctions averaged" if len(items) > 1 else "")
            res.observations.append(ctx.obs(ind, d, round(val, 4), "percent", release_date=d, notes=note))
        if unmapped:
            res.warnings.append(f"tenors not mapped to an indicator: {sorted(unmapped)}")
        if res.observations:
            _standard_curve(ctx, resp.content, res)
            return res
    raise LayoutChanged("no table with Issue date / Tenor / Cut off yield columns")


STD = {2: "bgtb_std_2y", 5: "bgtb_std_5y", 10: "bgtb_std_10y", 15: "bgtb_std_15y", 20: "bgtb_std_20y"}


def _standard_curve(ctx: Context, content: bytes, res: ParseResult) -> None:
    """BB's 'Standard Tenor & Yield' table (yields interpolated to 2/5/10/15/20 years).
    It has no date of its own, so values are stored as a snapshot on the retrieval date."""
    for t in html_tables(content):
        c_year = find_col(list(t.columns), "standard", "year")
        c_yld = find_col(list(t.columns), "standard", "yield (%)")
        if not (c_year and c_yld):
            continue
        for _, row in t.iterrows():
            yrs, y = num(row[c_year]), num(row[c_yld])
            if yrs is not None and y is not None and int(yrs) in STD:
                res.observations.append(ctx.obs(STD[int(yrs)], ctx.today_dhaka, y, "percent",
                                                notes="BB standard-tenor yield as shown on retrieval date"))
        return
    res.warnings.append("standard tenor & yield table not found")
