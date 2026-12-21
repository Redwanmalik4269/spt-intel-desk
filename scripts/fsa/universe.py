"""Refresh config/fsa_universe.csv from the Dhaka Stock Exchange's public pages.

Fills only empty cells (website, reports_url, psi_url, year_end_month) and adds tickers that have
newly appeared in the Bank or Financial Institutions sectors. It never overwrites a value someone
typed in, and never removes a row (a delisted institution is only noted).
"""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from pipeline.http import FetchError

from .common import rules

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def sector_codes(html: str, page_url: str) -> dict[str, str]:
    """{TICKER: company name} from a DSE sector company list."""
    soup = BeautifulSoup(html, "lxml")
    out: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        m = re.search(r"/company/([^/?#]+)/?$", urljoin(page_url, a["href"]))
        if not m:
            continue
        code = m.group(1).strip().upper()
        row = a.find_parent("tr")
        name = ""
        if row:
            cells = [re.sub(r"\s+", " ", td.get_text(" ")).strip() for td in row.find_all(["td", "th"])]
            # the company name is the longest cell with words in it (not a serial number or a code)
            cands = [c for c in cells if " " in c and not re.fullmatch(r"[\d.,\s%+-]+", c)]
            name = max(cands, key=len) if cands else ""
        out.setdefault(code, name or re.sub(r"\s+", " ", a.get_text(" ")).strip())
    return out


def company_details(html: str, page_url: str) -> dict[str, str]:
    """Website, financial statements link, PSI link and year-end month from a DSE company page."""
    soup = BeautifulSoup(html, "lxml")
    text = re.sub(r"\s+", " ", soup.get_text(" "))
    out = {"website": "", "reports_url": "", "psi_url": "", "year_end_month": ""}
    m = re.search(r"Year\s*End\s*[:\-]?\s*(?:\d{1,2}[\s\-/]*)?([A-Za-z]{3})[a-z]*", text, re.I)
    if m and m.group(1).lower() in MONTHS:
        out["year_end_month"] = str(MONTHS[m.group(1).lower()])
    dse_host = urlparse(page_url).netloc.lower().removeprefix("www.")
    external = []
    for a in soup.find_all("a", href=True):
        url = urljoin(page_url, a["href"].strip())
        host = urlparse(url).netloc.lower().removeprefix("www.")
        if not url.startswith("http") or not host or host == dse_host or host.endswith("." + dse_host):
            continue
        own = re.sub(r"\s+", " ", a.get_text(" ")).strip().lower()
        row = a.find_parent(["tr", "li", "p", "dd", "dl"])
        ctx = re.sub(r"\s+", " ", row.get_text(" ")).lower()[:160] if row else ""
        external.append((url, own, ctx))
    patterns = {"reports_url": r"financial\s*statement|financial\s*report",
                "psi_url": r"price\s*sensitive|\bpsi\b",
                "website": r"web\s*(site|address)"}
    used: set[str] = set()
    # First trust the link's own text, then the small table row / list item around it.
    for field in ("own", "ctx"):
        for key, pat in patterns.items():
            if out[key]:
                continue
            for url, own, ctx in external:
                if url in used:
                    continue
                if re.search(pat, own if field == "own" else ctx):
                    if key == "website" and urlparse(url).path not in ("", "/"):
                        continue
                    out[key] = url
                    used.add(url)
                    break
    return out


def refresh(client, rows: list[dict], log) -> tuple[list[dict], list[str]]:
    """Return (updated rows, notes)."""
    dse = rules().get("dse", {})
    notes: list[str] = []
    by_ticker = {r["ticker"].upper(): r for r in rows}
    sector_of: dict[str, str] = {}
    for sector, url in (dse.get("sector_pages") or {}).items():
        try:
            codes = sector_codes(client.page(url), url)
        except FetchError as e:
            notes.append(f"DSE sector page {sector} failed: {e}")
            continue
        log(f"  DSE {sector}: {len(codes)} companies")
        for code, name in codes.items():
            sector_of[code] = sector
            if code not in by_ticker:
                row = {"ticker": code, "name": name, "sector": sector, "exchange": "DSE", "enabled": "1",
                       "notes": "added from DSE sector list"}
                rows.append(row)
                by_ticker[code] = row
                notes.append(f"new on DSE {sector} list: {code}")
    if sector_of:
        for t, r in by_ticker.items():
            if t not in sector_of and "not on DSE" not in r.get("notes", ""):
                r["notes"] = (r.get("notes", "") + "; not on DSE sector list at last refresh").strip("; ")
                notes.append(f"not on DSE list any more: {t}")
    tmpl = dse.get("company_page", "")
    for r in rows:
        need = [k for k in ("website", "reports_url", "psi_url", "year_end_month") if not r.get(k)]
        if not need or not tmpl:
            continue
        url = tmpl.format(code=r["ticker"])
        try:
            det = company_details(client.page(url), url)
        except FetchError as e:
            notes.append(f"DSE company page {r['ticker']} failed: {e}")
            continue
        filled = [k for k in need if det.get(k)]
        for k in filled:
            r[k] = det[k]
        log(f"  {r['ticker']}: filled {', '.join(filled) or 'nothing'}")
    return rows, notes
