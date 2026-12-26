"""Build site/data/peer.json: capital adequacy peer analysis of listed banks and NBFIs.

Reads the CSVs that `python scripts/fsa/peer/run.py` writes to data/fsa/peer/ and the thresholds in
config/peer_capital.yaml. Nothing is fetched and nothing is estimated here: every figure comes from the
hand-checked inputs, which carry the report file and PDF page they were read from.
"""
from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
PEER = ROOT / "data" / "fsa" / "peer"
CONFIG = ROOT / "config" / "peer_capital.yaml"
YEARS = [2021, 2022, 2023, 2024, 2025, 2026]
WORKBOOK = "data/peer/Capital_Adequacy_Peer_Analysis_FY2025.xlsx"


def _v(x, nd=2):
    """JSON-safe number: NaN becomes None, floats are rounded."""
    if x is None:
        return None
    if isinstance(x, (bool,)):
        return x
    try:
        f = float(x)
    except (TypeError, ValueError):
        return x if isinstance(x, str) and x.strip() else None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, nd)


def _s(x):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return ""
    return str(x).strip()


def requirements(cfg: dict) -> dict:
    b, n = cfg["bank"], cfg["nbfi"]
    return {
        "bank": {"required_pct": b["required_crar_pct"], "minimum_pct": b["min_crar_pct"], "cet1_pct": b["required_cet1_pct"],
                 "tier1_pct": b["min_tier1_pct"], "leverage_pct": b["min_leverage_pct"], "lcr_pct": b["min_lcr_pct"],
                 "nsfr_pct": b["min_nsfr_pct"]},
        "nbfi": {"required_pct": n["min_car_pct"], "minimum_pct": n["min_car_pct"], "tier1_pct": n["min_tier1_pct"],
                 "floor_bdt_mn": n["min_capital_floor_bdt_mn"]},
    }


def flags(r: dict, bank: bool, req: dict) -> list[str]:
    """Plain-language warnings, the same rules as the Red flags column in the Excel workbook."""
    q = req["bank"] if bank else req["nbfi"]
    out = []
    car = r.get("car")
    if car is not None:
        if car < 0:
            out.append("Negative capital")
        elif car < q["minimum_pct"]:
            out.append(f"Below {q['minimum_pct']:g}% minimum")
        elif bank and car < q["required_pct"]:
            out.append(f"Below {q['required_pct']:g}% with buffer")
    if bank:
        if (r.get("cet1_shortfall_mn") or 0) > 0:
            out.append(f"CET1 below {q['cet1_pct']:g}%")
        for key, lim, label in (("leverage", "leverage_pct", "Leverage"), ("lcr", "lcr_pct", "LCR"), ("nsfr", "nsfr_pct", "NSFR")):
            if r.get(key) is not None and r[key] < q[lim]:
                out.append(f"{label} below {q[lim]:g}%")
    if (r.get("prov_short_mn") or 0) < 0:
        out.append("Provision shortfall not charged")
    if r.get("npl") is not None and r["npl"] > 10:
        out.append("NPL above 10%")
    if r.get("roe") is not None and r["roe"] < 0:
        out.append("Loss-making")
    return out


def _pages(file, pages):
    f, p = _s(file), _s(pages).replace(".0", "")
    if not f:
        return ""
    return f"{f.replace('_', ' ')}, p{p.replace(';', ', p')}" if p else f.replace("_", " ")


