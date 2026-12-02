"""Bangladesh Bank - "Major Economic Indicators: Monthly Update" (PDF).

URL pattern (checked 2026-12-03): https://www.bb.org.bd/pub/monthly/selectedecooind/{yyyy}_{month}.pdf
e.g. 2026_october.pdf (Volume 10/2026). Sections used:
  1    Money and Credit Developments      Broad money, Private sector (level, crore; y-o-y % in brackets)
  4.1  Monthly Weighted Average Yields     14 numbers per month row (column map in config/parsers/bb_mei.yaml)
  7.1  Consumer Price Index (FY22=100)     12 numbers per month row
  7.2  Wage Rate Index (FY22=100)          layout not seen yet - 2 or 4 numbers per month row assumed
  14.1 Inward Workers' Remittance          "July 2478 2859" under "FY26R FY27P"

Text extraction loses table borders, so every table is located by its title and every row
is checked (corridor check for yields, bounds for CPI) before it is accepted.
"""
from __future__ import annotations

import re
from datetime import date
from io import BytesIO

import pdfplumber

from pipeline import config
from pipeline.http import FetchError
from pipeline.periods import MONTH_RE, fy_month_year, fy_start_from_label, month_end, month_num
from .base import Context, LayoutChanged, ParseResult, assign_years_backwards, numbers_in, sha

MONTH_NAMES = ["january", "february", "march", "april", "may", "june", "july", "august",
               "september", "october", "november", "december"]
MONTH_ROW = re.compile(r"^\s*" + MONTH_RE + r"\b[\s,*]*(.*)$", re.I)


def edition_url(y: int, m: int) -> str:
    return f"https://www.bb.org.bd/pub/monthly/selectedecooind/{y}_{MONTH_NAMES[m - 1]}.pdf"


def _prev(y: int, m: int) -> tuple[int, int]:
    return (y, m - 1) if m > 1 else (y - 1, 12)


# ---------------- text helpers ----------------

def _regions(text: str, start: str, end: str) -> list[str]:
    """All text blocks from each `start` match to the next `end` match, last match first."""
    out = []
    for m in reversed(list(re.finditer(start, text, flags=re.I))):
        rest = text[m.end():]
        e = re.search(end, rest, flags=re.I)
        out.append(rest[: e.start()] if e else rest[:6000])
    return out


def _month_rows(block: str, n_numbers: set[int]) -> list[tuple[int, list[float]]]:
    rows = []
    for line in block.splitlines():
        m = MONTH_ROW.match(line)
        if not m:
            continue
        nums = numbers_in(m.group(2))
        if len(nums) not in n_numbers and nums and float(nums[0]).is_integer() and 1990 <= nums[0] <= 2040 \
                and len(nums) - 1 in n_numbers:
            nums = nums[1:]                       # "October 2026 8.83 ..." - drop the year
        if len(nums) in n_numbers:
            rows.append((month_num(m.group(1)), nums))
    return rows


def _dated(rows, last_possible: date):
    """Attach years to month rows. Tables may list months oldest-first or newest-first."""
    ms = [r[0] for r in rows]
    asc = sum((b - a) % 12 == 1 for a, b in zip(ms, ms[1:]))
    desc = sum((a - b) % 12 == 1 for a, b in zip(ms, ms[1:]))
    if desc > asc:
        ym = list(reversed(assign_years_backwards(list(reversed(ms)), last_possible)))
    else:
        ym = assign_years_backwards(ms, last_possible)
    return [(month_end(y, m), nums) for (y, m), (_, nums) in zip(ym, rows)]


# ---------------- section parsers ----------------

def parse_cpi(text: str, pub_end: date, cfg: dict) -> list[tuple[str, date, float]]:
    cols = cfg["cpi_columns"]
    store = set(cfg["cpi_store"])
    lo, hi = cfg.get("checks", {}).get("cpi_rate_bounds", [-5, 30])
    for block in _regions(text, r"Consumer\s+Price\s+Index\s*\(\s*FY\s*22", r"Wage\s+Rate\s+Index"):
        rows = _month_rows(block, {len(cols)})
        if not rows:
            continue
        out = []
        for d, nums in _dated(rows, pub_end):
            vals = dict(zip(cols, nums))
            if not (lo <= vals["cpi_general_p2p"] <= hi and lo <= vals["cpi_general_12ma"] <= hi):
                continue
            out += [(k, d, v) for k, v in vals.items() if k in store]
        if out:
            return out
    return []


