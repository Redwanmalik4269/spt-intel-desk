"""Add metric, solo-vs-consolidated, statements and validation sheets to the workbook."""
import pandas as pd, numpy as np
from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter as CL
from openpyxl.formatting.rule import FormulaRule

OUT = "../../../site/data/peer/Capital_Adequacy_Peer_Analysis_FY2025.xlsx"
R = pd.read_csv("metrics_inst.csv")
V = pd.read_csv("validation.csv", keep_default_na=False)
wb = load_workbook(OUT)
F = "Arial"
H = Font(name=F, bold=True, color="FFFFFF", size=10); HF = PatternFill("solid", fgColor="8C1919")
B = Font(name=F, size=10); BB = Font(name=F, size=10, bold=True); BLUE = Font(name=F, size=10, color="0000FF")
TITLE = Font(name=F, size=14, bold=True, color="8C1919"); IT = Font(name=F, size=9, italic=True)
IDLCF = PatternFill("solid", fgColor="FDE9E9")
red = PatternFill("solid", fgColor="F8CBAD"); amber = PatternFill("solid", fgColor="FFE699"); green = PatternFill("solid", fgColor="C6EFCE")
PCT = '0.00%;(0.00%);"-"'; MN = '#,##0.0;(#,##0.0);"-"'; PP = '0.00;(0.00);"-"'

# ---- Assumptions: add bank leverage / liquidity minimums ----
A = wb["Assumptions"]
extra = [("Bank: minimum leverage ratio (2025)", 0.0375, "Phase-in schedule 3.00% (2021) to 3.75% (2025), 4.00% (2026): UCB 2025 AR p219; 3.75% also cited by BRAC, Jamuna, Trust, Standard Islami"),
         ("Bank: minimum LCR", 1.0, "Stated as >=100% in bank reports (e.g. Jamuna 2025 AR p81)"),
         ("Bank: minimum NSFR", 1.0, "Stated as >100% in bank reports (e.g. EBL 2025 AR p81)")]
for i, (k, v, s) in enumerate(extra, 11):
    A.cell(row=i, column=1, value=k).font = B
    c = A.cell(row=i, column=2, value=v); c.font = BLUE; c.number_format = "0.00%"; c.fill = PatternFill("solid", fgColor="FFFF00")
    A.cell(row=i, column=3, value=s).font = B
A["A15"] = "Yellow cells are the inputs: change them and every required-capital, shortfall and status formula updates."; A["A15"].font = IT
if A["A13"].value and str(A["A13"].value).startswith("Yellow"):
    pass
LEV_MIN, LCR_MIN, NSFR_MIN = "Assumptions!$B$11", "Assumptions!$B$12", "Assumptions!$B$13"
REQ_B, CET1_REQ, MIN_N, FLOOR = "Assumptions!$B$5", "Assumptions!$B$7", "Assumptions!$B$9", "Assumptions!$B$10"

def header(ws, row, cols, widths):
    for i, c in enumerate(cols, 1):
        x = ws.cell(row=row, column=i, value=c); x.font = H; x.fill = HF
        x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[row].height = 54
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[CL(i)].width = w

def v(x, pct=False):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return None
    return float(x) / 100 if pct else float(x)

def flags(r, bank):
    f = []
    req = 12.5 if bank else 10
    if pd.notna(r.car):
        if r.car < 0: f.append("negative capital")
        elif r.car < (10 if bank else 10): f.append("below 10% minimum")
        elif bank and r.car < 12.5: f.append("below 12.5% with buffer")
    if bank and pd.notna(r.get("cet1_shortfall_pp")) and r.cet1_shortfall_pp > 0: f.append("CET1 below 7%")
    if bank and pd.notna(r.get("leverage_pct")) and r.leverage_pct < 3.75: f.append("leverage below 3.75%")
    if bank and pd.notna(r.get("lcr_pct")) and r.lcr_pct < 100: f.append("LCR below 100%")
    if bank and pd.notna(r.get("nsfr_pct")) and r.nsfr_pct < 100: f.append("NSFR below 100%")
    if pd.notna(r.get("prov_short_mn")) and r.prov_short_mn < 0: f.append("provision shortfall not charged")
    if pd.notna(r.get("npl_pct")) and r.npl_pct > 10: f.append("NPL above 10%")
    if pd.notna(r.get("roe")) and r.roe < 0: f.append("loss-making")
    if pd.notna(r.get("equity")) and pd.notna(r.get("total_assets")) and r.total_assets and 0 < r.equity / r.total_assets < 0.04: f.append("thin book equity (ROE not meaningful)")
    return "; ".join(f)

