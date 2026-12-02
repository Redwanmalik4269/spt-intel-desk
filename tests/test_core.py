"""Unit tests: periods, validation rules, schedule, robots handling, config integrity."""
from __future__ import annotations

import importlib
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
import yaml

from parsers.base import assign_years_backwards, num
from pipeline import periods, schedule

REPO = Path(__file__).resolve().parent.parent


def test_periods():
    assert periods.parse_date_any("Dec 02, 2026") == date(2026, 12, 2)
    assert periods.parse_date_any("01 December, 2026") == date(2026, 12, 1)
    assert periods.parse_date_any("2nd December, 2026") == date(2026, 12, 2)
    assert periods.parse_date_any("15.02.2026") == date(2026, 2, 15)
    assert periods.parse_month_year("Sep, 2025") == date(2025, 9, 30)
    assert periods.fy_start_from_label("2026-2027") == 2026
    assert periods.fy_start_from_label("FY27") == 2026
    assert periods.fy_month_year(2026, 1) == 2027
    assert assign_years_backwards([11, 12, 1, 2], date(2026, 2, 28)) == [(2025, 11), (2025, 12), (2026, 1), (2026, 2)]
    assert num("(+6.49)") == 6.49 and num("1,234.5") == 1234.5 and num("-") is None


def test_validation_rules(sandbox):
    from pipeline import validate
    src = {"source_id": "t", "url": "u"}
    now = datetime(2026, 12, 3, tzinfo=timezone.utc)
    obs = [
        {"indicator_id": "cpi_general_p2p", "period_date": date(2026, 9, 30), "value": 8.3},
        {"indicator_id": "cpi_general_p2p", "period_date": date(2026, 10, 31), "value": 14.9},   # jump > 3pp
        {"indicator_id": "cpi_general_p2p", "period_date": date(2026, 11, 30), "value": 99},     # out of range
        {"indicator_id": "cpi_general_p2p", "period_date": date(2027, 5, 31), "value": 8},        # future -> rejected
        {"indicator_id": "cpi_general_p2p", "period_date": date(2026, 9, 30), "value": 8.3},     # duplicate
        {"indicator_id": "call_on_volume", "period_date": date(2026, 12, 1), "value": "4,382.93", "original_unit": "crore_bdt"},
        {"indicator_id": "reserves_gross", "period_date": date(2026, 9, 30), "value": "abc"},     # bad value
        {"indicator_id": "reserves_gross", "period_date": date(2026, 9, 30), "value": 1, "original_unit": "furlongs"},
    ]
    rows, errors = validate.build_rows(obs, src, now)
    by = {(r["indicator_id"], r["period_date"]): r for r in rows}
    assert by[("cpi_general_p2p", "2026-09-30")]["status"] == "VERIFIED"
    assert by[("cpi_general_p2p", "2026-10-31")]["status"] == "FLAGGED"
    assert "outside plausible range" in by[("cpi_general_p2p", "2026-11-30")]["notes"]
    assert ("cpi_general_p2p", "2027-05-31") not in by
    v = by[("call_on_volume", "2026-12-01")]
    assert (v["value"], v["unit"], v["original_value"]) == ("43.8293", "bdt_bn", "4382.93")
    assert len(errors) == 4                                       # future, duplicate, bad value, unknown unit


def test_gaps(sandbox):
    from pipeline.validate import find_gaps
    assert find_gaps(["2026-01-31", "2026-02-28", "2026-05-31"], "monthly") == ["2026-03", "2026-04"]


def test_schedule():
    now = datetime(2026, 12, 3, 7, 0, tzinfo=timezone.utc)   # Thursday 13:00 Dhaka
    assert schedule.is_due({"schedule": "daily"}, {}, now)[0]                                   # never run
    assert not schedule.is_due({"schedule": "daily"}, {"last_success_at": "2026-12-03T02:00:00Z", "last_status": "SUCCESS"}, now)[0]
    assert schedule.is_due({"schedule": "daily"}, {"last_success_at": "2026-12-03T02:00:00Z", "last_status": "FAILED"}, now)[0]
    st = {"last_success_at": "2026-12-01T02:00:00Z", "last_change_at": "2026-12-01T02:00:00Z", "last_status": "SUCCESS"}
    assert not schedule.is_due({"schedule": "window:1-10"}, st, now)[0]                         # already got this month
    st["last_change_at"] = "2026-11-05T02:00:00Z"
    assert schedule.is_due({"schedule": "window:1-10"}, st, now)[0]                             # waiting for December's
    assert not schedule.is_due({"schedule": "weekly:SUN"}, st, now)[0]


def test_robots_respected(monkeypatch, sandbox):
    from pipeline import http
    monkeypatch.delenv("SPT_FIXTURES", raising=False)
    c = http.PoliteClient()

    class R:
        def __init__(self, code, text=""):
            self.status_code, self.text, self.content, self.url, self.headers = code, text, text.encode(), "", {}

    calls = []

    def fake_get(url, timeout=None, params=None):
        calls.append(url)
        if url.endswith("/robots.txt"):
            return R(200, "User-agent: *\nDisallow: /private/\n")
        return R(200, "<html>ok</html>")

    monkeypatch.setattr(c.session, "get", fake_get)
    assert c.get("https://example.org/public/page").status == 200
    with pytest.raises(http.RobotsDisallowed):
        c.get("https://example.org/private/data")
    assert "https://example.org/private/data" not in calls       # never requested


def test_access_refused_is_not_retried(monkeypatch, sandbox):
    from pipeline import http
    monkeypatch.delenv("SPT_FIXTURES", raising=False)
    c = http.PoliteClient()
    n = {"page": 0}

    class R:
        def __init__(self, code):
            self.status_code, self.text, self.content, self.url, self.headers = code, "", b"", "", {}

    def fake_get(url, timeout=None, params=None):
        if url.endswith("/robots.txt"):
            return R(404)
        n["page"] += 1
        return R(403)

    monkeypatch.setattr(c.session, "get", fake_get)
    with pytest.raises(http.FetchError, match="403"):
        c.get("https://example.org/x")
    assert n["page"] == 1


def test_config_integrity():
    srcs = yaml.safe_load((REPO / "config/sources.yaml").read_text())["sources"]
    inds = yaml.safe_load((REPO / "config/indicators.yaml").read_text())["indicators"]
    ids = [s["source_id"] for s in srcs]
    assert len(ids) == len(set(ids))
    for s in srcs:
        if s.get("parser"):
            importlib.import_module(f"parsers.{s['parser']}")
        for i in s.get("indicators", []):
            assert i in inds, f"{s['source_id']} lists unknown indicator {i}"
    for k, v in inds.items():
        for sid in v["sources"]:
            assert sid in ids, f"{k} refers to unknown source {sid}"
            assert k in next(s for s in srcs if s["source_id"] == sid)["indicators"], f"{sid} does not list {k}"
        for f in ("name", "category", "frequency", "unit", "definition"):
            assert f in v, (k, f)
