# Live parser test log — github-runner

Run at 2026-12-04T09:55:57+00:00 from **github-runner**. Each parser was run once against
the live source with `backfill = false` in a temporary folder (nothing was stored).

| Source | Result | Rows | Flagged | Rejected | Newest period | Time (s) |
|---|---|---|---|---|---|---|
| bb_homepage_rates | OK | 8 | 0 | 0 | 2026-12-04 | 9.2 |
| bb_fx | OK | 6 | 0 | 0 | 2026-12-03 | 0.6 |
| bb_call_money | OK | 4 | 0 | 0 | 2026-12-03 | 2.7 |
| bb_interest_rates | OK | 76 | 0 | 0 | 2026-09-30 | 3.0 |
| bb_tbill | **FAILED** | 0 | - | - | - | 3.2 |
| bb_reserves | OK | 48 | 1 | 0 | 2026-10-31 | 2.8 |
| bb_remittance | OK | 89 | 0 | 0 | 2026-11-30 | 4.7 |
| bb_cofi_nbfi | OK | 26 | 0 | 0 | 2026-09-30 | 1.3 |
| bb_mei | OK | 38 | 0 | 0 | 2026-10-31 | 25.6 |
| bb_met_excel | OK | 49202 | 49202 | 2886 | 2025-06-30 | 22.7 |
| bbs_cpi_wri | **FAILED** | 0 | - | - | - | 33.6 |
| manual_inputs | NO ROWS | 0 | 0 | 0 | - | 0.0 |

HTTP requests made: 14

## bb_homepage_rates
URL: https://www.bb.org.bd/en/index.php

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| dommr_on | 2026-12-03 | 9.26 | percent | 9.26 percent | VERIFIED |
| bank_rate | 2026-12-04 | 4 | percent | 4 percent | VERIFIED |
| policy_rate_repo | 2026-12-04 | 9.5 | percent | 9.5 percent | VERIFIED |
| policy_rate_sdf | 2026-12-04 | 7.5 | percent | 7.5 percent | VERIFIED |
| policy_rate_slf | 2026-12-04 | 11 | percent | 11 percent | VERIFIED |

## bb_fx
URL: https://www.bb.org.bd/en/index.php/econdata/exchangerate

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| fx_eur_bdt | 2026-12-03 | 135.2103 | bdt_per_unit | 135.2103 bdt_per_unit | VERIFIED |
| fx_gbp_bdt | 2026-12-03 | 162.33715 | bdt_per_unit | 162.33715 bdt_per_unit | VERIFIED |
| fx_inr_bdt | 2026-12-03 | 1.3416 | bdt_per_unit | 1.3416 bdt_per_unit | VERIFIED |
| fx_jpy_bdt | 2026-12-03 | 0.77565 | bdt_per_unit | 0.77565 bdt_per_unit | VERIFIED |
| fx_usd_bdt_war | 2026-12-03 | 124.75 | bdt_per_usd | 124.75 bdt_per_usd | VERIFIED |

## bb_call_money
URL: https://www.bb.org.bd/en/index.php/monetaryactivity/call_money_market

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| call_on_avg | 2026-12-03 | 9.29 | percent | 9.29 percent | VERIFIED |
| call_on_high | 2026-12-03 | 11 | percent | 11 percent | VERIFIED |
| call_on_low | 2026-12-03 | 9.15 | percent | 9.15 percent | VERIFIED |
| call_on_volume | 2026-12-03 | 43.7791 | bdt_bn | 4377.91 crore_bdt | VERIFIED |

## bb_interest_rates
URL: https://www.bb.org.bd/en/index.php/econdata/intrate

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| spread_banks | 2026-08-31 | 5.67 | percent | 5.67 percent | VERIFIED |
| call_money_wavg_m | 2026-09-30 | 8.84 | percent | 8.84 percent | VERIFIED |
| deposit_rate_wavg_banks | 2026-09-30 | 6.09 | percent | 6.09 percent | VERIFIED |
| lending_rate_wavg_banks | 2026-09-30 | 11.8 | percent | 11.8 percent | VERIFIED |
| spread_banks | 2026-09-30 | 5.71 | percent | 5.71 percent | VERIFIED |

## bb_tbill
URL: https://www.bb.org.bd/en/index.php/monetaryactivity/treasury

**Error:** `LayoutChanged: no table with Issue date / Tenor / Cut off yield columns`

```
Traceback (most recent call last):
  File "/home/runner/work/spt-intel-desk/spt-intel-desk/scripts/live_test.py", line 61, in main
    res = importlib.import_module(f"parsers.{src['parser']}").run(ctx)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/runner/work/spt-intel-desk/spt-intel-desk/parsers/bb_tbill.py", line 80, in run
    raise LayoutChanged("no table with Issue date / Tenor / Cut off yield columns")
parsers.base.LayoutChanged: no table with Issue date / Tenor / Cut off yield columns

```

## bb_reserves
URL: https://www.bb.org.bd/en/index.php/econdata/intreserve

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| reserves_gross | 2026-08-31 | 37.3523 | usd_bn | 37352.3 million_usd | VERIFIED |
| reserves_bpm6 | 2026-09-30 | 31.1989 | usd_bn | 31198.9 million_usd | VERIFIED |
| reserves_gross | 2026-09-30 | 36.0148 | usd_bn | 36014.8 million_usd | VERIFIED |
| reserves_bpm6 | 2026-10-31 | 31.4613 | usd_bn | 31461.3 million_usd | VERIFIED |
| reserves_gross | 2026-10-31 | 36.3275 | usd_bn | 36327.5 million_usd | VERIFIED |

