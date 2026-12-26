"""Capital adequacy peer analysis: the site export reads the hand-checked CSVs faithfully."""
import json
import math

import pandas as pd
import pytest

from pipeline import peer_view


@pytest.fixture(scope="module")
def peer():
    return peer_view.build()


def by(peer, ticker):
    return next(r for r in peer["institutions"] if r["ticker"] == ticker)


def test_builds_and_serialises_without_nan(peer):
    assert peer["available"] is True
    text = json.dumps(peer, allow_nan=False)  # NaN would break the browser's JSON parser
    assert "IDLC" in text


def test_one_row_per_institution_on_its_comparison_basis(peer):
    tickers = [r["ticker"] for r in peer["institutions"]]
    assert len(tickers) == len(set(tickers))
    m = pd.read_csv(peer_view.PEER / "metrics_inst.csv")
    assert len(tickers) == int(m.comparison_basis.astype(bool).sum())
    assert {r["sector"] for r in peer["institutions"]} == {"Bank", "NBFI"}


def test_idlc_matches_the_report(peer):
    r = by(peer, "IDLC")
    assert r["basis"] == "Solo" and r["fy"] == 2025
    assert r["car"] == 17.82 and r["car_other_basis"] == 22.3
    assert r["required_pct"] == 10.0 and r["status"] == "Compliant"
    assert "p170" in r["sources"]["capital"]


def test_every_ratio_has_a_source_page(peer):
    for r in peer["institutions"]:
        if r["car"] is not None:
            assert r["sources"]["capital"], r["ticker"]
            assert "p" in r["sources"]["capital"], r["ticker"]


def test_status_agrees_with_requirement(peer):
    req = peer["requirements"]
    for r in peer["institutions"]:
        q = req["bank" if r["sector"] == "Bank" else "nbfi"]
        if r["car"] is None:
            continue
        if r["car"] < 0:
            assert r["status"] == "Negative capital", r["ticker"]
        elif r["status"] == "Compliant":
            assert r["car"] >= q["required_pct"] - 1e-9 or r["surplus"] >= 0, r["ticker"]


def test_requirements_come_from_config(peer):
    assert peer["requirements"]["bank"]["required_pct"] == 12.5
    assert peer["requirements"]["bank"]["minimum_pct"] == 10.0
    assert peer["requirements"]["nbfi"]["required_pct"] == 10.0


def test_flags_rules():
    req = peer_view.requirements({"bank": {"required_crar_pct": 12.5, "min_crar_pct": 10, "required_cet1_pct": 7, "min_tier1_pct": 6,
                                           "min_leverage_pct": 3.75, "min_lcr_pct": 100, "min_nsfr_pct": 100},
                                  "nbfi": {"min_car_pct": 10, "min_tier1_pct": 5, "min_capital_floor_bdt_mn": 1000}})
    f = peer_view.flags({"car": 11.0, "leverage": 3.0, "npl": 12, "prov_short_mn": -5, "roe": -1}, True, req)
    assert f == ["Below 12.5% with buffer", "Leverage below 3.75%", "Provision shortfall not charged", "NPL above 10%", "Loss-making"]
    assert peer_view.flags({"car": -2}, False, req) == ["Negative capital"]
    assert peer_view.flags({"car": 15, "npl": 4}, False, req) == []


def test_adjusted_ratio_never_above_reported(peer):
    for r in peer["institutions"]:
        if r["car_adjusted"] is not None and r["car"] is not None:
            assert r["car_adjusted"] <= r["car"] + 1e-9, r["ticker"]


def test_validation_counts_add_up(peer):
    v = peer["validation"]
    assert v["pass"] + v["fail"] + v["na"] == v["checks"]
    assert len(v["fails"]) == v["fail"]
    assert all(f["explanation"] for f in v["fails"]), "every failed check needs an explanation"


def test_missing_inputs_mean_not_available(tmp_path):
    assert peer_view.build(peer_dir=tmp_path) == {"available": False}


def test_values_are_json_safe():
    assert peer_view._v(float("nan")) is None
    assert peer_view._v(1.23456) == 1.23
    assert peer_view._v(None) is None
    assert not math.isnan(peer_view._v(0.0))


# ---- Q3 2026 (nine months to 30 Sep 2026, unaudited) ----

def test_q3_rows_have_sources_and_period(peer):
    q3 = peer["q3"]["institutions"]
    assert len(q3) >= 40
    for r in q3:
        assert r["source"] and "p" in r["source"], r["ticker"]
        assert r["period_end"] == "2026-09-30"
        assert r["months"] in (3, 9)


def test_q3_idlc_matches_statement(peer):
    q = by(peer, "IDLC")["q3"]
    assert q["npat"] == 1419.3 and q["npat_prev"] == 1364.6
    assert q["equity"] == 17498.0 and q["equity_prior"] == 16727.8
    assert q["car"] is None  # IDLC does not disclose a capital ratio at Q3


def test_q3_comparatives_agree_with_audited_accounts():
    v = pd.read_csv(peer_view.PEER / "validation.csv", keep_default_na=False)
    q = v[v.check.str.startswith("Q3:")]
    assert len(q) > 0
    assert (q.result != "fail").all(), q[q.result == "fail"].to_dict("records")


def test_q3_capital_point_added_to_trend(peer):
    assert by(peer, "BRACBANK")["trend"]["Sep 2026"] == 15.76
    assert "Sep 2026" not in by(peer, "IDLC")["trend"]


def test_ncc_fy2025_balance_sheet_uses_2025_column():
    m = pd.read_csv(peer_view.PEER / "metrics_inst.csv")
    r = m[(m.ticker == "NCCBANK") & (m.scope == "solo")].iloc[0]
    assert r.total_assets == 398829.08 and r.equity == 30162.02


# ---- audit 26 Dec 2026: regressions for errors found in the full recheck ----

def test_uttara_solo_and_conso_not_swapped():
    r = pd.read_csv(peer_view.PEER / "records.csv")
    u = r[(r.ticker == "UTTARABANK") & (r.fy == 2025)].set_index("scope")
    assert u.loc["solo", "car_pct"] == 17.14 and u.loc["conso", "car_pct"] == 17.11


def test_sbac_deferral_counted(peer):
    s = by(peer, "SBACBANK")
    assert abs(s["deferral_mn"] - 10235.75) < 0.1 and s["car_adjusted"] < 12.5


def test_bay_leasing_ranked_on_labelled_solo_note(peer):
    b = by(peer, "BAYLEASING")
    assert b["basis"] == "Solo" and b["car"] == -31.43


def test_prior_year_leverage_is_not_the_consolidated_column():
    a = pd.read_csv(peer_view.PEER / "aq_manual.csv").set_index("ticker")
    for t in ("UTTARABANK", "STANDBANKL", "ALARABANK", "RUPALIBANK", "MERCANBANK"):
        assert pd.isna(a.loc[t, "leverage_pct_prev"]), t
    assert a.loc["IPDC", "leverage_pct"] == 6.96
