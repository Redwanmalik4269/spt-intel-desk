"""Manual inputs: data/manual/*.csv (edited in the GitHub web editor) and optional published
Google Sheets (settings.manual_inputs.google_sheet_csv_urls).

Required columns: indicator_id, period_date (YYYY-MM-DD), value, unit, evidence_url
Optional columns: entered_by, notes
Rows without an evidence_url are rejected. Values are shown as MANUAL on the site.
Files whose names start with "_" (e.g. _TEMPLATE.csv) are ignored.
"""
from __future__ import annotations

import csv
import io
from datetime import date

from pipeline import config
from .base import Context, ParseResult

REQUIRED = ("indicator_id", "period_date", "value", "unit", "evidence_url")


def _rows_from(text: str, origin: str, res: ParseResult, ctx: Context) -> None:
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
    if missing:
        res.warnings.append(f"{origin}: missing columns {missing}")
        return
    known = config.indicators()
    for n, r in enumerate(reader, start=2):
        if not any((v or "").strip() for v in r.values()):
            continue
        ind = (r["indicator_id"] or "").strip()
        if not (r.get("evidence_url") or "").strip().startswith("http"):
            res.warnings.append(f"{origin} line {n}: evidence_url missing - row ignored")
            continue
        if ind not in known and not ind.startswith("manual_"):
            res.warnings.append(f"{origin} line {n}: unknown indicator '{ind}' (use an id from indicators.yaml or prefix 'manual_')")
            continue
        try:
            d = date.fromisoformat(r["period_date"].strip())
        except ValueError:
            res.warnings.append(f"{origin} line {n}: period_date must be YYYY-MM-DD")
            continue
        res.observations.append(ctx.obs(
            ind, d, r["value"], r["unit"].strip(), source_url=r["evidence_url"].strip(),
            notes=f"manual entry ({origin}" + (f", by {r['entered_by']}" if r.get("entered_by") else "") + ")"
            + (f"; {r['notes']}" if r.get("notes") else ""),
            manual=True, indicator_name=ind, category="manual", frequency="periodic"))


def run(ctx: Context) -> ParseResult:
    res = ParseResult()
    for p in sorted(config.MANUAL.glob("*.csv")):
        if p.name.startswith("_"):
            continue
        _rows_from(p.read_text(encoding="utf-8-sig"), f"data/manual/{p.name}", res, ctx)
    for url in ctx.settings.get("manual_inputs", {}).get("google_sheet_csv_urls", []) or []:
        try:
            _rows_from(ctx.http.get(url).text, "google sheet", res, ctx)
        except Exception as e:
            res.warnings.append(f"google sheet {url}: {e}")
    if res.warnings:
        res.needs_review = True
    return res
