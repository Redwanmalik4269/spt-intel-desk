"""Build site/data/sectors.json: market size and growth by sector, exports and imports.

Layout in config/sectors.yaml. Growth is only shown against the same quarter end (or the same
fiscal-year-to-date month) one period earlier; if that figure is missing the cell stays blank.
NBFCs' share of a sector is worked out only for a quarter that both publications cover.
The world price change beside an import is the average Pink Sheet price over the same
July-to-date months, against a year earlier. It is context, not an explanation of the change.
"""
from __future__ import annotations

from datetime import date

import yaml

from . import config
from .periods import month_end

CRORE_PER_LAKH = 0.01


def _months_back(d: date, months: int) -> str:
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    return month_end(y, m + 1).isoformat()


def _pct(new: float | None, old: float | None):
    if new is None or not old:
        return None
    return round((new / old - 1) * 100, 2)


def _points(series: dict, ind: str) -> dict[str, list]:
    return {p[0]: p for p in series.get(ind, {}).get("points", [])}


def _value(series: dict, ind: str, period: str) -> float | None:
    p = _points(series, ind).get(period)
    return p[1] if p else None


def _cell(series: dict, ind: str, period: str | None, total: str) -> dict | None:
    if not period or (p := _points(series, ind).get(period)) is None:
        return None
    d, v = date.fromisoformat(period), p[1]
    whole = _value(series, total, period)
    return {"crore": round(v * CRORE_PER_LAKH, 2), "status": p[2],
            "share": round(v / whole * 100, 2) if whole else None,
            "qoq": _pct(v, _value(series, ind, _months_back(d, 3))),
            "yoy": _pct(v, _value(series, ind, _months_back(d, 12)))}


def _latest(series: dict, ind: str) -> str | None:
    pts = series.get(ind, {}).get("points", [])
    return pts[-1][0] if pts else None


def _lending(series: dict, cfg: dict, keys: list[str], periods: dict, common: str | None) -> list[dict]:
    rows = []
    for k in keys:
        spec = cfg["bank"]["tables"][0]["rows"].get(k) or cfg["nbfi"]["tables"][0]["rows"].get(k)
        row = {"key": k, "name": spec[0]}
        for kind, prefix in (("bank", "sbs"), ("nbfi", "nbfi")):
            row[kind] = _cell(series, f"{prefix}_loan_{k}", periods[kind], f"{prefix}_loan_total")
        b = _value(series, f"sbs_loan_{k}", common) if common else None
        n = _value(series, f"nbfi_loan_{k}", common) if common else None
        row["nbfi_share_of_both"] = round(n / (n + b) * 100, 2) if n is not None and b is not None and n + b else None
        rows.append(row)
    return rows


def _trade(series: dict, spec: dict, with_price: bool) -> dict | None:
    end = _latest(series, spec["total"])
    if not end:
        return None
    d = date.fromisoformat(end)
    before = _months_back(d, 12)
    total = _value(series, spec["total"], end)
    months = (d.month - 7) % 12 + 1                       # July to the period end
    rows = []
    for row in spec["rows"]:
        name, ind = row[0], row[1]
        v = _value(series, ind, end)
        out = {"name": name, "usd_mn": v, "share": round(v / total * 100, 2) if v is not None and total else None,
               "yoy": _pct(v, _value(series, ind, before))}
        if with_price:
            out["price_series"], out["price_change"] = None, None
            if row[2]:
                by_month = {p[0][:7]: p[1] for p in series.get(row[2], {}).get("points", [])}
                now = [by_month.get(_months_back(d, i)[:7]) for i in range(months)]
                then = [by_month.get(_months_back(d, i + 12)[:7]) for i in range(months)]
                if None not in now + then:
                    out["price_series"] = series[row[2]].get("name", row[2])
                    out["price_change"] = _pct(sum(now), sum(then))
        rows.append(out)
    pts = _points(series, spec["total"])
    return {"period": end, "compared_with": before if before in pts else None, "total_usd_mn": total,
            "total_yoy": _pct(total, _value(series, spec["total"], before)), "status": pts[end][2], "rows": rows}


def build(series: dict) -> dict:
    with open(config.CONFIG / "sectors.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    periods = {"bank": _latest(series, "sbs_loan_total"), "nbfi": _latest(series, "nbfi_loan_total")}
    shared = set(_points(series, "sbs_loan_total")) & set(_points(series, "nbfi_loan_total"))
    common = max(shared) if shared else None
    deposits = {}
    for kind, prefix in (("bank", "sbs"), ("nbfi", "nbfi")):
        end = _latest(series, f"{prefix}_dep_total")
        deposits[kind] = {"period": end, "rows": [
            {"name": spec[0], **cell} for k, spec in cfg[kind]["tables"][1]["rows"].items()
            if (cell := _cell(series, f"{prefix}_dep_{k}", end, f"{prefix}_dep_total"))]}
    sources = {}
    for kind, ind in (("bank", "sbs_loan_total"), ("nbfi", "nbfi_loan_total"), ("exports", cfg["exports"]["total"]),
                      ("imports", cfg["imports"]["total"])):
        meta = series.get(ind, {})
        sources[kind] = meta.get("source_url")
    return {"periods": periods, "common_period": common, "sources": sources,
            "lending": _lending(series, cfg, cfg["lending_groups"], periods, common),
            "detail_bank": _lending(series, cfg, cfg["detail_bank"], periods, None),
            "detail_nbfi": _lending(series, cfg, list(cfg["nbfi"]["tables"][0]["rows"])[9:], periods, None),
            "deposits": deposits,
            "exports": _trade(series, cfg["exports"], False), "imports": _trade(series, cfg["imports"], True)}
