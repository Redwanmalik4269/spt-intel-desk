"""Export the master database to JSON for the static site (site/data/).

  python -m pipeline.export

Outputs
  latest.json            newest value per indicator with status, source link, release and retrieval time
  series/<id>.json       full current-vintage series plus derived views (yoy, mom, diff)
  refresh_status.json    source health for the Data Refresh Centre
  global.json            global economy and commodity prices in USD and BDT
  sectors.json           market size and growth by sector, export earnings, import bill
  peer.json              capital adequacy peer analysis of listed banks and NBFIs (from data/fsa/peer/)
  catalog.json           indicator and source definitions (Methodology page, later phases)
  raw_series_index.json  list of auto-harvested met_* series awaiting mapping
  observations_current.csv  download of all current values (curated + manual)

Choosing between sources: for each period the first source in the indicator's `sources`
list wins, preferring values that are not FLAGGED. Values from a source whose last run
FAILED, or whose data is older than its max_age_days, are shown as STALE.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config, global_view, peer_view, sector_view, state, store
from .periods import month_end
from .validate import find_gaps

DHAKA = ZoneInfo("Asia/Dhaka")


def _utcnow() -> datetime:
    v = os.environ.get("SPT_NOW")          # tests and replays only
    return datetime.fromisoformat(v).replace(tzinfo=timezone.utc) if v else datetime.now(timezone.utc)


def _today() -> date:
    return _utcnow().astimezone(DHAKA).date()


def _next_release(src: dict, latest: str | None) -> str | None:
    if not latest:
        return None
    d = date.fromisoformat(latest)
    f = src.get("frequency")
    lag = int(src.get("expected_release_lag") or 0)
    if f == "daily":
        n = d + timedelta(days=1)
        while n.weekday() in (4, 5):          # Friday, Saturday
            n += timedelta(days=1)
        return (n + timedelta(days=lag)).isoformat()
    if f == "monthly":
        y, m = (d.year, d.month + 1) if d.month < 12 else (d.year + 1, 1)
        return (month_end(y, m) + timedelta(days=lag)).isoformat()
    if f == "quarterly":
        y, m = d.year, d.month + 3
        if m > 12:
            y, m = y + 1, m - 12
        return (month_end(y, m) + timedelta(days=lag)).isoformat()
    if f in ("per_auction", "weekly"):
        return (d + timedelta(days=7)).isoformat()
    return None


def source_health(src: dict, st: dict, today: date) -> str:
    if not st:
        return "NEVER_RUN"
    if st.get("last_status") == "FAILED":
        return "FAILED"
    lp = st.get("latest_period")
    if lp and src.get("max_age_days") and (today - date.fromisoformat(lp)).days > int(src["max_age_days"]):
        return "STALE"
    if st.get("needs_review"):
        return "NEEDS_REVIEW"
    return "OK"


def _transform(points: list[tuple[str, float]], kind: str, freq: str) -> list[list]:
    if freq != "monthly" and kind in ("yoy", "mom", "diff_12"):
        return []
    by = {p[:7]: v for p, v in points}
    out = []
    for p, v in points:
        y, m = int(p[:4]), int(p[5:7])
        if kind == "yoy" or kind == "diff_12":
            k = f"{y - 1:04d}-{m:02d}"
        elif kind == "mom":
            k = f"{y:04d}-{m - 1:02d}" if m > 1 else f"{y - 1:04d}-12"
        elif kind == "diff_1":
            idx = [q for q, _ in points].index(p)
            if idx == 0:
                continue
            out.append([p, round(v - points[idx - 1][1], 6)])
            continue
        else:
            continue
        if k in by and by[k] not in (None, 0):
            val = (v / by[k] - 1) * 100 if kind in ("yoy", "mom") else v - by[k]
            out.append([p, round(val, 6)])
    return out


def _write_json(path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def build() -> dict:
    today = _today()
    gen = _utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
    cat = config.indicators()
    srcs = {s["source_id"]: s for s in config.sources()}
    states = {sid: state.load(sid) for sid in srcs}
    health = {sid: source_health(srcs[sid], states[sid], today) for sid in srcs}

    rows = store.read_all()
    current = store.latest_vintages(rows)
    total_rows: dict[str, int] = {}
    for r in rows:
        total_rows[r["source_id"]] = total_rows.get(r["source_id"], 0) + 1
    by_ind: dict[str, list[dict]] = {}
    for r in current.values():
        by_ind.setdefault(r["indicator_id"], []).append(r)

    def display_status(r: dict) -> str:
        if r["status"] in ("VERIFIED", "REVISED") and health.get(r["source_id"]) in ("FAILED", "STALE"):
            return "STALE"
        return r["status"]

    latest_list, series_out, csv_rows, library = [], {}, [], []
    ids = list(cat.keys()) + sorted(i for i in by_ind if i not in cat and not i.startswith("met_"))
    for ind in ids:
        curated = ind in cat or ind.startswith("manual_")
        meta = cat.get(ind, {})
        cand = by_ind.get(ind, [])
        if not cand:
            if meta:
                latest_list.append({"indicator_id": ind, "name": meta.get("name"), "category": meta.get("category"),
                                    "unit": meta.get("unit"), "decimals": meta.get("decimals", 2), "status": "NO_DATA",
                                    "sources": meta.get("sources", [])})
            continue
        prio = list(meta.get("sources", []))
        prio += sorted({r["source_id"] for r in cand} - set(prio))
        rank = {s: i for i, s in enumerate(prio)}
        chosen: dict[str, dict] = {}
        for r in sorted(cand, key=lambda r: (r["period_date"], r["status"] == "FLAGGED", rank.get(r["source_id"], 99))):
            chosen.setdefault(r["period_date"], r)
        pts = [chosen[p] for p in sorted(chosen)]
        freq = meta.get("frequency") or pts[-1]["frequency"]
        numeric = [(p["period_date"], float(p["value"])) for p in pts]
        # Headline = newest value that is not FLAGGED (a newer flagged value is reported separately).
        ok_idx = [i for i, p in enumerate(pts) if p["status"] != "FLAGGED"]
        li = ok_idx[-1] if ok_idx else len(pts) - 1
        last = pts[li]
        prev = pts[ok_idx[-2]] if len(ok_idx) > 1 else (pts[li - 1] if li > 0 and not ok_idx else None)
        newer_flagged = pts[-1] if li < len(pts) - 1 else None
        retrieved = datetime.fromisoformat(last["retrieved_at"].replace("Z", "+00:00"))
        item = {
            "indicator_id": ind, "name": meta.get("name") or last["indicator_name"],
            "category": meta.get("category") or last["category"], "unit": last["unit"],
            "decimals": meta.get("decimals", 2), "frequency": freq,
            "period_date": last["period_date"], "value": float(last["value"]),
            "status": display_status(last), "stored_status": last["status"],
            "source_id": last["source_id"], "source_url": last["source_url"],
            "release_date": last["release_date"] or None, "retrieved_at": last["retrieved_at"],
            "vintage": last["vintage"], "notes": last["notes"],
            "original_value": last["original_value"], "original_unit": last["original_unit"],
            "previous": {"period_date": prev["period_date"], "value": float(prev["value"])} if prev else None,
            "change": round(float(last["value"]) - float(prev["value"]), 6) if prev else None,
            "days_since_retrieved": (_utcnow() - retrieved).days,
            "period_age_days": (today - date.fromisoformat(last["period_date"])).days,
            "gaps": find_gaps([p for p, _ in numeric], freq),
            "n_points": len(pts), "sources": prio,
            "newer_unconfirmed": {"period_date": newer_flagged["period_date"], "value": float(newer_flagged["value"]),
                                  "source_id": newer_flagged["source_id"], "notes": newer_flagged["notes"]}
            if newer_flagged else None,
        }
        if curated:
            latest_list.append(item)
        else:
            src_meta = srcs.get(item["source_id"], {})
            library.append({k: item[k] for k in ("indicator_id", "name", "unit", "frequency", "period_date", "value",
                                                 "status", "source_id", "source_url", "retrieved_at", "release_date",
                                                 "previous", "change", "n_points")}
                           | {"dataset": src_meta.get("dataset"), "publisher": src_meta.get("publisher"),
                              "first_period": pts[0]["period_date"]})
        series_out[ind] = {
            "indicator_id": ind, "name": item["name"], "unit": item["unit"], "frequency": freq,
            "decimals": item["decimals"], "definition": meta.get("definition"), "source_url": item["source_url"],
            "points": [[p["period_date"], float(p["value"]), display_status(p), p["source_id"]] for p in pts],
            "transformations": {t: _transform(numeric, t, freq) for t in meta.get("transformations", ["level"]) if t != "level"},
            "generated_at": gen,
        }
        if curated:
            for p in pts:
                csv_rows.append({**{k: p[k] for k in store.COLUMNS}, "status": display_status(p)})

    # raw harvested series (index only)
    raw_index = {}
    for ind, cand in by_ind.items():
        if ind.startswith("met_"):
            ps = sorted(r["period_date"] for r in cand)
            raw_index[ind] = {"name": cand[0]["indicator_name"], "frequency": cand[0]["frequency"],
                              "points": len(ps), "first": ps[0], "last": ps[-1], "source_url": cand[0]["source_url"]}

    # refresh centre
    runs = {}
    for runner in ("github", "desktop"):
        p = config.STATE / f"last_run_{runner}.json"
        if p.exists():
            runs[runner] = json.loads(p.read_text(encoding="utf-8"))
    last_run = max((r.get("finished_at", "") for r in runs.values()), default=None)
    src_list = []
    for sid, s in srcs.items():
        st = states[sid]
        connected = bool(s.get("enabled") and s.get("parser"))
        src_list.append({
            "source_id": sid, "publisher": s.get("publisher"), "dataset": s.get("dataset"), "url": s.get("url"),
            "format": s.get("format"), "frequency": s.get("frequency"), "schedule": s.get("schedule"),
            "runner": s.get("runner", "github"), "feasibility": s.get("feasibility"),
            "max_age_days": s.get("max_age_days"),
            "feasibility_reason": s.get("feasibility_reason"), "live_check": s.get("live_check"),
            "connected": connected, "health": health[sid] if connected else "NOT_BUILT",
            "last_status": st.get("last_status"), "last_success_at": st.get("last_success_at"),
            "last_attempt_at": st.get("last_attempt_at"), "latest_period": st.get("latest_period") or None,
            "next_expected_release": _next_release(s, st.get("latest_period")) if connected else None,
            "error": st.get("last_error") or None, "warnings": st.get("last_warnings", []),
            "consecutive_failures": st.get("consecutive_failures", 0), "rows_stored": total_rows.get(sid, 0),
            "indicators": s.get("indicators", []),
        })
    conn = [s for s in src_list if s["connected"]]
    counts = {
        "connected": len(conn),
        "ok": sum(s["health"] == "OK" for s in conn),
        "needs_review": sum(s["health"] == "NEEDS_REVIEW" for s in conn),
        "failed": sum(s["health"] == "FAILED" for s in conn),
        "stale": sum(s["health"] == "STALE" for s in conn),
        "never_run": sum(s["health"] == "NEVER_RUN" for s in conn),
        "registered_not_built": len(src_list) - len(conn),
    }
    log_tail = state.read_log()[-60:]
    refresh = {"generated_at": gen, "last_run_finished_at": last_run, "runs": runs, "counts": counts,
               "sources": src_list, "log_tail": log_tail, "raw_series_count": len(raw_index)}
    catalog = {"generated_at": gen, "categories": config.categories(), "indicators": cat,
               "sources": [{k: s.get(k) for k in ("source_id", "publisher", "dataset", "url", "frequency",
                                                  "feasibility", "feasibility_reason", "extraction_method")}
                           for s in srcs.values()]}
    library.sort(key=lambda x: (x["source_id"], x["indicator_id"]))
    datasets = {}
    for x in library:
        d = datasets.setdefault(x["source_id"], {"source_id": x["source_id"], "dataset": x["dataset"],
                                                 "publisher": x["publisher"], "series": 0, "latest_period": ""})
        d["series"] += 1
        d["latest_period"] = max(d["latest_period"], x["period_date"])
    return {"latest": {"generated_at": gen, "indicators": latest_list}, "series": series_out,
            "library": {"generated_at": gen, "datasets": list(datasets.values()), "series": library},
            "global": {"generated_at": gen, **global_view.build(series_out, latest_list, today)},
            "sectors": {"generated_at": gen, **sector_view.build(series_out)},
            "refresh": refresh, "catalog": catalog, "raw_index": {"generated_at": gen, "series": raw_index},
            "csv_rows": csv_rows}


def main(argv=None) -> int:
    out = build()
    d = config.SITE_DATA
    _write_json(d / "latest.json", out["latest"])
    _write_json(d / "refresh_status.json", out["refresh"])
    _write_json(d / "catalog.json", out["catalog"])
    _write_json(d / "raw_series_index.json", out["raw_index"])
    _write_json(d / "library.json", out["library"])
    _write_json(d / "global.json", out["global"])
    _write_json(d / "sectors.json", out["sectors"])
    peer = peer_view.build()
    if peer.get("available"):
        _write_json(d / "peer.json", {"generated_at": out["latest"]["generated_at"], **peer})
    sd = d / "series"
    sd.mkdir(parents=True, exist_ok=True)
    keep = set()
    for ind, s in out["series"].items():
        (sd / f"{ind}.json").write_text(json.dumps(s, separators=(",", ":"), default=str), encoding="utf-8")
        keep.add(f"{ind}.json")
    for p in sd.glob("*.json"):
        if p.name not in keep:
            p.unlink()
    with open(d / "observations_current.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=store.COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(out["csv_rows"])
    c = out["refresh"]["counts"]
    print(f"Exported {len(out['series'])} series ({len(out['library']['series'])} in the library); sources: {c}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