def metric_sheet(name, sector, title, note):
    if name in wb.sheetnames: del wb[name]
    ws = wb.create_sheet(name, index=wb.sheetnames.index("NBFI_Peer") + 1)
    ws["A1"] = title; ws["A1"].font = TITLE
    ws["A2"] = note; ws["A2"].font = IT
    bank = sector == "Bank"
    cols = ["Ticker", "Institution", "Peer group", "FY", "Basis",                     # A-E
            "Total capital (BDT mn)", "Tier 1 (BDT mn)", "Tier 2 (BDT mn)", "RWA (BDT mn)",  # F-I
            "Capital ratio (reported)", "Capital ratio, other basis", "Tier 1 ratio", "Tier 2 ratio", "Tier 2 share of capital",  # J-N
            "CET1 ratio", "CET1 shortfall vs 7% (BDT mn)", "Leverage ratio", "LCR", "NSFR",  # O-S
            "NPL ratio", "NPL ratio prior year", "Provision shortfall not charged (BDT mn)", "Ratio if shortfall charged",  # T-W
            "Total assets (BDT mn)", "Total assets prior year", "RWA density", "Book equity (BDT mn)", "Book equity prior year", "Equity to assets",  # X-AC
            "Net profit after tax (BDT mn)", "ROE", "ROA", "RWA growth", "Tier 1 growth", "Capital self-sufficiency (BDT mn)",  # AD-AI
            "Red flags", "Basis note", "Capital source", "Statements pages", "Asset quality pages / notes"]  # AJ-AN
    widths = [11, 26, 18, 6, 7, 13, 12, 11, 13, 10, 10, 9, 9, 9, 9, 12, 9, 9, 9, 9, 9, 13, 11, 14, 14, 9, 12, 12, 9, 12, 9, 9, 9, 9, 13, 44, 30, 40, 14, 60]
    header(ws, 4, cols, widths)
    d = R[(R.sector == sector) & (R.comparison_basis)].copy()
    d = d.sort_values("car", ascending=False).reset_index(drop=True)
    for i, r in d.iterrows():
        n = 5 + i
        other = R[(R.ticker == r.ticker) & (R.scope != r.scope)]
        vals = {1: r.ticker, 2: r["name"], 3: r.peer_group, 4: str(int(r.fy)), 5: r.scope,
                6: v(r.total_capital), 7: v(r.tier1), 8: v(r.tier2), 9: v(r.rwa), 10: v(r.car, True),
                11: v(other.iloc[0].car, True) if len(other) else None,
                15: v(r.cet1_ratio, True) if bank else None, 17: v(r.get("leverage_pct"), True), 18: v(r.get("lcr_pct"), True), 19: v(r.get("nsfr_pct"), True),
                20: v(r.get("npl_pct"), True), 21: v(r.get("npl_pct_prev"), True), 22: v(r.get("prov_short_mn")) if pd.notna(r.get("prov_short_mn")) and r.prov_short_mn < 0 else None,
                24: v(r.get("total_assets")), 25: v(r.get("total_assets_prev")), 27: v(r.get("equity")), 28: v(r.get("equity_prev")),
                30: v(r.get("npat")), 33: v(r.get("rwa_growth"), True), 34: v(r.get("tier1_growth"), True),
                36: flags(r, bank), 37: r.get("basis_reason"), 38: r.source,
                39: ";".join(str(int(x)) for x in (r.get("bs_page"), r.get("pl_page")) if pd.notna(x)),
                40: "; ".join(str(x) for x in (r.get("aq_pages"), r.get("aq_note"), r.get("fs_note")) if pd.notna(x) and str(x) != "nan")}
        for col, x in vals.items():
            c = ws.cell(row=n, column=col, value=x)
            c.font = BLUE if col in (6, 7, 8, 9, 10, 11, 15, 17, 18, 19, 20, 21, 22, 24, 25, 27, 28, 30, 33, 34) else B
            if col in (6, 7, 8, 9, 22, 24, 25, 27, 28, 30): c.number_format = MN
            if col in (10, 11, 15, 17, 18, 19, 20, 21, 33, 34): c.number_format = PCT
        # formulas (black)
        fm = {12: f'=IF(AND(ISNUMBER(G{n}),ISNUMBER(I{n}),I{n}<>0),G{n}/I{n},"")',
              13: f'=IF(AND(ISNUMBER(H{n}),ISNUMBER(I{n}),I{n}<>0),H{n}/I{n},"")',
              14: f'=IF(AND(ISNUMBER(H{n}),ISNUMBER(F{n}),F{n}>0),H{n}/F{n},"")',
              16: (f'=IF(AND(ISNUMBER(O{n}),ISNUMBER(I{n})),MAX(0,{CET1_REQ}-O{n})*I{n},"")' if bank else None),
              23: f'=IF(AND(ISNUMBER(V{n}),ISNUMBER(F{n}),ISNUMBER(I{n})),(F{n}+V{n})/I{n},"")',
              26: f'=IF(AND(ISNUMBER(I{n}),ISNUMBER(X{n}),X{n}<>0),I{n}/X{n},"")',
              29: f'=IF(AND(ISNUMBER(AA{n}),ISNUMBER(X{n}),X{n}<>0),AA{n}/X{n},"")',
              31: f'=IF(AND(ISNUMBER(AD{n}),ISNUMBER(AA{n})),IF(AVERAGE(AA{n},AB{n})>0,AD{n}/AVERAGE(AA{n},AB{n}),"n.m."),"")',
              32: f'=IF(AND(ISNUMBER(AD{n}),ISNUMBER(X{n})),AD{n}/AVERAGE(X{n},Y{n}),"")',
              35: (f'=IF(AND(ISNUMBER(AH{n}),ISNUMBER(G{n}),ISNUMBER(AG{n}),ISNUMBER(I{n})),(G{n}-G{n}/(1+AH{n}))-{REQ_B if bank else MIN_N}*(I{n}-I{n}/(1+AG{n})),"")')}
        for col, f in fm.items():
            if f is None: continue
            c = ws.cell(row=n, column=col, value=f); c.font = B
            c.number_format = MN if col in (16, 35) else PCT
        if r.ticker == "IDLC":
            for j in range(1, 41): ws.cell(row=n, column=j).fill = IDLCF
    end = 4 + len(d)
    ws.freeze_panes = "C5"
    # highlight breaches
    ws.conditional_formatting.add(f"J5:J{end}", FormulaRule(formula=[f'AND(ISNUMBER(J5),J5<{REQ_B if bank else MIN_N})'], fill=red))
    ws.conditional_formatting.add(f"W5:W{end}", FormulaRule(formula=[f'AND(ISNUMBER(W5),W5<{REQ_B if bank else MIN_N})'], fill=red))
    if bank:
        ws.conditional_formatting.add(f"O5:O{end}", FormulaRule(formula=[f'AND(ISNUMBER(O5),O5<{CET1_REQ})'], fill=red))
        ws.conditional_formatting.add(f"Q5:Q{end}", FormulaRule(formula=[f'AND(ISNUMBER(Q5),Q5<{LEV_MIN})'], fill=red))
        ws.conditional_formatting.add(f"R5:R{end}", FormulaRule(formula=[f'AND(ISNUMBER(R5),R5<{LCR_MIN})'], fill=red))
        ws.conditional_formatting.add(f"S5:S{end}", FormulaRule(formula=[f'AND(ISNUMBER(S5),S5<{NSFR_MIN})'], fill=red))
    ws.conditional_formatting.add(f"T5:T{end}", FormulaRule(formula=['AND(ISNUMBER(T5),T5>0.1)'], fill=amber))
    if not bank:
        for col in (15, 16, 17, 18, 19):
            ws.column_dimensions[CL(col)].hidden = True
    k = end + 2
    lines = ["Blue = typed from the report (source page in the last columns). Black = formula. Red fill = breach of the requirement on the Assumptions sheet; amber = NPL above 10%.",
             "Ratio if shortfall charged = (total capital + provision shortfall not charged) / RWA. It ignores tax effects and RWA changes: an order of magnitude, not a restatement.",
             "Capital self-sufficiency = growth in Tier 1 capital minus the capital the year's RWA growth required. Negative = RWA grew faster than capital could support.",
             "ROE uses average book equity attributable to shareholders; 'n.m.' where equity is negative. Asset quality (NPL, provisions) is the company-level figure in almost every report.",
             "Blank = not disclosed in the report used, or not extracted (scanned reports of deeply negative-capital NBFIs: balance sheet and profit not extracted)."]
    for j, t in enumerate(lines):
        ws.cell(row=k + j, column=1, value=t).font = IT
    return ws

