"""Bangladesh Bureau of Statistics - monthly CPI / inflation / Wage Rate Index release.

Checked 2026-12-03: https://bbs.portal.gov.bd/pages/static-pages/6922de7a933eb65569e1ae8f
("Price and wages (CPI, IIP)") lists "Monthly Release on Price & Wage Statistics" with a PDF and an
Excel per month. The web reader could not see the link targets, and the month list appeared to stop
at February 2026, so this parser is BEST EFFORT:

  1. find .xlsx/.xls links on the page (if the page is built by JavaScript there will be none ->
     the source fails with a clear message; CPI/WRI keep flowing from bb_mei, about a month later);
  2. take the newest one (by month/year in its link text, otherwise the last listed);
  3. look for rows labelled General / Food / Non-food and a wage-rate row, and read the rate.

Values from step 3 are FLAGGED until an analyst confirms the layout once (then set
`layout_confirmed: true` in config/parsers/bbs_cpi_wri.yaml).
"""
from __future__ import annotations

import re
from io import BytesIO
from urllib.parse import urljoin

import pandas as pd
from bs4 import BeautifulSoup

from pipeline import config
from pipeline.periods import month_end, parse_month_year
from .base import Context, LayoutChanged, ParseResult, num, row_cells

LABELS = {
    "cpi_general_p2p": re.compile(r"^\s*(general|overall)\b", re.I),
    "cpi_food_p2p": re.compile(r"^\s*food\b", re.I),
    "cpi_nonfood_p2p": re.compile(r"^\s*non[\s\-]*food\b", re.I),
    "wri_growth_p2p": re.compile(r"wage\s+rate", re.I),
}


def find_links(html: bytes, base: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if re.search(r"\.(xlsx?|pdf)(\?|$)", href, flags=re.I):
            ctx_text = " ".join([a.get_text(" ", strip=True)] + [p.get_text(" ", strip=True)[:120] for p in a.parents if p.name in ("li", "tr", "p")][:1])
            out.append((urljoin(base, href), ctx_text))
    return out


def run(ctx: Context) -> ParseResult:
    pcfg = config.parser_config("bbs_cpi_wri")
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"bbs_page.html": resp.content})
    links = [(u, t) for u, t in find_links(resp.content, url) if re.search(r"\.xlsx?(\?|$)", u, re.I)]
    res.probe = {"page": url, "excel_links_found": len(links), "links": links[:50]}
    if not links:
        raise LayoutChanged("no Excel links in the page HTML (page may be built by JavaScript). "
                            "CPI/WRI still arrive via bb_mei. Consider a manual entry in data/manual/ for faster updates.")
    dated = [(parse_month_year(t) or parse_month_year(u), u, t) for u, t in links]
    dated_ok = [x for x in dated if x[0] is not None]
    period, xurl, _ = max(dated_ok) if dated_ok else (None, links[-1][0], links[-1][1])
    x = ctx.http.get(xurl)
    res.raw["bbs_release.xlsx"] = x.content
    book = pd.read_excel(BytesIO(x.content), sheet_name=None, header=None)
    if period is None:
        # look for "Month: November 2026" style text in the first rows
        for df in book.values():
            for r in df.head(15).itertuples(index=False):
                for c in row_cells(r):
                    period = period or parse_month_year(c)
    if period is None:
        raise LayoutChanged("could not tell which month the BBS file covers")
    confirmed = bool(pcfg.get("layout_confirmed", False))
    found = {}
    for name, df in book.items():
        for r in df.itertuples(index=False):
            cells = row_cells(r)
            label = next((c for c in cells if c and num(c) is None), "")
            for ind, pat in LABELS.items():
                if ind in found or not pat.search(label):
                    continue
                nums = [num(c) for c in cells]
                rates = [v for v in nums if v is not None and -5 <= v <= 30]
                if rates:
                    found[ind] = (rates[-1], name)
    for ind, (v, sheet) in found.items():
        res.observations.append(ctx.obs(
            ind, month_end(period.year, period.month), v, "percent", source_url=xurl,
            notes=f"BBS release, sheet '{sheet}', last plausible rate in the '{ind}' row",
            flag=None if confirmed else "BBS layout not yet confirmed by an analyst"))
    if not res.observations:
        raise LayoutChanged("BBS workbook downloaded but General/Food/Non-food rows not recognised")
    res.needs_review = not confirmed
    return res
