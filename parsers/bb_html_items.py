"""Generic reader for Bangladesh Bank "Items x periods" HTML tables.

Used by several pages (one source each in config/sources.yaml, `url:` + `prefix:`), e.g.
  econdata/bankdeposit   Items | Sep, 2026 | Aug, 2026 | Sep, 2025 | % changes
  econdata/moneysupply, econdata/monetarysurvey, econdata/inflation
  econdata/nationalincome  Items | 2025-26 | 2024-25 | changes
  econdata/bop, bop_service, bop_exp_shipment, bop_imp_statistics, bop_remittance/1
                           Items | 2025-26 R July-Sep | 2026-27 R July-Aug | 2026-27 P July-Sep | % change
  econdata/debtserv        Particulars | FY21 | FY22 R | FY23 P

How it works: in each table, the header row is the first row with at least one cell that reads
as a period; those columns are kept ("% change" columns are ignored). Every later row whose first
cell contains letters becomes a series "<prefix>_<table>_<row label>". A fiscal-year-to-date
column ("2026-27 P July-Sep") is stored at the end month (30 Sep 2026) with frequency "fytd"
(cumulative from July). Unit comes from the table caption ("Taka in Millions", "In million US$").
Rows are never guessed: a row without a number in a period column is skipped.
"""
from __future__ import annotations

import re
from datetime import date

from pipeline.periods import MONTH_RE, fy_start_from_label, month_end, month_num, parse_month_year
from .base import Context, LayoutChanged, ParseResult, num, soup_tables

FYTD_RE = re.compile(r"((?:19|20)\d{2})\s*-\s*(\d{2,4})\s*[RP*]?\s*,?\s*" + MONTH_RE + r"\s*-\s*" + MONTH_RE, re.I)
FY_RE = re.compile(r"^\s*(?:FY\s*)?((?:19|20)\d{2})\s*-\s*(\d{2,4})\s*[RP*]?\s*$", re.I)
FYSHORT_RE = re.compile(r"^\s*FY\s*(\d{2})\s*[RP*]?\s*$", re.I)


def classify(cell: str):
    """-> (date, frequency) or None."""
    s = (cell or "").strip()
    if not s or "%" in s or "over" in s.lower() or "change" in s.lower():
        return None
    m = FYTD_RE.search(s)
    if m:
        fy = int(m.group(1))
        end_m = month_num(m.group(4))
        return month_end(fy if end_m >= 7 else fy + 1, end_m), "fytd"
    m = FY_RE.match(s)
    if m:
        return date(int(m.group(1)) + 1, 6, 30), "fiscal_year"
    m = FYSHORT_RE.match(s)
    if m:
        return date(2000 + int(m.group(1)), 6, 30), "fiscal_year"
    if re.fullmatch(r"\s*" + MONTH_RE + r"[,\s]+\d{4}\s*[RP*]?\s*", s, flags=re.I):
        d = parse_month_year(s)
        return (d, "monthly") if d else None
    return None


def slug(s: str, n: int = 48) -> str:
    s = re.sub(r"^\s*(\d+\.|[ivx]+\)|\(?[a-z]\)|\d+\))\s*", "", s.strip(), flags=re.I)
    s = re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")
    return s[:n].strip("_") or "x"


def unit_from(rows: list[list[str]]) -> str:
    text = " ".join(" ".join(r) for r in rows[:4]).lower()
    for pat, u in ((r"taka in million", "BDT million"), (r"million\s+taka", "BDT million"),
                   (r"billion\s+taka", "BDT billion"), (r"crore", "BDT crore"),
                   (r"million\s+us|million us\$|us\$ in million|in million us", "USD million"),
                   (r"million sdr", "SDR million"), (r"percent|rate of inflation", "percent")):
        if re.search(pat, text):
            return u
    return "as published"


def parse_tables(content: bytes, prefix: str) -> tuple[list[dict], list[str]]:
    out, warnings = [], []
    tables = soup_tables(content)
    useful = 0
    for ti, rows in enumerate(tables):
        hdr_i, cols = None, {}
        for i, r in enumerate(rows[:8]):
            found = {j: classify(c) for j, c in enumerate(r) if j > 0}
            found = {j: v for j, v in found.items() if v}
            if found:
                hdr_i, cols = i, found
                break
        if hdr_i is None:
            continue
        title_cells = [c for c in rows[0] if c] if hdr_i > 0 else []
        title = title_cells[0] if title_cells and len(set(title_cells)) == 1 else ""
        if not title and hdr_i > 0:
            title = rows[0][0]
        tkey = slug(title, 24) if title and not re.search(r"million|taka|us\$|sdr", title, re.I) else f"t{ti + 1}"
        unit = unit_from(rows[: hdr_i + 1])
        seen: dict[str, int] = {}
        n = 0
        for r in rows[hdr_i + 1:]:
            if not r or not re.search(r"[A-Za-z]", r[0] or ""):
                continue
            label = r[0].strip()
            base = f"{prefix}_{tkey}_{slug(label)}"
            seen[base] = seen.get(base, 0) + 1
            sid = base if seen[base] == 1 else f"{base}_{seen[base]}"
            # header and body rows can differ in length when a header row is split; align from the right
            offset = len(r) - len(rows[hdr_i]) if len(r) != len(rows[hdr_i]) else 0
            for j, (d, freq) in cols.items():
                k = j + offset
                if k < 1 or k >= len(r):
                    continue
                v = num(r[k])
                if v is None:
                    continue
                name = f"{title + ': ' if title and tkey != f't{ti + 1}' else ''}{label}"
                if freq == "fytd":
                    name += " (fiscal year to date)"
                out.append({"indicator_id": sid, "period_date": d, "value": v, "unit": unit,
                            "name": name, "frequency": freq})
                n += 1
        if n:
            useful += 1
        else:
            warnings.append(f"table {ti + 1}: period header found but no numeric rows")
    if not useful:
        raise LayoutChanged("no table with an Items column and period columns (e.g. 'Sep, 2026', '2025-26') found")
    return out, warnings


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    prefix = ctx.source.get("prefix") or ctx.source["source_id"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"page.html": resp.content})
    rows, res.warnings = parse_tables(resp.content, prefix)
    for r in rows:
        res.observations.append(ctx.obs(r["indicator_id"], r["period_date"], r["value"], r["unit"],
                                        indicator_name=r["name"], category=ctx.source["source_id"],
                                        frequency=r["frequency"]))
    return res