metric_sheet("Bank_Metrics", "Bank", "Banks: capital, capital quality, leverage, liquidity, asset quality and profitability (latest audited year)",
             "One row per bank on its comparison basis (solo where clearly labelled, consolidated where the labels are unclear). BDT mn.")
metric_sheet("NBFI_Metrics", "NBFI", "NBFIs: capital, capital quality, asset quality and profitability (latest audited year)",
             "One row per NBFI on its comparison basis (solo where clearly labelled, consolidated where the labels are unclear). BDT mn.")

# ---- Solo vs consolidated ----
if "Solo_vs_Conso" in wb.sheetnames: del wb["Solo_vs_Conso"]
SC = wb.create_sheet("Solo_vs_Conso", index=wb.sheetnames.index("NBFI_Metrics") + 1)
SC["A1"] = "Solo (company) vs consolidated (group), same year"; SC["A1"].font = TITLE
SC["A2"] = "Only institutions that publish both. Difference = consolidated minus solo. Comparison basis column shows which one the metric sheets rank on and why."; SC["A2"].font = IT
cols = ["Ticker", "Institution", "Sector", "FY", "Solo capital ratio", "Conso capital ratio", "Difference (pp)", "Solo total capital", "Conso total capital",
        "Solo RWA", "Conso RWA", "Solo book equity", "Conso book equity", "Solo net profit", "Conso net profit", "Comparison basis", "Why"]
