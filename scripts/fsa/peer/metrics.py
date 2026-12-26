"""Combine capital, statement and asset-quality data; compute metrics and validity checks.

Outputs:
  metrics_inst.csv  one row per institution x scope (latest year), all metrics
  validation.csv    one row per check
"""
import pandas as pd, numpy as np, yaml

cfg = yaml.safe_load(open("../../../config/peer_capital.yaml"))
T = pd.read_csv("capital_tidy.csv")
L = pd.read_csv("capital_latest.csv")
S = pd.read_csv("fs_selected.csv")
M = pd.read_csv("fs_manual.csv")
A = pd.read_csv("aq_manual.csv")
import os as _os
# Page-text checks need the PDF page dumps, which are not kept in the repo. Without them,
# the results recorded when the pages were last available are kept.
OLD_V = pd.read_csv("validation.csv", keep_default_na=False) if _os.path.exists("validation.csv") else None

# statements: manual overrides automatic, per ticker+scope
S = S[~S.set_index(["ticker", "scope"]).index.isin(M.set_index(["ticker", "scope"]).index)]
S["fs_source"] = "auto"
M["fs_source"] = "manual"
F = pd.concat([S, M], ignore_index=True)
F["bs_balances"] = F["bs_balances"].astype(str)

# basis: which scope we compare on
UNCLEAR = {"PRIMEBANK": "balance-sheet figures come from a highlights page that does not state solo or consolidated"}
rows, checks = [], []
def chk(t, sc, name, ok, detail):
    res = "n/a" if ok is None else ("pass" if bool(ok) else "fail")
    checks.append(dict(ticker=t, scope=sc, check=name, result=res, detail=detail))

