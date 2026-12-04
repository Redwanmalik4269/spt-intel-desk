"""Each parser against its reconstructed fixture (see tests/fixtures/README.md)."""
from __future__ import annotations

import importlib
from datetime import date, datetime, timezone

import pytest


def _run(sandbox, source_id, backfill=False, state=None):
    from parsers.base import Context
    from pipeline.http import PoliteClient
    cfg = sandbox["config"]
    src = cfg.source(source_id)
    mod = importlib.import_module(f"parsers.{src['parser']}")
    ctx = Context(source=src, http=PoliteClient(), now=datetime(2026, 12, 3, 7, 15, tzinfo=timezone.utc),
                  backfill=backfill, state=state or {}, existing=[], settings=cfg.settings(), log=lambda *_: None)
    return mod.run(ctx)


def _val(res, ind, period=None):
    hits = [o for o in res.observations if o["indicator_id"] == ind and (period is None or o["period_date"] == period)]
    assert hits, f"{ind} {period} not parsed"
    return float(hits[-1]["value"])


def test_homepage(sandbox):
    r = _run(sandbox, "bb_homepage_rates")
    assert _val(r, "policy_rate_repo") == 9.50
    assert _val(r, "policy_rate_slf") == 11.00
    assert _val(r, "policy_rate_sdf") == 7.50
    assert _val(r, "bank_rate") == 4.00
    assert _val(r, "call_money_war_daily", date(2026, 12, 2)) == 9.28
    assert _val(r, "dommr_on", date(2026, 12, 2)) == 9.24
    assert _val(r, "fx_usd_bdt_reference", date(2026, 12, 2)) == 125.1582
    # policy rates are snapshots on the retrieval date, not the page's 'last update' label
    repo = [o for o in r.observations if o["indicator_id"] == "policy_rate_repo"][0]
    assert repo["period_date"] == date(2026, 12, 3) and "15.02.2026" in repo["notes"]


def test_fx_page_and_archive(sandbox):
    r = _run(sandbox, "bb_fx", backfill=True)
    assert _val(r, "fx_usd_bdt_war", date(2026, 12, 2)) == 124.75
    assert _val(r, "fx_eur_bdt", date(2026, 12, 2)) == pytest.approx((135.4286 + 135.4785) / 2)
    assert _val(r, "fx_usd_bdt_war", date(2026, 12, 1)) == 124.70          # from archive "xls" (HTML in disguise)
    assert any("1 files failed" in w for w in r.warnings)                   # the 404 file is reported, not fatal


def test_call_money(sandbox):
    r = _run(sandbox, "bb_call_money")
    d = date(2026, 12, 1)
    assert (_val(r, "call_on_avg", d), _val(r, "call_on_high", d), _val(r, "call_on_low", d)) == (9.25, 11.0, 9.10)
    assert _val(r, "call_on_volume", d) == 4382.93                          # crore; converted later


def test_interest_rates_spread_check(sandbox):
    r = _run(sandbox, "bb_interest_rates")
    assert _val(r, "deposit_rate_wavg_banks", date(2026, 6, 30)) == 6.16
    assert _val(r, "lending_rate_wavg_banks", date(2026, 1, 31)) == 12.02
    assert _val(r, "call_money_wavg_m", date(2026, 3, 31)) == 10.01
    assert _val(r, "deposit_rate_wavg_banks", date(2025, 11, 30)) == 6.50


def test_tbill_buckets(sandbox):
    r = _run(sandbox, "bb_tbill")
    assert _val(r, "tbill_91d_cutoff", date(2026, 11, 30)) == 8.1193
    assert _val(r, "tbill_364d_cutoff", date(2026, 11, 30)) == 8.4298
    assert _val(r, "bgtb_2y_cutoff", date(2026, 12, 2)) == 8.3499           # 10yr re-issue lands in 2yr bucket
    assert _val(r, "bgtb_10y_cutoff", date(2026, 11, 18)) == 9.33
    assert _val(r, "frtb_3y_cutoff", date(2026, 12, 2)) == 9.0


def test_reserves_fiscal_year_groups(sandbox):
    r = _run(sandbox, "bb_reserves")
    assert _val(r, "reserves_gross", date(2026, 9, 30)) == 36014.8
    assert _val(r, "reserves_bpm6", date(2026, 7, 31)) == 31578.0
    assert _val(r, "reserves_gross", date(2026, 6, 30)) == 37578.0            # FY2025-26 June -> 2026


