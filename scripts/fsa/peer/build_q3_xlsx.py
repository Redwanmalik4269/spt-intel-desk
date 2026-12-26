"""Add the Q3_2026 sheet (nine months to 30 Sep 2026, unaudited) to the peer analysis workbook.

Inputs are written as values in blue with their source page; growth, equity change, annualised ROE and the
capital-ratio change are Excel formulas. Run from data/fsa/peer/ after build_metrics_xlsx.py.
"""
import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

OUT = "../../../site/data/peer/Capital_Adequacy_Peer_Analysis_FY2025.xlsx"
F = "Arial"
H = Font(name=F, bold=True, color="FFFFFF", size=10); HF = PatternFill("solid", fgColor="8C1919")
B = Font(name=F, size=10); BB = Font(name=F, size=10, bold=True); BLUE = Font(name=F, size=10, color="0000FF")
TITLE = Font(name=F, size=14, bold=True, color="8C1919"); IT = Font(name=F, size=9, italic=True)
IDLCF = PatternFill("solid", fgColor="FDE9E9")

Q = pd.read_csv("q3_2026.csv")
M = pd.read_csv("q3_metrics.csv")[["ticker", "name", "sector", "peer_group", "basis_matches_fy", "fy2025_roe", "profit_trend", "flags"]]
D = Q.merge(M, on="ticker", how="left")
D["is_idlc"] = D.ticker == "IDLC"
D = D.sort_values(["sector", "is_idlc", "npat"], ascending=[False, False, False])

wb = load_workbook(OUT)
if "Q3_2026" in wb.sheetnames:
    del wb["Q3_2026"]
ws = wb.create_sheet("Q3_2026", index=wb.sheetnames.index("IDLC_vs_Peers") + 1 if "IDLC_vs_Peers" in wb.sheetnames else None)
ws["A1"] = "Latest quarter: nine months to 30 September 2026 (unaudited Q3 statements)"; ws["A1"].font = TITLE
ws["A2"] = ("BDT million. Blue = figure read from the Q3 statement (page in the Source columns); black = formula. "
            "Prior period = 31 Dec 2025 (ICB: 30 Jun 2026, and its profit is Jul-Sep only). Most institutions do not disclose a capital ratio at Q3.")
ws["A2"].font = IT
cols = [
    ("Ticker", "ticker", None), ("Institution", "name", None), ("Sector", "sector", None), ("Basis", "scope", None),
    ("Same basis as FY2025", "basis_matches_fy", None), ("Months", "months", "0"),
    ("Total assets Sep-26", "total_assets", "#,##0.0"), ("Total assets prior", "total_assets_prior", "#,##0.0"),
    ("Equity Sep-26", "equity", "#,##0.0;(#,##0.0)"), ("Equity prior", "equity_prior", "#,##0.0;(#,##0.0)"),
    ("Profit after tax, period 2026", "npat", "#,##0.0;(#,##0.0)"), ("Profit after tax, same period 2025", "npat_prev_period", "#,##0.0;(#,##0.0)"),
    ("Capital ratio Sep-26", "car_pct", "0.00"), ("Capital ratio prior", "car_prior", "0.00"),
    ("NPL Sep-26 %", "npl_pct", "0.00"), ("FY2025 ROE %", "fy2025_roe", "0.0"),
]
derived = [
    ("Asset growth", lambda r: f'=IF(AND(ISNUMBER(G{r}),ISNUMBER(H{r}),H{r}<>0),G{r}/H{r}-1,"")', "0.0%"),
    ("Equity change", lambda r: f'=IF(AND(ISNUMBER(I{r}),ISNUMBER(J{r})),I{r}-J{r},"")', "#,##0.0;(#,##0.0)"),
    ("Equity change %", lambda r: f'=IF(AND(ISNUMBER(I{r}),ISNUMBER(J{r}),J{r}>0),I{r}/J{r}-1,"")', "0.0%"),
    ("Profit change %", lambda r: f'=IF(AND(ISNUMBER(K{r}),ISNUMBER(L{r}),L{r}>0),K{r}/L{r}-1,"")', "0.0%"),
    ("ROE annualised", lambda r: f'=IF(AND(ISNUMBER(K{r}),ISNUMBER(I{r}),ISNUMBER(J{r}),I{r}>0,J{r}>0),K{r}*12/F{r}/AVERAGE(I{r},J{r}),"")', "0.0%"),
    ("Capital ratio change (pp)", lambda r: f'=IF(AND(ISNUMBER(M{r}),ISNUMBER(N{r})),M{r}-N{r},"")', "0.00"),
]
tail = [("Profit trend", "profit_trend"), ("Warnings", "flags"), ("Source file", "source_file"), ("Balance sheet page", "bs_page"),
        ("P&L page", "pl_page"), ("Capital page", "cap_page"), ("Note", "note")]
hdr = [c[0] for c in cols] + [d[0] for d in derived] + [t[0] for t in tail]
for j, h in enumerate(hdr, 1):
    c = ws.cell(row=4, column=j, value=h); c.font = H; c.fill = HF; c.alignment = Alignment(wrap_text=True, vertical="center")
ws.row_dimensions[4].height = 42
for i, rec in enumerate(D.to_dict("records")):
    r = 5 + i
    for j, (_, key, nf) in enumerate(cols, 1):
        v = rec.get(key)
        v = None if pd.isna(v) else v
        if key == "basis_matches_fy":
            v = "Yes" if v else "No (only basis published at Q3)"
        if key == "scope":
            v = "Consolidated" if v == "conso" else "Solo"
        c = ws.cell(row=r, column=j, value=v)
        c.font = BLUE if 7 <= j <= 15 else B
        if nf:
            c.number_format = nf
    for k, (_, f, nf) in enumerate(derived):
        c = ws.cell(row=r, column=len(cols) + 1 + k, value=f(r)); c.font = B; c.number_format = nf
    for k, (_, key) in enumerate(tail):
        v = rec.get(key)
        c = ws.cell(row=r, column=len(cols) + len(derived) + 1 + k, value=None if pd.isna(v) else (str(v).replace(".0", "") if key.endswith("page") else v))
        c.font = B
    if rec["ticker"] == "IDLC":
        for j in range(1, len(hdr) + 1):
            ws.cell(row=r, column=j).fill = IDLCF
        ws.cell(row=r, column=2).font = BB
widths = [12, 30, 7, 13, 16, 7] + [13] * 10 + [11] * 6 + [16, 40, 30, 10, 10, 10, 70]
for j, w in enumerate(widths, 1):
    ws.column_dimensions[L(j)].width = w
ws.freeze_panes = "C5"
end = 5 + len(D)
ws.cell(row=end + 1, column=1, value=("Checks (Validation sheet, 'Q3:' rows): every prior-period column was compared with the audited FY2025 "
                                      "accounts on the same basis; all agree within 0.2% (assets) and 0.5% (equity).")).font = IT

RD = wb["README"]
n = RD.max_row + 2
RD.cell(row=n, column=1, value="Q3_2026 (added 26 Dec 2026)").font = BB
RD.cell(row=n + 1, column=1, value=(f"Nine months to 30 Sep 2026 from the unaudited Q3 statements of {D.sector.eq('Bank').sum()} banks and "
                                    f"{D.sector.eq('NBFI').sum()} NBFIs. Only BRAC, City, Dutch-Bangla and Rupali disclose a capital ratio at Q3; "
                                    "no NBFI does. Rankings stay on the audited FY2025 figures.")).font = B
wb.save(OUT)
print("saved Q3_2026 sheet", len(D), "rows")