header(SC, 4, cols, [11, 26, 7, 6, 10, 10, 10, 13, 13, 13, 13, 13, 13, 12, 12, 10, 60])
both = R.groupby("ticker").scope.nunique()
k = 5
for t in both[both == 2].index:
    s = R[(R.ticker == t) & (R.scope == "solo")].iloc[0]; c = R[(R.ticker == t) & (R.scope == "conso")].iloc[0]
    basis = s if s.comparison_basis else c
    row = [t, s["name"], s.sector, str(int(s.fy)), v(s.car, True), v(c.car, True), None, v(s.total_capital), v(c.total_capital), v(s.rwa), v(c.rwa),
           v(s.get("equity")), v(c.get("equity")), v(s.get("npat")), v(c.get("npat")), basis.scope, basis.basis_reason]
    for j, x in enumerate(row, 1):
        cc = SC.cell(row=k, column=j, value=x); cc.font = BLUE if 5 <= j <= 15 and j != 7 else B
        if j in (5, 6): cc.number_format = PCT
        if 8 <= j <= 15: cc.number_format = MN
    SC.cell(row=k, column=7, value=f'=IF(AND(ISNUMBER(E{k}),ISNUMBER(F{k})),(F{k}-E{k})*100,"")').number_format = PP
    k += 1
SC.freeze_panes = "C5"

# ---- Statements data ----
if "Statements_Data" in wb.sheetnames: del wb["Statements_Data"]
SD = wb.create_sheet("Statements_Data", index=wb.sheetnames.index("Capital_Data") + 1)
SD["A1"] = "Balance sheet and profit figures used (BDT mn)"; SD["A1"].font = TITLE
SD["A2"] = "From the audited balance sheet and income statement of the report named in Capital_Data. auto = parsed and checked that assets equal liabilities plus equity; manual = read by hand from the page given."; SD["A2"].font = IT
cols = ["Ticker", "Scope", "FY", "Total assets", "Total assets prior year", "Book equity", "Book equity prior year", "Retained earnings", "Retained earnings prior year",
        "Net profit after tax", "Net profit prior year", "Balance sheet page", "Income statement page", "Method", "Balance sheet balances", "Note"]
