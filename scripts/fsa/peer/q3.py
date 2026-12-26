"""Latest interim period (Q3 2026: nine months to 30 September 2026, unaudited) for the peer analysis.

Input  q3_2026.csv      hand-checked figures from the Q3 statements, with file and page
       metrics_inst.csv the audited FY2025 metrics (written by metrics.py)
Output q3_metrics.csv   one row per institution with a Q3 statement
       validation.csv   Q3 checks appended (comparative columns agree with the audited accounts)
Run from data/fsa/peer/ (scripts/fsa/peer/run.py does this). No network, no AI calls.
"""
import ast
import math
from pathlib import Path

import pandas as pd
import yaml

cfg = yaml.safe_load(open("../../../config/peer_capital.yaml"))
REQ = {"Bank": cfg["bank"]["required_crar_pct"], "NBFI": cfg["nbfi"]["min_car_pct"]}
MIN = {"Bank": cfg["bank"]["min_crar_pct"], "NBFI": cfg["nbfi"]["min_car_pct"]}

Q = pd.read_csv("q3_2026.csv")
M = pd.read_csv("metrics_inst.csv")
src = (Path(__file__).resolve().parent / "analyze.py").read_text(encoding="utf-8")
node = next(n for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "META")
META = ast.literal_eval(node.value)  # ticker -> (name, sector, peer group)
meta = pd.DataFrame.from_dict(META, orient="index", columns=["name", "sector", "peer_group"])
FY = {(r.ticker, r.scope): r for r in M.itertuples()}
BASIS = {r.ticker: r for r in M[M.comparison_basis.astype(bool)].itertuples()}


