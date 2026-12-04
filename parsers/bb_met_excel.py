"""Bangladesh Bank - Monthly Economic Trends workbooks (generic harvester).

Files (links checked 2026-12-03):
  current:     https://www.bb.org.bd/pub/monthly/econtrds/statisticaltable.xlsx
  time series: https://www.bb.org.bd/econdata/time_series_data1972-2024.xlsx
The sheet layout could not be seen in Phase 1, so this parser does not assume one. For every
sheet it finds the column that holds periods (month-year, fiscal year, year or dates), builds
column names from the header rows above, and stores each numeric column as a raw series
"met_<sheet>_<column>". It also writes an inventory of every sheet to data/probe/bb_met_excel.json.

Raw series are FLAGGED ("auto-harvested; column meaning not yet confirmed") until an analyst
maps them to curated indicators in config/parsers/bb_met_excel.yaml (see docs/ADD_A_SOURCE.md).
"""
from __future__ import annotations

import re
from datetime import date, datetime
from io import BytesIO

import pandas as pd

from pipeline import config
from pipeline.periods import MONTH_RE, fy_start_from_label, month_end, month_num, parse_month_year
from .base import Context, LayoutChanged, ParseResult, num, sha


def _slug(s: str, n: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")
    return s[:n].strip("_") or "x"


def classify_period(v, ctx_year: int | None = None) -> tuple[date | None, str | None, int | None]:
    """-> (period_end_date, frequency, new_context_year)."""
    if isinstance(v, (datetime, pd.Timestamp)):
        return month_end(v.year, v.month), "monthly", None
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None, None, None
    s = str(v).strip()
    if not s:
        return None, None, None
    fy = fy_start_from_label(s)
    if fy is not None and re.fullmatch(r"(FY\s*)?(19|20)\d{2}\s*[-–/]\s*\d{2,4}[RP*]?\s*", s, flags=re.I):
        return date(fy + 1, 6, 30), "fiscal_year", fy
    d = parse_month_year(s)
    if d is not None:
        return d, "monthly", None
    if re.fullmatch(r"(19|20)\d{2}[RP*]?", s):
        return date(int(s[:4]), 12, 31), "annual", int(s[:4])
    m = re.fullmatch(r"\s*" + MONTH_RE + r"\.?[RP*]?\s*", s, flags=re.I)
    if m and ctx_year is not None:
        mo = month_num(m.group(1))
        # context year from a FY label row: Jul-Dec belong to the first calendar year
        return month_end(ctx_year if mo >= 7 else ctx_year + 1, mo), "monthly", None
    return None, None, None


def harvest_sheet(name: str, df: pd.DataFrame, max_series: int, prefix: str = "met") -> tuple[list[dict], dict]:
    info = {"sheet": name, "shape": list(df.shape), "period_column": None, "series": 0,
            "preview": df.head(12).astype(str).values.tolist()}
    best = None
    for c in range(min(3, df.shape[1])):
        hits, ctx_year = 0, None
        for v in df.iloc[:, c].tolist():
            d, f, cy = classify_period(v, ctx_year)
            if cy is not None:
                ctx_year = cy
            if d is not None:
                hits += 1
        if hits >= 6 and (best is None or hits > best[1]):
            best = (c, hits)
    if best is None:
        return [], info
    pc = best[0]
    info["period_column"] = pc

    # period rows; a sheet may stack several tables, so start a new block when a period repeats
    blocks, cur, seen, ctx_year = [], [], set(), None
    for i, v in enumerate(df.iloc[:, pc].tolist()):
        d, f, cy = classify_period(v, ctx_year)
        if cy is not None:
            ctx_year = cy
        if d is None:
            continue
        if (d, f) in seen:
            blocks.append(cur)
            cur, seen = [], set()
        seen.add((d, f))
        cur.append((i, d, f))
    if cur:
        blocks.append(cur)
    info["blocks"] = len(blocks)

    out = []
    for b, rows_periods in enumerate(blocks):
        first_row = rows_periods[0][0]
        period_rows = {i for i, _, _ in rows_periods}
        prev_end = blocks[b - 1][-1][0] + 1 if b else 0
        hdr = df.iloc[max(prev_end, first_row - 6): first_row]
        hdr = hdr[[i not in period_rows for i in hdr.index]] if len(hdr) else hdr
        hdr = hdr[hdr.notna().sum(axis=1) > 1].ffill(axis=1)        # drop title rows (one filled cell)
        labels = []
        for c in range(df.shape[1]):
            parts = [str(x).strip() for x in hdr.iloc[:, c].tolist() if isinstance(x, str) and x.strip()] if len(hdr) else []
            labels.append(" / ".join(dict.fromkeys(parts)) or f"col{c}")
        for c in range(df.shape[1]):
            if c == pc:
                continue
            vals = [(d, f, num(df.iat[i, c])) for i, d, f in rows_periods]
            good = [(d, f, v) for d, f, v in vals if v is not None]
            if len(good) < max(3, 0.5 * len(vals)):
                continue
            blk = f"b{b + 1}_" if len(blocks) > 1 else ""
            sid = f"{prefix}_{_slug(name, 20)}_{blk}{_slug(labels[c], 30)}_{c}"
            for d, f, v in good:
                out.append({"indicator_id": sid, "period_date": d, "value": v, "original_unit": "as_published",
                            "indicator_name": f"{name}: {labels[c]}" + (f" (table {b + 1})" if blk else ""),
                            "category": "met_raw", "frequency": f})
            info["series"] += 1
            if info["series"] >= max_series:
                return out, info
    return out, info


def run(ctx: Context) -> ParseResult:
    pcfg = config.parser_config("bb_met_excel")
    max_series = int(pcfg.get("max_series_per_sheet", 80))
    exclude = [re.compile(p, re.I) for p in pcfg.get("exclude_sheets", [])]
    files = {"current": ctx.source["url"]}
    if ctx.backfill or not ctx.state.get("met_hashes", {}).get("time_series"):
        files["time_series"] = ctx.source.get("urls", {}).get("time_series")
    res = ParseResult()
    hashes = dict(ctx.state.get("met_hashes", {}))
    inventory = {"files": {}}
    for key, url in files.items():
        if not url:
            continue
        resp = ctx.http.get(url)
        h = sha(resp.content)
        if hashes.get(key) == h and not ctx.backfill:
            continue
        hashes[key] = h
        try:
            book = pd.read_excel(BytesIO(resp.content), sheet_name=None, header=None)
        except Exception as e:
            raise LayoutChanged(f"{key} workbook could not be opened: {e}")
        sheets = []
        for name, df in book.items():
            if any(p.search(name) for p in exclude):
                continue
            obs, info = harvest_sheet(name, df, max_series, prefix="met_cur" if key == "current" else "met_ts")
            sheets.append(info)
            for o in obs:
                res.observations.append(ctx.obs(
                    o["indicator_id"], o["period_date"], o["value"], "as_published", source_url=url,
                    notes=f"{key} workbook, sheet '{name}'",
                    flag="auto-harvested; column meaning not yet confirmed",
                    indicator_name=o["indicator_name"], category="met_raw", frequency=o["frequency"]))
        inventory["files"][key] = {"url": url, "hash": h, "sheets": sheets}
    # Analyst-confirmed mappings: raw harvested column -> curated indicator (stored unflagged).
    maps = {m["raw_id"]: m for m in pcfg.get("mappings", []) or []}
    if maps:
        for o in list(res.observations):
            mp = maps.get(o["indicator_id"])
            if mp:
                res.observations.append(ctx.obs(
                    mp["indicator_id"], o["period_date"], o["value"], mp.get("original_unit"),
                    source_url=o["source_url"], notes=f"mapped from {o['indicator_id']} ({o['notes']})"))
    res.probe = inventory
    res.state_updates["met_hashes"] = hashes
    if inventory["files"] and not res.observations:
        res.needs_review = True
        res.warnings.append("workbook(s) downloaded but no period columns recognised; see data/probe/bb_met_excel.json")
    return res
