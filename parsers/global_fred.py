"""FRED public CSV download, one request per series (no API key).

  https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF
  observation_date,DFF
  2026-12-04,3.89
Missing days are blank or "." and are skipped. `series:` in sources.yaml maps
indicator_id -> FRED series id; `start:` limits how much history is stored.
"""
from __future__ import annotations

import csv
import io
from datetime import date

from pipeline import config
from pipeline.periods import month_end
from .base import Context, LayoutChanged, ParseResult, num


def parse_csv(text: str, series_id: str) -> list[tuple[date, float]]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or len(rows[0]) != 2 or rows[0][1].strip() != series_id:
        raise LayoutChanged(f"FRED {series_id}: unexpected header {rows[:1]}")
    out = []
    for r in rows[1:]:
        if len(r) != 2:
            continue
        v = num(r[1]) if r[1].strip() != "." else None
        if v is not None:
            out.append((date.fromisoformat(r[0]), v))
    return out


def run(ctx: Context) -> ParseResult:
    res = ParseResult()
    start = date.fromisoformat(ctx.source.get("start", "2015-01-01"))
    cat = config.indicators()
    for ind, sid in ctx.source["series"].items():
        url = f"{ctx.source['url']}?id={sid}"
        points = parse_csv(ctx.http.get(url).text, sid)
        for d, v in points:
            if d < start:
                continue
            if cat[ind]["frequency"] == "monthly":          # FRED dates months on the 1st
                d = month_end(d.year, d.month)
            res.observations.append(ctx.obs(ind, d, v, cat[ind]["unit"],
                                            source_url=f"https://fred.stlouisfed.org/series/{sid}"))
    return res
