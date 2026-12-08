"""Global economy and commodity collectors, and the USD/BDT view."""
from datetime import date

import pytest

from parsers import global_eia, global_fred, global_pinksheet
from parsers.base import LayoutChanged
from pipeline import global_view


def test_fred_csv_skips_missing_and_checks_series():
    text = "observation_date,DGS2\n2026-12-03,4.86\n2026-12-04,.\n2026-12-07,\n"
    assert global_fred.parse_csv(text, "DGS2") == [(date(2026, 12, 3), 4.86)]
    with pytest.raises(LayoutChanged):
        global_fred.parse_csv(text, "DGS10")


def test_eia_rows_need_matching_sourcekey():
    rows = [["Back to Contents", "x"], ["Sourcekey", "RBRTE"], ["Date", "Brent"], [46356.0, 99.13], [46357.0, ""]]
    assert global_eia.parse_rows(rows, "RBRTE") == [(date(2026, 11, 30), 99.13)]
    with pytest.raises(LayoutChanged):
        global_eia.parse_rows(rows, "RWTC")


def test_pinksheet_checks_name_and_unit():
    rows = [("Pink Sheet", None, None), ("Updated on December 02, 2026", None, None),
            (None, "Crude oil, Brent", "Urea "), (None, "($/bbl)", "($/mt)"), ("2026M11", 95.3, "…")]
    series = {"wb_brent": "Crude oil, Brent", "wb_urea": "Urea"}
    units = {"wb_brent": "usd_per_bbl", "wb_urea": "usd_per_mt"}
    points, release = global_pinksheet.parse_rows(rows, series, units)
    assert points == [("wb_brent", date(2026, 11, 30), 95.3)] and release == date(2026, 12, 2)
    with pytest.raises(LayoutChanged):
        global_pinksheet.parse_rows(rows, series, {**units, "wb_urea": "usd_per_kg"})


def test_view_converts_to_bdt_and_leaves_blank_without_rate():
    item = {"indicator_id": "wb_urea", "name": "Urea", "unit": "usd_per_mt", "decimals": 2, "frequency": "monthly",
            "period_date": "2026-10-31", "value": 500.0, "status": "VERIFIED", "source_url": "u", "retrieved_at": "r"}
    fx = {"indicator_id": "fx_usd_bdt_war", "value": 125.0, "period_date": "2026-12-03", "status": "VERIFIED",
          "source_url": "u"}
    series = {"wb_urea": {"points": [["2025-10-31", 400.0], ["2026-09-30", 450.0], ["2026-10-31", 500.0]]},
              "nsdp_exr_enda_xdc_usd_rate": {"points": [["2025-10-31", 120.0], ["2026-10-31", 123.0]]}}
    out = global_view.build(series, [item, fx], date(2026, 12, 8))
    row = next(r for g in out["groups"] for r in g["rows"] if r["indicator_id"] == "wb_urea")
    assert row["bdt_value"] == 62500.0
    assert row["change_12m"] == 25.0 and row["change_1m"] == 11.11
    assert row["bdt_change_12m"] == round((500 * 123 / (400 * 120) - 1) * 100, 2)
    del series["nsdp_exr_enda_xdc_usd_rate"]
    out = global_view.build(series, [item, fx], date(2026, 12, 8))
    row = next(r for g in out["groups"] for r in g["rows"] if r["indicator_id"] == "wb_urea")
    assert row["bdt_change_12m"] is None
