"""Global economy and commodity collectors, and the USD/BDT view."""
from datetime import date

import pytest

from parsers import bd_fuel_notice, global_eia, global_fred, global_pinksheet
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


NOTICE = ("তািরেখর ২৮.০০.০০০০.০০০.০২৬.০৭.০০১৭.২৬.২১৫ নং (cid:3)(cid:76)াপনমূেল (cid:55)ভা(cid:72)া পয(cid:63)ােয় িব(cid:77)য়মূল(cid:21) িডেজল ১৩৫.০০\n"
          "টাকা/িলটার, অকেটন ১৬৫.০০ টাকা/িলটার, (cid:55)পে(cid:58)াল ১৬০.০০ টাকা/িলটার এবং (cid:55)কেরািসন ১৫৫.০০ টাকা/িলটার-এ িনধ(cid:63)ারণ")


def test_fuel_notice_text_and_title():
    assert bd_fuel_notice.parse_notice_text(NOTICE) == {
        "bd_diesel_retail": 135.0, "bd_octane_retail": 165.0, "bd_petrol_retail": 160.0, "bd_kerosene_retail": 155.0}
    title = "ডিসেম্বর ২০২৬ মাসে জ্বালানি তেল (ডিজেল, অকটেন, পেট্রোল, কেরোসিন)-এর মূল্য পুনর্নির্ধারণ/সমন্বয়"
    assert bd_fuel_notice.notice_month(title) == date(2026, 12, 1)
    assert bd_fuel_notice.notice_month("জ্বালানি তেলের মূল্য পুনর্নির্ধারণ") is None


@pytest.mark.parametrize("bad", [
    NOTICE.replace("অকেটন", "x"),                           # name missing
    NOTICE + " ডিজেল ১১৫.০০ টাকা/লিটার",                     # old and new prices in one notice
    "no prices here"])
def test_fuel_notice_never_guesses(bad):
    with pytest.raises(LayoutChanged):
        bd_fuel_notice.parse_notice_text(bad)
