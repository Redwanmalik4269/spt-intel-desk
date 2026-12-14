"""Shared reader for Bangladesh Bank's quarterly sector workbooks (scheduled banks and NBFCs).

The publication list page links one archive (.zip or .rar) per quarter, newest first. Inside it
is an Excel workbook whose sheet names are inconsistent, so a table is found by the "Table-N"
title and the institution group written in its first rows. Each table has this quarter and the
previous quarter side by side. Amounts are in lakh taka. "---" means nil.

Rows form a hierarchy ("A." > "1." > "a)"). config/sectors.yaml says which rows to keep, as one
pattern per level. A row that has disappeared raises LayoutChanged: nothing is guessed.
"""
from __future__ import annotations

import io
import re
import subprocess
import tempfile
import zipfile
from datetime import date
from urllib.parse import urljoin

import openpyxl
import yaml
from bs4 import BeautifulSoup

from pipeline import config
from .base import Context, LayoutChanged, ParseResult

BACKFILL_RELEASES = 5          # five quarters give one year-on-year comparison
RANKS = [re.compile(r"^[A-N]\s*\.\s*"), re.compile(r"^\d+\s*\.\s*"), re.compile(r"^[a-z]\s*[).]\s*")]
UNIT_RE = re.compile(r"\b(lac|lakh)\b", re.I)
DATE_RE = re.compile(r"(\d{2})-(\d{2})-(\d{4})")


