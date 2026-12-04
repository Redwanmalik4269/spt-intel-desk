"""Bangladesh Bank - Exchange Rate of Taka.

Checked 2026-12-03:
  heading "Exchange Rate of Taka (Dec 02, 2026)"; "FX Rate Sheet effective for 02/12/2026"
  Table A: Currency | Bid Rate | Ask Rate | WAR       (USD 124.7500 / 124.7500 / 124.7500)
  Table B: Currency | Bid Rate | Ask Rate             (EUR, GBP, AUD, JPY, CAD, SEK, SGD, CNH, INR, LKR)
  Archive: econdata/exchangerate_archive?select_year=YYYY, 10 rows per page, links to
           econdata/exchange_rate/exchange_rate_DD_MM_YYYY.{xls,pdf}

History (first run): the daily .xls files from the archive for the last
settings.backfill.fx_archive_days days, fetched one by one with the polite delay.
The .xls layout was not visible in Phase 1 checks; the reader looks for rows whose first
cell is a currency code followed by numbers, and accepts .xls files that are really HTML.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from io import BytesIO
from urllib.parse import urljoin

import pandas as pd

from pipeline.periods import parse_date_any
from .base import Context, LayoutChanged, ParseResult, html_tables, html_text, num, row_cells

CROSS = {"EUR": "fx_eur_bdt", "GBP": "fx_gbp_bdt", "JPY": "fx_jpy_bdt", "CNH": "fx_cnh_bdt", "INR": "fx_inr_bdt"}
FILE_RE = re.compile(r"exchange_rate_(\d{2})_(\d{2})_(\d{4})\.xls\b", re.I)


def _page_date(text: str) -> date | None:
    m = re.search(r"Exchange\s+Rate\s+of\s+Taka\s*\(([^)]+)\)", text, flags=re.I)
    if m:
        d = parse_date_any(m.group(1))
        if d:
            return d
    m = re.search(r"effective\s+for\s+(\d{1,2}/\d{1,2}/\d{4})", text, flags=re.I)
    return parse_date_any(m.group(1)) if m else None


def _rows_to_obs(ctx: Context, rows: list[list[str]], d: date, url: str, note: str) -> list[dict]:
    out, seen = [], set()
    for cells in rows:
        cells = [c for c in cells if c != ""]
        if not cells:
            continue
        code = cells[0].upper().strip()
        nums = [num(c) for c in cells[1:]]
        nums = [n for n in nums if n is not None]
        if code in seen:                 # some files list a currency twice; keep the first (main) table
            continue
        if code == "USD" and nums:
            seen.add(code)
            war = nums[2] if len(nums) >= 3 else (sum(nums[:2]) / 2 if len(nums) >= 2 else nums[0])
            out.append(ctx.obs("fx_usd_bdt_war", d, war, "bdt_per_usd", source_url=url, release_date=d,
                               notes=f"{note}; bid/ask/WAR as published: {nums[:3]}"))
        elif code in CROSS and len(nums) >= 2:
            seen.add(code)
            mid = (nums[0] + nums[1]) / 2
            out.append(ctx.obs(CROSS[code], d, round(mid, 6), "bdt_per_unit", source_url=url, release_date=d,
                               notes=f"{note}; mid of bid {nums[0]} / ask {nums[1]}"))
    return out


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"exchangerate.html": resp.content})
    d = _page_date(html_text(resp.content))
    if d is None:
        raise LayoutChanged("date heading 'Exchange Rate of Taka (Mon DD, YYYY)' not found")
    rows = []
    for t in html_tables(resp.content):
        cols = " ".join(t.columns).lower()
        if "currency" in cols or t.astype(str).apply(lambda c: c.str.fullmatch("USD|EUR|GBP")).any().any():
            rows.extend(row_cells(r) for r in t.itertuples(index=False))
    res.observations = _rows_to_obs(ctx, rows, d, url, "BB Exchange Rate of Taka page")
    if not any(o["indicator_id"] == "fx_usd_bdt_war" for o in res.observations):
        raise LayoutChanged("USD row with Bid/Ask/WAR not found in page tables")

    if ctx.backfill:
        res.observations.extend(_backfill(ctx, res))
    return res


def _archive_links(ctx: Context, year: int, res: ParseResult) -> dict[date, str]:
    base = ctx.source.get("urls", {}).get("archive")
    links: dict[date, str] = {}
    seen_pages, queue = set(), [f"{base}?select_year={year}"]
    while queue and len(seen_pages) < 40:
        page = queue.pop(0)
        if page in seen_pages:
            continue
        seen_pages.add(page)
        try:
            r = ctx.http.get(page)
        except Exception as e:  # archive problems must not break the daily value
            res.warnings.append(f"archive page {page}: {e}")
            break
        html = r.text
        for m in re.finditer(r'href="([^"]+)"', html):
            href = urljoin(page, m.group(1).replace("&amp;", "&"))
            fm = FILE_RE.search(href)
            if fm:
                dd, mm, yy = map(int, fm.groups())
                try:
                    links[date(yy, mm, dd)] = href
                except ValueError:
                    pass
            elif "exchangerate_archive" in href and "pg=" in href and f"select_year={year}" in href:
                if href not in seen_pages:
                    queue.append(href)
    return links


def _read_xls(content: bytes) -> list[list[str]]:
    rows: list[list[str]] = []
    try:
        for df in pd.read_excel(BytesIO(content), sheet_name=None, header=None).values():
            rows.extend(row_cells(r) for r in df.itertuples(index=False))
        return rows
    except Exception:
        pass
    # Some ".xls" downloads are HTML tables in disguise.
    for t in html_tables(content):
        rows.extend(row_cells(r) for r in t.itertuples(index=False))
    return rows


def _backfill(ctx: Context, res: ParseResult) -> list[dict]:
    days = int(ctx.settings.get("backfill", {}).get("fx_archive_days", 365))
    start = ctx.today_dhaka - timedelta(days=days)
    have = ctx.existing_periods("fx_usd_bdt_war")
    links: dict[date, str] = {}
    for y in range(start.year, ctx.today_dhaka.year + 1):
        links.update(_archive_links(ctx, y, res))
    out, failed = [], 0
    for d in sorted(links):
        if d < start or d.isoformat() in have:
            continue
        try:
            content = ctx.http.get(links[d]).content
            got = _rows_to_obs(ctx, _read_xls(content), d, links[d], "BB daily FX archive file")
            if not got:
                failed += 1
            out.extend(got)
        except Exception as e:
            failed += 1
            res.warnings.append(f"archive {d}: {e}")
        if failed >= 5 and not out:
            res.warnings.append("stopped archive backfill: first 5 files unreadable (layout differs?)")
            res.needs_review = True
            break
    res.warnings.append(f"archive backfill: {len(links)} files listed, {len(out)} observations read, {failed} files failed")
    return out
