"""Live parser test: run every connected parser against the LIVE source and write a test log.

  python scripts/live_test.py                 # writes docs/TEST_LOG_LIVE.md
  python scripts/live_test.py --label desktop

Works in a temporary copy of the repo, so it never changes data/. For each source it records:
reachable or not, rows retrieved, how many would be FLAGGED or rejected by validation,
sample values (newest 5), warnings and the error if any. Run it by the "Live parser test"
workflow (from GitHub's network) and from your desktop (from Bangladesh) and compare.
"""
from __future__ import annotations

import argparse
import importlib
import os
import shutil
import sys
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default=os.environ.get("SPT_RUNNER", "github"))
    ap.add_argument("--out", default=str(REPO / "docs" / "TEST_LOG_LIVE.md"))
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="spt_live_"))
    shutil.copytree(REPO / "config", tmp / "config")
    for d in ("data/master", "data/state", "data/probe", "site/data"):
        (tmp / d).mkdir(parents=True)
    shutil.copytree(REPO / "data" / "manual", tmp / "data" / "manual")
    os.environ["SPT_ROOT"] = str(tmp)
    sys.path.insert(0, str(REPO))
    from parsers.base import Context
    from pipeline import config, validate
    from pipeline.http import PoliteClient

    now = datetime.now(timezone.utc)
    http = PoliteClient()
    lines = [f"# Live parser test log — {args.label}", "",
             f"Run at {now.isoformat(timespec='seconds')} from **{args.label}**. Each parser was run once against",
             "the live source with `backfill = false` in a temporary folder (nothing was stored).", "",
             "| Source | Result | Rows | Flagged | Rejected | Newest period | Time (s) |", "|---|---|---|---|---|---|---|"]
    details = []
    for src in config.sources():
        if not (src.get("enabled") and src.get("parser")):
            continue
        if args.only and src["source_id"] not in args.only:
            continue
        t0 = time.time()
        ctx = Context(source=src, http=http, now=now, backfill=False, state={}, existing=[],
                      settings=config.settings(), log=lambda *_: None)
        try:
            res = importlib.import_module(f"parsers.{src['parser']}").run(ctx)
            rows, errors = validate.build_rows(res.observations, src, now)
            flagged = sum(r["status"] == "FLAGGED" for r in rows)
            newest = max((r["period_date"] for r in rows), default="-")
            result = "OK" if rows else "NO ROWS"
            lines.append(f"| {src['source_id']} | {result} | {len(rows)} | {flagged} | {len(errors)} | {newest} | {time.time() - t0:.1f} |")
            sample = sorted(rows, key=lambda r: r["period_date"])[-5:]
            details += [f"## {src['source_id']}", f"URL: {src['url']}", "", "Sample (newest 5):", "",
                        "| Indicator | Period | Value | Unit | Original | Status |", "|---|---|---|---|---|---|"]
            details += [f"| {r['indicator_id']} | {r['period_date']} | {r['value']} | {r['unit']} | "
                        f"{r['original_value']} {r['original_unit']} | {r['status']} |" for r in sample]
            if res.warnings or errors:
                details += ["", "Warnings:", ""] + [f"- {w}" for w in (res.warnings + errors)[:15]]
            details.append("")
        except Exception as e:  # noqa: BLE001
            lines.append(f"| {src['source_id']} | **FAILED** | 0 | - | - | - | {time.time() - t0:.1f} |")
            details += [f"## {src['source_id']}", f"URL: {src['url']}", "", f"**Error:** `{type(e).__name__}: {e}`",
                        "", "```", traceback.format_exc()[-1500:], "```", ""]
    lines += ["", f"HTTP requests made: {http.requests_made}", ""] + details
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:40]))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
