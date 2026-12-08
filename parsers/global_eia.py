"""EIA daily spot prices, public history workbooks (no API key).

  https://www.eia.gov/dnav/pet/hist_xls/RBRTEd.xls
  sheet "Data 1": row 2 = ['Sourcekey', 'RBRTE'], row 3 = ['Date', '<title>'], then date serial, price.
`series:` in sources.yaml maps indicator_id -> {key, url}. The Sourcekey must match.
"""
from __future__ import annotations

from datetime import date

import xlrd

from pipeline import config
from .base import Context, LayoutChanged, ParseResult, num


def parse_rows(rows: list[list], key: str, datemode: int = 0) -> list[tuple[date, float]]:
    if len(rows) < 4 or str(rows[1][0]).strip() != "Sourcekey" or str(rows[1][1]).strip() != key:
        raise LayoutChanged(f"EIA {key}: Sourcekey row not found")
    out = []
    for r in rows[3:]:
        v = num(r[1])
        if v is not None and isinstance(r[0], (int, float)):
            out.append((xlrd.xldate_as_datetime(r[0], datemode).date(), v))
    return out


def run(ctx: Context) -> ParseResult:
    res = ParseResult()
    start = date.fromisoformat(ctx.source.get("start", "2015-01-01"))
    cat = config.indicators()
    for ind, spec in ctx.source["series"].items():
        try:
            book = xlrd.open_workbook(file_contents=ctx.http.get(spec["url"]).content)
            sheet = book.sheet_by_name("Data 1")
            points = parse_rows([sheet.row_values(i) for i in range(sheet.nrows)], spec["key"], book.datemode)
        except Exception as e:  # one missing series must not lose the others
            res.warnings.append(f"{ind}: {type(e).__name__}: {e}")
            res.needs_review = True
            continue
        res.observations += [ctx.obs(ind, d, v, cat[ind]["unit"], source_url=spec["url"])
                             for d, v in points if d >= start]
    return res