def test_cofi(sandbox):
    r = _run(sandbox, "bb_cofi_nbfi")
    assert _val(r, "nbfi_cofi", date(2026, 9, 30)) == 8.05
    assert _val(r, "nbfi_cofi_adjusted", date(2025, 9, 30)) == 10.84


def test_remittance_row_total_check(sandbox):
    r = _run(sandbox, "bb_remittance")
    assert _val(r, "remittance_monthly", date(2026, 7, 31)) == 2859
    assert _val(r, "remittance_monthly", date(2025, 10, 31)) == 2562
    bad = [o for o in r.observations if o["period_date"] == date(2019, 9, 30)]
    assert bad and bad[0].get("flag")                                       # malformed row is flagged, not trusted
    assert r.needs_review


def test_mei_sections(sandbox):
    r = _run(sandbox, "bb_mei", backfill=True)
    oct_, sep = date(2026, 10, 31), date(2026, 9, 30)
    assert _val(r, "cpi_general_p2p", oct_) == 8.27
    assert _val(r, "cpi_food_p2p", oct_) == 6.40
    assert _val(r, "cpi_general_12ma", oct_) == 8.66
    assert _val(r, "cpi_general_p2p", sep) == 8.34                          # newest edition wins ...
    note = [o for o in r.observations if o["indicator_id"] == "cpi_general_p2p" and o["period_date"] == sep][0]["notes"]
    assert "earlier edition showed 8.36" in note                            # ... and the older value is recorded
    assert _val(r, "tbill_91d_wavg_m", oct_) == 8.10
    assert _val(r, "call_money_wavg_m", oct_) == 8.60
    # Oct edition's September yield row has SDF 13.00 > SLF -> corridor check rejects it; Sep edition supplies 8.20
    assert _val(r, "tbill_91d_wavg_m", sep) == 8.20
    assert _val(r, "private_credit_yoy", sep) == 4.09
    assert _val(r, "broad_money_level", sep) == 2474136
    assert _val(r, "remittance_monthly", date(2026, 10, 31)) == 2874
    assert _val(r, "remittance_monthly", date(2025, 10, 31)) == 2562
    # Commercial-bank FX balance table (also 'Month FY26 FY27P') must not be read as remittance
    assert not any(o["indicator_id"] == "remittance_monthly" and float(o["value"]) == 3865 for o in r.observations)


def test_met_harvester(sandbox):
    r = _run(sandbox, "bb_met_excel", backfill=True)
    ids = {o["indicator_id"] for o in r.observations}
    assert any(i.startswith("met_cur_") for i in ids) and any(i.startswith("met_ts_") for i in ids)
    assert all(o.get("flag") for o in r.observations)                      # raw series always need review
    jul = [o for o in r.observations if "broad_money" in o["indicator_id"] and o["period_date"] == date(2025, 7, 31)]
    assert jul and float(jul[0]["value"]) == 2180000
    assert r.probe["files"]["current"]["sheets"]


def test_bbs_best_effort(sandbox):
    r = _run(sandbox, "bbs_cpi_wri")
    assert _val(r, "cpi_general_p2p", date(2026, 11, 30)) == 8.20
    assert all(o.get("flag") for o in r.observations)                      # unconfirmed layout -> flagged


def test_met_stacked_tables_are_split():
    import pandas as pd
    from parsers.bb_met_excel import harvest_sheet
    rows = [["Table A"], ["Year", "Exports", "Imports"], ["2022-23", 1, 2], ["2023-24", 3, 4], ["2024-25", 5, 6],
            [None], ["Table B"], ["Year", "Reserves", "Rate"], ["2022-23", 7, 8], ["2023-24", 9, 10], ["2024-25", 11, 12]]
    df = pd.DataFrame(rows)
    obs, info = harvest_sheet("S", df, 80)
    assert info["blocks"] == 2
    ids = {o["indicator_id"] for o in obs}
    assert any("b2_" in i and "reserves" in i for i in ids)
    assert len(obs) == len({(o["indicator_id"], o["period_date"]) for o in obs})   # no duplicates


def test_tbill_on_live_capture(sandbox):
    """Real page saved from a GitHub runner on 2026-12-04."""
    import json
    fx = sandbox["fixtures"]
    idx = json.loads((fx / "index.json").read_text())
    idx["https://www.bb.org.bd/en/index.php/monetaryactivity/treasury"] = "treasury_live_20261204.html"
    (fx / "index.json").write_text(json.dumps(idx))
    r = _run(sandbox, "bb_tbill")
    assert _val(r, "tbill_91d_cutoff", date(2026, 11, 30)) == 8.1193
    assert _val(r, "tbill_14d_cutoff", date(2026, 10, 29)) == 8.9707
    assert _val(r, "bgtb_std_10y", date(2026, 12, 3)) == 9.32          # snapshot on retrieval date (Dhaka)


