"""Build site/data/global.json: latest global prices in USD and BDT (layout in config/global.yaml).

BDT rule (simple and shown on the page):
  latest BDT value   = latest USD price x newest Bangladesh Bank inter-bank USD/BDT rate
  BDT 12-month change = (price x that month's average rate) / (same, a year earlier) - 1
The monthly average rate is BB's published average; for months not published yet, the mean of the
daily rates collected. If neither exists, the BDT change is left blank rather than estimated.
Changes are against the last observation on or before one month / one year earlier. Percent
series change in percentage points; everything else in percent.
"""
from __future__ import annotations

from datetime import date, timedelta

import yaml

from . import config


def _on_or_before(points: list, target: date, slack: int):
    for p in reversed(points):
        d = date.fromisoformat(p[0])
        if d <= target:
            return p if (target - d).days <= slack else None
    return None


def _earlier(d: date, months: int, monthly: bool) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    first_next = date(y + (m == 11), (m + 1) % 12 + 1, 1)
    last = first_next - timedelta(days=1)
    return last if monthly else date(y, m + 1, min(d.day, last.day))


def _change(new: float, old: float | None, unit: str):
    if old is None:
        return None
    if unit == "percent":
        return round(new - old, 4)
    return round((new / old - 1) * 100, 2) if old else None


def monthly_rates(series: dict, cfg: dict) -> dict[str, float]:
    daily: dict[str, list[float]] = {}
    for p in series.get(cfg["fx_indicator"], {}).get("points", []):
        daily.setdefault(p[0][:7], []).append(p[1])
    out = {m: sum(v) / len(v) for m, v in daily.items()}
    for p in series.get(cfg["fx_monthly_indicator"], {}).get("points", []):
        out[p[0][:7]] = p[1]
    return out


def build(series: dict, latest: list[dict], today: date) -> dict:
    with open(config.CONFIG / "global.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    by_id = {x["indicator_id"]: x for x in latest}
    fx = by_id.get(cfg["fx_indicator"]) or {}
    rates = monthly_rates(series, cfg)
    groups = []
    for g in cfg["groups"]:
        rows = []
        for ind in g["indicators"]:
            item, s = by_id.get(ind), series.get(ind)
            if not item or not s or item.get("status") == "NO_DATA":
                rows.append({"indicator_id": ind, "name": (item or {}).get("name", ind), "status": "NO_DATA"})
                continue
            monthly = item["frequency"] == "monthly"
            pts = [p for p in s["points"] if p[0] <= item["period_date"]]
            d, v = date.fromisoformat(item["period_date"]), item["value"]
            m1 = _on_or_before(pts, _earlier(d, 1, monthly), 10)
            y1 = _on_or_before(pts, _earlier(d, 12, monthly), 10)
            row = {k: item[k] for k in ("indicator_id", "name", "unit", "decimals", "frequency", "period_date",
                                        "value", "status", "source_url", "retrieved_at")}
            row.update(change_1m=_change(v, m1 and m1[1], item["unit"]),
                       change_12m=_change(v, y1 and y1[1], item["unit"]),
                       spark=[p[1] for p in (pts[-24:] if monthly else pts[-260::5])])
            if item["unit"].startswith("usd_per") and fx.get("value"):
                row["bdt_value"] = round(v * fx["value"], 2)
                now_r, then_r = rates.get(d.isoformat()[:7]), rates.get(y1[0][:7]) if y1 else None
                row["bdt_change_12m"] = _change(v * now_r, y1[1] * then_r, "") if now_r and then_r else None
            if ind == "us_cpi_index":       # headline as inflation, from the newest month that has a year-earlier index
                row["inflation_yoy"], row["inflation_period"] = None, None
                by_month = {p[0][:7]: p[1] for p in pts}
                for p in reversed(pts):
                    base = by_month.get(f"{int(p[0][:4]) - 1}{p[0][4:7]}")
                    if base:
                        row["inflation_yoy"], row["inflation_period"] = _change(p[1], base, ""), p[0]
                        break
            rows.append(row)
        groups.append({"title": g["title"], "rows": rows})

    pump = []
    for ind in cfg["bd_fuel"]:
        item = by_id.get(ind)
        if item and item.get("status") != "NO_DATA":
            row = {k: item[k] for k in ("indicator_id", "name", "value", "period_date", "status", "source_url")}
            row["check_for_new_notice"] = (today - date.fromisoformat(item["period_date"])).days > cfg["bd_fuel_check_after_days"]
            pump.append(row)
    return {"fx": {k: fx.get(k) for k in ("value", "period_date", "status", "source_url")} if fx.get("value") else None,
            "groups": groups, "bd_fuel": pump}
