"""Shared helpers for the Phase 3 PDF collector: paths, config, CSV tables, file names."""
from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import yaml

from pipeline import config as pcfg

CONFIG = pcfg.CONFIG
FSA_DATA = pcfg.DATA / "fsa"
UNIVERSE_CSV = CONFIG / "fsa_universe.csv"
SEED_DOCS_CSV = CONFIG / "fsa_documents.csv"
MANIFEST_CSV = FSA_DATA / "manifest.csv"
CANDIDATES_CSV = FSA_DATA / "candidates.csv"
QUEUE_CSV = FSA_DATA / "manual_queue.csv"
COVERAGE_CSV = FSA_DATA / "coverage.csv"
RUNS_CSV = FSA_DATA / "runs.csv"

UNIVERSE_COLS = ["ticker", "name", "sector", "exchange", "year_end_month", "website", "reports_url",
                 "psi_url", "extra_pages", "pilot", "enabled", "notes"]
MANIFEST_COLS = ["file_name", "ticker", "sector", "fiscal_year", "period", "doc_type", "scope", "priority",
                 "sha256", "bytes", "pages", "has_text", "release_tag", "asset_url", "source_url",
                 "source_page", "link_text", "source_last_modified", "retrieved_at_utc", "status", "notes"]
CANDIDATE_COLS = ["ticker", "source_page", "url", "link_text", "doc_type", "fiscal_year", "period",
                  "scope_hint", "priority", "decision", "detail", "seen_at_utc"]
QUEUE_COLS = ["ticker", "name", "issue", "requirement", "url", "detail", "first_seen_utc",
              "last_seen_utc", "status"]
COVERAGE_COLS = ["ticker", "name", "sector", "requirement", "met", "file_names", "checked_at_utc"]
RUNS_COLS = ["run_at_utc", "release_tag", "priority", "tickers", "pages_fetched", "pdf_links",
             "downloaded", "uploaded", "skipped_known", "bytes_uploaded", "queue_open", "dry_run"]

DOC_TYPE_SLUG = {"annual_report": "annual-report", "fin_statements": "fin-statements",
                 "basel_pillar3": "basel-pillar3"}
SLUG_DOC_TYPE = {v: k for k, v in DOC_TYPE_SLUG.items()}
SCOPES = ("consolidated", "standalone", "combined", "unspecified")
PERIODS = ("Q1", "Q2", "Q3", "FY")

NAME_RE = re.compile(
    r"^(?P<ticker>[A-Z0-9-]+)_(?P<fy>20\d\d)_(?P<period>Q1|Q2|Q3|FY)_"
    r"(?P<doc>annual-report|fin-statements|basel-pillar3)_"
    r"(?P<scope>consolidated|standalone|combined|unspecified)_(?P<sha8>[0-9a-f]{8})\.pdf$")


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@lru_cache(maxsize=None)
def rules() -> dict:
    with open(CONFIG / "fsa_collect.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def safe_ticker(t: str) -> str:
    return re.sub(r"[^A-Z0-9-]+", "-", t.upper()).strip("-")


def file_name(ticker: str, fiscal_year: int | str, period: str, doc_type: str, scope: str, sha256: str) -> str:
    """{ticker}_{fiscal_year}_{period}_{doc_type}_{scope}_{sha8}.pdf"""
    return (f"{safe_ticker(ticker)}_{int(fiscal_year)}_{period}_{DOC_TYPE_SLUG[doc_type]}_"
            f"{scope}_{sha256[:8]}.pdf")


def parse_file_name(name: str) -> dict | None:
    m = NAME_RE.match(name)
    if not m:
        return None
    return {"ticker": m["ticker"], "fiscal_year": int(m["fy"]), "period": m["period"],
            "doc_type": SLUG_DOC_TYPE[m["doc"]], "scope": m["scope"], "sha8": m["sha8"]}


# ---------- CSV tables ----------
def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], cols: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in cols})


def universe() -> list[dict]:
    return read_csv(UNIVERSE_CSV)


def select_institutions(rows: list[dict], tickers: list[str] | None, pilot_only: bool) -> list[dict]:
    rows = [r for r in rows if r.get("enabled", "1").strip() in ("1", "true", "yes")]
    if tickers:
        want = {t.upper() for t in tickers}
        unknown = want - {r["ticker"].upper() for r in rows}
        if unknown:
            raise SystemExit(f"Not in config/fsa_universe.csv (or disabled): {', '.join(sorted(unknown))}")
        return [r for r in rows if r["ticker"].upper() in want]
    if pilot_only:
        return [r for r in rows if r.get("pilot", "").strip() in ("1", "true", "yes")]
    return rows
