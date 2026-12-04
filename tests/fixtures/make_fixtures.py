"""Generate the PDF/Excel test fixtures and the URL -> file index.

    python tests/fixtures/make_fixtures.py

All numbers marked TEST-ONLY are invented. See README.md in this folder.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent


def pdf(path: Path, pages: list[list[str]]) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    for lines in pages:
        y = 800
        c.setFont("Helvetica", 9)
        for line in lines:
            c.drawString(40, y, line)
            y -= 14
        c.showPage()
    c.save()


def remittance_pdf() -> None:
    fy26 = [2478, 2422, 2686, 2562, 2890, 3220, 2980, 2730, 3190, 2950, 3010]  # Jul-Oct real (MEI); rest TEST-ONLY
    fy26.append(35589 - sum(fy26))                                              # FY26 total 35589 (MEI)
    fy27 = [2859, 2968, 2766, 2874, 2700]                                       # Jul-Oct real (MEI); Nov TEST-ONLY
    pdf(HERE / "premittances.pdf", [
        ["Workers' Remittance during the month of November, 2026",
         "Statistics Department (BOP Division), Bangladesh Bank      (In million USD)",
         "State Owned Commercial Banks  October, 2026  01-07, November, 2026  01-30, November, 2026",
         "1 Agrani Bank PLC 209.27 95.77 55.27 34.78 19.88 205.69",
         "Sub Total 503.48 187.37 123.14 79.00 80.85 470.37"],
        ["Month-wise Workers' Remittance (In million USD)   [TEST-ONLY layout reconstruction]",
         "Year Jul Aug Sept Oct Nov Dec Jan Feb Mar Apr May Jun Total",
         "2026-27 " + " ".join(f"{v:.2f}" for v in fy27) + f" {sum(fy27):.2f}",
         "2025-26 " + " ".join(f"{v:.2f}" for v in fy26) + f" {sum(fy26):.2f}",
         "2019-20 1000.00 1000.00 5000.00"],   # TEST-ONLY malformed row -> must be FLAGGED
    ])


def mei_pdf(name: str, month: str, cpi_rows: list[str], yield_rows: list[str], rem_rows: list[str]) -> None:
    toc = ["Major Economic Indicators: Monthly Update", f"Volume 10/2026 {month} 2026", "Contents",
           "1. Money and Credit Developments 2", "4.1. Monthly Weighted Average Yields/Rates 6",
           "4.2. Interest Rate Spread 7", "7.1. Consumer Price Index (FY22 = 100) and Rate of Inflation 13",
           "7.2. Wage Rate Index (FY22 = 100) and Growth Rate at National Level 14",
           "8. Industrial Production 15", "14.1. Inward Workers' Remittance Trend 24",
           "14.2. Remittance Inflow from Top Ten Source Countries 25",
           "15. Foreign Exchange Reserves of Bangladesh Bank and Commercial Banks 26"]
    money = ["1. Money and Credit Developments", "(BDT in crore)",
             "Particulars June 2025R September 2025R June 2026P September 2026P July-September FY26R July-September FY27P",
             "Broad money (A+B) 2174622 2189987 2416278 2474136 15365 57859",
             "(+6.95) (+8.14) (+11.11) (+12.97) (-40.99) (-52.50)",
             "i) Public Sector 400000 410000 430000 440000 1000 2000",
             "(+1.00) (+2.00) (+3.00) (+4.00) (+5.00) (+6.00)",
             "ii) Private Sector 1747687 1756089 1825963 1827942 8402 1979",
             "(+6.49) (+6.29) (+4.48) (+4.09) (+28.86) (+38.27)"]
    yields = ["4.1. Monthly Weighted Average Yields/Rates",
              "FRTB Policy Rate (Repo) SLF Rate SDF Rate Call Money Rate 14-Day 91-Day 182-Day 364-Day 2-Year 5-Year 10-Year 15-Year 20-Year 3-Year",
              *yield_rows, "4.2. Interest Rate Spread", "September 6.10 11.80 5.70"]
    prices = ["7.1. Consumer Price Index (FY22 = 100) and Rate of Inflation",
              "Twelve-month Average Point to Point", "Period General Food Non-food General Food Non-food",
              "FY25 131.62 10.03 133.16 10.70 130.37 9.47 133.85 8.48 133.10 7.39 134.45 9.37",
              "FY26 143.05 8.68 143.90 8.06 142.36 9.20 146.11 9.16 144.54 8.60 147.38 9.61",
              *cpi_rows,
              "7.2. Wage Rate Index (FY22 = 100) and Growth Rate at National Level   [TEST-ONLY rows]",
              "July 140.10 8.22", "August 141.00 8.05", "September 141.90 7.90", "October 142.80 7.63",
              "8. Industrial Production"]
    rem = ["14.1. Inward Workers' Remittance Trend", "FY24 FY25 FY26", "23912 30329 35589",
           "(+10.65) (+26.83) (+17.35)", "Month FY26R FY27P", *rem_rows,
           "14.2. Remittance Inflow from Top Ten Source Countries",
           "15.2. Gross Foreign Exchange Balance Held by Commercial Banks", "Month FY26 FY27P",
           "July 4267 3865", "August 4359 4138"]
    pdf(HERE / name, [toc, money + yields, prices, rem])


def met_xlsx() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "IA Money (TEST-ONLY)"
    ws.append(["Table IA: Selected Economic Indicators - SYNTHETIC TEST DATA, NOT REAL"])
    ws.append(["Period", "Broad money", "Reserve money", "Private credit", "Note"])
    ws.append(["", "(crore Tk)", "(crore Tk)", "(crore Tk)", ""])
    ws.append(["2024-25", 2174622, 413179, 1747687, "x"])
    ws.append(["2025-26", None, None, None, None])
    for i, mon in enumerate(["July", "August", "September", "October", "November", "December",
                             "January", "February", "March", "April", "May", "June"]):
        ws.append([mon, 2180000 + i * 10000, 415000 + i * 1000, 1750000 + i * 5000, "x"])
    ws2 = wb.create_sheet("XVI Call money (TEST-ONLY)")
    ws2.append(["Monthly average call money rate - SYNTHETIC TEST DATA"])
    ws2.append(["Month", "Rate (%)"])
    for m in range(1, 13):
        ws2.append([datetime(2025, m, 1), 9.0 + m / 10])
    wb.create_sheet("Notes").append(["no table here"])
    wb.save(HERE / "met.xlsx")


def bbs_xlsx() -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Table-1"
    ws.append(["Month: November 2026  (SYNTHETIC TEST DATA, NOT REAL)"])
    ws.append(["Group", "Index Nov-25", "Index Nov-26", "Inflation (%)"])
    ws.append(["General", 146.0, 157.97, 8.20])
    ws.append(["Food", 150.0, 160.65, 7.10])
    ws.append(["Non-food", 142.0, 155.49, 9.50])
    ws.append(["Wage Rate Index (national)", 139.0, 149.98, 7.90])
    wb.save(HERE / "bbs_nov2026.xlsx")


def main() -> None:
    remittance_pdf()
    mei_pdf("mei_2026_october.pdf", "October",
            cpi_rows=["July 144.00 8.66 144.72 8.02 143.41 9.20 148.21 8.32 148.26 7.16 148.18 9.28",
                      "August 144.96 8.66 145.56 7.97 144.48 9.23 151.64 8.26 153.98 7.02 149.73 9.32",
                      "September 145.95 8.65 146.44 7.93 145.55 9.26 153.33 8.34 156.04 7.22 151.13 9.30",
                      "October 146.94 8.66 147.24 7.86 146.70 9.32 156.13 8.27 159.02 6.40 153.78 9.89"],
            yield_rows=["October 8.83 8.10 8.30 8.41 8.21 8.34 9.18 9.32 9.31 9.13 9.50 11.00 7.50 8.60",
                        "September 8.90 8.20 8.40 8.50 8.30 8.40 9.20 9.35 9.33 9.15 9.50 11.00 13.00 8.70"],  # TEST-ONLY bad corridor
            rem_rows=["July 2478 2859", "August 2422 2968", "September 2686 2766", "October 2562 2874",
                      "10148 11466 (July-October)"])
    # September edition: CPI September shown as 8.36 (TEST-ONLY) so the October edition's 8.34 is a revision.
    mei_pdf("mei_2026_september.pdf", "September",
            cpi_rows=["July 144.00 8.66 144.72 8.02 143.41 9.20 148.21 8.32 148.26 7.16 148.18 9.28",
                      "August 144.96 8.66 145.56 7.97 144.48 9.23 151.64 8.26 153.98 7.02 149.73 9.32",
                      "September 145.95 8.65 146.44 7.93 145.55 9.26 153.36 8.36 156.04 7.22 151.13 9.30"],
            yield_rows=["September 8.90 8.20 8.40 8.50 8.30 8.40 9.20 9.35 9.33 9.15 9.50 11.00 7.50 8.70"],
            rem_rows=["July 2478 2859", "August 2422 2968", "September 2686 2766"])
    met_xlsx()
    bbs_xlsx()

    B = "https://www.bb.org.bd"
    index = {
        f"{B}/en/index.php": "home.html",
        f"{B}/en/index.php/econdata/exchangerate": "exchangerate.html",
        f"{B}/en/index.php/econdata/exchangerate_archive?select_year=2026": "fx_archive_2026.html",
        f"{B}/en/index.php/econdata/exchangerate_archive?select_year=2025": "HTTP 404",
        f"{B}/econdata/exchange_rate/exchange_rate_01_12_2026.xls": "fx_01_12_2026.xls.html",
        f"{B}/econdata/exchange_rate/exchange_rate_02_12_2026.xls": "HTTP 404",
        f"{B}/en/index.php/monetaryactivity/call_money_market": "call_money.html",
        f"{B}/en/index.php/econdata/intrate": "intrate.html",
        f"{B}/en/index.php/monetaryactivity/treasury": "treasury.html",
        f"{B}/en/index.php/econdata/intreserve": "intreserve.html",
        f"{B}/en/index.php/econdata/costofindex": "costofindex.html",
        f"{B}/econdata/provisionalwrem/premittances.pdf": "premittances.pdf",
        f"{B}/pub/monthly/selectedecooind/2026_september.pdf": "mei_2026_september.pdf",
        f"{B}/pub/monthly/selectedecooind/2026_october.pdf": "mei_2026_october.pdf",
        f"{B}/pub/monthly/selectedecooind/2026_november.pdf": "HTTP 404",
        f"{B}/pub/monthly/selectedecooind/2026_december.pdf": "HTTP 404",
        f"{B}/pub/monthly/econtrds/statisticaltable.xlsx": "met.xlsx",
        f"{B}/econdata/time_series_data1972-2024.xlsx": "met.xlsx",
        "https://bbs.portal.gov.bd/pages/static-pages/6922de7a933eb65569e1ae8f": "bbs_page.html",
        "https://bbs.portal.gov.bd/sites/default/files/files/nov2026.xlsx": "bbs_nov2026.xlsx",
    }
    # Real pages captured from a GitHub runner on 2026-12-04 (public Bangladesh Bank data).
    for f in sorted((HERE / "live").glob("*.html")):
        path = f.stem.replace("econdata_", "econdata/").replace("fxmarket_", "fxmarket/").replace("monetaryactivity_", "monetaryactivity/")
        path = path.replace("bop_remittance_1", "bop_remittance/1")
        index[f"{B}/en/index.php/{path}"] = f"live/{f.name}"
    for f in sorted((HERE / "live").glob("nsdp_*.xml")):
        index[f"{B}/econdata/nsdp/xml/bgd/{f.stem.replace('nsdp_', '')}_bgd.xml"] = f"live/{f.name}"
    (HERE / "index.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(index)} fixture mappings")


if __name__ == "__main__":
    main()
