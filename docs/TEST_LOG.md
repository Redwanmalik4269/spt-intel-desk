# Phase 1 test log

## Update, 4 December 2026: first live run (GitHub runner)

The **Live parser test** and **Probe sources** workflows ran on GitHub's servers.
Full output: `docs/TEST_LOG_LIVE.md` and `data/probe/connectivity_github.json`.

| Source | First live run | After fixes |
|---|---|---|
| bb_homepage_rates | OK, 8 rows (repo 9.50, SLF 11.00, SDF 7.50, DOMMR 9.26) | - |
| bb_fx | OK, USD WAR 124.75 (3 Dec) and cross rates | - |
| bb_call_money | OK, overnight avg 9.29, volume 4,377.91 crore (3 Dec) | - |
| bb_interest_rates | OK, 76 rows to Sep 2026 (deposit 6.09, lending 11.80) | - |
| bb_tbill | **Failed**: picked the "Range of yields" column | Fixed: uses "Cut off yield (%)"; also reads BB's standard 2-20 year curve. Tested on the saved live page |
| bb_reserves | OK, to Oct 2026 (gross 36,327.5 USD mn) | - |
| bb_remittance | OK, 89 months to Nov 2026 (Nov: 2,940.5 USD mn) | - |
| bb_cofi_nbfi | OK, Sep 2026 8.05 / adjusted 10.07 | - |
| bb_mei | Partly: CPI and yields OK; WRI, remittance, money & credit not recognised | Fixed all three (8-column WRI table, curly apostrophe, column dates wrapped over two lines). Tested on the saved live October edition: CPI 8.27, WRI 7.63, private credit 4.09, broad money 12.97 |
| bb_met_excel | OK but 2,886 duplicate rows (sheets with stacked tables) | Fixed: stacked tables split into separate series |
| bbs_cpi_wri | **Failed**: `bbs.portal.gov.bd` does not resolve from GitHub (DNS) | Parked (disabled). CPI/WRI come from bb_mei |
| manual_inputs | No rows (none entered yet) | - |

**Geo-blocking:** every bb.org.bd URL returned HTTP 200 from GitHub's runner, so the desktop
fallback is **not needed**. Only the BBS portal failed, at the DNS step (the name could not be looked
up), which is not something a desktop run in Bangladesh would necessarily fix. It's untested from there.

**Saving the first collection:** the first collection run gathered history for 41 minutes but its
save step clashed with a concurrent site-rebuild commit, so nothing was stored. The workflows now
replay their commit on top of any newer one (fresh data wins on a clash) and rebuild the site JSON
after that; the run was restarted. Missing-file (404) responses are no longer retried, which
shortens the history backfill.