## bb_remittance
URL: https://www.bb.org.bd/econdata/provisionalwrem/premittances.pdf

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| remittance_monthly | 2026-07-31 | 2858.76 | usd_mn | 2858.76 million_usd | VERIFIED |
| remittance_monthly | 2026-08-31 | 2967.53 | usd_mn | 2967.53 million_usd | VERIFIED |
| remittance_monthly | 2026-09-30 | 2766.02 | usd_mn | 2766.02 million_usd | VERIFIED |
| remittance_monthly | 2026-10-31 | 2879.09 | usd_mn | 2879.09 million_usd | VERIFIED |
| remittance_monthly | 2026-11-30 | 2940.5 | usd_mn | 2940.5 million_usd | VERIFIED |

## bb_cofi_nbfi
URL: https://www.bb.org.bd/en/index.php/econdata/costofindex

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| nbfi_cofi_adjusted | 2026-07-31 | 9.98 | percent | 9.98 percent | VERIFIED |
| nbfi_cofi | 2026-08-31 | 8.32 | percent | 8.32 percent | VERIFIED |
| nbfi_cofi_adjusted | 2026-08-31 | 9.97 | percent | 9.97 percent | VERIFIED |
| nbfi_cofi | 2026-09-30 | 8.05 | percent | 8.05 percent | VERIFIED |
| nbfi_cofi_adjusted | 2026-09-30 | 10.07 | percent | 10.07 percent | VERIFIED |

## bb_mei
URL: https://www.bb.org.bd/pub/monthly/selectedecooind/{yyyy}_{monthname}.pdf

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| cpi_nonfood_p2p | 2026-10-31 | 9.89 | percent | 9.89 percent | VERIFIED |
| tbill_14d_wavg_m | 2026-10-31 | 8.83 | percent | 8.83 percent | VERIFIED |
| tbill_182d_wavg_m | 2026-10-31 | 8.3 | percent | 8.3 percent | VERIFIED |
| tbill_364d_wavg_m | 2026-10-31 | 8.41 | percent | 8.41 percent | VERIFIED |
| tbill_91d_wavg_m | 2026-10-31 | 8.1 | percent | 8.1 percent | VERIFIED |

Warnings:

- 2026-10: wri: section not recognised
- 2026-10: remittance: section not recognised
- 2026-10: money and credit: section not recognised

## bb_met_excel
URL: https://www.bb.org.bd/pub/monthly/econtrds/statisticaltable.xlsx

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|
| met_ts_xxxi_statistics_revised_budget_only_17 | 2025-06-30 | 797000 | as_published | 797000 as_published | FLAGGED |
| met_ts_xxxi_statistics_revised_budget_only_18 | 2025-06-30 | -251600 | as_published | -251600 as_published | FLAGGED |
| met_ts_xxxi_statistics_revised_budget_only_19 | 2025-06-30 | 90700 | as_published | 90700 as_published | FLAGGED |
| met_ts_xxxi_statistics_revised_budget_only_20 | 2025-06-30 | 160900 | as_published | 160900 as_published | FLAGGED |
| met_ts_xxxi_statistics_table_xxix_financin_21 | 2025-06-30 | 251600 | as_published | 251600 as_published | FLAGGED |

Warnings:

- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_10', '2019-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_10', '2020-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_10', '2021-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_11', '2019-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_11', '2020-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_12', '2019-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_12', '2020-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_f_12', '2021-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_w_13', '2019-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_w_13', '2020-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_w_13', '2021-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_w_14', '2019-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_w_14', '2020-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_forex_reserves_exchange_rate_w_14', '2021-06-30', 'bb_met_excel')
- duplicate in same run dropped: ('met_cur_table_ib_rate_of_inflation_in_banglades_1', '2019-06-30', 'bb_met_excel')

## bbs_cpi_wri
URL: https://bbs.portal.gov.bd/pages/static-pages/6922de7a933eb65569e1ae8f

**Error:** `FetchError: ConnectionError: HTTPSConnectionPool(host='bbs.portal.gov.bd', port=443): Max retries exceeded with url: /pages/static-pages/6922de7a933eb65569e1ae8f (Caused by NameResolutionError("HTTPSConnection(host='bbs.portal.gov.bd', port=443): Failed to resolve 'bbs.portal.gov.bd' ([Errno -2] Name or service not known)"))`

```
Traceback (most recent call last):
  File "/home/runner/work/spt-intel-desk/spt-intel-desk/scripts/live_test.py", line 61, in main
    res = importlib.import_module(f"parsers.{src['parser']}").run(ctx)
          ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/home/runner/work/spt-intel-desk/spt-intel-desk/parsers/bbs_cpi_wri.py", line 51, in run
    resp = ctx.http.get(url)
           ^^^^^^^^^^^^^^^^^
  File "/home/runner/work/spt-intel-desk/spt-intel-desk/pipeline/http.py", line 92, in get
    raise last_err or FetchError(f"Failed to fetch {url}")
pipeline.http.FetchError: ConnectionError: HTTPSConnectionPool(host='bbs.portal.gov.bd', port=443): Max retries exceeded with url: /pages/static-pages/6922de7a933eb65569e1ae8f (Caused by NameResolutionError("HTTPSConnection(host='bbs.portal.gov.bd', port=443): Failed to resolve 'bbs.portal.gov.bd' ([Errno -2] Name or service not known)"))

```

## manual_inputs
URL: data/manual/

Sample (newest 5):

| Indicator | Period | Value | Unit | Original | Status |
|---|---|---|---|---|---|