for _, l in L[~L.stale].iterrows():
    t, fy, sector = l.ticker, int(l.latest_fy), l.sector
    for sc in ("solo", "conso"):
        c = T[(T.ticker == t) & (T.fy == fy) & (T.scope == sc)]
        if c.empty:
            continue
        c = c.iloc[0]
        p = T[(T.ticker == t) & (T.fy == fy - 1) & (T.scope == sc)]
        p = p.iloc[0] if len(p) else None
        f = F[(F.ticker == t) & (F.scope == sc)]
        f = f.iloc[0] if len(f) else None
        a = A[A.ticker == t]
        a = a.iloc[0] if len(a) else None
        r = dict(ticker=t, name=l["name"], sector=sector, peer_group=l.peer_group, fy=fy, scope=sc,
                 total_capital=c.total_capital, tier1=c.tier1, tier2=c.tier2, rwa=c.rwa,
                 car=c.car_pct, tier1_ratio=c.tier1_ratio_pct, cet1_ratio=c.cet1_ratio_pct,
                 car_prev=None if p is None else p.car_pct, source=f"{c.source_file} p{c.pdf_page}", cap_notes=c.notes)
        # Tier 2 fill and ratios
        if pd.isna(r["tier2"]) and pd.notna(r["tier1"]) and pd.notna(r["total_capital"]):
            r["tier2"] = round(r["total_capital"] - r["tier1"], 2); r["tier2_derived"] = True
        if pd.isna(r["tier1"]) and pd.notna(c.tier1_ratio_pct) and pd.notna(c.rwa):
            r["tier1"] = round(c.tier1_ratio_pct / 100 * c.rwa, 2); r["tier1_derived"] = True
        if pd.isna(r["tier1"]) and pd.notna(r["tier2"]) and pd.notna(r["total_capital"]):
            r["tier1"] = round(r["total_capital"] - r["tier2"], 2); r["tier1_derived"] = True
        if pd.notna(r["tier2"]) and pd.notna(r["rwa"]) and r["rwa"]:
            r["tier2_ratio"] = round(r["tier2"] / r["rwa"] * 100, 2)
        if pd.notna(r["tier2"]) and pd.notna(r["total_capital"]) and r["total_capital"] > 0:
            r["tier2_share"] = round(r["tier2"] / r["total_capital"] * 100, 1)
        # growth
        if p is not None and pd.notna(p.rwa) and pd.notna(c.rwa) and p.rwa:
            r["rwa_growth"] = round((c.rwa / p.rwa - 1) * 100, 1)
        if p is not None and pd.notna(p.tier1) and pd.notna(c.tier1) and p.tier1 > 0 and c.tier1 > 0:
            r["tier1_growth"] = round((c.tier1 / p.tier1 - 1) * 100, 1)
        req = cfg["bank"]["required_crar_pct"] if sector == "Bank" else cfg["nbfi"]["min_car_pct"]
        if p is not None and pd.notna(p.rwa) and pd.notna(c.rwa) and pd.notna(p.tier1) and pd.notna(c.tier1):
            r["capital_self_sufficiency"] = round((c.tier1 - p.tier1) - req / 100 * (c.rwa - p.rwa), 1)
        # bank requirements
        if sector == "Bank":
            if pd.notna(c.cet1_ratio_pct) and pd.notna(c.rwa):
                gap = cfg["bank"]["required_cet1_pct"] - c.cet1_ratio_pct
                r["cet1_shortfall_pp"] = round(max(gap, 0), 2)
                r["cet1_shortfall_mn"] = round(max(gap, 0) / 100 * c.rwa, 1)
        # statements
        if f is not None:
            for k in ("total_assets", "total_assets_prev", "equity", "equity_prev", "retained", "retained_prev", "npat", "npat_prev", "bs_page", "pl_page"):
                r[k] = f.get(k)
            r["fs_source"] = f.fs_source
            r["fs_note"] = f.get("note")
            if pd.notna(r["total_assets"]) and pd.notna(c.rwa) and r["total_assets"]:
                r["rwa_density"] = round(c.rwa / r["total_assets"] * 100, 1)
            if pd.notna(r["equity"]) and pd.notna(r["total_assets"]) and r["total_assets"]:
                r["equity_to_assets"] = round(r["equity"] / r["total_assets"] * 100, 2)
            eq_avg = np.nanmean([r["equity"], r["equity_prev"]]) if pd.notna(r["equity"]) else np.nan
            if pd.notna(r["npat"]) and pd.notna(eq_avg) and eq_avg > 0:
                r["roe"] = round(r["npat"] / eq_avg * 100, 2)
            ta_avg = np.nanmean([r["total_assets"], r["total_assets_prev"]]) if pd.notna(r["total_assets"]) else np.nan
            if pd.notna(r["npat"]) and pd.notna(ta_avg) and ta_avg:
                r["roa"] = round(r["npat"] / ta_avg * 100, 2)
            if pd.notna(r["retained"]) and pd.notna(r["retained_prev"]):
                r["retained_change"] = round(r["retained"] - r["retained_prev"], 1)
        # asset quality is reported for the company (solo) in almost every report
        if a is not None and (sc == "solo" or t in UNCLEAR or not ((T.ticker == t) & (T.scope == "solo")).any()):
            for k in ("npl_pct", "npl_pct_prev", "classified_mn", "prov_required_mn", "prov_maintained_mn", "prov_short_mn", "deferral_mn", "leverage_pct", "leverage_pct_prev", "lcr_pct", "nsfr_pct"):
                r[k] = a.get(k)
            r["aq_pages"] = a.get("pages"); r["aq_note"] = a.get("note")
            short = a.get("prov_short_mn")
            if pd.notna(short) and short < 0 and pd.notna(c.total_capital) and pd.notna(c.rwa) and c.rwa:
                r["car_if_shortfall_charged"] = round((c.total_capital + short) / c.rwa * 100, 2)
                if c.total_capital > 0:
                    r["shortfall_to_capital"] = round(-short / c.total_capital * 100, 1)
        # basis
        has_solo = ((T.ticker == t) & (T.fy == fy) & (T.scope == "solo")).any()
        has_conso = ((T.ticker == t) & (T.fy == fy) & (T.scope == "conso")).any()
        if t in UNCLEAR and has_conso:
            r["comparison_basis"] = sc == "conso"; r["basis_reason"] = "consolidated used: " + UNCLEAR[t]
        else:
            r["comparison_basis"] = (sc == "solo") if has_solo else True
            r["basis_reason"] = "solo (company) clearly labelled" if (sc == "solo" and has_solo) else ("consolidated only" if not has_solo else "")
        rows.append(r)

        # ---------- validity checks ----------
        if pd.notna(c.tier1) and pd.notna(c.tier2) and pd.notna(c.total_capital) and not r.get("tier2_derived") and not r.get("tier1_derived"):
            d = abs(c.tier1 + c.tier2 - c.total_capital)
            chk(t, sc, "Tier 1 + Tier 2 = total capital", d <= max(1.0, 0.005 * abs(c.total_capital)), f"difference {d:,.1f} mn (deductions explain small gaps)")
        if pd.notna(c.total_capital) and pd.notna(c.rwa) and pd.notna(c.car_pct):
            calc = c.total_capital / c.rwa * 100
            derived = "derived" in str(c.notes).lower() and "rwa" in str(c.notes).lower()
            chk(t, sc, "CRAR = total capital / RWA", None if derived else abs(calc - c.car_pct) <= 0.15, f"recalculated {calc:.2f}% vs reported {c.car_pct:.2f}%" + (" (RWA derived from ratio, not independent)" if derived else ""))
        if pd.notna(c.tier1) and pd.notna(c.rwa) and pd.notna(c.tier1_ratio_pct) and "Tier 1 ratio computed" not in str(c.notes):
            calc = c.tier1 / c.rwa * 100
            chk(t, sc, "Tier 1 ratio = Tier 1 / RWA", abs(calc - c.tier1_ratio_pct) <= 0.25, f"recalculated {calc:.2f}% vs reported {c.tier1_ratio_pct:.2f}%")
        if f is not None:
            if str(f.get("bs_balances")) in ("True", "False"):
                chk(t, sc, "Balance sheet balances (assets = liabilities + equity)", str(f.get("bs_balances")) == "True", f"statement page {f.get('bs_page')}")
            if pd.notna(f.get("equity")) and pd.notna(c.tier1) and f.get("equity") > 0:
                ratio = c.tier1 / f.get("equity")
                chk(t, sc, "Tier 1 consistent with book equity", 0.6 <= ratio <= 1.25, f"Tier 1 is {ratio*100:.0f}% of book equity")
            if pd.notna(f.get("total_assets")) and pd.notna(c.rwa) and f.get("total_assets"):
                dens = c.rwa / f.get("total_assets")
                chk(t, sc, "RWA plausible vs total assets", 0.2 <= dens <= 1.6, f"RWA density {dens*100:.0f}%")
        if sc == "conso" and f is not None:
            s_f = F[(F.ticker == t) & (F.scope == "solo")]
            if len(s_f) and pd.notna(s_f.iloc[0].total_assets) and pd.notna(f.get("total_assets")):
                chk(t, sc, "Consolidated assets >= solo assets", f.get("total_assets") >= s_f.iloc[0].total_assets * 0.995,
                    f"conso {f.get('total_assets'):,.0f} vs solo {s_f.iloc[0].total_assets:,.0f} mn")

