"""End-to-end pipeline behaviour: storage, revisions, failure isolation, STALE, issues, exports."""
from __future__ import annotations

import csv
import json
import re

from pipeline import export, issues, run


def _rows(root, sid):
    p = root / "data/master" / f"{sid}.csv"
    return list(csv.DictReader(open(p))) if p.exists() else []


def _latest(root, ind):
    d = json.loads((root / "site/data/latest.json").read_text())
    return next(i for i in d["indicators"] if i["indicator_id"] == ind)


def _status(root, sid):
    d = json.loads((root / "site/data/refresh_status.json").read_text())
    return next(s for s in d["sources"] if s["source_id"] == sid)


def test_full_run_then_no_change(sandbox):
    root = sandbox["root"]
    assert run.main(["--force"]) == 0
    s = json.loads((root / "data/state/last_run_github.json").read_text())
    assert all(v["status"] in ("SUCCESS", "NO_CHANGE") for v in s["sources"].values()), s
    # unit normalisation keeps the original
    r = [x for x in _rows(root, "bb_reserves") if x["period_date"] == "2026-09-30" and x["indicator_id"] == "reserves_gross"][0]
    assert (r["value"], r["unit"], r["original_value"], r["original_unit"]) == ("36.0148", "usd_bn", "36014.8", "million_usd")
    # traceability fields are filled
    assert r["source_url"].startswith("https://www.bb.org.bd/") and r["retrieved_at"] and r["vintage"]
    n = len(_rows(root, "bb_reserves"))
    run.main(["--force"])
    s2 = json.loads((root / "data/state/last_run_github.json").read_text())
    assert s2["sources"]["bb_reserves"]["status"] == "NO_CHANGE"
    assert len(_rows(root, "bb_reserves")) == n
    log = list(csv.DictReader(open(root / "data/refresh_log.csv")))
    assert len({l["run_id"] for l in log}) == 1 or len(log) >= 24


def test_revision_is_appended_not_overwritten(sandbox, monkeypatch):
    root, fx = sandbox["root"], sandbox["fixtures"]
    run.main(["--only", "bb_reserves"])
    html = (fx / "intreserve.html").read_text().replace("36014.8", "36100.0")
    (fx / "intreserve.html").write_text(html)
    monkeypatch.setenv("SPT_NOW", "2026-12-04T07:15:00")
    run.main(["--only", "bb_reserves"])
    sep = [r for r in _rows(root, "bb_reserves") if r["indicator_id"] == "reserves_gross" and r["period_date"] == "2026-09-30"]
    assert [r["value"] for r in sep] == ["36.0148", "36.1"]
    assert sep[1]["status"] == "REVISED" and "revised from 36.0148" in sep[1]["notes"]
    assert _latest(root, "reserves_gross")["value"] == 36.1


def test_one_failure_does_not_stop_run_and_marks_stale(sandbox, monkeypatch):
    root, fx = sandbox["root"], sandbox["fixtures"]
    run.main(["--force"])
    before = _latest(root, "nbfi_cofi")
    idx = json.loads((fx / "index.json").read_text())
    idx["https://www.bb.org.bd/en/index.php/econdata/costofindex"] = "HTTP 500"
    (fx / "index.json").write_text(json.dumps(idx))
    (fx / "intreserve.html").write_text((fx / "intreserve.html").read_text().replace("<table>", "<p>maintenance</p><div>"))
    monkeypatch.setenv("SPT_NOW", "2026-12-04T07:15:00")
    run.main(["--force"])
    s = json.loads((root / "data/state/last_run_github.json").read_text())["sources"]
    assert s["bb_cofi_nbfi"]["status"] == "FAILED" and "500" in s["bb_cofi_nbfi"]["error"]
    assert s["bb_reserves"]["status"] == "FAILED" and "LayoutChanged" in s["bb_reserves"]["error"]
    assert s["bb_tbill"]["status"] in ("SUCCESS", "NO_CHANGE")                  # others carried on
    after = _latest(root, "nbfi_cofi")
    assert after["value"] == before["value"] and after["status"] == "STALE"     # last value kept, shown STALE
    assert _status(root, "bb_cofi_nbfi")["health"] == "FAILED"
    # issue planning: create for failures
    summary = json.loads((root / "data/state/last_run_github.json").read_text())
    acts = issues.plan_actions(summary, {}, "parser-failure", True)
    assert {(a["op"], a["source_id"]) for a in acts} >= {("create", "bb_cofi_nbfi"), ("create", "bb_reserves")}
    # recovery closes the issue
    acts = issues.plan_actions({"sources": {"bb_cofi_nbfi": {"status": "SUCCESS"}}},
                               {"[parser-failure] bb_cofi_nbfi": {"number": 7, "body": "x"}}, "parser-failure", True)
    assert acts == [{"op": "close", "number": 7, "source_id": "bb_cofi_nbfi", "s": {"status": "SUCCESS"}}]