def num(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


def pct(a, b):
    return None if a is None or b is None or b == 0 else (a / b - 1) * 100


def status(car, sector):
    if car is None:
        return ""
    if car < 0:
        return "Negative capital"
    if car < MIN[sector]:
        return "Below minimum"
    if car < REQ[sector]:
        return "Below buffer"
    return "Compliant"


rows, checks = [], []
for q in Q.itertuples():
    if q.ticker not in meta.index:
        raise SystemExit(f"{q.ticker} is not in the META table in analyze.py")
    name, sector, group = meta.loc[q.ticker]
    ta, tap, eq, eqp = num(q.total_assets), num(q.total_assets_prior), num(q.equity), num(q.equity_prior)
    npat, prev = num(q.npat), num(q.npat_prev_period)
    k = 12 / q.months
    fy = FY.get((q.ticker, q.scope))
    basis = BASIS.get(q.ticker)
    car, carp = num(q.car_pct), num(q.car_prior)
    if car is not None and carp is None and fy is not None:
        carp = num(fy.car)
    if npat is None or prev is None:
        trend = ""
    elif prev > 0 and npat > 0:
        trend = "Profit up" if npat >= prev else "Profit down"
    elif prev <= 0 < npat:
        trend = "Turned to profit"
    elif prev > 0 >= npat:
        trend = "Turned to loss"
    else:
        trend = "Loss narrowed" if npat > prev else "Loss widened"
    avg_eq = (eq + eqp) / 2 if eq is not None and eqp is not None else None
    roe = npat * k / avg_eq * 100 if npat is not None and avg_eq and eq > 0 and eqp > 0 else None
    roa = npat * k / ((ta + tap) / 2) * 100 if npat is not None and ta and tap else None
    fy_roe = num(fy.roe) if fy is not None else None
    flags = []
    if eq is not None and eq < 0 <= (eqp or 0):
        flags.append("Equity turned negative")
    elif eq is not None and eq < 0:
        flags.append("Negative equity")
    if eq is not None and eqp and eqp > 0 and eq > 0 and pct(eq, eqp) < -10:
        flags.append("Equity down more than 10%")
    if npat is not None and npat < 0:
        flags.append("Loss in the period")
    if car is not None and status(car, sector) != "Compliant":
        flags.append(f"Capital ratio {status(car, sector).lower()}")
    if car is not None and carp is not None and car < carp - 1:
        flags.append("Capital ratio down more than 1 pp")
    rows.append(dict(
        ticker=q.ticker, name=name, sector=sector, peer_group=group, scope=q.scope,
        basis_matches_fy=bool(basis is not None and basis.scope == q.scope), fy_basis=basis.scope if basis is not None else "",
        period_end=q.period_end, months=q.months, comparison_date=q.comparison_date,
        total_assets=ta, total_assets_prior=tap, assets_growth_pct=pct(ta, tap),
        equity=eq, equity_prior=eqp, equity_change=None if eq is None or eqp is None else eq - eqp,
        equity_change_pct=pct(eq, eqp) if eqp and eqp > 0 and eq is not None else None,
        equity_to_assets=eq / ta * 100 if eq is not None and ta else None,
        npat=npat, npat_prev_period=prev, npat_growth_pct=pct(npat, prev) if prev and prev > 0 and npat is not None else None,
        profit_trend=trend, roe_annualised=roe, roa_annualised=roa, fy2025_roe=fy_roe,
        car=car, car_prior=carp, car_change=None if car is None or carp is None else car - carp, car_status=status(car, sector),
        tier1=num(q.tier1), tier2=num(q.tier2), total_capital=num(q.total_capital), rwa=num(q.rwa),
        tier1_ratio=num(q.tier1) / num(q.rwa) * 100 if num(q.tier1) is not None and num(q.rwa) else None,
        npl=num(q.npl_pct), npl_prior=num(q.npl_prior),
        fy2025_car=num(fy.car) if fy is not None else None, fy2025_npl=num(fy.npl_pct) if fy is not None else None,
        flags="; ".join(flags), source_file=q.source_file, bs_page=q.bs_page, pl_page=q.pl_page,
        cap_page="" if pd.isna(q.cap_page) else int(q.cap_page), note="" if pd.isna(q.note) else q.note,
    ))

    # Checks: the comparative column in the Q3 statement must agree with the audited accounts.
    def chk(name_, ok, detail):
        checks.append(dict(ticker=q.ticker, scope=q.scope, check=name_,
                           result="n/a" if ok is None else ("pass" if ok else "fail"), detail=detail))
    a = fy if (fy is not None and q.comparison_date == "2025-12-31") else None
    if a is not None and tap is not None and num(a.total_assets) is not None:
        d = pct(tap, num(a.total_assets))
        chk("Q3: prior-period total assets = audited", abs(d) <= 0.2, f"Q3 comparative {tap:,.1f} vs audited {a.total_assets:,.1f} ({d:+.2f}%)")
    else:
        chk("Q3: prior-period total assets = audited", None, "no audited figure for this basis")
    if a is not None and eqp is not None and num(a.equity) is not None:
        diff = eqp - a.equity
        chk("Q3: prior-period equity = audited", abs(diff) <= max(50, 0.005 * abs(a.equity)), f"Q3 comparative {eqp:,.1f} vs audited {a.equity:,.1f} (diff {diff:+,.1f})")
    else:
        chk("Q3: prior-period equity = audited", None, "no audited figure for this basis")
    if car is not None and num(q.total_capital) is not None and num(q.rwa):
        calc = num(q.total_capital) / num(q.rwa) * 100
        chk("Q3: CRAR = total capital / RWA", abs(calc - car) <= 0.05, f"recalculated {calc:.2f}% vs reported {car:.2f}%")
    if car is not None and num(q.car_prior) is not None and a is not None and num(a.car) is not None:
        chk("Q3: prior-period CRAR = audited", abs(num(q.car_prior) - a.car) <= 0.05, f"Q3 comparative {q.car_prior:.2f}% vs audited {a.car:.2f}%")

out = pd.DataFrame(rows)
out.to_csv("q3_metrics.csv", index=False)
V = pd.read_csv("validation.csv", keep_default_na=False)
V = V[~V.check.str.startswith("Q3:")]
V = pd.concat([V, pd.DataFrame(checks).assign(explanation="")], ignore_index=True)
V.to_csv("validation.csv", index=False)
c = pd.DataFrame(checks).result.value_counts().to_dict()
print(f"q3: {len(out)} institutions; checks {c}")
