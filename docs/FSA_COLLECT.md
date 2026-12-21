# Phase 3: collecting financial statement PDFs

The collector finds and downloads the published financial statements of DSE-listed banks and
NBFIs (FY2022 to FY2026, calendar years). It runs only on GitHub Actions.

## Where things go

| What | Where | In git? |
|---|---|---|
| The PDFs | Assets on a GitHub Release, one per batch (e.g. tag `fsa-pdfs-2026q3`) | **No** |
| Institution list | `config/fsa_universe.csv` | Yes |
| Rules (years, priorities, patterns, limits) | `config/fsa_collect.yaml` | Yes |
| Direct PDF links you add by hand | `config/fsa_documents.csv` | Yes |
| What was stored, with source URL, SHA-256, retrieval time | `data/fsa/manifest.csv` | Yes |
| Every PDF link seen and what was done with it | `data/fsa/candidates.csv` | Yes |
| Priority-A checklist per institution | `data/fsa/coverage.csv` | Yes |
| Things a person has to do | `data/fsa/manual_queue.csv` | Yes |
| One line per run | `data/fsa/runs.csv` | Yes |

File names: `{ticker}_{fiscal_year}_{period}_{doc_type}_{scope}_{sha8}.pdf`, for example
`IDLC_2026_Q3_fin-statements_combined_1a2b3c4d.pdf`.
period is Q1, Q2, Q3 or FY; doc_type is `annual-report`, `fin-statements` or `basel-pillar3`;
scope is `consolidated`, `standalone`, `combined` (both in one file) or `unspecified`;
sha8 is the first 8 characters of the file's SHA-256.

## Running it

GitHub, Actions tab, **FSA PDF collection**, Run workflow. Leave tickers blank for the 11 pilot
institutions (marked `pilot=1` in the universe file), or type tickers, or tick "all institutions".
Priority A covers Q3 2026 statements, FY2024 and FY2025 accounts and Pillar 3 capital disclosures.

## When a site cannot be collected

The collector respects robots.txt, waits between requests, and never tries to get past a login,
CAPTCHA or firewall page. Such sites, and any priority-A document it could not find, appear in
`data/fsa/manual_queue.csv`. Two ways to fill a gap:

1. **You have a direct link to the PDF**: add a row to `config/fsa_documents.csv`
   (ticker, url, and if you know them fiscal_year, period, doc_type, scope) and run again.
2. **You downloaded the PDF yourself**: open the Release on GitHub, Edit, attach the file named by
   the pattern above (use any 8 characters for sha8 if unsure), save, then run the workflow with
   "Register PDFs uploaded to the Release by hand" ticked. It is added to the manifest as
   `manual-upload`; a badly named file is listed as `check-name`.

## Reading the PDFs for extraction

From any machine with the GitHub CLI: `gh release download fsa-pdfs-2026q3 --pattern "IDLC_*"`.
Inside a Claude session (where GitHub's GraphQL API is refused), use the REST API instead:
find the asset id with `gh api repos/Redwanmalik4269/spt-intel-desk/releases/tags/fsa-pdfs-2026q3`, then
`gh api -H "Accept: application/octet-stream" repos/Redwanmalik4269/spt-intel-desk/releases/assets/ID > file.pdf`.

Many statement PDFs are scans with no text layer (`has_text` = 0 in the manifest); read those page by page as images.
