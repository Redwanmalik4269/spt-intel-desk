"""World Bank commodity "Pink Sheet", monthly prices.

The workbook address changes each year, so the link is read from the Commodity Markets page.
Sheet "Monthly Prices": a few title lines ("Updated on December 02, 2026"), a row of commodity
names (some marked "**"), a row of units like ($/bbl), then rows "2026M11", values; "…" = missing.
`series:` in sources.yaml maps indicator_id -> commodity name. Name and unit must both match.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime

import openpyxl

from pipeline import config
from pipeline.periods import month_end
from .base import Context, LayoutChanged, ParseResult, num

LINK_RE = re.compile(r"https://thedocs\.worldbank\.org/[^\"'\s]+/CMO-Historical-Data-Monthly\.xlsx")
UNITS = {"usd_per_bbl": "($/bbl)", "usd_per_mt": "($/mt)", "usd_per_mmbtu": "($/mmbtu)",
         "usd_per_kg": "($/kg)", "usd_per_troy_oz": "($/troy oz)"}


def _clean(s) -> str:
    return str(s or "").replace("**", "").strip()


def parse_rows(rows: list[tuple], series: dict, units: dict) -> tuple[list[tuple], date | None]:
    """-> ([(indicator_id, month_end, value)], release date)."""
    release, hdr = None, None
    for i, r in enumerate(rows[:12]):
        m = re.search(r"Updated on\s+([A-Z][a-z]+ \d{1,2}, \d{4})", str(r[0] or ""))
        if m:
            release = datetime.strptime(m.group(1), "%B %d, %Y").date()
        if any(_clean(c) == "Crude oil, Brent" for c in r):
            hdr = i
            break
    if hdr is None:
        raise LayoutChanged("Pink Sheet: commodity header row not found")
    names = [_clean(c) for c in rows[hdr]]
    cols = {}
    for ind, name in series.items():
        if name not in names:
            raise LayoutChanged(f"Pink Sheet: column '{name}' not found")
        j = names.index(name)
        found = str(rows[hdr + 1][j]).strip()
        if found != UNITS[units[ind]]:
            raise LayoutChanged(f"Pink Sheet: '{name}' unit is {found}, expected {UNITS[units[ind]]}")
        cols[ind] = j
    out = []
    for r in rows[hdr + 2:]:
        m = re.fullmatch(r"(\d{4})M(\d{2})", str(r[0] or "").strip())
        if not m:
            continue
        d = month_end(int(m.group(1)), int(m.group(2)))
        for ind, j in cols.items():
            v = num(r[j]) if j < len(r) else None
            if v is not None:
                out.append((ind, d, v))
    return out, release


def run(ctx: Context) -> ParseResult:
    page = ctx.http.get(ctx.source["url"])
    links = LINK_RE.findall(page.text)
    if not links:
        raise LayoutChanged("Pink Sheet: monthly workbook link not found on the Commodity Markets page")
    url = links[0]
    book = openpyxl.load_workbook(io.BytesIO(ctx.http.get(url).content), read_only=True, data_only=True)
    rows = list(book["Monthly Prices"].iter_rows(values_only=True))
    cat = config.indicators()
    series = ctx.source["series"]
    points, release = parse_rows(rows, series, {i: cat[i]["unit"] for i in series})
    start = date.fromisoformat(ctx.source.get("start", "2015-01-01"))
    return ParseResult(observations=[ctx.obs(i, d, v, cat[i]["unit"], source_url=url, release_date=release)
                                     for i, d, v in points if d >= start])
