"""Run the collection pipeline.

  python -m pipeline.run                       # all due sources, then export JSON for the site
  python -m pipeline.run --only bb_fx bb_mei   # just these (ignores schedule)
  python -m pipeline.run --force               # every enabled source, ignore schedule
  python -m pipeline.run --backfill --only bb_fx
  python -m pipeline.run --runner desktop      # used by the Windows fallback
  python -m pipeline.run --list                # show sources and whether they are due

One failing source never stops the run: it is logged, its last values are kept, and it is
marked FAILED (values shown as STALE on the site). Exit code is 0 unless --strict.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import sys
import time
import traceback
from datetime import datetime, timezone

from . import config, export, schedule, state, store, validate
from .http import PoliteClient


def _now() -> datetime:
    """Current UTC time; SPT_NOW=2026-12-03T07:15:00 overrides it (tests and replays only)."""
    v = os.environ.get("SPT_NOW")
    if v:
        return datetime.fromisoformat(v).replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def _obs_hash(observations: list[dict]) -> str:
    items = sorted((str(o["indicator_id"]), str(o["period_date"]), str(o["value"])) for o in observations)
    return hashlib.sha256(json.dumps(items).encode()).hexdigest()[:16]


def _runs_here(src: dict, runner: str, mode: str) -> bool:
    if mode == "github":
        return runner == "github"
    if mode == "desktop":
        return runner == "desktop"
    return src.get("runner", "github") == runner          # mode == both


def run_source(src: dict, http: PoliteClient, now: datetime, force_backfill: bool, log) -> dict:
    sid = src["source_id"]
    st = state.load(sid)
    existing = store.read_source(sid)
    backfill = force_backfill or not existing
    from parsers.base import Context  # local import keeps `--list` fast
    ctx = Context(source=src, http=http, now=now, backfill=backfill, state=st, existing=existing,
                  settings=config.settings(), log=log)
    t0 = time.time()
    entry = {"source_id": sid, "status": "FAILED", "rows_parsed": 0, "rows_added": 0, "rows_revised": 0,
             "rows_flagged": 0, "rows_unchanged": 0, "rows_rejected": 0, "latest_period": st.get("latest_period", ""),
             "error": "", "warnings": [], "backfill": backfill}
    st["last_attempt_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        mod = importlib.import_module(f"parsers.{src['parser']}")
        res = mod.run(ctx)
        entry["warnings"] = res.warnings[-20:]
        st.update(res.state_updates)
        _save_debug(sid, res)
        entry["rows_parsed"] = len(res.observations)
        h = _obs_hash(res.observations)
        if res.unchanged:
            entry["status"] = "NO_CHANGE"
            st.update(last_status="NO_CHANGE", last_success_at=st["last_attempt_at"], last_error="",
                      consecutive_failures=0, needs_review=False, last_warnings=[])
            entry["duration_s"] = round(time.time() - t0, 1)
            entry["consecutive_failures"] = 0
            state.save(sid, st)
            return entry
        if not res.observations and src["parser"] != "manual_inputs":
            raise RuntimeError("parser returned no observations (page empty or layout changed)")
        if h == st.get("obs_hash") and not backfill:
            entry["status"] = "NO_CHANGE"
        else:
            rows, errors = validate.build_rows(res.observations, src, now, store.latest_vintages(existing))
            counts = store.append(sid, rows, float(config.validation().get("revision_tolerance_abs", 1e-4)))
            entry.update(rows_added=counts["added"], rows_revised=counts["revised"], rows_unchanged=counts["unchanged"],
                         rows_flagged=sum(r["status"] == "FLAGGED" for r in rows), rows_rejected=len(errors))
            entry["warnings"] += errors[:20]
            entry["status"] = "SUCCESS" if (counts["added"] or counts["revised"]) else "NO_CHANGE"
            if counts["added"] or counts["revised"]:
                st["last_change_at"] = st["last_attempt_at"]
            if rows:
                entry["latest_period"] = max(r["period_date"] for r in rows if not r["indicator_id"].startswith("met_")) \
                    if any(not r["indicator_id"].startswith("met_") for r in rows) else max(r["period_date"] for r in rows)
                if entry["latest_period"] < st.get("latest_period", ""):
                    entry["latest_period"] = st["latest_period"]
            st["obs_hash"] = h
        st.update(last_status=entry["status"], last_success_at=st["last_attempt_at"], last_error="",
                  consecutive_failures=0, latest_period=entry["latest_period"],
                  needs_review=bool(res.needs_review or entry["rows_flagged"] or entry["rows_rejected"]),
                  last_warnings=entry["warnings"][-10:])
    except Exception as e:  # noqa: BLE001 - isolation is the point
        entry["error"] = f"{type(e).__name__}: {e}"[:500]
        entry["traceback"] = traceback.format_exc()[-2000:]
        st.update(last_status="FAILED", last_error=entry["error"],
                  consecutive_failures=int(st.get("consecutive_failures", 0)) + 1)
        log(f"  FAILED {sid}: {entry['error']}")
    entry["duration_s"] = round(time.time() - t0, 1)
    entry["consecutive_failures"] = st.get("consecutive_failures", 0)
    state.save(sid, st)
    return entry


def _save_debug(sid: str, res) -> None:
    if res.raw:
        d = config.RAW / sid
        d.mkdir(parents=True, exist_ok=True)
        for name, content in res.raw.items():
            (d / name).write_bytes(content)
    if res.probe is not None:
        config.PROBE.mkdir(parents=True, exist_ok=True)
        (config.PROBE / f"{sid}.json").write_text(json.dumps(res.probe, indent=1, default=str)[:5_000_000], encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", help="source_ids to run (ignores schedule and runner)")
    ap.add_argument("--force", action="store_true", help="run every enabled source now")
    ap.add_argument("--backfill", action="store_true", help="ask parsers to fetch history")
    ap.add_argument("--runner", default=os.environ.get("SPT_RUNNER", "github"), choices=["github", "desktop", "rebuild"])
    ap.add_argument("--no-export", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--strict", action="store_true", help="exit 1 if any source failed")
    args = ap.parse_args(argv)

    now = _now()
    mode = config.settings().get("runner_mode", "github")
    runnable = [s for s in config.sources() if s.get("enabled") and s.get("parser")]
    if args.only:
        unknown = set(args.only) - {s["source_id"] for s in runnable}
        if unknown:
            print(f"Unknown or disabled source(s): {sorted(unknown)}")
            return 2

    plan = []
    for s in runnable:
        st = state.load(s["source_id"])
        if args.only:
            due, why = (s["source_id"] in args.only), "requested"
        elif not _runs_here(s, args.runner, mode):
            due, why = False, f"runner_mode={mode}, source runner={s.get('runner', 'github')}"
        elif args.force or args.backfill:
            due, why = True, "forced"
        else:
            due, why = schedule.is_due(s, st, now)
        plan.append((s, due, why))

    if args.list:
        for s, due, why in plan:
            print(f"{'RUN ' if due else 'skip'}  {s['source_id']:<22} {why}")
        return 0

    run_id = now.strftime("%Y%m%dT%H%MZ") + f"-{args.runner}"
    print(f"Run {run_id} (runner_mode={mode})")
    http = PoliteClient()
    entries, summary = [], {"run_id": run_id, "runner": args.runner, "started_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "sources": {}}
    for s, due, why in plan:
        if not due:
            summary["sources"][s["source_id"]] = {"status": "SKIPPED", "reason": why}
            continue
        print(f"- {s['source_id']} ({why})")
        e = run_source(s, http, now, args.backfill, print)
        print(f"  {e['status']}: parsed {e['rows_parsed']}, added {e['rows_added']}, revised {e['rows_revised']}, "
              f"flagged {e['rows_flagged']}, rejected {e['rows_rejected']} ({e['duration_s']}s)")
        entries.append({**e, "run_id": run_id, "run_time": summary["started_at"], "runner": args.runner,
                        "error": e["error"].replace("\n", " ")})
        summary["sources"][s["source_id"]] = {k: e[k] for k in ("status", "error", "rows_added", "rows_revised",
                                                               "rows_flagged", "rows_rejected", "latest_period",
                                                               "warnings", "consecutive_failures", "duration_s")}
    summary["finished_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    summary["http_requests"] = http.requests_made
    state.append_log(entries)
    config.STATE.mkdir(parents=True, exist_ok=True)
    (config.STATE / f"last_run_{args.runner}.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    if not args.no_export:
        export.main([])
    failed = [k for k, v in summary["sources"].items() if v["status"] == "FAILED"]
    print(f"Done. {len(entries)} sources run, {len(failed)} failed{': ' + ', '.join(failed) if failed else ''}.")
    return 1 if (failed and args.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
