"""Per-source run state (data/state/<source_id>.json) and the refresh log."""
from __future__ import annotations

import csv
import json

from . import config

LOG_COLUMNS = [
    "run_id", "run_time", "runner", "source_id", "status", "rows_parsed", "rows_added",
    "rows_revised", "rows_flagged", "rows_unchanged", "rows_rejected", "latest_period",
    "duration_s", "error",
]


def load(source_id: str) -> dict:
    p = config.STATE / f"{source_id}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save(source_id: str, st: dict) -> None:
    config.STATE.mkdir(parents=True, exist_ok=True)
    p = config.STATE / f"{source_id}.json"
    p.write_text(json.dumps(st, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def append_log(entries: list[dict]) -> None:
    p = config.REFRESH_LOG
    new = not p.exists() or p.stat().st_size == 0
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LOG_COLUMNS, extrasaction="ignore", lineterminator="\n")
        if new:
            w.writeheader()
        w.writerows(entries)


def read_log() -> list[dict]:
    p = config.REFRESH_LOG
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("run_id") != "run_id"]
