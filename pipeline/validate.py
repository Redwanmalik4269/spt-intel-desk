"""Validation and unit normalisation (rules in config/validation.yaml).

Input: raw observations from a parser. Output: rows in the master schema, each with status
VERIFIED, FLAGGED or MANUAL and notes explaining any rule that fired. Hard errors (unparseable
date or value, unknown unit pair) reject the row; they are counted and reported, never stored.
"""
from __future__ import annotations

import bisect
import math
from datetime import date, datetime, timedelta

from . import config


class RowError(Exception):
    pass


def _conversion(orig_unit: str, target_unit: str) -> float:
    if orig_unit == target_unit:
        return 1.0
    for c in config.validation().get("unit_conversions", []):
        if c["from"] == orig_unit and c["to"] == target_unit:
            return float(c["factor"])
    raise RowError(f"no unit conversion from {orig_unit} to {target_unit}")


def _to_float(v) -> float:
    if isinstance(v, (int, float)):
        f = float(v)
    else:
        s = str(v).replace(",", "").replace("%", "").strip()
        if s.startswith("(") and s.endswith(")"):
            s = s[1:-1]
        f = float(s)
    if math.isnan(f) or math.isinf(f):
        raise ValueError("not a finite number")
    return f


def build_rows(raw_obs: list[dict], source: dict, retrieved_at: datetime,
               previous_current: dict[tuple, dict] | None = None) -> tuple[list[dict], list[str]]:
    """Return (rows, errors). previous_current: latest stored rows for jump checks."""
    rules = config.validation()
    cat = config.indicators()
    unit_bounds = rules.get("unit_bounds", {})
    ind_rules = rules.get("indicator_rules", {})
    min_period = date.fromisoformat(rules.get("min_period_date", "1970-01-01"))
    max_future = retrieved_at.date() + timedelta(days=int(rules.get("max_future_days", 3)))
    vintage = retrieved_at.strftime("%Y-%m-%dT%H:%MZ")

    # index of earlier values per (indicator, source) for jump checks, updated as we go
    hist: dict[tuple, list] = {}
    for (i, p, s_id), r in (previous_current or {}).items():
        try:
            bisect.insort(hist.setdefault((i, s_id), []), (p, float(r["value"])))
        except (TypeError, ValueError):
            pass

    raw_obs = sorted(raw_obs, key=lambda o: (str(o.get("indicator_id")), str(o.get("period_date"))))
    rows, errors, seen = [], [], set()
    for o in raw_obs:
        try:
            ind_id = o["indicator_id"]
            meta = cat.get(ind_id)
            pd_ = o["period_date"]
            if isinstance(pd_, str):
                pd_ = date.fromisoformat(pd_)
            if not isinstance(pd_, date):
                raise RowError(f"bad period_date {o.get('period_date')!r}")
            if pd_ < min_period or pd_ > max_future:
                raise RowError(f"period {pd_} outside allowed range")
            orig_val = _to_float(o["value"])
            orig_unit = o.get("original_unit") or (meta or {}).get("unit", "as_published")
            if meta:
                unit = meta["unit"]
                value = orig_val * _conversion(orig_unit, unit)
                name, category, freq = meta["name"], meta["category"], meta["frequency"]
            else:
                # Raw harvested series (e.g. met_*): stored as published.
                unit, value = orig_unit, orig_val
                name = o.get("indicator_name", ind_id)
                category = o.get("category", "raw")
                freq = o.get("frequency", "unknown")
            key = (ind_id, pd_.isoformat(), source["source_id"])
            if key in seen:
                errors.append(f"duplicate in same run dropped: {key}")
                continue
            seen.add(key)

            notes = [o["notes"]] if o.get("notes") else []
            status = "MANUAL" if o.get("manual") else "PROVISIONAL" if o.get("provisional") else "VERIFIED"
            if o.get("flag"):
                status = "FLAGGED"
                notes.append(str(o["flag"]))
            # plausibility bounds
            b = dict(unit_bounds.get(unit, {})) if meta else {}      # raw/library series: no generic bounds
            b.update({k: v for k, v in ind_rules.get(ind_id, {}).items() if k in ("min", "max")})
            if ("min" in b and value < b["min"]) or ("max" in b and value > b["max"]):
                status = "FLAGGED"
                notes.append(f"outside plausible range [{b.get('min')}, {b.get('max')}]")
            # jump vs previous stored period
            r = ind_rules.get(ind_id, {})
            if "max_jump_abs" in r or "max_jump_pct" in r:
                prev = _previous_value(hist, ind_id, pd_.isoformat(), source["source_id"])
                if prev is not None:
                    jump = value - prev
                    if "max_jump_abs" in r and abs(jump) > r["max_jump_abs"]:
                        status = "FLAGGED"
                        notes.append(f"jump {jump:+.3f} vs previous period exceeds {r['max_jump_abs']}")
                    if "max_jump_pct" in r and prev and abs(jump / prev) * 100 > r["max_jump_pct"]:
                        status = "FLAGGED"
                        notes.append(f"jump {jump / prev * 100:+.1f}% vs previous period exceeds {r['max_jump_pct']}%")

            bisect.insort(hist.setdefault((ind_id, source["source_id"]), []), (pd_.isoformat(), value))
            rows.append({
                "indicator_id": ind_id,
                "indicator_name": name,
                "category": category,
                "frequency": freq,
                "period_date": pd_.isoformat(),
                "value": _fmt(value),
                "unit": unit,
                "original_value": _fmt(orig_val),
                "original_unit": orig_unit,
                "source_id": source["source_id"],
                "source_url": o.get("source_url") or source.get("url"),
                "release_date": o.get("release_date") or "",
                "retrieved_at": retrieved_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "vintage": vintage,
                "status": status,
                "notes": "; ".join(n for n in notes if n),
            })
        except (RowError, KeyError, ValueError, TypeError) as e:
            errors.append(f"rejected {o.get('indicator_id')} {o.get('period_date')}: {e}")
    return rows, errors


def _previous_value(hist: dict[tuple, list], ind_id: str, period: str, source_id: str) -> float | None:
    lst = hist.get((ind_id, source_id), [])
    i = bisect.bisect_left(lst, (period, float("-inf")))
    return lst[i - 1][1] if i > 0 else None


def _fmt(x: float) -> str:
    s = f"{x:.6f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def find_gaps(periods: list[str], frequency: str) -> list[str]:
    """Missing month-ends between first and last period of a monthly series."""
    if frequency != "monthly" or not config.validation().get("gap_detection", {}).get("monthly", True):
        return []
    ds = sorted({p[:7] for p in periods})
    if len(ds) < 2:
        return []
    y, m = map(int, ds[0].split("-"))
    end = ds[-1]
    have, missing = set(ds), []
    while f"{y:04d}-{m:02d}" <= end:
        k = f"{y:04d}-{m:02d}"
        if k not in have:
            missing.append(k)
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return missing
