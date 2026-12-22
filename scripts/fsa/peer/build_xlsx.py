"""Build the capital adequacy peer workbook from capital_tidy.csv / capital_latest.csv."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.comments import Comment

OUT = "../../../site/data/peer/Capital_Adequacy_Peer_Analysis_FY2025.xlsx"
T = pd.read_csv("capital_tidy.csv", dtype={"pdf_page": str})
LALL = pd.read_csv("capital_latest.csv", dtype={"pdf_page": str})
L = LALL[~LALL.stale].copy()
OLD = LALL[LALL.stale].copy()

F = "Arial"
H = Font(name=F, bold=True, color="FFFFFF", size=10)
HF = PatternFill("solid", fgColor="8C1919")
B = Font(name=F, size=10)
BB = Font(name=F, size=10, bold=True)
BLUE = Font(name=F, size=10, color="0000FF")
GREEN = Font(name=F, size=10, color="008000")
TITLE = Font(name=F, size=14, bold=True, color="8C1919")
YEL = PatternFill("solid", fgColor="FFFF00")
IDLCF = PatternFill("solid", fgColor="FDE9E9")
thin = Side(style="thin", color="BFBFBF")
PCT = '0.00%;(0.00%);"-"'
MN = '#,##0.0;(#,##0.0);"-"'

wb = Workbook()

def header(ws, row, cols, widths=None):
    for i, c in enumerate(cols, 1):
        x = ws.cell(row=row, column=i, value=c)
        x.font, x.fill = H, HF
        x.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    ws.row_dimensions[row].height = 42
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w

def fnum(v):
    return None if pd.isna(v) else float(v)

# ---------------- Assumptions ----------------
A = wb.active
A.title = "Assumptions"
A["A1"] = "Regulatory requirements used in this workbook"; A["A1"].font = TITLE
rows = [
    ("Bank: minimum CRAR", 0.10, "BRPD circular 18 (21 Dec 2014), Basel III; stated in EBL 2025 AR p274, BRAC 2025 AR p437"),
    ("Bank: capital conservation buffer", 0.025, "Same source"),
    ("Bank: required CRAR incl. buffer", "=B3+B4", "Minimum + buffer"),
    ("Bank: minimum CET1 ratio", 0.045, "BRAC 2025 AR p437"),
    ("Bank: required CET1 incl. buffer", "=B6+B4", "Minimum CET1 + buffer"),
    ("Bank: minimum Tier 1 ratio", 0.06, "BRAC 2025 AR p437"),
    ("NBFI: minimum CAR", 0.10, "DFIM circular 14 (28 Dec 2011), CAMD for FIs; IDLC 2025 AR p170, IPDC 2025 AR p285"),
    ("NBFI: minimum capital floor (BDT mn)", 1000, "Required capital = higher of 10% of RWA or Tk 100 crore; NHFIL 2025 AR p158, FIRSTFIN 2025 AR p104"),
]
header(A, 2, ["Parameter", "Value", "Source / note"], [40, 12, 100])
for i, (k, v, s) in enumerate(rows, 3):
    A.cell(row=i, column=1, value=k).font = B
    c = A.cell(row=i, column=2, value=v)
    c.font = BLUE if not str(v).startswith("=") else B
    c.number_format = "0.00%" if "floor" not in k else "#,##0"
    if not str(v).startswith("="):
        c.fill = YEL
    A.cell(row=i, column=3, value=s).font = B
A["A13"] = "Yellow cells are the inputs: change them and every required-capital, shortfall and status formula updates."
A["A13"].font = Font(name=F, size=10, italic=True)
REQ_B, MIN_B, CET1_B, MIN_N, FLOOR_N = "Assumptions!$B$5", "Assumptions!$B$3", "Assumptions!$B$7", "Assumptions!$B$9", "Assumptions!$B$10"

# ---------------- Capital_Data ----------------
D = wb.create_sheet("Capital_Data")
cols = ["Ticker", "Institution", "Sector", "Peer group", "FY", "Scope", "Tier 1 (BDT mn)", "Tier 2 (BDT mn)",
        "Total capital (BDT mn)", "RWA (BDT mn)", "CRAR reported", "CRAR recalculated", "Difference (pp)",
        "Tier 1 ratio", "CET1 ratio", "Required ratio", "Required capital (BDT mn)", "Surplus / (shortfall) vs required (BDT mn)",
        "Capital needed to comply (BDT mn)", "Status", "Forbearance / deferral noted", "Source file", "PDF page", "Notes"]
header(D, 1, cols, [12, 26, 7, 20, 6, 7, 13, 12, 14, 14, 10, 11, 10, 9, 9, 9, 14, 16, 14, 16, 11, 44, 10, 70])
T = T.sort_values(["sector", "ticker", "fy", "scope"], ascending=[True, True, False, False]).reset_index(drop=True)
for i, r in T.iterrows():
    n = i + 2
    vals = [r.ticker, r["name"], r.sector, r.peer_group, str(int(r.fy)), r.scope, fnum(r.tier1), fnum(r.tier2),
            fnum(r.total_capital), fnum(r.rwa), None if pd.isna(r.car_pct) else r.car_pct / 100]
    for j, v in enumerate(vals, 1):
        c = D.cell(row=n, column=j, value=v); c.font = BLUE if j >= 7 else B
        if j in (7, 8, 9, 10): c.number_format = MN
        if j == 11: c.number_format = PCT
    D.cell(row=n, column=12, value=f'=IF(AND(ISNUMBER(I{n}),ISNUMBER(J{n}),J{n}<>0),I{n}/J{n},"")').number_format = PCT
    D.cell(row=n, column=13, value=f'=IF(AND(ISNUMBER(K{n}),ISNUMBER(L{n})),(L{n}-K{n})*100,"")').number_format = '0.00;(0.00);"-"'
    for j, v in ((14, r.tier1_ratio_pct), (15, r.cet1_ratio_pct)):
        c = D.cell(row=n, column=j, value=None if pd.isna(v) else v / 100); c.font = BLUE; c.number_format = PCT
    D.cell(row=n, column=16, value=f'=IF(C{n}="Bank",{REQ_B},{MIN_N})').number_format = PCT
    D.cell(row=n, column=17, value=f'=IF(ISNUMBER(J{n}),IF(C{n}="Bank",J{n}*{REQ_B},MAX(J{n}*{MIN_N},{FLOOR_N})),"")').number_format = MN
    D.cell(row=n, column=18, value=f'=IF(AND(ISNUMBER(I{n}),ISNUMBER(Q{n})),I{n}-Q{n},"")').number_format = MN
    D.cell(row=n, column=19, value=f'=IF(ISNUMBER(R{n}),MAX(0,-R{n}),"")').number_format = MN
    D.cell(row=n, column=20, value=(f'=IF(NOT(ISNUMBER(K{n})),"n/a",IF(K{n}<0,"Negative capital",'
                                     f'IF(K{n}<IF(C{n}="Bank",{MIN_B},{MIN_N}),"Below minimum",IF(K{n}<P{n},"Below buffer","Compliant"))))'))
    D.cell(row=n, column=21, value="Yes" if r.forbearance_flag else "")
    D.cell(row=n, column=22, value=r.source_file); D.cell(row=n, column=23, value=str(r.pdf_page))
    D.cell(row=n, column=24, value=None if pd.isna(r.notes) else r.notes)
    for j in range(12, 25):
        D.cell(row=n, column=j).font = B
last = len(T) + 1
D.freeze_panes = "C2"
tab = Table(displayName="CapitalData", ref=f"A1:X{last}")
tab.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
D.add_table(tab)
red = PatternFill("solid", fgColor="F8CBAD"); amber = PatternFill("solid", fgColor="FFE699"); green = PatternFill("solid", fgColor="C6EFCE")
for rng in (f"T2:T{last}",):
    D.conditional_formatting.add(rng, FormulaRule(formula=['OR(T2="Negative capital",T2="Below minimum")'], fill=red))
    D.conditional_formatting.add(rng, FormulaRule(formula=['T2="Below buffer"'], fill=amber))
    D.conditional_formatting.add(rng, FormulaRule(formula=['T2="Compliant"'], fill=green))
D.conditional_formatting.add(f"M2:M{last}", FormulaRule(formula=['AND(ISNUMBER(M2),ABS(M2)>0.15)'], fill=amber))

# ---------------- Peer ranking sheets ----------------
def peer_sheet(name, sector, title, note):
    S = wb.create_sheet(name)
    S["A1"] = title; S["A1"].font = TITLE
    S["A2"] = note; S["A2"].font = Font(name=F, size=9, italic=True)
    cols = ["Rank", "Ticker", "Institution", "Peer group", "Latest FY", "Scope", "Total capital (BDT mn)", "RWA (BDT mn)",
            "CRAR (latest)", "CRAR prior year", "Change (pp)", "CRAR consolidated", "Tier 1 ratio", "CET1 ratio",
            "Required ratio", "Headroom vs required (pp)", "Surplus / (shortfall) (BDT mn)", "Status", "Forbearance noted", "Source", "Notes"]
    header(S, 4, cols, [6, 12, 28, 20, 8, 7, 14, 14, 10, 10, 9, 11, 9, 9, 9, 11, 15, 16, 10, 40, 60])
    d = L[L.sector == sector].sort_values("car_pct", ascending=False).reset_index(drop=True)
    first = 5
    for i, r in d.iterrows():
        n = first + i
        v = [None, r.ticker, r["name"], r.peer_group, str(int(r.latest_fy)), r.scope, fnum(r.total_capital), fnum(r.rwa),
             r.car_pct / 100, None if pd.isna(r.car_prev) else r.car_prev / 100, None,
             None if pd.isna(r.car_conso) else r.car_conso / 100,
             None if pd.isna(r.tier1_ratio_pct) else r.tier1_ratio_pct / 100,
             None if pd.isna(r.cet1_ratio_pct) else r.cet1_ratio_pct / 100]
        for j, x in enumerate(v, 1):
            c = S.cell(row=n, column=j, value=x); c.font = BLUE if j >= 7 else B
            if j in (7, 8): c.number_format = MN
            if j in (9, 10, 12, 13, 14): c.number_format = PCT
        S.cell(row=n, column=1, value=f"=RANK(I{n},$I${first}:$I${first+len(d)-1},0)").font = B
        S.cell(row=n, column=11, value=f'=IF(ISNUMBER(J{n}),(I{n}-J{n})*100,"")').number_format = '0.00;(0.00);"-"'
        req = REQ_B if sector == "Bank" else MIN_N
        S.cell(row=n, column=15, value=f"={req}").number_format = PCT
        S.cell(row=n, column=16, value=f"=(I{n}-O{n})*100").number_format = '0.00;(0.00);"-"'
        reqcap = f"H{n}*{REQ_B}" if sector == "Bank" else f"MAX(H{n}*{MIN_N},{FLOOR_N})"
        S.cell(row=n, column=17, value=f'=IF(AND(ISNUMBER(G{n}),ISNUMBER(H{n})),G{n}-{reqcap},"")').number_format = MN
        mn = MIN_B if sector == "Bank" else MIN_N
        S.cell(row=n, column=18, value=f'=IF(I{n}<0,"Negative capital",IF(I{n}<{mn},"Below minimum",IF(I{n}<O{n},"Below buffer","Compliant")))')
        S.cell(row=n, column=19, value="Yes" if r.forbearance_flag else "")
        S.cell(row=n, column=20, value=f"{r.source_file} p{r.pdf_page}")
        S.cell(row=n, column=21, value=None if pd.isna(r.notes) else r.notes)
        for j in (1, 11, 15, 16, 17, 18, 19, 20, 21):
            S.cell(row=n, column=j).font = B
        if r.ticker == "IDLC":
            for j in range(1, 22):
                S.cell(row=n, column=j).fill = IDLCF
                S.cell(row=n, column=j).font = Font(name=F, size=10, bold=True, color=S.cell(row=n, column=j).font.color)
    end = first + len(d) - 1
    rng = f"R{first}:R{end}"
    S.conditional_formatting.add(rng, FormulaRule(formula=[f'OR(R{first}="Negative capital",R{first}="Below minimum")'], fill=red))
    S.conditional_formatting.add(rng, FormulaRule(formula=[f'R{first}="Below buffer"'], fill=amber))
    S.conditional_formatting.add(rng, FormulaRule(formula=[f'R{first}="Compliant"'], fill=green))
    S.freeze_panes = "D5"
    # summary block
    s0 = end + 3
    S.cell(row=s0, column=2, value="Summary").font = BB
    labels = [("Institutions", f"=COUNTA(B{first}:B{end})", "0"),
              ("Compliant", f'=COUNTIF(R{first}:R{end},"Compliant")', "0"),
              ("Below buffer", f'=COUNTIF(R{first}:R{end},"Below buffer")', "0"),
              ("Below minimum", f'=COUNTIF(R{first}:R{end},"Below minimum")', "0"),
              ("Negative capital", f'=COUNTIF(R{first}:R{end},"Negative capital")', "0"),
              ("Median CRAR", f"=MEDIAN(I{first}:I{end})", PCT),
              ("Total shortfall of non-compliant (BDT mn)", f'=-SUMIF(Q{first}:Q{end},"<0")', MN),
              ("Total surplus of compliant (BDT mn)", f'=SUMIF(Q{first}:Q{end},">0")', MN)]
    for k, (lab, f, fmt) in enumerate(labels, 1):
        S.cell(row=s0 + k, column=2, value=lab).font = B
        c = S.cell(row=s0 + k, column=4, value=f); c.number_format = fmt; c.font = BB
    return S, first, end, d

SB, fb, eb, db = peer_sheet("Banks_Peer", "Bank", "Banks: capital adequacy, latest audited year (solo basis, consolidated where solo not disclosed)",
                            "Required CRAR = 10% minimum + 2.5% capital conservation buffer (Assumptions sheet). BDT mn. Sorted by latest CRAR.")
SN, fn, en, dn = peer_sheet("NBFI_Peer", "NBFI", "NBFIs: capital adequacy, latest audited year (solo basis, consolidated where solo not disclosed)",
                            "Required CAR = 10% of RWA; required capital is the higher of 10% of RWA or Tk 100 crore. BDT mn. Sorted by latest CAR.")

def bar(S, first, end, title, anchor, height=12):
    ch = BarChart(); ch.type = "bar"; ch.style = 10; ch.title = title
    ch.y_axis.title = "CRAR"; ch.y_axis.number_format = "0%"
    data = Reference(S, min_col=9, min_row=first - 1, max_row=end)
    cats = Reference(S, min_col=2, min_row=first, max_row=end)
    ch.add_data(data, titles_from_data=True); ch.set_categories(cats)
    ch.legend = None; ch.roundedCorners = False
    ch.x_axis.delete = False; ch.y_axis.delete = False
    ch.x_axis.scaling.orientation = "maxMin"
    ch.height, ch.width = height, 18
    ch.title.overlay = False
    S.add_chart(ch, anchor)

bar(SB, fb, eb, "Banks: latest CRAR (required 12.5%)", f"W4", 16)
# NBFI chart: only those with CAR >= -50% keeps the scale readable; full list in the table
bar(SN, fn, fn + int((dn.car_pct >= 0).sum()) - 1, "NBFIs with positive CAR (required 10%)", "W4", 9)

# ---------------- IDLC vs peers ----------------
P = wb.create_sheet("IDLC_vs_Peers")
P["A1"] = "IDLC vs core NBFI peers: CAR trend (company/solo and group/consolidated)"; P["A1"].font = TITLE
P["A2"] = "Values link to Capital_Data where available (green = cross-sheet link). Blank = not disclosed in the reports collected."; P["A2"].font = Font(name=F, size=9, italic=True)
peers = ["IDLC", "IPDC", "DBH", "UNITEDFIN", "LANKABAFIN", "NHFIL"]
years = [2021, 2022, 2023, 2024, 2025, 2026]
pyears = [2021, 2022, 2023, 2024, 2025]
hdr = ["Ticker", "Institution", "Scope"] + [str(y) for y in pyears] + ["Change 2024-25 (pp)", "Total capital 2025 (BDT mn)", "Surplus vs required 2025 (BDT mn)"]
header(P, 4, hdr, [12, 26, 8, 9, 9, 9, 9, 9, 12, 14, 16])
key = {(r.ticker, int(r.fy), r.scope): i + 2 for i, r in T.iterrows()}
row = 5
for t in peers:
    for sc in ("solo", "conso"):
        if not any((t, y, sc) in key for y in pyears):
            continue
        P.cell(row=row, column=1, value=t).font = B
        P.cell(row=row, column=2, value=L[L.ticker == t]["name"].iloc[0] if (L.ticker == t).any() else t).font = B
        P.cell(row=row, column=3, value=sc).font = B
        for k, y in enumerate(pyears):
            if (t, y, sc) in key:
                c = P.cell(row=row, column=4 + k, value=f"=Capital_Data!K{key[(t, y, sc)]}")
                c.font = GREEN; c.number_format = PCT
        P.cell(row=row, column=9, value=f'=IF(AND(ISNUMBER(H{row}),ISNUMBER(G{row})),(H{row}-G{row})*100,"")').number_format = '0.00;(0.00);"-"'
        if (t, 2025, sc) in key:
            c = P.cell(row=row, column=10, value=f"=Capital_Data!I{key[(t, 2025, sc)]}"); c.font = GREEN; c.number_format = MN
            c = P.cell(row=row, column=11, value=f"=Capital_Data!R{key[(t, 2025, sc)]}"); c.font = GREEN; c.number_format = MN
        if t == "IDLC":
            for j in range(1, 12):
                P.cell(row=row, column=j).fill = IDLCF
        row += 1
ch = BarChart(); ch.type = "col"; ch.title = "CAR 2024 vs 2025 (solo)"; ch.style = 10
solo_rows = [r for r in range(5, row) if P.cell(row=r, column=3).value == "solo"]
# build a compact helper block for the chart
hb = row + 2
P.cell(row=hb, column=1, value="Chart data (solo)").font = BB
P.cell(row=hb + 1, column=1, value="Ticker").font = BB
P.cell(row=hb + 1, column=2, value="2024").font = BB
P.cell(row=hb + 1, column=3, value="2025").font = BB
for k, r in enumerate(solo_rows):
    P.cell(row=hb + 2 + k, column=1, value=f"=A{r}")
    P.cell(row=hb + 2 + k, column=2, value=f'=IF(ISNUMBER(G{r}),G{r},0)').number_format = PCT
    P.cell(row=hb + 2 + k, column=3, value=f'=IF(ISNUMBER(H{r}),H{r},0)').number_format = PCT
data = Reference(P, min_col=2, max_col=3, min_row=hb + 1, max_row=hb + 1 + len(solo_rows))
cats = Reference(P, min_col=1, min_row=hb + 2, max_row=hb + 1 + len(solo_rows))
ch.add_data(data, titles_from_data=True); ch.set_categories(cats)
ch.y_axis.number_format = "0%"; ch.roundedCorners = False; ch.legend.overlay = False; ch.title.overlay = False
ch.x_axis.delete = False; ch.y_axis.delete = False; ch.height, ch.width = 8, 16
P.add_chart(ch, "M4")

# ---------------- Trend ----------------
TR = wb.create_sheet("Trend")
TR["A1"] = "CRAR / CAR by year (solo; consolidated where solo not available)"; TR["A1"].font = TITLE
TR["A2"] = "Links to Capital_Data. FY2021-FY2023 are only filled where a report's five-year table or prior-year column disclosed them."; TR["A2"].font = Font(name=F, size=9, italic=True)
header(TR, 4, ["Ticker", "Institution", "Sector", "Scope"] + [str(y) for y in years], [12, 28, 8, 8, 9, 9, 9, 9, 9, 9])
row = 5
for _, r in LALL.sort_values(["sector", "car_pct"], ascending=[True, False]).iterrows():
    sc = r.scope
    TR.cell(row=row, column=1, value=r.ticker).font = B
    TR.cell(row=row, column=2, value=r["name"]).font = B
    TR.cell(row=row, column=3, value=r.sector).font = B
    TR.cell(row=row, column=4, value=sc).font = B
    for k, y in enumerate(years):
        if (r.ticker, y, sc) in key:
            c = TR.cell(row=row, column=5 + k, value=f"=Capital_Data!K{key[(r.ticker, y, sc)]}"); c.font = GREEN; c.number_format = PCT
    row += 1
TR.freeze_panes = "E5"

# ---------------- Older data ----------------
O = wb.create_sheet("Older_Data")
O["A1"] = "Listed institutions whose latest report in the folder is older than FY2024 (not ranked)"; O["A1"].font = TITLE
O["A2"] = "Shown for completeness; their current position may differ materially."; O["A2"].font = Font(name=F, size=9, italic=True)
header(O, 4, ["Ticker", "Institution", "Sector", "Latest FY", "Scope", "Total capital (BDT mn)", "RWA (BDT mn)", "Ratio", "Status", "Source", "Notes"], [12, 30, 8, 9, 7, 14, 14, 10, 16, 40, 70])
for k, (_, r) in enumerate(OLD.sort_values(["sector", "car_pct"], ascending=[True, False]).iterrows()):
    n = 5 + k
    vals = [r.ticker, r["name"], r.sector, str(int(r.latest_fy)), r.scope, fnum(r.total_capital), fnum(r.rwa), r.car_pct / 100, r.status, f"{r.source_file} p{r.pdf_page}", r.notes]
    for j, v in enumerate(vals, 1):
        c = O.cell(row=n, column=j, value=v); c.font = BLUE if j in (6, 7, 8) else B
        if j in (6, 7): c.number_format = MN
        if j == 8: c.number_format = PCT

# ---------------- Coverage status ----------------
CS = pd.read_csv("coverage_status.csv")
V = wb.create_sheet("Coverage_Status")
V["A1"] = "Coverage by institution"; V["A1"].font = TITLE
V["A2"] = "Full = latest report FY2025 (ICB: June 2026) with total capital, RWA, capital ratio, Tier 1 ratio (banks: CET1 too), plus prior-year capital, RWA and ratio."; V["A2"].font = Font(name=F, size=9, italic=True)
header(V, 4, ["Coverage", "Sector", "Ticker", "Institution", "Latest FY", "Latest ratio", "What is missing"], [12, 8, 12, 34, 9, 11, 70])
order = {"Full": 0, "Partial": 1, "Not covered": 2}
CS = CS.assign(o=CS.coverage.map(order)).sort_values(["o", "sector", "name"])
for k, (_, r) in enumerate(CS.iterrows()):
    n = 5 + k
    vals = [r.coverage, r.sector, r.ticker, r["name"], None if pd.isna(r.latest_fy) else str(int(r.latest_fy)), None if pd.isna(r.car) else r.car / 100, None if pd.isna(r.gaps) else r.gaps]
    for j, v in enumerate(vals, 1):
        c = V.cell(row=n, column=j, value=v); c.font = B
        if j == 6: c.number_format = PCT
    fill = green if r.coverage == "Full" else (amber if r.coverage == "Partial" else red)
    V.cell(row=n, column=1).fill = fill
V.freeze_panes = "A5"

# ---------------- Checks ----------------
C = wb.create_sheet("Data_Checks")
C["A1"] = "Data checks and caveats"; C["A1"].font = TITLE
header(C, 3, ["Ticker", "FY", "Scope", "CRAR reported", "CRAR recalculated", "Issue"], [12, 6, 8, 12, 14, 110])
row = 4
chk = T[T.check_flag | T.notes.fillna("").str.contains("derived|computed|scanned|assumed|CHECK", case=False)]
for _, r in chk.iterrows():
    n = key[(r.ticker, int(r.fy), r.scope)]
    C.cell(row=row, column=1, value=r.ticker); C.cell(row=row, column=2, value=str(int(r.fy))); C.cell(row=row, column=3, value=r.scope)
    c = C.cell(row=row, column=4, value=f"=Capital_Data!K{n}"); c.font = GREEN; c.number_format = PCT
    c = C.cell(row=row, column=5, value=f"=Capital_Data!L{n}"); c.font = GREEN; c.number_format = PCT
    C.cell(row=row, column=6, value=r.notes)
    row += 1

# ---------------- README ----------------
R = wb.create_sheet("README", 0)
R["A1"] = "Capital adequacy peer analysis: listed banks and NBFIs, Bangladesh (FY2024-FY2025)"; R["A1"].font = TITLE
lines = [
    "Prepared for SP&T, IDLC Finance PLC. Public data only: audited annual reports and Basel III / CAMD Pillar 3 disclosures.",
    "Sources: annual reports collected in E:\\Work\\IDLC\\Annual Statements, plus Pillar 3 disclosures from the SP&T intel desk collector (GitHub Release fsa-pdfs-2026q3) where a report was missing.",
    "Every row in Capital_Data names its source file and PDF page (page index in the PDF, not the printed page number).",
    "",
    "Sheets",
    "  Assumptions: regulatory requirements (inputs, yellow). All required-capital, shortfall and status formulas use these.",
    "  Banks_Peer / NBFI_Peer: one row per institution, latest audited year, ranked by ratio, with status, headroom and surplus/shortfall.",
    "  IDLC_vs_Peers: IDLC against IPDC, DBH, United Finance, LankaBangla and National Housing Finance, 2021-2025 where disclosed.",
    "  Trend: ratio by year for every institution.",
    "  Coverage_Status: every institution in the folder marked Full, Partial or Not covered, with what is missing.",
    "  Older_Data: Pubali, Union Bank, Prime Finance and Uttara Finance, whose latest report is older than FY2024 (not ranked).",
    "  Capital_Data: all extracted figures (one row per institution, year and scope), with recalculation check.",
    "  Data_Checks: rows where a figure was derived, read from a scanned page, or does not reconcile.",
    "",
    "Definitions",
    "  CRAR / CAR = total eligible regulatory capital / total risk-weighted assets (credit + market + operational).",
    "  Banks are judged against 12.5% (10% minimum + 2.5% conservation buffer). NBFIs against 10% (and Tk 100 crore minimum capital).",
    "  Status: Compliant = at or above requirement; Below buffer = above 10% but below 12.5% (banks); Below minimum = under 10%; Negative capital = eligible capital below zero.",
    "  Solo = the company alone; consolidated = group. Ranking uses solo where disclosed.",
    "",
    "Important caveats",
    "  Reported ratios include Bangladesh Bank forbearance where granted (provision deferrals not deducted from capital). Rows marked 'Forbearance noted' would be weaker without it.",
    "  Blue = figure typed from the report; black = formula; green = link to another sheet.",
    "  Not covered (no report available): Shahjalal Islami, Southeast and NRBC (empty folders, nothing on the collector release).",
    "  ICB has a June year-end: 2025 = FY2024-25 (to 30 June 2025), 2026 = FY2025-26.",
    "  EXIM, First Security, Social Islami and Union Bank were merged into the state-owned Sammilito Islami Bank (operating as one entity from August 2026); their FY2024 figures are historical.",
]
for i, t in enumerate(lines, 3):
    c = R.cell(row=i, column=1, value=t); c.font = BB if t in ("Sheets", "Definitions", "Important caveats") else B
R.column_dimensions["A"].width = 150
# Coverage summary on README (formulas count the rows on the other sheets)
cr = len(lines) + 5
R.cell(row=cr, column=1, value="Coverage").font = BB
hdrs = ["", "In folder", "Ranked (FY2024-26)", "Older data only", "Not covered"]
for j, h in enumerate(hdrs, 1):
    c = R.cell(row=cr + 1, column=j, value=h); c.font = H; c.fill = HF
nb, nn = len(db), len(dn)
ob, on = int((OLD.sector == "Bank").sum()), int((OLD.sector == "NBFI").sum())
rows_cov = [("Banks", f"=C{cr+2}+D{cr+2}+E{cr+2}", f"=COUNTA(Banks_Peer!B{fb}:B{eb})", f'=COUNTIF(Older_Data!C5:C50,"Bank")', 3),
            ("NBFIs", f"=C{cr+3}+D{cr+3}+E{cr+3}", f"=COUNTA(NBFI_Peer!B{fn}:B{en})", f'=COUNTIF(Older_Data!C5:C50,"NBFI")', 0),
            ("Total", f"=SUM(B{cr+2}:B{cr+3})", f"=SUM(C{cr+2}:C{cr+3})", f"=SUM(D{cr+2}:D{cr+3})", f"=SUM(E{cr+2}:E{cr+3})")]
for i, rr in enumerate(rows_cov):
    for j, v in enumerate(rr, 1):
        c = R.cell(row=cr + 2 + i, column=j, value=v)
        c.font = BB if rr[0] == "Total" else (BLUE if j == 5 and i < 2 else B)
R.cell(row=cr + 5, column=1, value="Not covered = empty folders (NRBC, Shahjalal Islami, Southeast), typed in blue. Older data = latest report before FY2024 (Pubali, Union Bank, Prime Finance, Uttara Finance).").font = Font(name=F, size=9, italic=True)
for col, w in zip("BCDE", (12, 18, 16, 13)):
    R.column_dimensions[col].width = w


for ws in wb.worksheets:
    ws.sheet_view.showGridLines = False if ws.title in ("README",) else True
import os
os.makedirs(os.path.dirname(OUT), exist_ok=True)
wb.save(OUT)
print("saved", OUT, len(T), "rows")
