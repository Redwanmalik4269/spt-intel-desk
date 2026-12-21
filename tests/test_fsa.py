"""Phase 3 PDF collector (scripts/fsa): classification, naming, crawling, storing, queue."""
from __future__ import annotations

import csv
import importlib
import json

import pytest


@pytest.fixture
def fsa(sandbox, tmp_path, monkeypatch):
    """Sandbox + a fake institution website served from fixtures + fresh module state."""
    from reportlab.pdfgen import canvas

    site = tmp_path / "site"
    site.mkdir()

    def pdf(name, lines):
        c = canvas.Canvas(str(site / name))
        for _ in range(3):                                  # 3 pages: full statements, not a PSI summary
            y = 800
            for line in lines * 6:                          # enough text to count as a text layer
                c.drawString(40, y, line)
                y -= 14
            c.showPage()
        c.save()
        return name

    q3 = pdf("q3.pdf", ["Consolidated and Separate Balance Sheet", "as at 30 September 2026"])
    ar = pdf("ar.pdf", ["Annual Report 2025", "Consolidated Financial Statements"])
    ar24 = pdf("ar24.pdf", ["Annual Report 2024"])
    p3 = pdf("p3.pdf", ["Disclosures under Pillar 3"])
    (site / "reports.html").write_text("""<html><body>
      <h2>Quarterly Financial Statements</h2>
      <table><tr><td>Q3 2026</td><td><a href="/files/Q3_FS_30_Sep_2026.pdf">Download</a></td></tr>
             <tr><td>Q2 2026</td><td><a href="/files/H1-2026.pdf">Download</a></td></tr></table>
      <h2>Annual Reports</h2>
      <ul><li><a href="/files/AR2025.pdf">Annual Report 2025</a></li>
          <li><a href="/files/AR2024.pdf">Annual Report 2024</a></li>
          <li><a href="/files/AGM_notice_2025.pdf">AGM Notice 2025</a></li>
          <li><a href="/files/misc.pdf">Brochure</a></li></ul>
      <a href="/investor/basel">Basel III Disclosures</a>
      <a href="/login">Login</a>
      </body></html>""")
    (site / "basel.html").write_text("""<html><body><h3>Market Discipline</h3>
      <a href="https://cdn.example.org/docs/Market_Discipline_2025.pdf">Disclosure 2025</a>
      <a href="/files/AR2025.pdf">Annual Report 2025</a></body></html>""")
    (site / "blocked.html").write_text("<html><title>Attention Required</title>captcha</html>")
    index = {
        "https://bank.example.com/reports": "site/reports.html",
        "https://bank.example.com/investor/basel": "site/basel.html",
        "https://bank.example.com/files/Q3_FS_30_Sep_2026.pdf": f"site/{q3}",
        "https://bank.example.com/files/H1-2026.pdf": f"site/{q3}",
        "https://bank.example.com/files/AR2025.pdf": f"site/{ar}",
        "https://bank.example.com/files/AR2024.pdf": f"site/{ar24}",
        "https://cdn.example.org/docs/Market_Discipline_2025.pdf": f"site/{p3}",
        "https://blocked.example.net/reports": "site/blocked.html",
    }
    (tmp_path / "fsa_index.json").write_text(json.dumps(index))
    monkeypatch.setenv("SPT_FIXTURES", str(tmp_path / "fsa_index.json"))

    root = sandbox["root"]
    with open(root / "config/fsa_universe.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["ticker", "name", "sector", "exchange", "year_end_month", "website", "reports_url",
                    "psi_url", "extra_pages", "pilot", "enabled", "notes"])
        w.writerow(["TESTBANK", "Test Bank PLC", "bank", "DSE", "12", "", "https://bank.example.com/reports",
                    "", "", "1", "1", ""])
        w.writerow(["WALLED", "Walled Finance", "nbfi", "DSE", "12", "", "https://blocked.example.net/reports",
                    "", "", "1", "1", ""])
        w.writerow(["NOPAGE", "No Page Ltd", "nbfi", "DSE", "12", "", "", "", "", "", "1", ""])

    import scripts.fsa.common as common
    importlib.reload(common)
    import scripts.fsa.classify, scripts.fsa.fetch, scripts.fsa.store, scripts.fsa.universe, scripts.fsa.collect
    for m in (scripts.fsa.classify, scripts.fsa.fetch, scripts.fsa.store, scripts.fsa.universe, scripts.fsa.collect):
        importlib.reload(m)
    return {"root": root, "store": tmp_path / "store", "collect": scripts.fsa.collect, "common": common,
            "classify": scripts.fsa.classify}


def rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


# ---------- classification ----------
@pytest.mark.parametrize("text,url,row,heading,expect", [
    ("Download", "https://x/Q3_FS_30_Sep_2026.pdf", "", "", ("fin_statements", 2026, "Q3")),
    ("Annual Report 2024", "https://x/a.pdf", "", "", ("annual_report", 2024, "FY")),
    ("Un-audited Financial Statements for the period ended 31 March 2026", "https://x/a.pdf", "", "",
     ("fin_statements", 2026, "Q1")),
    ("Audited Financial Statements 2025", "https://x/a.pdf", "", "", ("fin_statements", 2025, "FY")),
    ("2025", "https://x/disclosure.pdf", "", "Market Discipline Disclosures", ("basel_pillar3", 2025, "FY")),
    ("Download", "https://x/f.pdf", "Half Yearly Financial Statements 2026", "", ("fin_statements", 2026, "Q2")),
    ("Financial Statements", "https://x/FS-31.12.2025.pdf", "", "", ("fin_statements", 2025, "FY")),
])
def test_classify(fsa, text, url, row, heading, expect):
    c = fsa["classify"].classify(text, url, row, heading)
    assert (c.doc_type, c.fiscal_year, c.period) == expect


def test_priority_and_skip(fsa):
    cl = fsa["classify"]
    assert cl.priority_of(cl.classify("Q3 2026 Financial Statements", "https://x/a.pdf")) == "A"
    assert cl.priority_of(cl.classify("Q1 2023 Financial Statements", "https://x/a.pdf")) == "B"
    assert cl.priority_of(cl.classify("Annual Report 2019", "https://x/a.pdf")) is None
    assert cl.classify("Prospectus 2025 annual report", "https://x/a.pdf").skipped


def test_file_name_round_trip(fsa):
    C = fsa["common"]
    n = C.file_name("IDLC", 2026, "Q3", "fin_statements", "combined", "ab12cd34" + "0" * 56)
    assert n == "IDLC_2026_Q3_fin-statements_combined_ab12cd34.pdf"
    assert C.parse_file_name(n) == {"ticker": "IDLC", "fiscal_year": 2026, "period": "Q3",
                                    "doc_type": "fin_statements", "scope": "combined", "sha8": "ab12cd34"}
    assert C.parse_file_name("random.pdf") is None