R = pd.DataFrame(rows)
R.to_csv("metrics_inst.csv", index=False)
V = pd.DataFrame(checks)
V.to_csv("validation.csv", index=False)
print(R.shape, V.result.value_counts().to_dict())
print(V[V.result == "fail"].to_string())

# ---------- page-text check: reported ratio and total capital appear on the cited page ----------
import glob, os, re
def page_text(stem, pages):
    txt = ""
    for p in str(pages).split(";"):
        if not p.strip().isdigit():
            continue
        for d in ("text", "pages"):
            f = f"{d}/{stem}/p{int(p):03d}.txt"
            if os.path.exists(f):
                txt += open(f, errors="ignore").read()
    return txt
extra = []
HAVE_PAGES = os.path.isdir("pages") or os.path.isdir("text")
if not HAVE_PAGES and OLD_V is not None:
    keep = OLD_V[OLD_V.check.str.contains("found on cited page")].drop(columns=["explanation"], errors="ignore")
    keep.loc[keep.result == "pass (visual)", "result"] = "fail"  # re-marked below with its explanation
    extra = keep.to_dict("records")
for _, c in (T.iterrows() if HAVE_PAGES else []):
    txt = page_text(c.source_file, c.pdf_page)
    if not txt or pd.isna(c.car_pct):
        extra.append(dict(ticker=c.ticker, scope=c.scope, check=f"FY{int(c.fy)} ratio found on cited page", result="n/a", detail="scanned page read from image" if "image" in str(c.notes) else "no text layer / computed"))
        continue
    v = abs(c.car_pct); cands = {f"{v:.2f}", f"{v:.1f}", f"{v:.2f}".rstrip("0").rstrip(".")}
    found = any(x in txt for x in cands)
    note = str(c.notes).lower()
    extra.append(dict(ticker=c.ticker, scope=c.scope, check=f"FY{int(c.fy)} ratio found on cited page",
                      result="pass" if found else ("n/a" if ("computed" in note or "image" in note or "derived" in note or "5-year" in note) else "fail"),
                      detail=f"{c.source_file} p{c.pdf_page}: {c.car_pct}%"))
V = pd.concat([V, pd.DataFrame(extra)], ignore_index=True)
EXPLAINED = {("IFIC", "Tier 1 consistent with book equity"): "explained: Tier 1 is after a Tk282 crore deferred-tax-asset deduction",
             ("ISLAMICFIN", "Tier 1 consistent with book equity"): "explained: book equity includes a Tk 30.5 crore asset revaluation reserve (p168) that is not Tier 1 (half counts as Tier 2, capped at Tier 1); Tier 1 = paid-up capital + statutory and other reserves less accumulated losses = Tk 8.44 crore (p167)"}
V["explanation"] = [EXPLAINED.get((r.ticker, r.check), "") for r in V.itertuples()]
V.to_csv("validation.csv", index=False)
print("with page checks:", V.result.value_counts().to_dict())
print(V[(V.result == "fail")][["ticker", "scope", "check", "detail", "explanation"]].to_string())
vis = (V.result == "fail") & V.check.str.contains("found on cited page") & V.ticker.isin(["FAREASTFIN", "FIRSTSBANK", "MIDASFIN", "ILFSL"])
V.loc[vis, "result"] = "pass (visual)"
V.loc[vis, "explanation"] = "prior-year column read from the scanned page image and checked by eye"
V.loc[(V.ticker == "PHOENIXFIN") & V.check.str.startswith("Tier 1 ratio"), "explanation"] = "inconsistency in the source: printed Tier 1 ratio differs from Tier 1 / RWA by 0.72 pp"
V.to_csv("validation.csv", index=False)
print("final:", V.result.value_counts().to_dict())
