"""Decide whether a source is due in this run, from its `schedule` field in sources.yaml."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

DHAKA = ZoneInfo("Asia/Dhaka")
DOW = {"MON": 0, "TUE": 1, "WED": 2, "THU": 3, "FRI": 4, "SAT": 5, "SUN": 6}


def _d(ts: str | None) -> date | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(DHAKA).date()


def is_due(source: dict, st: dict, now_utc: datetime) -> tuple[bool, str]:
    sched = str(source.get("schedule", "every_run"))
    today = now_utc.astimezone(DHAKA).date()
    last_ok = _d(st.get("last_success_at"))
    last_change = _d(st.get("last_change_at"))
    failed_last = st.get("last_status") == "FAILED"

    if not st:
        return True, "never run"
    if failed_last:
        return True, "retrying after failure"
    if sched == "every_run":
        return True, "every run"
    if sched == "daily":
        return (last_ok != today), "daily"
    if sched.startswith("weekly:"):
        dow = DOW.get(sched.split(":")[1].upper(), 6)
        weekly_due = (last_ok is None or (today - last_ok) >= timedelta(days=7)
                      or (today.weekday() == dow and last_ok != today))
        return weekly_due, sched
    if sched.startswith("window:"):
        a, b = (int(x) for x in sched.split(":")[1].split("-"))
        in_window = a <= today.day <= b
        got_this_month = last_change is not None and (last_change.year, last_change.month) == (today.year, today.month) \
            and last_change.day >= a
        if in_window and not got_this_month:
            return True, f"release window {a}-{b}, waiting for new data"
        weekly_due = last_ok is None or (today - last_ok) >= timedelta(days=7)
        return weekly_due, "outside window / already updated: weekly check"
    return True, f"unknown schedule '{sched}', running"