def test_mei_on_live_capture(sandbox):
    """Real October 2026 edition, downloaded by a GitHub runner on 2026-12-04."""
    from pipeline import config
    from parsers import bb_mei
    content = (sandbox["fixtures"] / "mei_live_2026_october.pdf").read_bytes()
    items, notes = bb_mei.parse_edition(content, 2026, 10, config.parser_config("bb_mei"))
    assert notes == []
    v = {(i, d): x for i, d, x, _ in items}
    assert v[("cpi_general_p2p", date(2026, 10, 31))] == 8.27
    assert v[("cpi_food_p2p", date(2026, 10, 31))] == 6.40
    assert v[("wri_growth_p2p", date(2026, 10, 31))] == 7.63
    assert v[("private_credit_yoy", date(2026, 9, 30))] == 4.09
    assert v[("broad_money_yoy", date(2026, 9, 30))] == 12.97
    assert v[("remittance_monthly", date(2026, 10, 31))] == 2874
    assert v[("tbill_91d_wavg_m", date(2026, 10, 31))] == 8.10


# ---------- added 2026-12-04: wider Bangladesh Bank coverage, tested on real captured pages ----------

def test_nsdp_sdmx(sandbox):
    from parsers.bb_nsdp import parse_sdmx, period_end
    rows, meta = parse_sdmx((sandbox["fixtures"] / "live/nsdp_cpi.xml").read_bytes(), "cpi")
    assert meta["series"] == 30 and meta["prepared"] == "2026-11-30"
    v = {(r["indicator_id"], r["period_date"]): r for r in rows}
    r = v[("nsdp_cpi_pcpi_ix", date(2023, 4, 30))]
    assert float(r["value"]) == 111.45 and r["frequency"] == "monthly" and "All items" in r["full_name"]
    assert period_end("2026", "NGDP_FY_XDC") == date(2026, 6, 30)          # FY2025-26
    assert period_end("2026-Q3", "BCA_BP6_XDC") == date(2026, 9, 30)


def test_html_items_generic(sandbox):
    from parsers.bb_html_items import parse_tables
    out, _ = parse_tables((sandbox["fixtures"] / "live/econdata_bankdeposit.html").read_bytes(), "bbh_bankdeposit")
    v = {(o["indicator_id"], o["period_date"]): o["value"] for o in out}
    assert v[("bbh_bankdeposit_deposits_held_in_dmbs_total", date(2026, 9, 30))] == 21625286
    out, _ = parse_tables((sandbox["fixtures"] / "live/econdata_bop.html").read_bytes(), "bbh_bop")
    v = {(o["indicator_id"], o["period_date"]): (o["value"], o["frequency"]) for o in out}
    assert v[("bbh_bop_t1_trade_balance", date(2026, 9, 30))] == (-7475, "fytd")


def test_institution_rates(sandbox):
    from parsers.bb_inst_rates import parse
    rows, period = parse((sandbox["fixtures"] / "live/econdata_w_avg_interest_nbfi.html").read_bytes(), "nbfi")
    assert period == "2026-10-31"
    v = {r["indicator_id"]: r["value"] for r in rows}
    assert v["inst_nbfi_all_deposit"] == 9.76 and v["inst_nbfi_all_lending"] == 13.57
    assert v["inst_nbfi_211_deposit"] == 10.55                       # FI ID 211 = Phoenix Finance
    rows, period = parse((sandbox["fixtures"] / "live/econdata_w_avg_interest.html").read_bytes(), "bank")
    assert {r["indicator_id"]: r["value"] for r in rows}["inst_bank_all_spread"] == 5.71


def test_fx_pages(sandbox):
    from parsers import bb_fx_pages
    rows = bb_fx_pages.refrate((sandbox["fixtures"] / "live/econdata_rfrexrate.html").read_bytes())
    assert ("fx_usd_bdt_ref_5pm", date(2026, 12, 2), 125.697) in [(a, b, c) for a, b, c, _, _ in rows]
    rows = bb_fx_pages.auction((sandbox["fixtures"] / "live/fxmarket_fx_auction_result.html").read_bytes())
    assert ("fxauc_sell_cutoff", date(2026, 11, 12), 124.75) in [(a, b, c) for a, b, c, _, _ in rows]