def parse_wri(text: str, pub_end: date, cfg: dict) -> list[tuple[str, date, float]]:
    for block in _regions(text, r"Wage\s+Rate\s+Index\s*\(\s*FY\s*22", r"Industrial\s+Production|Food\s+Situation"):
        rows = _month_rows(block, {2, 4})
        if not rows:
            continue
        out = []
        for d, nums in _dated(rows, pub_end):
            cols = cfg["wri_columns_2"] if len(nums) == 2 else cfg["wri_columns_4"]
            vals = dict(zip(cols, nums))
            if 50 <= vals.get("wri_index", 0) <= 500 and -5 <= vals.get("wri_growth_p2p", 99) <= 30:
                out += [("wri_index", d, vals["wri_index"]), ("wri_growth_p2p", d, vals["wri_growth_p2p"])]
        if out:
            return out
    return []


def parse_yields(text: str, pub_end: date, cfg: dict) -> list[tuple[str, date, float]]:
    cols = cfg["yield_columns"]
    for block in _regions(text, r"Weighted\s+Average\s+Yields", r"Interest\s+Rate\s+Spread"):
        rows = _month_rows(block, {len(cols)})
        out = []
        for d, nums in _dated(rows, pub_end):
            vals = dict(zip(cols, nums))
            repo, slf, sdf = vals.get("_repo"), vals.get("_slf"), vals.get("_sdf")
            if cfg.get("checks", {}).get("yield_corridor", True):
                if None in (repo, slf, sdf) or not (0 <= sdf <= repo <= slf <= 25):
                    continue
            out += [(k, d, v) for k, v in vals.items() if not k.startswith("_") and not k.startswith("frtb")]
        if out:
            return out
    return []


def parse_money(text: str) -> list[tuple[str, date, float, str]]:
    """Broad money and private-sector credit: 4 dated level columns, y-o-y % on the next line."""
    lines = text.splitlines()
    out = []
    targets = [(r"Broad\s+money", "broad_money"), (r"Private\s+Sector", "private_credit")]
    last_dates: list[date] = []
    for i, line in enumerate(lines):
        for pat, key in targets:
            if not re.search(pat, line, flags=re.I):
                continue
            nums = numbers_in(re.split(pat, line, flags=re.I)[-1])
            nums = [n for n in nums if abs(n) >= 1000]          # levels are in crore (6-7 digits)
            if len(nums) < 4 or i + 1 >= len(lines):
                continue
            growth = re.findall(r"\(([+\-]?\d+\.?\d*)\)", lines[i + 1])
            # dated column headers (may wrap over several lines): month-year tokens above this line
            hdr = " ".join(lines[max(0, i - 12): i])
            dates = [month_end(int(y), month_num(mn)) for mn, y in
                     re.findall(MONTH_RE + r"[,\s]*(?:R|P)?\s*(\d{4})", hdr, flags=re.I)]
            if len(dates) >= 4:
                last_dates = dates[-4:]
            if len(last_dates) < 4:
                continue
            for j in range(4):
                out.append((f"{key}_level", last_dates[j], nums[j], "crore_bdt"))
                if j < len(growth):
                    out.append((f"{key}_yoy", last_dates[j], float(growth[j]), "percent"))
    # keep first occurrence of each (indicator, date) - the table, not later mentions
    seen, uniq = set(), []
    for o in out:
        if (o[0], o[1]) not in seen:
            seen.add((o[0], o[1]))
            uniq.append(o)
    return uniq


def parse_remittance(text: str) -> list[tuple[str, date, float]]:
    for block in _regions(text, r"Inward\s+Workers'?\s*\.?\s*Remittance", r"Top\s+Ten|Foreign\s+Exchange\s+Reserves"):
        fys = [fy_start_from_label(f"FY{x}") for x in re.findall(r"FY\s*(\d{2})\s*[RP]?\b", block)]
        rows = _month_rows(block, {2})
        if len(fys) < 2 or not rows:
            continue
        prev_fy, cur_fy = fys[-2], fys[-1]
        if cur_fy != prev_fy + 1:
            continue
        out = []
        for m, (a, b) in rows:
            out.append(("remittance_monthly", month_end(fy_month_year(prev_fy, m), m), a))
            out.append(("remittance_monthly", month_end(fy_month_year(cur_fy, m), m), b))
        return out
    return []