# ---------- full run against the fake site ----------
def test_collect_stores_pdfs_and_queues_gaps(fsa):
    collect = fsa["collect"]
    rc = collect.main(["--tag", "fsa-test", "--store-dir", str(fsa["store"]), "--tickers", "TESTBANK", "WALLED", "NOPAGE"])
    assert rc == 0
    d = fsa["root"] / "data/fsa"
    man = rows(d / "manifest.csv")
    names = sorted(r["file_name"] for r in man)
    # Q3 2026 (combined, from first-page text), AR 2025, AR 2024, Pillar 3 2025 from the sub-page.
    assert [n.rsplit("_", 1)[0] for n in names] == [
        "TESTBANK_2024_FY_annual-report_unspecified",
        "TESTBANK_2025_FY_annual-report_consolidated",
        "TESTBANK_2025_FY_basel-pillar3_unspecified",
        "TESTBANK_2026_Q3_fin-statements_combined",
    ]
    stored = {p.name for p in (fsa["store"] / "fsa-test").glob("*.pdf")}
    assert stored == set(names)                                   # PDFs went to the store, not to git
    assert not list(d.glob("*.pdf"))
    for r in man:
        assert r["source_url"].startswith("https://") and r["retrieved_at_utc"] and len(r["sha256"]) == 64
        assert r["asset_url"].endswith("/releases/download/fsa-test/" + r["file_name"])
        assert r["file_name"].split("_")[-1][:8] == r["sha256"][:8]

    cands = {r["url"].rsplit("/", 1)[-1]: r["decision"] for r in rows(d / "candidates.csv")}
    assert cands["H1-2026.pdf"] in ("not-wanted", "duplicate-content")   # Q2 is priority B
    assert cands["AGM_notice_2025.pdf"] == "skip-pattern"
    assert cands["misc.pdf"] == "unclassified"

    cov = {(r["ticker"], r["requirement"]): r["met"] for r in rows(d / "coverage.csv")}
    assert all(cov[("TESTBANK", k)] == "1" for k in ("q3_2026_fs", "fy2025_accounts", "fy2024_accounts", "pillar3_2025"))

    q = rows(d / "manual_queue.csv")
    issues = {(r["ticker"], r["issue"]) for r in q if r["status"] == "open"}
    assert ("WALLED", "challenge_page") in issues
    assert ("NOPAGE", "no_reports_url") in issues
    assert ("WALLED", "missing_required") in issues
    assert not any(t == "TESTBANK" for t, _ in issues)

    # Second run: nothing new is downloaded, nothing duplicated.
    collect.main(["--tag", "fsa-test", "--store-dir", str(fsa["store"]), "--tickers", "TESTBANK"])
    man2 = rows(d / "manifest.csv")
    assert len(man2) == len(man)
    runs = rows(d / "runs.csv")
    assert runs[-1]["uploaded"] == "0" and int(runs[-1]["skipped_known"]) >= 3
    # WALLED was not processed in run 2, so its queue items stay open.
    assert any(r["ticker"] == "WALLED" and r["status"] == "open" for r in rows(d / "manual_queue.csv"))


def test_sync_registers_hand_uploaded_asset(fsa):
    collect = fsa["collect"]
    store = fsa["store"] / "fsa-test"
    store.mkdir(parents=True)
    src = fsa["root"].parent / "site" / "q3.pdf"
    import hashlib, shutil
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    good = f"WALLED_2026_Q3_fin-statements_combined_{sha[:8]}.pdf"
    shutil.copy(src, store / good)
    shutil.copy(src, store / "walled q3.pdf")
    collect.main(["--tag", "fsa-test", "--store-dir", str(fsa["store"]), "--tickers", "WALLED", "--sync-release"])
    d = fsa["root"] / "data/fsa"
    man = {r["file_name"]: r for r in rows(d / "manifest.csv")}
    assert man[good]["status"] == "manual-upload" and man[good]["ticker"] == "WALLED"
    assert man["walled q3.pdf"]["status"] == "check-name"
    cov = {(r["ticker"], r["requirement"]): r["met"] for r in rows(d / "coverage.csv")}
    assert cov[("WALLED", "q3_2026_fs")] == "1"


def test_universe_parsers(fsa):
    from scripts.fsa import universe
    company_html = """<table><tr><th>Web Address</th><td><a href="http://www.idlc.com">http://www.idlc.com</a></td></tr>
      <tr><th>Year End</th><td>31-Dec</td></tr></table>
      <p><a href="https://idlc.com/financial-reports">Financial Statements</a>
         <a href="https://idlc.com/price-sensitive-information-and-notices">Price Sensitive Information</a>
         <a href="/markets">DSE markets</a></p>"""
    det = universe.company_details(company_html, "https://www.dse.com.bd/company/IDLC")
    assert det == {"website": "http://www.idlc.com", "reports_url": "https://idlc.com/financial-reports",
                   "psi_url": "https://idlc.com/price-sensitive-information-and-notices", "year_end_month": "12"}


def test_universe_parser_current_dse_layout(fsa):
    from scripts.fsa import universe
    html = """<div>Website http://www.example.com Year-end December</div>
      <div class="flex"><span>Details of Financial Statement</span> <a href="https://example.com/fr">https://example.com/fr</a></div>
      <div class="flex"><span>Price Sensitive Information</span> <a href="https://example.com/psi">https://example.com/psi</a></div>"""
    assert universe.company_details(html, "https://www.dse.com.bd/company/X") == {
        "website": "http://www.example.com", "reports_url": "https://example.com/fr",
        "psi_url": "https://example.com/psi", "year_end_month": "12"}
