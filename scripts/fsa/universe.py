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


def company_details(html: str, page_url: str) -> dict[str, str]:
    """Website, financial statements link, PSI link and year-end month from a DSE company page."""
    soup = BeautifulSoup(html, "lxml")
    text = re.sub(r"\s+", " ", soup.get_text(" "))
    out = {"website": "", "reports_url": "", "psi_url": "", "year_end_month": ""}
    m = re.search(r"Year[\s-]*end(?:ing)?\s*[:\-]?\s*(?:\d{1,2}[\s\-/]*)?([A-Za-z]{3})[a-z]*", text, re.I)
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
        # DSE puts the label and the link side by side in one small element ("Details of Financial
        # Statement  https://..."); older layouts used a table row or list item.
        row = a.parent if a.parent is not None and len(a.parent.get_text(" ")) < 300 else a.find_parent(["tr", "li", "p", "dd"])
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
    if not out["website"]:
        m = re.search(r"Web\s*(?:site|address)\s*:?\s+((?:https?://)?(?:www\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)", text, re.I)
        if m:
            out["website"] = m.group(1) if m.group(1).startswith("http") else "http://" + m.group(1)
    return out


def refresh(client, rows: list[dict], log) -> tuple[list[dict], list[str]]:
    """Fill blank cells from each institution's DSE company page. Returns (rows, notes).

    It does not add or remove institutions: DSE's sector pages also carry a site-wide ticker strip,
    so membership is kept by hand in config/fsa_universe.csv (36 banks + 23 NBFIs as of Dec 2026).
    """
    dse = rules().get("dse", {})
    notes: list[str] = []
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
        valid = lambda v: bool(re.match(r"^https?://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(/\S*)?$", v)) or v.isdigit()
        filled = [k for k in need if det.get(k) and valid(det[k])]
        for k in filled:
            r[k] = det[k]
        log(f"  {r['ticker']}: filled {', '.join(filled) or 'nothing'}")
    return rows, notes
