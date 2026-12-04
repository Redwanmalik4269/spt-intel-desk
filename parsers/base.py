"""Shared helpers for parsers."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from io import StringIO
from typing import Callable
from zoneinfo import ZoneInfo

import pandas as pd
from bs4 import BeautifulSoup

from pipeline.http import PoliteClient
from pipeline.periods import MONTH_RE, month_num

DHAKA = ZoneInfo("Asia/Dhaka")
NUM_RE = re.compile(r"\(?[+\-]?\d[\d,]*\.?\d*\)?")


class LayoutChanged(Exception):
    """The page/file no longer looks the way the parser expects. Fix the parser."""


@dataclass
class ParseResult:
    observations: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    needs_review: bool = False
    raw: dict[str, bytes] = field(default_factory=dict)      # saved to data/raw/ for debugging
    probe: dict | None = None                                # saved to data/probe/<source>.json
    state_updates: dict = field(default_factory=dict)        # merged into data/state/<source>.json
    unchanged: bool = False                                  # parser saw the same file as last time


@dataclass
class Context:
    source: dict
    http: PoliteClient
    now: datetime                     # UTC
    backfill: bool
    state: dict
    existing: list[dict]
    settings: dict
    log: Callable[[str], None] = print

    @property
    def today_dhaka(self) -> date:
        return self.now.astimezone(DHAKA).date()

    def obs(self, indicator_id: str, period_date: date, value, original_unit: str | None = None,
            source_url: str | None = None, release_date: date | str | None = None,
            notes: str | None = None, flag: str | None = None, **extra) -> dict:
        o = {
            "indicator_id": indicator_id,
            "period_date": period_date,
            "value": value,
            "original_unit": original_unit,
            "source_url": source_url or self.source.get("url"),
            "release_date": release_date.isoformat() if isinstance(release_date, date) else (release_date or ""),
            "notes": notes or "",
        }
        if flag:
            o["flag"] = flag
        o.update(extra)
        return o

    def existing_periods(self, indicator_id: str) -> set[str]:
        return {r["period_date"] for r in self.existing if r["indicator_id"] == indicator_id}


# ---------- text and number helpers ----------

def num(s) -> float | None:
    """'1,234.5' -> 1234.5 ; '(+6.49)' -> 6.49 ; '-' / '' -> None."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        if pd.isna(s):
            return None
        return float(s)
    t = str(s).strip().replace(",", "").replace("%", "")
    t = t.strip("()").replace("+", "")
    t = t.replace("−", "-")
    if t in ("", "-", "--", "n.a.", "na", "N/A", "nan", "NaN"):
        return None
    try:
        return float(t)
    except ValueError:
        return None


def numbers_in(line: str) -> list[float]:
    out = []
    for tok in NUM_RE.findall(line):
        v = num(tok)
        if v is not None:
            out.append(v)
    return out


def html_text(content: bytes | str) -> str:
    soup = BeautifulSoup(content, "lxml")
    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text)


def html_tables(content: bytes | str) -> list[pd.DataFrame]:
    html = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else content
    try:
        tables = pd.read_html(StringIO(html), flavor="lxml")
    except ValueError:
        return []
    out = []
    for t in tables:
        t = t.copy()
        t.columns = [flat_col(c) for c in t.columns]
        out.append(t)
    return out


def flat_col(c) -> str:
    if isinstance(c, tuple):
        parts = []
        for p in c:
            p = str(p)
            if p.startswith("Unnamed") or p in parts:
                continue
            parts.append(p)
        return " | ".join(parts)
    return str(c)


def row_cells(row) -> list[str]:
    return ["" if (v is None or (isinstance(v, float) and pd.isna(v))) else str(v).strip() for v in row]


def find_col(columns: list[str], *keywords: str, exclude: tuple[str, ...] = ()) -> str | None:
    for c in columns:
        lc = c.lower()
        if all(k in lc for k in keywords) and not any(x in lc for x in exclude):
            return c
    return None


def is_month_label(cell: str) -> int | None:
    m = re.fullmatch(r"\s*" + MONTH_RE + r"\.?\s*\*?\s*", str(cell), flags=re.I)
    return month_num(m.group(1)) if m else None


def is_label_row(cells: list[str]) -> bool:
    """True if every non-empty cell just repeats the first one (HTML colspan rows, e.g. '2026')."""
    first = cells[0] if cells else ""
    for c in cells[1:]:
        if not c or c == first:
            continue
        a, b = num(c), num(first)
        if a is not None and b is not None and a == b:
            continue
        return False
    return bool(first)


def sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()[:16]


def assign_years_backwards(months: list[int], last_possible: date) -> list[tuple[int, int]]:
    """Given month numbers listed in time order, give each a (year, month), assuming the
    last one is the most recent month not after `last_possible` and the list has no gaps
    longer than a year. Used for tables that list month names without years."""
    out: list[tuple[int, int]] = []
    cy, cm = last_possible.year, last_possible.month
    for m in reversed(months):
        y = cy if m <= cm else cy - 1
        out.append((y, m))
        cy, cm = (y, m - 1) if m > 1 else (y - 1, 12)
    return list(reversed(out))


def soup_tables(content: bytes | str) -> list[list[list[str]]]:
    """Every <table> as a list of rows (header and body alike), colspans repeated. Works when
    pages put data rows inside <thead>, which confuses pandas.read_html."""
    soup = BeautifulSoup(content, "lxml")
    out = []
    for t in soup.find_all("table"):
        rows = []
        for tr in t.find_all("tr"):
            cells = []
            for c in tr.find_all(["td", "th"]):
                txt = re.sub(r"\s+", " ", c.get_text(" ", strip=True)).strip()
                try:
                    span = max(1, min(int(c.get("colspan", 1)), 30))
                except ValueError:
                    span = 1
                cells.extend([txt] * span)
            if cells:
                rows.append(cells)
        out.append(rows)
    return out