**Second collection run (restarted, 16:42-17:14 Dhaka): saved.** Stored: home-page rates 8, FX 264
(BB's archive only goes back to 1 Oct 2026, so 44 days), call money 4, interest rates 76 months,
T-bills 15, reserves 48 months, remittance 89 months, CoFI 26, MEI 428 values from 41 editions
(Jul 2023 - Oct 2026; older editions lay out WRI/remittance differently, so those sections come only
from recent editions). Duplicate currency rows inside archive files are now ignored.
The workbook harvester was paused and its 50,860 raw values removed: some month rows had been given
the wrong year.

---

# Original Phase 1 log (3 December 2026)

Date: 3 December 2026 (Dhaka). Built and tested in a sandboxed build environment.

## 1. Live parser runs: NOT DONE from the build environment

The build environment's outbound network blocks Bangladeshi government hosts. Both attempts
failed before reaching the site:

```
bb_homepage_rates  FAILED  ProxyError ... Tunnel connection failed: 403 Forbidden
                   (agent proxy: no rule or network setting allows this host)
bb_fx              FAILED  (same)
```

So **no parser has yet been run against a live page or file.** The live test log is produced
by you, in one click, after setup:

* GitHub: **Actions → Live parser test → Run workflow** → writes `docs/TEST_LOG_LIVE.md`
  (rows retrieved, newest period, 5 sample values per source, warnings, errors).
* Desktop: `python scripts/live_test.py --label desktop --out docs/TEST_LOG_LIVE_desktop.md`

Comparing the two also answers the geo-blocking question.

## 2. Live structure checks (web-reading tool)

Every source URL was opened with a web-reading tool on 3 Dec 2026, which shows each page as text.
Table headers, date formats and the newest values were recorded and the parsers were written to
those layouts. Results are in `docs/FEASIBILITY.md`. Not reachable or not readable:

| Source | Problem |
|---|---|
| `econdata/wageremitance` (remittance HTML page) | Returned an error twice. The PDF route works and is the one used. |
| `statisticaltable.xlsx`, `time_series_data1972-2024.xlsx` | Binary; layout not visible. Parser is a generic harvester; review after first run. |
| BBS price & wage page | Link targets not visible; possibly built by JavaScript. Best-effort parser; MEI is the fallback. |
| Exchange-rate archive `.xls` files | Layout not visible. Reader handles real Excel and HTML-in-disguise. |
| Declared rates of banks (APEX app), PMI, NSD, MoF, NBR, ADB | Not opened (not in Phase 1). |

## 3. Offline tests (25 of 25 passed)

`python -m pytest -q` against fixtures in `tests/fixtures/`. The HTML fixtures were rebuilt by hand
from the text renderings above (real newest values, invented older rows marked TEST-ONLY); the
PDF/Excel fixtures are generated. **They prove the pipeline logic and the parsers' handling of the
layouts as seen, not that the parsers work on the live files.**

| Test | What it checks | Result |
|---|---|---|
| test_homepage | repo 9.50, SLF 11.00, SDF 7.50, bank rate 4.00, call WAR 9.28 (2 Dec), DOMMR 9.24, USDBDT ref 125.1582; policy rate stored on retrieval date, page label kept in notes | passed |
| test_fx_page_and_archive | USD WAR 124.75; EUR mid of bid/ask; archive "xls" that is really HTML read; a 404 archive file reported, not fatal | passed |
| test_call_money | Overnight avg 9.25 / high 11.00 / low 9.10 on 1 Dec; volume 4,382.93 crore | passed |
| test_interest_rates_spread_check | deposit 6.16 (Jun 2026), lending 12.02 (Jan), call 10.01 (Mar); year rows with colspan handled | passed |
| test_tbill_buckets | 91d 8.1193, 364d 8.4298; 10-yr re-issue lands in 2-yr bucket 8.3499; FRTB 3y 9.00 | passed |
| test_reserves_fiscal_year_groups | Sep 2026 gross 36,014.8; FY 2025-26 June → June 2026 | passed |
| test_cofi | Sep 2026 8.05; Sep 2025 adjusted 10.84 | passed |
| test_remittance_row_total_check | FY rows read; a row whose months don't sum to its total is FLAGGED | passed |
| test_mei_sections | CPI Oct 8.27 / food 6.40 / 12MA 8.66; newer edition's 8.34 replaces older 8.36 with note; yield row breaking the SDF ≤ repo ≤ SLF check rejected; private credit 4.09; remittance read from 14.1 but not from the look-alike bank-balance table | passed |
| test_met_harvester | period column and headers found; FY + month rows; every raw series FLAGGED | passed |
| test_bbs_best_effort | link discovery and label search; values FLAGGED until layout confirmed | passed |
| test_full_run_then_no_change | all 12 connected sources succeed; unit normalisation keeps original; second run = NO_CHANGE, no duplicate rows | passed |
| test_revision_is_appended_not_overwritten | changed value stored as new vintage, status REVISED, old value kept | passed |
| test_one_failure_does_not_stop_run_and_marks_stale | HTTP 500 and a broken layout fail only their sources; others finish; last value kept and shown STALE; issue "create" planned; recovery plans "close" | passed |
| test_flagged_values_and_headline_choice | headline uses newest unflagged value; newer flagged value shown separately | passed |
| test_manual_inputs_need_evidence | row without evidence link rejected; accepted row is MANUAL with its evidence URL | passed |
| test_runner_mode_split | `runner_mode: desktop` makes GitHub skip all sources and the desktop run them | passed |
| test_export_transformations | month-on-month difference computed; refresh counts exported | passed |
| test_periods, test_validation_rules, test_gaps, test_schedule | dates, bounds, jumps, future dates, duplicates, unit conversion, gap detection, schedule windows | passed |
| test_robots_respected, test_access_refused_is_not_retried | disallowed path never requested; 403 not retried | passed |
| test_config_integrity | every source/indicator cross-reference valid; every parser imports | passed |

## 4. Site check

The Refresh Centre was rendered in headless Chrome at 1280 px and 390 px wide, with the fixture
run's data (test data, not published) and in its empty "no data collected yet" state. The shipped
`site/data/` holds the empty state; the first workflow run replaces it.

## Phase 2: sector page (14 Dec 2026)

* `bb_sbs_sector` and `bb_nbfi_sector` read the five newest quarterly releases (banks to Sep 2026,
  NBFCs to Jun 2026). In all ten workbooks the top-level rows add to the printed grand total.
* The files were downloaded by the debug-fetch workflow and loaded by replaying them through the
  pipeline. A live scheduled collection of these two sources has not run yet: check after the merge.
* `site/sectors.html` was rendered at 1200 px and 390 px wide with no console errors.
* Watch: bank SME industry loans jumped in the Sep 2026 quarter while large-industry accounts fell,
  which may be a reclassification.
