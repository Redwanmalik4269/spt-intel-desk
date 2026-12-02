"""Bangladesh Bank home page key-rate boxes.

Checked 2026-12-03 (rendered text):
  Policy Rate (Repo Rate) 9.50% | SLF Rate 11.00% | SDF Rate 7.50% | Bank Rate 4.00% (last update: 15.02.2026)
  Call Money Rate ... Weighted Average Interest Rate 9.28 (02 December, 2026) | DOMMR (O/N) 9.24 | BOFR (O/N) 9.28
  FX Market Spot Exchange Rate (Reference Rate in USDBDT) 02 December, 2026 ... 125.1582

The "last update" label next to the policy rates is NOT used as the effective date: on
2026-12-03 it read 15.02.2026 although the MEI reports the repo cut to 9.50% in August 2026.
Policy rates are therefore stored as daily snapshots ("rate in force on the retrieval date").
"""
from __future__ import annotations

import re

from pipeline.periods import parse_date_any
from .base import Context, LayoutChanged, ParseResult, html_text

LONG_DATE = r"\d{1,2}(?:st|nd|rd|th)?\s+[A-Z][a-z]+,?\s+\d{4}"
NUMDATE = r"\d{1,2}[./]\d{1,2}[./]\d{4}"

PATTERNS = {
    "policy_rate_repo": r"Policy\s+Rate\s*\(\s*Repo\s+Rate\s*\)\s*:?\s*([\d.]+)\s*%",
    "policy_rate_slf": r"\bSLF\s+Rate\s*:?\s*([\d.]+)\s*%",
    "policy_rate_sdf": r"\bSDF\s+Rate\s*:?\s*([\d.]+)\s*%",
    "bank_rate": r"\bBank\s+Rate\s*:?\s*([\d.]+)\s*%",
}


def _near_date(text: str, pos: int, window: int = 350, pattern: str = LONG_DATE):
    lo, hi = max(0, pos - window), min(len(text), pos + window)
    best = None
    for m in re.finditer(pattern, text[lo:hi]):
        d = parse_date_any(m.group(0))
        if d is None:
            continue
        dist = abs((lo + m.start()) - pos)
        if best is None or dist < best[0]:
            best = (dist, d)
    return best[1] if best else None


def run(ctx: Context) -> ParseResult:
    url = ctx.source["url"]
    resp = ctx.http.get(url)
    text = html_text(resp.content)
    res = ParseResult(raw={"home.html": resp.content})
    today = ctx.today_dhaka

    # Policy corridor: snapshot on the retrieval date.
    label = None
    for ind, pat in PATTERNS.items():
        m = re.search(pat, text, flags=re.I)
        if not m:
            res.warnings.append(f"{ind}: label not found on home page")
            continue
        if label is None:
            lm = re.search(r"last\s+update\s*:?\s*(" + NUMDATE + ")", text[max(0, m.start() - 400): m.end() + 400], flags=re.I)
            label = lm.group(1) if lm else None
        res.observations.append(ctx.obs(
            ind, today, m.group(1), "percent", source_url=url,
            notes="rate in force on retrieval date" + (f"; page label 'last update {label}'" if label else ""),
        ))

    # Call money WAR, DOMMR, BOFR (dated boxes).
    m = re.search(r"Call\s+Money\s+Rate.{0,200}?Weighted\s+Average\s+Interest\s+Rate\s*:?\s*([\d.]+)", text, flags=re.I)
    if m:
        d = _near_date(text, m.start())
        if d:
            res.observations.append(ctx.obs("call_money_war_daily", d, m.group(1), "percent", source_url=url, release_date=d))
        else:
            res.warnings.append("call_money_war_daily: date label not found")
    else:
        res.warnings.append("call_money_war_daily: label not found")

    for ind, pat in (("dommr_on", r"DOMMR\s*\(\s*O/N\s*\)\s*:?\s*([\d.]+)"), ("bofr_on", r"BOFR\s*\(\s*O/N\s*\)\s*:?\s*([\d.]+)")):
        m = re.search(pat, text, flags=re.I)
        if not m:
            res.warnings.append(f"{ind}: label not found")
            continue
        d = _near_date(text, m.start())
        if d:
            res.observations.append(ctx.obs(ind, d, m.group(1), "percent", source_url=url, release_date=d))

    m = re.search(r"Reference\s+Rate\s+in\s+USDBDT\)?(.{0,250})", text, flags=re.I)
    if m:
        v = re.search(r"\b(1\d{2}\.\d{2,4})\b", m.group(1))
        d = parse_date_any(m.group(1)) or _near_date(text, m.start())
        if v and d:
            res.observations.append(ctx.obs("fx_usd_bdt_reference", d, v.group(1), "bdt_per_usd", source_url=url, release_date=d,
                                            notes="FX market spot reference rate as shown on BB home page"))
        else:
            res.warnings.append("fx_usd_bdt_reference: value or date not found near label")

    if len(res.observations) < 3:
        raise LayoutChanged(f"only {len(res.observations)} key rates found on the home page; layout probably changed. "
                            f"Warnings: {res.warnings}")
    return res
