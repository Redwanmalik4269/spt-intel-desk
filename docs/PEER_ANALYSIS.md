# Peer analysis: capital adequacy

The **Peer analysis** page (`site/peer.html`) compares the capital strength of listed banks and NBFIs and shows where IDLC stands.

## Where the numbers come from

The figures were read by hand from audited annual reports and Basel III Pillar 3 disclosures. Each figure is stored with its report file and PDF page, and nothing is estimated. The inputs live in `data/fsa/peer/`:

| File | What it holds |
|---|---|
| `records.csv` | Capital figures: Tier 1, Tier 2, total capital, risk-weighted assets, capital ratio, Tier 1 and CET1 ratios. Solo and consolidated, by year, with `source_file` and `pdf_page`. |
| `fs_selected.csv` | Balance sheet and income statement items read automatically from the statements. |
| `fs_manual.csv` | The same items read by eye where automatic reading failed. These override `fs_selected.csv`. |
| `q3_2026.csv` | Latest interim period: Q3 2026 (nine months to 30 Sep 2026, unaudited). Balance sheet, period profit, and the capital ratio and NPL where the statement discloses them, with the prior-period columns and the source pages. |
| `aq_manual.csv` | Asset quality and liquidity: NPL ratio, provision required/kept/shortfall, regulator-approved deferral, leverage ratio, LCR, NSFR. `pages` and `note` give the source. |

The requirements (12.5% for banks with the buffer, 10% / Tk 100 crore for NBFIs, CET1, leverage, LCR, NSFR) are in `config/peer_capital.yaml`.

## Updating a figure or adding an institution

1. Edit the input CSV. Keep the report file and page with every number.
2. Rebuild:
   ```
   python scripts/fsa/peer/run.py --excel
   python -m pipeline.export
   python -m pytest tests/test_peer.py
   ```
   The first command writes `capital_tidy.csv`, `capital_latest.csv`, `metrics_inst.csv`, `validation.csv` and `coverage_status.csv`, and rebuilds the Excel download in `site/data/peer/`. The second command writes `site/data/peer.json` for the page.
   The Q3 step (`scripts/fsa/peer/q3.py`) writes `q3_metrics.csv` and adds "Q3:" checks to `validation.csv`. Each prior-period column in a Q3 statement must agree with the audited accounts on the same basis.
3. Open `validation.csv`. Every `fail` needs an explanation. Explanations live at the end of `scripts/fsa/peer/metrics.py`.

New institutions also need a line in the `META` table at the top of `scripts/fsa/peer/analyze.py` (name, sector, peer group).

The check "ratio found on cited page" needs the PDF page text, which is not kept in the repo. Without it, the rebuild keeps the result recorded when the pages were last read.

The rebuild makes no network or AI calls. The scheduled export only re-reads the CSVs. Figures change only when someone edits the inputs.

## What the page shows

- Headline tiles: IDLC's ratio and rank, how many banks and NBFIs meet the requirement, and median bank NPL.
- Filters: sector, ratio view (as reported, consolidated, or with the deferred provision shortfall charged), peer group, status, and up to five peers to compare.
- Charts:
  - Ranking against the requirement.
  - Reported vs adjusted ratio.
  - NPL against capital.
  - Tier 1 / Tier 2 mix.
  - Change over the year.
  - Ratio over time.
- IDLC vs chosen peers, with a rank for each metric.
- Risk map of pass/fail rules.
- A sortable table where each row opens a full profile with its source pages.
- Data checks and coverage.

Links: `peer.html#bank` opens the bank view, and `peer.html#open=IDLC` opens an institution's profile.

## Adding the next quarter

Put the new statements' figures in a new `qN_YYYY.csv` with the same columns as `q3_2026.csv`, point `q3.py` at it, and rerun. Read the comparative columns as well, because they check the scope (solo or consolidated) and the column order. In Q3 2026 that check caught a wrong-year balance sheet in NCC's FY2025 figures.

## Known gaps

- Most institutions have only FY2024 and FY2025, so multi-year trends need older reports added to `records.csv`.
- NRBC, Shahjalal and Southeast have no reports.
- Prime Bank, ICB Islamic and ICB have no NPL figure.
- At Q3 2026, only BRAC, City, Dutch-Bangla and Rupali disclose a capital ratio, and only BRAC and EBL an NPL ratio. No NBFI discloses either.
- MTB, NRB, Premier Bank, LankaBangla and Bangladesh Finance published only consolidated Q3 statements.
- Standard Bank's Q3 file in the folder is its corporate governance report, not its statements.
- Tier 2 is not yet split into sub-debt and general provisions.
