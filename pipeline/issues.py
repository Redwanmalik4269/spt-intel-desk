"""Open, update and close GitHub Issues for failing sources.

  python -m pipeline.issues            # uses GITHUB_TOKEN and GITHUB_REPOSITORY (set in Actions)
  python -m pipeline.issues --dry-run  # print what it would do

One open issue per failing source, titled "[parser-failure] <source_id>". It is commented on
when the error changes or on the 3rd and 10th consecutive failure (not on every run, to avoid
noise), and closed automatically when the source works again.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import requests

from . import config

API = "https://api.github.com"


def plan_actions(summary: dict, open_issues: dict[str, dict], label: str, auto_close: bool) -> list[dict]:
    actions = []
    for sid, s in summary.get("sources", {}).items():
        title = f"[{label}] {sid}"
        issue = open_issues.get(title)
        if s.get("status") == "FAILED":
            if issue is None:
                actions.append({"op": "create", "title": title, "source_id": sid, "s": s})
            else:
                changed = s.get("error", "") not in (issue.get("body") or "") and s.get("error", "") not in issue.get("_last_comment", "")
                if changed or s.get("consecutive_failures") in (3, 10):
                    actions.append({"op": "comment", "number": issue["number"], "source_id": sid, "s": s})
        elif s.get("status") in ("SUCCESS", "NO_CHANGE") and issue is not None and auto_close:
            actions.append({"op": "close", "number": issue["number"], "source_id": sid, "s": s})
    return actions


def _body(sid: str, s: dict, run_url: str | None) -> str:
    src = config.source(sid)
    return (
        f"The **{sid}** source failed during the scheduled collection.\n\n"
        f"- Publisher / dataset: {src.get('publisher')} - {src.get('dataset')}\n"
        f"- URL: {src.get('url')}\n"
        f"- Error: `{s.get('error')}`\n"
        f"- Consecutive failures: {s.get('consecutive_failures')}\n"
        + (f"- Workflow run: {run_url}\n" if run_url else "")
        + "\nThe site keeps the last verified values and shows them as **STALE**.\n\n"
        "How to fix: see `docs/FIX_A_PARSER.md`. The downloaded page/file from this run is in the run's "
        "**raw-downloads** artifact.\n\n_This issue closes itself when the source works again._"
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--runner", default=os.environ.get("SPT_RUNNER", "github"))
    args = ap.parse_args(argv)

    cfg = config.settings().get("issues", {})
    if not cfg.get("enabled", True):
        print("Issue creation disabled in settings.yaml")
        return 0
    p = config.STATE / f"last_run_{args.runner}.json"
    if not p.exists():
        print("No run summary found; nothing to do.")
        return 0
    try:
        summary = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        print(f"Run summary unreadable ({e}); nothing to do.")
        return 0
    label = cfg.get("label", "parser-failure")
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    run_url = None
    if os.environ.get("GITHUB_RUN_ID") and repo:
        run_url = f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"

    open_issues: dict[str, dict] = {}
    if token and repo and not args.dry_run:
        h = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        r = requests.get(f"{API}/repos/{repo}/issues", headers=h, params={"state": "open", "labels": label, "per_page": 100}, timeout=30)
        r.raise_for_status()
        for it in r.json():
            if it.get("comments"):
                c = requests.get(it["comments_url"], headers=h, params={"per_page": 100}, timeout=30)
                if c.ok and c.json():
                    it["_last_comment"] = c.json()[-1].get("body", "")
            open_issues[it["title"]] = it
    elif not args.dry_run:
        print("GITHUB_TOKEN / GITHUB_REPOSITORY not set - printing actions only.")
        args.dry_run = True

    actions = plan_actions(summary, open_issues, label, cfg.get("auto_close_on_recovery", True))
    for a in actions:
        print(f"{a['op']}: {a['source_id']}")
        if args.dry_run:
            continue
        if a["op"] == "create":
            requests.post(f"{API}/repos/{repo}/labels", headers=h, json={"name": label, "color": "d73a4a"}, timeout=30)
            requests.post(f"{API}/repos/{repo}/issues", headers=h, timeout=30,
                          json={"title": a["title"], "body": _body(a["source_id"], a["s"], run_url), "labels": [label]}).raise_for_status()
        elif a["op"] == "comment":
            requests.post(f"{API}/repos/{repo}/issues/{a['number']}/comments", headers=h, timeout=30,
                          json={"body": f"Still failing ({a['s'].get('consecutive_failures')} in a row). "
                                        f"Latest error: `{a['s'].get('error')}`" + (f"\n\nRun: {run_url}" if run_url else "")}).raise_for_status()
        elif a["op"] == "close":
            requests.post(f"{API}/repos/{repo}/issues/{a['number']}/comments", headers=h, timeout=30,
                          json={"body": "Source is working again; closing automatically." + (f"\n\nRun: {run_url}" if run_url else "")})
            requests.patch(f"{API}/repos/{repo}/issues/{a['number']}", headers=h, timeout=30, json={"state": "closed"}).raise_for_status()
    if not actions:
        print("No issue changes needed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
