"""Quarterly sector workbooks and the Sectors page figures."""
import io
import zipfile

import openpyxl
import pytest

from parsers import bb_sector_common as c
from parsers.base import LayoutChanged
from pipeline import sector_view


def _workbook(total=300.0, unit="(Taka in Lac )"):
    wb = openpyxl.Workbook()
    index = wb.active                      # the list of tables repeats titles and must be skipped
    index.append(["Table-2: Deposits by type", "All banks"])
    ws = wb.create_sheet("Table 2 ")
    for row in (["Table-2: Deposits distributed by types of accounts"], ["All banks"], [None, unit],
                [None, "As on 30-09-2026", None, None, None, "As on 30-06-2026"],
                ["Type", "No. of Accounts", "Amount", "%", "Avg", "No. of Accounts", "Amount", "%"],
                ["A. Current Deposit", 1, 100.0, 0, 0, 1, 90.0, 0],
                ["1. Without Interest", 1, 100.0, 0, 0, 1, 90.0, 0],
                ["B. Fixed\n   Deposits", 1, 200.0, 0, 0, 1, 180.0, 0],
                ["a. Less than 6 Months", 1, 200.0, 0, 0, "---", "---", "---"],
                ["GRAND TOTAL", 2, total, 1, 0, 2, 270.0, 1]):
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


SPEC = {"label": "Banks", "scope": "All banks", "tables": [{"number": 2, "prefix": "x_dep", "what": "deposits", "rows": {
    "fixed": ["Fixed", ["^fixed_deposits"]], "short": ["Short", ["^fixed_deposits", "^less_than_6"]]}}]}


def test_reads_both_quarters_by_row_hierarchy_and_skips_nil():
    out = {(i, d.isoformat()): v for i, _, d, v in c.parse_workbook(_workbook(), SPEC)}
    assert out == {("x_dep_fixed", "2026-09-30"): 200.0, ("x_dep_fixed", "2026-06-30"): 180.0,
                   ("x_dep_short", "2026-09-30"): 200.0}


def test_refuses_wrong_total_changed_unit_or_missing_row():
    with pytest.raises(LayoutChanged):
        c.parse_workbook(_workbook(total=500.0), SPEC)
    with pytest.raises(LayoutChanged):
        c.parse_workbook(_workbook(unit="(Taka in Crore)"), SPEC)
    spec = {**SPEC, "tables": [{**SPEC["tables"][0], "rows": {"g": ["Gone", ["^savings"]]}}]}
    with pytest.raises(LayoutChanged):
        c.parse_workbook(_workbook(), spec)


def test_picks_the_named_workbook_and_newest_link():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("d/NBFI STATISTICAL TABLE_June.xlsx", b"yes")
        z.writestr("d/List of Branches.xlsx", b"no")
    assert c.workbook_bytes(buf.getvalue(), "statistical table") == b"yes"
    html = b'<a href="a.pdf">p</a><a href="../../../../../../pub/new.rar">n</a><a href="../../pub/old.zip">o</a>'
    assert c.release_links(html, "https://x.org/en/index.php/p/2/14")[0] == "https://x.org/pub/new.rar"


def test_view_growth_and_share_only_on_matching_dates():
    s = lambda *pts: {"points": [[d, v, "VERIFIED", "s"] for d, v in pts]}
    series = {"sbs_loan_total": s(("2025-09-30", 800.0), ("2026-06-30", 900.0), ("2026-09-30", 1000.0)),
              "sbs_loan_industry": s(("2025-09-30", 400.0), ("2026-06-30", 360.0), ("2026-09-30", 500.0)),
              "nbfi_loan_total": s(("2026-06-30", 100.0)), "nbfi_loan_industry": s(("2026-06-30", 40.0))}
    out = sector_view.build(series)
    row = next(r for r in out["lending"] if r["key"] == "industry")
    assert row["bank"] == {"crore": 5.0, "status": "VERIFIED", "share": 50.0, "qoq": 38.89, "yoy": 25.0}
    assert row["nbfi"]["yoy"] is None and out["common_period"] == "2026-06-30"
    assert row["nbfi_share_of_both"] == 10.0          # 40 / (40 + 360), same quarter
    assert out["exports"] is None