header(SD, 4, cols, [11, 7, 6, 14, 14, 13, 13, 13, 13, 13, 13, 9, 9, 8, 10, 70])
k = 5
for _, r in R.sort_values(["sector", "ticker", "scope"]).iterrows():
    if pd.isna(r.get("total_assets")) and pd.isna(r.get("equity")) and pd.isna(r.get("npat")):
        continue
    row = [r.ticker, r.scope, str(int(r.fy)), v(r.get("total_assets")), v(r.get("total_assets_prev")), v(r.get("equity")), v(r.get("equity_prev")),
           v(r.get("retained")), v(r.get("retained_prev")), v(r.get("npat")), v(r.get("npat_prev")),
           None if pd.isna(r.get("bs_page")) else int(r.bs_page), None if pd.isna(r.get("pl_page")) else int(r.pl_page), r.get("fs_source"),
           "" if r.get("fs_source") == "manual" else "yes", None if pd.isna(r.get("fs_note")) else r.fs_note]
    for j, x in enumerate(row, 1):
        cc = SD.cell(row=k, column=j, value=x); cc.font = BLUE if 4 <= j <= 11 else B
        if 4 <= j <= 11: cc.number_format = MN
    k += 1
SD.freeze_panes = "C5"

# ---- Validation ----
if "Validation" in wb.sheetnames: del wb["Validation"]
VA = wb.create_sheet("Validation", index=wb.sheetnames.index("Coverage_Status") + 1)
VA["A1"] = "Data validity checks"; VA["A1"].font = TITLE
cnt = V.result.value_counts().to_dict()
VA["A2"] = (f"{len(V)} checks: {cnt.get('pass',0)} pass, {cnt.get('pass (visual)',0)} checked by eye on scanned pages, {cnt.get('fail',0)} fail (each explained or flagged), "
            f"{cnt.get('n/a',0)} not applicable (value derived or page has no text).")
VA["A2"].font = IT
header(VA, 4, ["Ticker", "Scope", "Check", "Result", "Detail", "Explanation / action"], [12, 7, 40, 12, 60, 70])
order = {"fail": 0, "pass (visual)": 1, "n/a": 2, "pass": 3}
V2 = V.assign(o=V.result.map(order)).sort_values(["o", "ticker", "check"])
for k, (_, r) in enumerate(V2.iterrows(), 5):
    for j, x in enumerate([r.ticker, r.scope, r.check, r.result, r.detail, r.explanation if isinstance(r.explanation, str) else ""], 1):
        VA.cell(row=k, column=j, value=x).font = B
    VA.cell(row=k, column=4).fill = red if r.result == "fail" else (amber if r.result in ("n/a", "pass (visual)") else green)
VA.freeze_panes = "A5"

# ---- README additions ----
RD = wb["README"]
add = ["",
       "Added metric sheets (22 Dec 2026)",
       "  Bank_Metrics / NBFI_Metrics: Tier 1, Tier 2 and their ratios, Tier 2 share of capital, CET1 shortfall against 7%, leverage, LCR, NSFR, NPL, provision shortfall not charged,",
       "    capital ratio if that shortfall were charged, RWA density, equity to assets, ROE, ROA, RWA growth, Tier 1 growth, capital self-sufficiency, and red flags.",
       "  Solo_vs_Conso: company vs group side by side. Comparison basis = solo where clearly labelled; consolidated where labels are unclear (Uttara Bank, Bay Leasing, Prime Bank statements).",
       "  Statements_Data: balance sheet and profit figures with page references. Validation: every identity and page check with its result."]
start = RD.max_row + 1
for j, t in enumerate(add):
    RD.cell(row=start + j, column=1, value=t).font = BB if t.startswith("Added") else B
wb.save(OUT)
print("saved")