def q3_rows(peer_dir: Path) -> list[dict]:
    """Latest interim period (Q3 2026) from q3_metrics.csv, one dict per institution."""
    f = peer_dir / "q3_metrics.csv"
    if not f.exists():
        return []
    Q = pd.read_csv(f, keep_default_na=False, na_values=[""])
    out = []
    for q in Q.itertuples():
        pages = [f"balance sheet p{_s(q.bs_page)}", f"profit and loss p{_s(q.pl_page).replace(';', ', p')}"]
        if _s(q.cap_page):
            pages.append(f"capital p{_s(q.cap_page)}")
        out.append({
            "ticker": q.ticker, "name": q.name, "sector": q.sector, "peer_group": q.peer_group,
            "scope": q.scope, "basis": "Consolidated" if q.scope == "conso" else "Solo", "basis_matches_fy": bool(q.basis_matches_fy),
            "period_end": q.period_end, "months": int(q.months), "comparison_date": q.comparison_date,
            "total_assets": _v(q.total_assets, 1), "assets_growth": _v(q.assets_growth_pct, 1),
            "equity": _v(q.equity, 1), "equity_prior": _v(q.equity_prior, 1), "equity_change": _v(q.equity_change, 1),
            "equity_change_pct": _v(q.equity_change_pct, 1), "equity_to_assets": _v(q.equity_to_assets),
            "npat": _v(q.npat, 1), "npat_prev": _v(q.npat_prev_period, 1), "npat_growth": _v(q.npat_growth_pct, 1),
            "profit_trend": _s(q.profit_trend), "roe_ann": _v(q.roe_annualised), "roa_ann": _v(q.roa_annualised), "fy_roe": _v(q.fy2025_roe),
            "car": _v(q.car), "car_prior": _v(q.car_prior), "car_change": _v(q.car_change), "car_status": _s(q.car_status),
            "tier1_ratio": _v(q.tier1_ratio), "npl": _v(q.npl), "npl_prior": _v(q.npl_prior),
            "flags": [x for x in _s(q.flags).split("; ") if x],
            "source": f"{_s(q.source_file).replace('_', ' ')}: " + ", ".join(pages), "note": _s(q.note),
        })
    return out


