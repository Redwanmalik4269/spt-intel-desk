# Manual inputs

Use these only for public figures with no machine-readable source (for example app-only digital
deposit rates). Every row must have an `evidence_url` (the page, PDF or screenshot link where you
saw the figure). Values appear on the site as **MANUAL**.

How to add one, in the browser:
1. On GitHub, open this folder and choose *Add file → Create new file*, e.g. `digital_deposits.csv`
   (or edit an existing file with the pencil icon).
2. First line must be:
   `indicator_id,period_date,value,unit,evidence_url,entered_by,notes`
3. One row per figure, e.g.
   `manual_bkash_dps_12m_rate,2026-11-30,7.50,percent,https://example.org/where-you-saw-it,Rafi,12-month DPS via bKash`
4. Commit. The "Rebuild site data" workflow reads it within a few minutes.

Rules: `period_date` as YYYY-MM-DD; `indicator_id` either from `config/indicators.yaml` or starting
with `manual_`; units: percent, bdt_bn, crore_bdt, usd_mn, index, bdt_per_usd. Files starting with
`_` (like `_TEMPLATE.csv`) are ignored. Deleting a row later does not delete it from the database;
to correct a value, add the corrected row (it is stored as a revision).
