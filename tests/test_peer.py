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