def build(peer_dir: Path = PEER, config_path: Path = CONFIG) -> dict:
    if not (peer_dir / "metrics_inst.csv").exists():
        return {"available": False}
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    req = requirements(cfg)
    T = pd.read_csv(peer_dir / "capital_tidy.csv", dtype={"pdf_page": str})
    L = pd.read_csv(peer_dir / "capital_latest.csv")
    M = pd.read_csv(peer_dir / "metrics_inst.csv")
    V = pd.read_csv(peer_dir / "validation.csv", keep_default_na=False)
    C = pd.read_csv(peer_dir / "coverage_status.csv")
    cov = {r.ticker: r for r in C.itertuples()}
    q3 = q3_rows(peer_dir)
    q3_by = {r["ticker"]: r for r in q3}

    insts = []
    for m in M[M.comparison_basis.astype(bool)].itertuples():
        bank = m.sector == "Bank"
        t = T[(T.ticker == m.ticker) & (T.fy == m.fy) & (T.scope == m.scope)]
        c = t.iloc[0] if len(t) else None
        other = M[(M.ticker == m.ticker) & (M.fy == m.fy) & (M.scope != m.scope)]
        o = other.iloc[0] if len(other) else None
        trend = {}
        for row in T[(T.ticker == m.ticker) & (T.scope == m.scope)].itertuples():
            if pd.notna(row.car_pct):
                trend[str(int(row.fy))] = _v(row.car_pct)
        r = {
            "ticker": m.ticker, "name": m.name, "sector": m.sector, "peer_group": m.peer_group,
            "fy": int(m.fy), "basis": "Consolidated" if m.scope == "conso" else "Solo", "basis_reason": _s(m.basis_reason),
            "car": _v(m.car), "car_prev": _v(m.car_prev), "car_change": _v(m.car - m.car_prev) if pd.notna(m.car) and pd.notna(m.car_prev) else None,
            "car_other_basis": _v(o.car) if o is not None else None,
            "other_basis": ("Consolidated" if m.scope == "solo" else "Solo") if o is not None else None,
            "tier1_ratio": _v(m.tier1_ratio), "cet1_ratio": _v(m.cet1_ratio), "tier2_ratio": _v(m.tier2_ratio),
            "tier2_share": _v(m.tier2_share, 1),
            "total_capital": _v(m.total_capital, 1), "tier1": _v(m.tier1, 1), "tier2": _v(m.tier2, 1), "rwa": _v(m.rwa, 1),
            "required_pct": _v(c.required_pct) if c is not None else None,
            "required_capital": _v(c.required_capital, 1) if c is not None else None,
            "headroom_pp": _v(c.headroom_pp) if c is not None else None,
            "surplus": _v(c.surplus_vs_required, 1) if c is not None else None,
            "status": _s(c.status) if c is not None else "",
            "forbearance": bool(c.forbearance_flag) if c is not None else False,
            "car_adjusted": _v(m.car_if_shortfall_charged),
            "prov_short_mn": _v(m.prov_short_mn, 1), "deferral_mn": _v(m.deferral_mn, 1),
            "cet1_shortfall_mn": _v(m.cet1_shortfall_mn, 1),
            "npl": _v(m.npl_pct), "npl_prev": _v(m.npl_pct_prev),
            "leverage": _v(m.leverage_pct), "lcr": _v(m.lcr_pct), "nsfr": _v(m.nsfr_pct),
            "total_assets": _v(m.total_assets, 1), "equity": _v(m.equity, 1), "npat": _v(m.npat, 1),
            "roe": _v(m.roe), "roa": _v(m.roa), "rwa_density": _v(m.rwa_density, 1), "equity_to_assets": _v(m.equity_to_assets),
            "rwa_growth": _v(m.rwa_growth, 1), "tier1_growth": _v(m.tier1_growth, 1),
            "self_sufficiency": _v(m.capital_self_sufficiency, 1),
            "trend": trend,
            "coverage": _s(cov[m.ticker].coverage) if m.ticker in cov else "",
            "gaps": _s(cov[m.ticker].gaps) if m.ticker in cov else "",
            "sources": {
                "capital": _pages(c.source_file, c.pdf_page) if c is not None else _s(m.source),
                "capital_note": _s(c.notes) if c is not None else "",
                "statements": (f"balance sheet p{_s(m.bs_page).replace('.0', '')}, income statement p{_s(m.pl_page).replace('.0', '')}"
                               if _s(m.bs_page) else ""),
                "asset_quality": (f"p{_s(m.aq_pages).replace(';', ', p')}" if _s(m.aq_pages) else ""),
                "asset_quality_note": _s(m.aq_note),
            },
        }
        r["flags"] = flags(r, bank, req)
        if m.ticker in q3_by:
            r["q3"] = q3_by[m.ticker]
            if r["q3"]["car"] is not None and r["q3"]["scope"] == m.scope:
                r["trend"]["Sep 2026"] = r["q3"]["car"]
        v = V[V.ticker == m.ticker]
        r["checks"] = {"pass": int(v.result.str.startswith("pass").sum()), "fail": int((v.result == "fail").sum()),
                       "na": int((v.result == "n/a").sum())}
        insts.append(r)

    older = []
    for l in L[L.stale.astype(bool)].itertuples():
        older.append({"ticker": l.ticker, "name": l.name, "sector": l.sector, "fy": int(l.fy),
                      "basis": "Consolidated" if l.scope == "conso" else "Solo", "car": _v(l.car_pct), "status": _s(l.status),
                      "source": _pages(l.source_file, l.pdf_page)})
    not_covered = [{"ticker": r.ticker, "name": r.name, "sector": r.sector, "gaps": _s(r.gaps)}
                   for r in C[C.coverage == "Not covered"].itertuples()]
    fails = [{"ticker": r.ticker, "scope": r.scope, "check": r.check, "detail": _s(r.detail), "explanation": _s(r.explanation)}
             for r in V[V.result == "fail"].itertuples()]
    counts = V.result.value_counts().to_dict()
    return {
        "available": True,
        "requirements": req,
        "institutions": insts,
        "older": older,
        "not_covered": not_covered,
        "coverage": {k: int(v) for k, v in C.coverage.value_counts().items()},
        "validation": {"checks": int(len(V)), "pass": int(sum(v for k, v in counts.items() if str(k).startswith("pass"))),
                       "fail": int(counts.get("fail", 0)), "na": int(counts.get("n/a", 0)), "fails": fails},
        "q3": {"period": "Nine months to 30 September 2026 (unaudited)", "institutions": q3,
               "note": ("From the institutions' unaudited Q3 2026 statements. Most do not disclose a capital ratio at Q3; "
                        "profit and the change in equity show whether capital is being built or eroded.")},
        "workbook": WORKBOOK,
        "source_note": ("Audited annual reports (FY2024 and FY2025; ICB to June 2026) and Basel III Pillar 3 "
                        "disclosures, read by hand with each figure's report file and PDF page recorded."),
    }