def sector_config() -> dict:
    with open(config.CONFIG / "sectors.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def release_links(html: bytes, base: str) -> list[str]:
    """Archive links in page order (newest first)."""
    soup = BeautifulSoup(html, "lxml")
    links = [urljoin(base, a["href"].strip()) for a in soup.find_all("a", href=True)
             if a["href"].strip().lower().endswith((".zip", ".rar"))]
    return list(dict.fromkeys(links))


def workbook_bytes(archive: bytes, name_has: str) -> bytes:
    """The one matching .xlsx inside the archive, read into memory (nothing is unpacked to disk)."""
    def pick(names: list[str]) -> str:
        hits = [n for n in names if n.lower().endswith(".xlsx") and name_has.lower() in n.rsplit("/", 1)[-1].lower()]
        if len(hits) != 1:
            raise LayoutChanged(f"expected one '{name_has}' workbook in the archive, found {len(hits)}")
        return hits[0]

    if archive[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            return z.read(pick(z.namelist()))
    with tempfile.NamedTemporaryFile(suffix=".rar") as f:      # .rar needs bsdtar (libarchive-tools)
        f.write(archive)
        f.flush()
        names = subprocess.run(["bsdtar", "-tf", f.name], capture_output=True, check=True, text=True).stdout.splitlines()
        member = pick(names)
        pattern = re.sub(r"([*?\[\]\\])", r"\\\1", member)     # bsdtar reads member names as patterns
        return subprocess.run(["bsdtar", "-xOf", f.name, pattern], capture_output=True, check=True).stdout


def find_table(wb, number: int, scope: str) -> list[tuple]:
    title = re.compile(rf"table\s*[-_]?\s*{number}(?!\d)", re.I)
    for ws in wb.worksheets:
        head = []
        for row in ws.iter_rows(max_row=8, values_only=True):
            head += [str(c) for c in row if c not in (None, "")]
        text = re.sub(r"\s+", " ", " ".join(head))
        # the unit must be there too: the workbook's list of tables repeats every title
        if title.search(text) and scope.lower() in text.lower() and UNIT_RE.search(text):
            return list(ws.iter_rows(values_only=True))
    raise LayoutChanged(f"Table-{number} ({scope}) not found in the workbook")


def _clean(label: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")


def read_table(rows: list[tuple]) -> tuple[list[date], dict[tuple, list]]:
    """-> ([this quarter end, previous quarter end], {label path: [amount now, amount before]})."""
    head = " ".join(str(c) for r in rows[:8] for c in r if c)
    if not UNIT_RE.search(head):
        raise LayoutChanged("table is no longer stated in lakh taka")
    dates, cols = None, None
    for r in rows[:12]:
        found = [date(int(y), int(m), int(d)) for c in r if isinstance(c, str) for d, m, y in DATE_RE.findall(c)]
        if dates is None and len(found) >= 2:
            dates = found[:2]
        amounts = [i for i, c in enumerate(r) if isinstance(c, str) and c.strip() == "Amount"]
        if cols is None and len(amounts) >= 2:
            cols = amounts[:2]
    if not dates or not cols or dates[0] <= dates[1]:
        raise LayoutChanged("quarter dates or the two 'Amount' columns not found")

    out: dict[tuple, list] = {}
    stack: list[tuple[int, str]] = []
    for r in rows:
        if not r or not isinstance(r[0], str) or len(r) <= cols[1]:
            continue
        label = re.sub(r"\s+", " ", r[0]).strip()
        values = [r[i] for i in cols]
        if not all(isinstance(v, (int, float)) or str(v).strip() == "---" for v in values):
            continue
        if label.lower().startswith("grand total"):
            rank, name = 0, "grand_total"
        else:
            rank = next((i for i, p in enumerate(RANKS) if p.match(label)), 1)
            name = _clean(RANKS[rank].sub("", label) if RANKS[rank].match(label) else label)
        stack = [s for s in stack if s[0] < rank] + [(rank, name)]
        out[tuple(n for _, n in stack)] = [float(v) if isinstance(v, (int, float)) else None for v in values]
    return dates, out


def select(table: dict[tuple, list], patterns: list[str]) -> list:
    hits = [v for path, v in table.items()
            if len(path) == len(patterns) and all(re.search(p, n) for p, n in zip(patterns, path))]
    if len(hits) != 1:
        raise LayoutChanged(f"row {' > '.join(patterns)}: expected once, found {len(hits)}")
    return hits[0]


def check_total(table: dict[tuple, list]) -> None:
    """The top-level rows must add up to the printed grand total, or a row has been misread."""
    total = table.get(("grand_total",))
    if not total or not total[0]:
        raise LayoutChanged("grand total row not found")
    parts = sum(v[0] or 0 for p, v in table.items() if len(p) == 1 and p != ("grand_total",))
    if abs(parts - total[0]) > total[0] * 0.005:
        raise LayoutChanged(f"rows add to {parts:.0f}, printed grand total is {total[0]:.0f}")


def parse_workbook(content: bytes, spec: dict) -> list[tuple[str, str, date, float]]:
    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    out = []
    for t in spec["tables"]:
        dates, table = read_table(find_table(wb, t["number"], spec["scope"]))
        check_total(table)
        for key, (label, patterns) in t["rows"].items():
            for d, v in zip(dates, select(table, patterns)):
                if v is not None:
                    out.append((f"{t['prefix']}_{key}", f"{spec['label']}, {t['what']}: {label}", d, v))
    return out


def run_kind(ctx: Context, kind: str) -> ParseResult:
    spec = sector_config()[kind]
    page = ctx.http.get(ctx.source["url"])
    links = release_links(page.content, ctx.source["url"])
    if not links:
        raise LayoutChanged("no quarterly archive links on the publication page")
    res = ParseResult()
    if not ctx.backfill and links[0] == ctx.state.get("last_url"):
        res.unchanged = True
        return res
    seen: set[tuple] = set()
    for url in links[:BACKFILL_RELEASES if ctx.backfill else 1]:
        book = workbook_bytes(ctx.http.get(url).content, spec["workbook_name_has"])
        for ind, name, d, v in parse_workbook(book, spec):
            if (ind, d) in seen:          # a newer release already gave this quarter
                continue
            seen.add((ind, d))
            res.observations.append(ctx.obs(ind, d, v, "lakh_bdt", source_url=url, indicator_name=name,
                                            category=ctx.source["source_id"], frequency="quarterly"))
    res.state_updates = {"last_url": links[0]}
    return res
