"""Bangladesh Bank - Workers' remittance (provisional monthly PDF).

Checked 2026-12-03: "Workers' Remittance during the month of November, 2026", million USD.
Page 1 is bank-wise; the second table has fiscal-year rows (2026-27 ... 2019-20) and
columns Jul ... Jun, Total. The current year row is partial (Jul-Nov + Total).

Each FY row is accepted only if its monthly values add up to its Total (tolerance 0.2%),
so a misread column cannot slip through.
"""
from __future__ import annotations

import re
from io import BytesIO

import pdfplumber

from pipeline.periods import fy_month_year, fy_start_from_label, month_end
from .base import Context, LayoutChanged, ParseResult, numbers_in

FY_ORDER = [7, 8, 9, 10, 11, 12, 1, 2, 3, 4, 5, 6]
ROW_RE = re.compile(r"^\s*((?:19|20)\d{2}\s*-\s*\d{2,4})\s+(.*)$")


def parse_pdf_text(text: str) -> list[tuple[int, list[float], float | None, bool]]:
    """Return [(fy_start, monthly_values, total, verified)]."""
    out = []
    for line in text.splitlines():
        m = ROW_RE.match(line)
        if not m:
            continue
        fy = fy_start_from_label(m.group(1))
        nums = numbers_in(m.group(2))
        if fy is None or len(nums) < 2 or len(nums) > 13:
            continue
        months, total = nums[:-1], nums[-1]
        if abs(sum(months) - total) <= max(1.0, 0.002 * total):
            out.append((fy, months, total, True))
        elif len(nums) <= 12:
            out.append((fy, nums, None, False))
    return out


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"premittances.pdf": resp.content})
    with pdfplumber.open(BytesIO(resp.content)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    title = re.search(r"during\s+the\s+month\s+of\s+([A-Za-z]+,?\s*\d{4})", text, flags=re.I)
    rows = parse_pdf_text(text)
    if not rows:
        raise LayoutChanged("no fiscal-year rows (e.g. '2026-27 2859 2968 ...') found in the remittance PDF")
    seen = set()
    for fy, months, total, verified in rows:
        if fy in seen:                       # a second table with FY rows (e.g. in BDT) - keep the first
            continue
        seen.add(fy)
        for i, v in enumerate(months):
            m = FY_ORDER[i]
            d = month_end(fy_month_year(fy, m), m)
            res.observations.append(ctx.obs(
                "remittance_monthly", d, v, "million_usd",
                notes=f"FY{fy}-{str(fy + 1)[2:]} row" + (f"; release '{title.group(1)}'" if title else ""),
                flag=None if verified else "row has no Total to check against",
            ))
    if any(not r[3] for r in rows):
        res.needs_review = True
        res.warnings.append("some FY rows could not be checked against their Total")
    return res
