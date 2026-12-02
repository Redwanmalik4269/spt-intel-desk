"""Geo-block / IP-block test: can this machine reach each source?

  python scripts/probe_connectivity.py --label github     # run by the "Probe sources" workflow
  python scripts/probe_connectivity.py --label desktop    # run on your PC to compare

Makes ONE polite request per source URL (plus robots.txt per host), records status code,
time taken and bytes, and writes data/probe/connectivity_<label>.json and a Markdown table
(printed, and added to the GitHub job summary when run in Actions).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import urllib.robotparser

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pipeline import config  # noqa: E402

EXTRA = {  # useful URLs beyond each source's main url
    "bb_fx archive": "https://www.bb.org.bd/en/index.php/econdata/exchangerate_archive?select_year=2026",
    "bb_remittance html": "https://www.bb.org.bd/en/index.php/econdata/wageremitance",
    "bb_met_excel time series": "https://www.bb.org.bd/econdata/time_series_data1972-2024.xlsx",
}


def probe(url: str, ua: str, timeout: int) -> dict:
    t0 = time.time()
    try:
        r = requests.get(url, headers={"User-Agent": ua}, timeout=timeout, stream=True)
        size = 0
        for chunk in r.iter_content(65536):
            size += len(chunk)
            if size > 5_000_000:
                break
        return {"status": r.status_code, "seconds": round(time.time() - t0, 1), "bytes": size,
                "content_type": r.headers.get("content-type", ""), "error": ""}
    except requests.RequestException as e:
        return {"status": None, "seconds": round(time.time() - t0, 1), "bytes": 0, "content_type": "",
                "error": f"{type(e).__name__}: {str(e)[:160]}"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", default=os.environ.get("SPT_RUNNER", "github"))
    args = ap.parse_args()
    s = config.settings()["http"]
    targets = {}
    for src in config.sources():
        u = str(src.get("url", ""))
        if u.startswith("http") and "{" not in u:
            targets[src["source_id"]] = u
    targets["bb_mei (Oct 2026 edition)"] = "https://www.bb.org.bd/pub/monthly/selectedecooind/2026_october.pdf"
    targets.update(EXTRA)
    hosts = sorted({f"{urlparse(u).scheme}://{urlparse(u).netloc}" for u in targets.values()})
    results = {"label": args.label, "ran_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "robots": {}, "urls": {}}
    rules = {}
    for h in hosts:
        results["robots"][h] = probe(h + "/robots.txt", s["user_agent"], s["timeout_seconds"])
        if results["robots"][h]["status"] == 200:
            rp = urllib.robotparser.RobotFileParser()
            try:
                rp.parse(requests.get(h + "/robots.txt", headers={"User-Agent": s["user_agent"]},
                                      timeout=s["timeout_seconds"]).text.splitlines())
                rules[h] = rp
            except requests.RequestException:
                pass
        time.sleep(s["min_delay_seconds"])
    for name, u in targets.items():
        h = f"{urlparse(u).scheme}://{urlparse(u).netloc}"
        if h in rules and not rules[h].can_fetch(s["user_agent"], u):
            results["urls"][name] = {"url": u, "status": None, "seconds": 0, "bytes": 0, "content_type": "",
                                     "error": "skipped: robots.txt disallows this path"}
            continue
        results["urls"][name] = {"url": u, **probe(u, s["user_agent"], s["timeout_seconds"])}
        time.sleep(s["min_delay_seconds"])

    config.PROBE.mkdir(parents=True, exist_ok=True)
    out = config.PROBE / f"connectivity_{args.label}.json"
    out.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    md = [f"### Connectivity from **{args.label}** ({results['ran_at']})", "",
          "| Source | HTTP | Seconds | Bytes | Error |", "|---|---|---|---|---|"]
    for name, r in results["urls"].items():
        md.append(f"| {name} | {r['status']} | {r['seconds']} | {r['bytes']} | {r['error']} |")
    md += ["", "| Host robots.txt | HTTP | Error |", "|---|---|---|"]
    for h, r in results["robots"].items():
        md.append(f"| {h} | {r['status']} | {r['error']} |")
    text = "\n".join(md)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text + "\n")
    blocked = [n for n, r in results["urls"].items() if r["status"] != 200]
    print(f"\n{len(blocked)} of {len(results['urls'])} URLs did not return 200: {blocked}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