def parse_edition(content: bytes, y: int, m: int, cfg: dict) -> tuple[list[tuple], list[str]]:
    with pdfplumber.open(BytesIO(content)) as pdf:
        text = "\n".join((p.extract_text() or "") for p in pdf.pages)
    if "Major Economic Indicators" not in text:
        raise LayoutChanged("file does not look like a 'Major Economic Indicators' edition")
    pub_end = month_end(y, m)
    found: list[tuple] = []
    notes = []
    for name, fn in (("cpi", lambda: parse_cpi(text, pub_end, cfg)),
                     ("wri", lambda: parse_wri(text, pub_end, cfg)),
                     ("yields", lambda: parse_yields(text, pub_end, cfg)),
                     ("remittance", lambda: parse_remittance(text))):
        got = fn()
        if not got:
            notes.append(f"{name}: section not recognised")
        found += [(i, d, v, None) for i, d, v in got]
    money = parse_money(text)
    if not money:
        notes.append("money and credit: section not recognised")
    found += money
    return found, notes


def _newest_edition_wins(obs: list[dict]) -> list[dict]:
    """Several editions report the same month; editions are processed oldest first, so the
    last value seen is the newest. Earlier differing values are kept in the notes."""
    out: dict[tuple, dict] = {}
    for o in obs:
        k = (o["indicator_id"], o["period_date"])
        prev = out.get(k)
        if prev is not None and abs(float(prev["value"]) - float(o["value"])) > 1e-9:
            o = dict(o)
            o["notes"] = f"{o['notes']}; earlier edition showed {prev['value']} ({prev['notes']})"
        out[k] = o
    return list(out.values())


# ---------------- entry point ----------------

def run(ctx: Context) -> ParseResult:
    cfg = config.parser_config("bb_mei")
    res = ParseResult()
    done = dict(ctx.state.get("mei_editions", {}))      # "2026-10" -> content hash
    today = ctx.today_dhaka
    y, m = today.year, today.month

    if ctx.backfill:
        sy, sm = map(int, ctx.settings.get("backfill", {}).get("mei_start", "2023-07").split("-"))
        targets = []
        cy, cm = y, m
        while (cy, cm) >= (sy, sm):
            targets.append((cy, cm))
            cy, cm = _prev(cy, cm)
        targets.reverse()
    else:
        targets = [_prev(*_prev(y, m)), _prev(y, m), (y, m)]

    found_any = False
    for ty, tm in targets:
        url = edition_url(ty, tm)
        key = f"{ty}-{tm:02d}"
        try:
            resp = ctx.http.get(url)
        except FetchError as e:
            if "404" in str(e):
                continue                                # edition not published yet / not under this name
            res.warnings.append(f"{key}: {e}")
            continue
        if not resp.content[:5] == b"%PDF-":
            continue                                    # an HTML error page, not an edition
        found_any = True
        h = sha(resp.content)
        if done.get(key) == h and not ctx.backfill:
            continue
        try:
            items, notes = parse_edition(resp.content, ty, tm, cfg)
        except Exception as e:                          # one bad edition must not stop the others
            res.warnings.append(f"{key}: {type(e).__name__}: {e}")
            res.needs_review = True
            continue
        res.raw[f"mei_{key}.pdf"] = resp.content
        for ind, d, v, unit in items:
            res.observations.append(ctx.obs(ind, d, v, unit, source_url=url,
                                            notes=f"MEI {MONTH_NAMES[tm - 1].title()} {ty} edition"))
        if notes:
            res.warnings += [f"{key}: {n}" for n in notes]
            res.needs_review = True
        done[key] = h
    res.observations = _newest_edition_wins(res.observations)
    res.state_updates["mei_editions"] = done
    if not found_any:
        raise LayoutChanged(f"no MEI edition found for {targets[0]}..{targets[-1]} under {edition_url(y, m)}")
    return res
