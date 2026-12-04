# Source feasibility (Phase 1)

Checked on **3 December 2026** with a web-reading tool (not from a GitHub runner, and not from
Bangladesh). "Seen" means the page loaded and its table layout and latest values were visible;
it does not mean a parser has run against it. The live parser run is the
**Live parser test** workflow → `docs/TEST_LOG_LIVE.md`.

| Source | Confirmed URL | What was seen | Rating | Built in Phase 1 |
|---|---|---|---|---|
| BB home page key rates | `bb.org.bd/en/index.php` | Repo 9.50%, SLF 11.00%, SDF 7.50%, bank rate 4.00% (label "last update 15.02.2026"); call money WAR 9.28 (2 Dec); DOMMR 9.24; BOFR 9.28; USDBDT reference 125.1582 | Fully automatable | Yes (`bb_homepage_rates`) |
| BB Exchange Rate of Taka | `.../econdata/exchangerate` | USD Bid/Ask/WAR 124.7500 (Dec 02, 2026); 10 cross rates; daily `.xls`/`.pdf`; archive by year | Fully automatable | Yes (`bb_fx`, with archive backfill) |
| BB Declared Exchange Rates of Banks | `exp.bb.org.bd/ords/f?p=104:1` | Oracle APEX app (session state) | Semi-automatic | No (not needed yet) |
| BB Call Money Market | `.../monetaryactivity/call_money_market` | 1 Dec 2026: Overnight 4,382.93 crore, high 11.00 / low 9.10 / avg 9.25, 58 deals. No history download | Fully automatable | Yes (`bb_call_money`) |
| BB Interest Rates (monthly) | `.../econdata/intrate` | Monthly rows by year: bank rate, call money WA, banks' WA deposit/lending, spread. June 2026: 6.16 / 11.86 / 5.70 | Fully automatable | Yes (`bb_interest_rates`) |
| BB T-bill/bond auctions | `.../monetaryactivity/treasury` | 30/11/2026: 91d 8.1193, 182d 8.3900, 364d 8.4298; bonds with re-issue notes and remaining-maturity buckets | Fully automatable | Yes (`bb_tbill`) |
| BB "Data of Treasury Bills & Bonds" | `.../monetaryactivity/tbillnbond` | Link found, not opened | Not rated | No |
| BB policy rate corridor | home page (above); `.../monetaryactivity/mptools` has no rates, only links | Repo/SLF/SDF only on the home page; MEI section 4.1 also gives them monthly | Fully automatable | Yes (via home page) |
| BB FX reserves | `.../econdata/intreserve` | Monthly gross and BPM6 by fiscal year. Sep 2026: 36,014.8 / 31,198.9 USD mn | Fully automatable | Yes (`bb_reserves`) |
| BB remittance | PDF `econdata/provisionalwrem/premittances.pdf`; HTML `.../econdata/wageremitance` | PDF: Nov 2026 release, bank-wise plus FY-by-month table back to 2019-20. **HTML page returned an error to the web reader twice** | Automatable with PDF parsing | Yes (`bb_remittance`, PDF) |
| BB Cost of Funds Index of NBFIs | `.../econdata/costofindex` | 13 months; Sep 2026 CoFI 8.05, adjusted 10.07. Unit not stated on the page | Fully automatable | Yes (`bb_cofi_nbfi`) |
| BB Major Economic Indicators: Monthly Update | `pub/monthly/selectedecooind/{yyyy}_{month}.pdf` | October 2026 edition exists. CPI P2P 8.27 (food 6.40, non-food 9.89); private credit 4.09% y-o-y (Sep); yields table; remittance Jul-Oct | Automatable with PDF parsing | Yes (`bb_mei`) |
| BB Monthly Economic Trends workbooks | `pub/monthly/econtrds/statisticaltable.xlsx`; `econdata/time_series_data1972-2024.xlsx` | Links confirmed; **file contents could not be read** by the web reader (binary) | Fully automatable (download); mapping needs one review | Yes (`bb_met_excel`, generic harvester) |
| BB MFS / digital finance statistics | `econdata/fin_digitalfstat/fin_digitalfstat.xlsx` (from Aug'25) and `fidfs_time_series_data.xlsx` (Dec'18-Jul'25) | Links confirmed, not opened | Fully automatable (likely) | No (Phase 2) |
| BB Scheduled Bank Statistics | none | Mentioned on the Economic Data page with no link | Manual only (for now) | No |
| BBS CPI / WRI release | `bbs.portal.gov.bd/pages/static-pages/6922de7a933eb65569e1ae8f` | "Monthly Release on Price & Wage Statistics" with PDF + Excel per month; link targets not visible; month list appeared to end at Feb 2026 | Semi-automatic | Parser built but **parked**: the host name does not resolve from GitHub (4 Dec). MEI supplies CPI/WRI |
| MCCI–PEB PMI | not verified | — | Semi-automatic (expected) | No (Phase 2) |
| National Savings, MoF, NBR | not verified | NSC sales, tax revenue, deficit financing are also in MEI sections 6.1–6.3 | Semi-automatic | No (Phase 2) |
| World Bank / IMF | documented free JSON APIs | — | Fully automatable | No (Phase 2) |
| ADB Asian Development Outlook | not verified | — | Semi-automatic | No (Phase 2) |
| Competitor deposit rates | per institution | — | Semi-automatic; app-only rates Manual only | No (Phase 3) |

## Added 4 December 2026: everything scrapable on bb.org.bd

All pages below were fetched from a GitHub runner and parsed; each is its own source.

| Source(s) | What | Rating |
|---|---|---|
| `bb_nsdp_*` (27 on, 3 off) | NSDP SDMX files: national accounts, CPI by group, central government operations and debt, depository corporations and central bank surveys, interest rates, DSEX, BOP (BPM6) and analytical BOP, external debt, reserves and reserve template, merchandise trade, IIP, exchange rates, industrial production, labour market, PPI, FSIs, wages, population, socio-demographic, financial access, monetary aggregates, remittances. Off by default (very detailed): BB balance sheet (10G, 224 series), DMB balance sheet (20G, 334), direction of trade (417) | Fully automatable |
| `bb_inst_rates_bank`, `bb_inst_rates_nbfi` | Weighted average deposit/lending rate and spread **for every bank and every NBFI**, monthly, plus industry rows | Fully automatable (history from now on) |
| `bb_fx_interbank`, `bb_fx_auction`, `bb_fx_refrate` | Interbank FX deals/volume/rates; BB FX auctions since Jul 2025; reference rate 11:00 and 17:00 | Fully automatable |
| `bb_mmrr` | DOMMR and BOFR rate, volume, deals | Fully automatable |
| `bb_remit_html` | Monthly remittance in USD and BDT | Fully automatable |
| `bbh_*` (11 pages) | Deposits and bank credit, money supply, monetary survey, inflation, national income, BOP summary, services, exports and imports by commodity, remittance by country and by bank, foreign aid and debt service | Fully automatable (each page shows only the latest periods; history builds up) |
| `bb_bankwise_rates_fnansys` | Bank-wise product rates (fnansys pages) | **Blocked** for GitHub by BB's firewall ("Request Rejected"); needs the desktop fallback |
| Not collected | PDF-only items (BOP graphs, remittance cost, district-wise remittance, primary dealer list, auction calendar), publications lists, MPS documents, IMF facility summary (no period column) | Manual or not data |

Notes: the period selectors on BB's HTML pages ignore direct requests, so those pages give the
latest periods only; the NSDP files supply long history. Values shown as "n.a.", "-" or "---" in the
SDMX files are skipped, never stored as zero.

## Findings worth knowing

* **Policy rate date label is unreliable.** The home page said "last update: 15.02.2026" while the
  MEI reports the repo rate was cut from 10.00% to 9.50% in **August 2026**. The parser stores the
  rate in force on each retrieval date instead of trusting that label.
* **The call money "Average" column is not labelled weighted.** The home page's "Weighted Average
  Interest Rate" (9.28 on 2 Dec) and the call money page's Overnight "Average" (9.25 on 1 Dec) are
  stored as separate indicators.
* **The CoFI page does not state units.** Stored as percent with a note on every row.
* **BBS portal.** The new BBS portal may be built with JavaScript, and its list may lag; inflation
  and WRI are guaranteed through the MEI PDF about a month after BBS releases them.

## Geo-blocking

**Result 4 Dec 2026 (Probe sources workflow):** all bb.org.bd URLs returned HTTP 200 from a GitHub
runner; no desktop fallback needed. bbs.portal.gov.bd failed name lookup (DNS) from GitHub.

Original note:

Not testable from here. The web-reading tool (servers outside Bangladesh) loaded every
bb.org.bd page except the remittance HTML page, which is mild evidence that BB does not block
foreign data centres in general. GitHub's runners use different (Azure) addresses, so run the
**Probe sources** workflow once after setup; the result is saved in
`data/probe/connectivity_github.json`. If sources fail there, switch them to the desktop fallback
(README, "Desktop fallback").
