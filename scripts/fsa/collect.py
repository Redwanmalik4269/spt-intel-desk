"""Phase 3 PDF collector. Run on GitHub Actions (workflow "FSA PDF collection").

    python -m scripts.fsa.collect --tag fsa-pdfs-2026q3                 # pilot institutions, priority A
    python -m scripts.fsa.collect --tag fsa-pdfs-2026q3 --all-institutions --priority all
    python -m scripts.fsa.collect --tickers IDLC DBH --dry-run          # no upload, local folder

PDFs go to GitHub Release assets named {ticker}_{fiscal_year}_{period}_{doc_type}_{scope}_{sha8}.pdf.
Only the CSVs in data/fsa/ (and config/fsa_universe.csv after --refresh-universe) are committed.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

from pipeline import config as pcfg
from pipeline.http import FetchError, RobotsDisallowed

from . import common as C
from .classify import Classification, classify, matches_rule, priority_of, scope_of
from .fetch import ChallengePage, Link, NotPdf, PdfClient, TooLarge, crawl
from .store import LocalStore, ReleaseStore
from .universe import refresh as refresh_universe

STORED = ("stored", "manual-upload")
VALID_URL = re.compile(r"^https?://[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(:\d+)?(/\S*)?$")


def log(msg: str) -> None:
    print(msg, flush=True)


def pdf_facts(path: Path) -> tuple[str, str, str]:
    """(pages, has_text, first-pages text) using pdfplumber; blanks if the PDF cannot be read."""
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            n = len(pdf.pages)
            txt = " ".join((p.extract_text() or "") for p in pdf.pages[:3])
        return str(n), "1" if len(txt.strip()) > 200 else "0", txt
    except Exception as e:                       # damaged or encrypted: still stored, flagged
        return "", "", f"__unreadable__ {type(e).__name__}"


def issue_for(err: Exception) -> str:
    s = str(err)
    if isinstance(err, RobotsDisallowed) or s.startswith("robots:"):
        return "robots_disallowed"
    if isinstance(err, ChallengePage) or s.startswith("challenge:"):
        return "challenge_page"
    if re.search(r"HTTP (401|403|429)", s):
        return "access_refused"
    if isinstance(err, TooLarge):
        return "too_large"
    return "fetch_failed"


class Run:
    def __init__(self, args):
        self.args = args
        self.rules = C.rules()
        self.client = PdfClient()
        if args.dry_run or args.store_dir:
            self.store = LocalStore(Path(args.store_dir or (pcfg.RAW / "fsa_store")), args.tag)
        else:
            self.store = ReleaseStore(args.tag, args.repo)
        self.manifest = C.read_csv(C.MANIFEST_CSV)
        self.candidates_old = C.read_csv(C.CANDIDATES_CSV)
        self.queue_old = C.read_csv(C.QUEUE_CSV)
        self.coverage_old = C.read_csv(C.COVERAGE_CSV)
        self.candidates: list[dict] = []
        self.queue_now: list[dict] = []
        self.stats = dict(pages_fetched=0, pdf_links=0, downloaded=0, uploaded=0, skipped_known=0,
                          bytes_uploaded=0)
        self.tmp = Path(tempfile.mkdtemp(prefix="fsa_"))
        self.run_bytes = 0
        self.now = C.now_utc()

    # ----- helpers -----
    def queue(self, inst: dict, issue: str, url: str = "", detail: str = "", requirement: str = "") -> None:
        self.queue_now.append({"ticker": inst["ticker"], "name": inst.get("name", ""), "issue": issue,
                               "requirement": requirement, "url": url, "detail": detail[:300]})

    def cand(self, inst, link: Link, c: Classification | None, prio, decision, detail="") -> None:
        self.candidates.append({
            "ticker": inst["ticker"], "source_page": link.page, "url": link.url, "link_text": link.text[:200],
            "doc_type": c.doc_type if c else "", "fiscal_year": c.fiscal_year if c else "",
            "period": c.period if c else "", "scope_hint": c.scope if c else "", "priority": prio or "",
            "decision": decision, "detail": detail[:300], "seen_at_utc": self.now})

    def known_urls(self) -> set[str]:
        return {r["source_url"] for r in self.manifest if r.get("status") in STORED}

    def known_sha(self) -> dict[str, dict]:
        return {r["sha256"]: r for r in self.manifest if r.get("sha256")}

    # ----- steps -----
    def sync_release(self, assets: dict) -> None:
        """Add rows for assets someone uploaded by hand (for blocked sites)."""
        in_manifest = {r["file_name"] for r in self.manifest}
        for name, a in sorted(assets.items()):
            if name in in_manifest or not name.lower().endswith(".pdf"):
                continue
            path = self.store.fetch(name, self.tmp)
            import hashlib
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            meta = C.parse_file_name(name)
            pages, has_text, _ = pdf_facts(path)
            status, note = "manual-upload", "uploaded by hand to the Release"
            if not meta:
                status, note = "check-name", "file name does not follow the naming pattern; rename the asset"
                meta = {}
            elif meta["sha8"] != sha[:8]:
                note += f"; sha8 in name ({meta['sha8']}) differs from content ({sha[:8]})"
            self.manifest.append({
                "file_name": name, "ticker": meta.get("ticker", ""), "sector": self.sector_of(meta.get("ticker", "")),
                "fiscal_year": meta.get("fiscal_year", ""), "period": meta.get("period", ""),
                "doc_type": meta.get("doc_type", ""), "scope": meta.get("scope", ""), "priority": "",
                "sha256": sha, "bytes": path.stat().st_size, "pages": pages, "has_text": has_text,
                "release_tag": self.store.tag, "asset_url": self.store.asset_url(name),
                "source_url": "manual-upload", "source_page": "", "link_text": "",
                "source_last_modified": "", "retrieved_at_utc": a.get("createdAt", "") or self.now,
                "status": status, "notes": note})
            path.unlink(missing_ok=True)
            log(f"  registered hand-uploaded asset {name} ({status})")

    def sector_of(self, ticker: str) -> str:
        for r in C.universe():
            if r["ticker"].upper() == ticker.upper():
                return r.get("sector", "")
        return ""

    def seed_links(self, inst: dict) -> list[tuple[Link, Classification]]:
        out = []
        for s in C.read_csv(C.SEED_DOCS_CSV):
            if s.get("ticker", "").upper() != inst["ticker"].upper() or not s.get("url"):
                continue
            c = classify(s.get("notes", ""), s["url"])
            c = Classification(s.get("doc_type") or c.doc_type,
                               int(s["fiscal_year"]) if s.get("fiscal_year") else c.fiscal_year,
                               s.get("period") or c.period, s.get("scope") or c.scope, False)
            out.append((Link(s["url"], s.get("notes", "") or "config/fsa_documents.csv", "", "", "config/fsa_documents.csv"), c))
        return out

    def institution(self, inst: dict, assets: dict, want: set[str]) -> None:
        t = inst["ticker"]
        log(f"\n== {t} ({inst.get('name', '')})")
        starts = [inst.get("reports_url", ""), inst.get("psi_url", "")]
        starts += [u.strip() for u in (inst.get("extra_pages") or "").split("|")]
        bad = [u for u in starts if u and not VALID_URL.match(u)]
        for u in bad:
            self.queue(inst, "bad_url", u, "Not a usable web address; fix it in config/fsa_universe.csv.")
        starts = [u for u in dict.fromkeys(starts) if u and VALID_URL.match(u)]
        found: list[tuple[Link, Classification]] = []
        if not starts:
            self.queue(inst, "no_reports_url", detail="No reports page known. Add reports_url or extra_pages in config/fsa_universe.csv.")
        else:
            links, visited, errors = crawl(self.client, starts, log)
            self.stats["pages_fetched"] += len(visited)
            for url, msg in errors:
                self.queue(inst, issue_for(FetchError(msg)), url, msg)
            if not links and len(errors) < len(visited):
                self.queue(inst, "no_pdf_links", starts[0],
                           "Pages opened but no PDF links found (the site may load its list with JavaScript). "
                           "Add direct PDF URLs to config/fsa_documents.csv or upload the PDFs to the Release by hand.")
            for l in links:
                found.append((l, classify(l.text, l.url, l.row_text, l.heading)))
        found += self.seed_links(inst)
        self.stats["pdf_links"] += len(found)

        done = 0
        cap = int(self.rules.get("download", {}).get("max_files_per_institution", 30))
        max_bytes = int(self.rules.get("download", {}).get("max_bytes", 200_000_000))
        run_cap = int(self.rules.get("download", {}).get("max_bytes_per_run", 4_000_000_000))
        # Priority A first, then B; newest years first.
        order = sorted(found, key=lambda lc: (priority_of(lc[1]) or "Z", -(lc[1].fiscal_year or 0)))
        for link, c in order:
            prio = priority_of(c)
            if link.page == "config/fsa_documents.csv" and c.complete and not prio:
                prio = "B"
            if c.skipped:
                self.cand(inst, link, c, prio, "skip-pattern"); continue
            if not c.complete:
                self.cand(inst, link, c, prio, "unclassified", "doc type, year or period not recognised"); continue
            if prio not in want:
                self.cand(inst, link, c, prio, "not-wanted"); continue
            if link.url in self.known_urls():
                self.stats["skipped_known"] += 1
                self.cand(inst, link, c, prio, "already-stored"); continue
            if done >= cap:
                self.cand(inst, link, c, prio, "deferred", f"per-institution cap {cap} reached"); continue
            if self.run_bytes >= run_cap:
                self.cand(inst, link, c, prio, "deferred", "per-run byte cap reached"); continue
            self.fetch_one(inst, link, c, prio, assets, max_bytes)
            done += 1

    def fetch_one(self, inst, link: Link, c: Classification, prio, assets, max_bytes) -> None:
        t = inst["ticker"]
        tmp = self.tmp / "download.pdf"
        try:
            d = self.client.download(link.url, tmp, max_bytes)
        except (RobotsDisallowed, ChallengePage, TooLarge) as e:
            self.cand(inst, link, c, prio, "blocked", str(e))
            self.queue(inst, issue_for(e), link.url, str(e)); return
        except NotPdf as e:
            self.cand(inst, link, c, prio, "not-pdf", str(e)); return
        except FetchError as e:
            issue = issue_for(e)
            self.cand(inst, link, c, prio, "failed", str(e))
            if issue != "fetch_failed" or "404" not in str(e):
                self.queue(inst, issue, link.url, str(e))
            return
        self.stats["downloaded"] += 1
        self.run_bytes += d.bytes
        dup = self.known_sha().get(d.sha256)
        if dup:
            tmp.unlink(missing_ok=True)
            self.cand(inst, link, c, prio, "duplicate-content", f"same file as {dup['file_name']}"); return
        pages, has_text, text = pdf_facts(tmp)
        scope = c.scope
        if scope == "unspecified" and not text.startswith("__unreadable__"):
            scope = scope_of(text)
        name = C.file_name(t, c.fiscal_year, c.period, c.doc_type, scope, d.sha256)
        if name not in assets:
            self.store.upload(tmp, name)
            assets[name] = {"name": name}
            self.stats["uploaded"] += 1
            self.stats["bytes_uploaded"] += d.bytes
        tmp.unlink(missing_ok=True)
        (self.tmp / name).unlink(missing_ok=True)
        notes = []
        if has_text == "0":
            notes.append("little or no text layer (scanned?)")
        if text.startswith("__unreadable__"):
            notes.append("pdfplumber could not open it")
        if pages and int(pages) <= 2 and c.doc_type == "fin_statements":
            notes.append("only 1-2 pages: probably a PSI summary, not the full statements")
        self.manifest.append({
            "file_name": name, "ticker": t, "sector": inst.get("sector", ""), "fiscal_year": c.fiscal_year,
            "period": c.period, "doc_type": c.doc_type, "scope": scope, "priority": prio,
            "sha256": d.sha256, "bytes": d.bytes, "pages": pages, "has_text": has_text,
            "release_tag": self.store.tag, "asset_url": self.store.asset_url(name), "source_url": link.url,
            "source_page": link.page, "link_text": link.text[:200], "source_last_modified": d.last_modified,
            "retrieved_at_utc": C.now_utc(), "status": "stored", "notes": "; ".join(notes)})
        self.cand(inst, link, c, prio, "stored", name)
        log(f"    stored {name} ({d.bytes:,} bytes, {pages or '?'} pages)")

    def coverage(self, insts: list[dict]) -> list[dict]:
        reqs = self.rules.get("requirements", {})
        min_pages = self.rules.get("requirement_min_pages", {}) or {}

        def long_enough(r):
            need = int(min_pages.get(r.get("doc_type"), 0) or 0)
            return not need or not r.get("pages") or int(r["pages"]) >= need
        rows = []
        for inst in insts:
            mine = [r for r in self.manifest if C.safe_ticker(r.get("ticker", "") or "?") == C.safe_ticker(inst["ticker"])
                    and r.get("status") in STORED]
            for rid, rule in reqs.items():
                hits = [r["file_name"] for r in mine if long_enough(r)
                        and matches_rule(rule, int(r["fiscal_year"]) if r.get("fiscal_year") else None,
                                        r.get("period"), r.get("doc_type"))]
                rows.append({"ticker": inst["ticker"], "name": inst.get("name", ""), "sector": inst.get("sector", ""),
                             "requirement": rid, "met": "1" if hits else "0", "file_names": " ".join(hits),
                             "checked_at_utc": self.now})
                if not hits:
                    self.queue(inst, "missing_required", requirement=rid,
                               detail="No stored PDF meets this yet. Check candidates.csv for this ticker, add a direct URL "
                                      "to config/fsa_documents.csv, or upload the PDF to the Release by hand.")
        return rows

    def merge_queue(self, processed: set[str]) -> list[dict]:
        key = lambda r: (r["ticker"], r["issue"], r.get("requirement", ""), r.get("url", ""))
        old = {key(r): r for r in self.queue_old}
        out = [r for r in self.queue_old if r["ticker"] not in processed]
        now_keys = set()
        for r in self.queue_now:
            k = key(r)
            if k in now_keys:
                continue
            now_keys.add(k)
            prev = old.get(k, {})
            out.append({**r, "first_seen_utc": prev.get("first_seen_utc") or self.now,
                        "last_seen_utc": self.now, "status": "open"})
        for r in self.queue_old:
            if r["ticker"] in processed and key(r) not in now_keys and r.get("status") == "open":
                out.append({**r, "status": "resolved", "last_seen_utc": self.now})
            elif r["ticker"] in processed and key(r) not in now_keys and r.get("status") == "resolved":
                out.append(r)
        return sorted(out, key=lambda r: (r["status"] != "open", r["ticker"], r["issue"], r.get("requirement", "")))

    def go(self) -> int:
        a = self.args
        rows = C.universe()
        if a.refresh_universe:
            log("Refreshing institution list from DSE ...")
            rows, notes = refresh_universe(self.client, rows, log)
            for n in notes:
                log(f"  note: {n}")
            C.write_csv(C.UNIVERSE_CSV, rows, C.UNIVERSE_COLS)
            C.rules.cache_clear()
        insts = C.select_institutions(rows, a.tickers, pilot_only=not a.all_institutions)
        want = {"A"} if a.priority == "A" else {"A", "B"}
        log(f"Release {a.tag} | priority {a.priority} | {len(insts)} institutions | "
            f"{'DRY RUN (local folder)' if (a.dry_run or a.store_dir) else 'uploading to GitHub Release'}")
        self.store.ensure_release()
        assets = self.store.assets()
        if a.sync_release:
            self.sync_release(assets)
        if not a.universe_only:
            for inst in insts:
                try:
                    self.institution(inst, assets, want)
                except Exception as e:                         # one bad site must not stop the run
                    log(f"  ERROR {inst['ticker']}: {type(e).__name__}: {e}")
                    self.queue(inst, "collector_error", detail=f"{type(e).__name__}: {e}")
        processed = {i["ticker"] for i in insts} if not a.universe_only else set()
        cov = self.coverage(insts) if not a.universe_only else []
        # write tables
        cov_all = [r for r in self.coverage_old if r["ticker"] not in processed] + cov
        C.write_csv(C.COVERAGE_CSV, sorted(cov_all, key=lambda r: (r["ticker"], r["requirement"])), C.COVERAGE_COLS)
        cands = [r for r in self.candidates_old if r["ticker"] not in processed] + self.candidates
        C.write_csv(C.CANDIDATES_CSV, sorted(cands, key=lambda r: (r["ticker"], r["decision"], r["url"])), C.CANDIDATE_COLS)
        man = sorted(self.manifest, key=lambda r: (r.get("ticker", ""), str(r.get("fiscal_year", "")),
                                                    r.get("period", ""), r.get("doc_type", ""), r["file_name"]))
        C.write_csv(C.MANIFEST_CSV, man, C.MANIFEST_COLS)
        queue = self.merge_queue(processed)
        C.write_csv(C.QUEUE_CSV, queue, C.QUEUE_COLS)
        runs = C.read_csv(C.RUNS_CSV)
        runs.append({"run_at_utc": self.now, "release_tag": a.tag, "priority": a.priority,
                     "tickers": " ".join(i["ticker"] for i in insts) if not a.universe_only else "(universe only)",
                     **self.stats, "queue_open": sum(1 for r in queue if r["status"] == "open"),
                     "dry_run": "1" if (a.dry_run or a.store_dir) else "0"})
        C.write_csv(C.RUNS_CSV, runs, C.RUNS_COLS)
        log(f"\nDone. {self.stats} | open queue items: {sum(1 for r in queue if r['status'] == 'open')}")
        return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tag", default="fsa-pdfs-2026q3", help="GitHub Release tag for this batch")
    p.add_argument("--priority", choices=["A", "all"], default="A")
    p.add_argument("--tickers", nargs="*", help="Only these tickers (default: pilot institutions)")
    p.add_argument("--all-institutions", action="store_true", help="Every enabled institution, not just the pilot")
    p.add_argument("--refresh-universe", action="store_true", help="Fill blanks in config/fsa_universe.csv from DSE first")
    p.add_argument("--universe-only", action="store_true", help="Only refresh the institution list")
    p.add_argument("--sync-release", action="store_true", help="Register PDFs uploaded to the Release by hand")
    p.add_argument("--dry-run", action="store_true", help="Save to data/raw/fsa_store/ instead of the Release")
    p.add_argument("--store-dir", help=argparse.SUPPRESS)
    p.add_argument("--repo", help="owner/repo (default: $GITHUB_REPOSITORY)")
    a = p.parse_args(argv)
    if not re.fullmatch(r"[A-Za-z0-9._-]+", a.tag):
        p.error("tag may contain only letters, digits, dot, dash and underscore")
    if a.universe_only:
        a.refresh_universe = True
    return Run(a).go()


if __name__ == "__main__":
    sys.exit(main())
