"""Bangladesh Bank - weighted average deposit and lending rates by institution.

Two pages (one source each; `kind:` in sources.yaml):
  bank: econdata/w_avg_interest       "Interest Rate Spread (Overall)": W. Avg. Deposits | W. Avg. Advances | Spread
        (also "Excl. Credit Card" and "Excl. Consumer Finance" groups - not stored), ~62 banks + "All Banks"
  nbfi: econdata/w_avg_interest_nbfi  Name of NBFI | FI ID | W. Avg. Deposits | W. Avg. Lending | Spread,
        ~33 NBFIs + "ALL NBFIs"
A row such as "September, 2026" across all columns gives the month. Checked 2026-12-04 from a GitHub
runner: banks Sep 2026 (All Banks 6.09 / 11.80 / 5.71), NBFIs Oct 2026 (ALL NBFIs 9.76 / 13.57 / 3.81).

Series ids: inst_bank_<name>_{deposit,lending,spread}; inst_nbfi_<FI ID>_{...} (the FI ID survives
name changes). Industry rows also feed curated indicators (nbfi_*_wavg, *_wavg_banks).
"""
from __future__ import annotations

import re

from pipeline.periods import parse_month_year
from .base import Context, LayoutChanged, ParseResult, num, soup_tables

DROP = r"\b(plc|ltd|limited|bangladesh|company|co|the)\b\.?"


def name_key(name: str) -> str:
    s = re.sub(r"\(.*?\)", " ", name.lower())
    s = re.sub(DROP, " ", s)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")[:40]


def parse(content: bytes, kind: str) -> tuple[list[dict], str | None]:
    for rows in soup_tables(content):
        hdr = next((r for r in rows[:6] if any("Deposit" in c for c in r) and any("Spread" in c for c in r)), None)
        if hdr is None:
            continue
        c_dep = next(i for i, c in enumerate(hdr) if "Deposit" in c)
        c_len = next((i for i, c in enumerate(hdr) if i > c_dep and ("Advance" in c or "Lending" in c)), c_dep + 1)
        c_spr = next((i for i, c in enumerate(hdr) if i > c_len and "Spread" in c), c_len + 1)
        c_name = next((i for i, c in enumerate(hdr) if "Name" in c), 1)
        c_id = next((i for i, c in enumerate(hdr) if "FI ID" in c), None)
        period, out = None, []
        for r in rows:
            first = next((c for c in r if c), "")
            if r and all(c == first for c in r if c) and parse_month_year(first):
                period = parse_month_year(first)
                continue
            if period is None or len(r) <= c_spr:
                continue
            name = r[c_name].strip()
            dep, lend, spr = num(r[c_dep]), num(r[c_len]), num(r[c_spr])
            if not name or dep is None or lend is None:
                continue
            industry = bool(re.match(r"all\s+(banks|nbfis?)", name, re.I))
            if kind == "nbfi" and c_id is not None and r[c_id].strip().isdigit():
                key = r[c_id].strip()
            else:
                key = "all" if industry else name_key(name)
            base = f"inst_{kind}_{key}"
            for suffix, v, label in (("deposit", dep, "weighted average deposit rate"),
                                     ("lending", lend, "weighted average lending rate"),
                                     ("spread", spr, "spread")):
                if v is None:
                    continue
                out.append({"indicator_id": f"{base}_{suffix}", "period_date": period, "value": v,
                            "name": f"{name}: {label} (%)", "industry": industry, "suffix": suffix})
        if out:
            return out, period and period.isoformat()
    raise LayoutChanged("no table with Name / W. Avg. Deposits / Spread columns and a month row")


CURATED = {("bank", "deposit"): "deposit_rate_wavg_banks", ("bank", "lending"): "lending_rate_wavg_banks",
           ("bank", "spread"): "spread_banks", ("nbfi", "deposit"): "nbfi_deposit_rate_wavg",
           ("nbfi", "lending"): "nbfi_lending_rate_wavg", ("nbfi", "spread"): "nbfi_spread"}


def run(ctx: Context) -> ParseResult:
    kind = ctx.source["kind"]
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    res = ParseResult(raw={"page.html": resp.content})
    rows, _ = parse(resp.content, kind)
    for r in rows:
        res.observations.append(ctx.obs(r["indicator_id"], r["period_date"], r["value"], "percent",
                                        indicator_name=r["name"], category=f"institution_rates_{kind}",
                                        frequency="monthly"))
        if r["industry"]:
            res.observations.append(ctx.obs(CURATED[(kind, r["suffix"])], r["period_date"], r["value"], "percent",
                                            notes="industry row of the institution table"))
    return res