def test_flagged_values_and_headline_choice(sandbox):
    root = sandbox["root"]
    import yaml
    p = root / "config/sources.yaml"
    d = yaml.safe_load(p.read_text())
    for s in d["sources"]:
        if s["source_id"] == "bbs_cpi_wri":
            s["enabled"], s["runner"] = True, "github"          # parked in production; switched on to test
    p.write_text(yaml.safe_dump(d, sort_keys=False))
    sandbox["config"].clear_caches()
    run.main(["--force"])
    rem = [r for r in _rows(root, "bb_remittance") if r["period_date"].startswith("2019-0")]
    assert rem and all(r["status"] == "FLAGGED" for r in rem)
    cpi = _latest(root, "cpi_general_p2p")
    # BBS value is newer but unconfirmed -> headline stays on the verified MEI value, BBS shown separately
    assert cpi["source_id"] == "bb_mei" and cpi["value"] == 8.27 and cpi["status"] == "VERIFIED"
    assert cpi["newer_unconfirmed"]["source_id"] == "bbs_cpi_wri"


def test_manual_inputs_need_evidence(sandbox):
    root = sandbox["root"]
    (root / "data/manual/digital_rates.csv").write_text(
        "indicator_id,period_date,value,unit,evidence_url,entered_by,notes\n"
        "manual_bkash_dps_12m,2026-11-30,7.5,percent,https://example.org/screenshot,analyst,test\n"
        "manual_no_evidence,2026-11-30,7.5,percent,,analyst,should be rejected\n")
    run.main(["--only", "manual_inputs"])
    rows = _rows(root, "manual_inputs")
    assert [r["indicator_id"] for r in rows] == ["manual_bkash_dps_12m"]
    assert rows[0]["status"] == "MANUAL" and rows[0]["source_url"] == "https://example.org/screenshot"
    assert _latest(root, "manual_bkash_dps_12m")["status"] == "MANUAL"


def test_runner_mode_split(sandbox, capsys):
    cfg = sandbox["config"]
    import yaml
    p = sandbox["root"] / "config/settings.yaml"
    s = yaml.safe_load(p.read_text())
    s["runner_mode"] = "desktop"
    p.write_text(yaml.safe_dump(s))
    cfg.clear_caches()
    run.main(["--list", "--runner", "github"])
    out = capsys.readouterr().out
    assert "RUN" not in out                                                     # GitHub runs nothing in desktop mode
    run.main(["--list", "--runner", "desktop"])
    assert re.search(r"RUN\s+bb_fx", capsys.readouterr().out)


def test_export_transformations(sandbox):
    root = sandbox["root"]
    run.main(["--force"])
    s = json.loads((root / "site/data/series/deposit_rate_wavg_banks.json").read_text())
    d1 = dict(s["transformations"]["diff_1"])
    assert round(d1["2026-02-28"], 2) == -0.06
    ref = json.loads((root / "site/data/refresh_status.json").read_text())
    assert ref["counts"]["failed"] == 0 and ref["counts"]["connected"] >= 10 and ref["last_run_finished_at"]
