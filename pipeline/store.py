"""Master database: long-format CSV, one file per source under data/master/.

Rows are never deleted or overwritten. A changed value for the same
(indicator_id, period_date, source_id) is appended as a new vintage with status REVISED.
"""
from __future__ import annotations

import csv
from pathlib import Path

from . import config

COLUMNS = [
    "indicator_id", "indicator_name", "category", "frequency", "period_date", "value", "unit",
    "original_value", "original_unit", "source_id", "source_url", "release_date", "retrieved_at",
    "vintage", "status", "notes",
]
KEY = ("indicator_id", "period_date", "source_id")


def master_path(source_id: str) -> Path:
    return config.MASTER / f"{source_id}.csv"


def read_source(source_id: str) -> list[dict]:
    p = master_path(source_id)
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_all() -> list[dict]:
    rows: list[dict] = []
    if not config.MASTER.exists():
        return rows
    for p in sorted(config.MASTER.glob("*.csv")):
        with open(p, newline="", encoding="utf-8") as f:
            rows.extend(csv.DictReader(f))
    return _dedupe_exact(rows)


def _dedupe_exact(rows: list[dict]) -> list[dict]:
    """Union merges (desktop + GitHub pushes) can duplicate identical lines; drop exact copies."""
    seen, out = set(), []
    for r in rows:
        k = tuple(r.get(c, "") for c in COLUMNS)
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


def latest_vintages(rows: list[dict]) -> dict[tuple, dict]:
    """(indicator, period, source) -> newest row."""
    cur: dict[tuple, dict] = {}
    for r in rows:
        k = tuple(r[c] for c in KEY)
        if k not in cur or r["retrieved_at"] >= cur[k]["retrieved_at"]:
            cur[k] = r
    return cur


def append(source_id: str, new_rows: list[dict], tolerance: float) -> dict:
    """Merge validated rows into the source file. Returns counts."""
    existing = read_source(source_id)
    current = latest_vintages(existing)
    added = revised = unchanged = 0
    to_write: list[dict] = []
    for r in new_rows:
        k = tuple(str(r[c]) for c in KEY)
        prev = current.get(k)
        if prev is None:
            added += 1
            to_write.append(r)
            current[k] = r
            continue
        try:
            same = abs(float(prev["value"]) - float(r["value"])) <= tolerance
        except (TypeError, ValueError):
            same = str(prev["value"]) == str(r["value"])
        if same:
            unchanged += 1
            continue
        r = dict(r)
        if r["status"] != "FLAGGED":
            r["status"] = "REVISED"
        note = f"revised from {prev['value']} (vintage {prev['vintage']})"
        r["notes"] = f"{r['notes']}; {note}" if r.get("notes") else note
        revised += 1
        to_write.append(r)
        current[k] = r

    if to_write:
        p = master_path(source_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        all_rows = existing + to_write
        all_rows.sort(key=lambda x: (x["indicator_id"], x["period_date"], x["retrieved_at"]))
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(all_rows)
    return {"added": added, "revised": revised, "unchanged": unchanged}
