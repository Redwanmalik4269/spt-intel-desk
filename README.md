# SP&T Economic & Market Intelligence Desk — Phase 1: data foundation

Collects Bangladesh macro and market data from public sources on a schedule, checks it, keeps
every version, and publishes a **Data Refresh Centre** web page your team opens from a link.
No servers, no paid services, no AI at runtime, no company data.

**What Phase 1 delivers**
* 55 connected sources from Bangladesh Bank (+ manual inputs): 67 curated indicators on the main page,
  plus a **Data library** of ~2,900 further series - every SDMX file on BB's IMF data page (NSDP:
  GDP, CPI by group, government finance, debt, money and credit, interest rates, BOP, IIP, reserves,
  trade, industrial production, PPI, wages, financial soundness, financial access...) with full
  history, and BB's HTML data pages (bank-wise and NBFI-wise deposit/lending rates, FX auctions,
  interbank FX, reference rates, DOMMR/BOFR, BOP and trade detail, money supply, monetary survey).
  The Monthly Economic Trends workbook harvester is built but paused until Phase 2 maps its tables.
* Validation, unit normalisation, revision tracking, STALE handling, automatic GitHub Issues.
* Scheduled GitHub Actions workflow, desktop fallback for Windows, geo-block probe.
* The Data Refresh Centre page (status of every source + latest figures with source links).

**Status (4 Dec 2026):** set up and live. All Bangladesh Bank sources work from GitHub's servers;
see `docs/TEST_LOG.md` for the live test results and the fixes made after them.

---

## Decisions taken (change them if you disagree)

| Question | Choice | Why |
|---|---|---|
| Public or private repo | **Public** | Actions minutes on standard GitHub-hosted runners are free for public repos; private repos on GitHub Free get 2,000 min/month. Only public data is stored. The dashboard itself is still behind a login. |
| Host | **Cloudflare Pages**, connected to the repo | Free, redeploys on every push, and pairs with Cloudflare Access. (Cloudflare now steers new projects to Workers static assets; Pages still works and is simpler here. Your earlier prototype already runs on pages.dev.) |
| Access control | **Team password** via a Cloudflare Pages Function | Free with no card. (Cloudflare Access with per-person email codes is free too, but needs a card on file; see step 7.) |
| Schedule | 13:17 and 18:47 Dhaka, Sunday–Thursday; Saturday 10:23 weekly checks | After BB posts daily FX/call money, and after end-of-day pages. |
| Selected institution | IDLC Finance PLC (public name only; used from Phase 3) | Change in `config/settings.yaml`. |

---

## How it works

```
GitHub Actions (cron) ─► fetch (robots.txt, 3 s between requests) ─► parse (one file per source)
  ─► validate (bounds, jumps, units, duplicates) ─► append to data/master/*.csv (never overwrite)
  ─► export JSON to site/data/ ─► commit ─► Cloudflare Pages redeploys ─► Access checks email
                          └─► failed source? keep last value, mark STALE, open a GitHub Issue
```

| Folder | What is in it |
|---|---|
| `config/` | **All editable logic**: `sources.yaml` (registry), `indicators.yaml` (catalogue), `validation.yaml` (rules), `settings.yaml`, `parsers/*.yaml` (column maps) |
| `parsers/` | One small module per source |
| `pipeline/` | Runner, HTTP client, validation, storage, export, issues |
| `data/master/` | The database: one long-format CSV per source, every vintage kept |
| `data/state/`, `data/refresh_log.csv` | Per-source status and the run log |
| `data/manual/` | Hand-entered public figures (with evidence links) |
| `data/probe/` | Geo-block test results; workbook inventories |
| `site/` | The static web page; `site/data/` is generated |
| `desktop/` | Windows fallback scripts |
| `docs/` | Feasibility, test logs, how-tos |

**Database columns** (long format): `indicator_id, indicator_name, category, frequency, period_date,
value, unit, original_value, original_unit, source_id, source_url, release_date, retrieved_at,
vintage, status, notes`. Status is `VERIFIED`, `REVISED`, `FLAGGED` or `MANUAL` in storage;
`STALE` is applied on the site when a source fails or goes quiet. Monthly periods use the last day
of the month; fiscal years run July–June.

---

## Setup (about 30 minutes, all in the browser except step 1)

### 1. Put the code on GitHub
1. Create a free account at github.com if you don't have one.
2. Top-right **+ → New repository**. Name: `spt-intel-desk`. Choose **Public**. Don't add a README.
3. Unzip this project on your PC. Easiest upload: on the new repo page click **uploading an existing
   file**, drag in *everything inside* the unzipped folder (including the hidden `.github` folder —
   on Windows turn on *View → Hidden items* first), and **Commit changes**.
   (Or with Git: `git init`, `git add .`, `git commit -m "Phase 1"`, `git branch -M main`,
   `git remote add origin https://github.com/<you>/spt-intel-desk.git`, `git push -u origin main`.)
4. Check the repo shows `.github/workflows/collect.yml`. If not, the hidden folder was skipped.

### 2. Allow the workflows to write
Repo **Settings → Actions → General → Workflow permissions** → **Read and write permissions** → Save.
Then open the **Actions** tab and click **I understand my workflows, enable them** if asked.

### 3. Contact email (already set to filmfreakred@gmail.com)
Edit `config/settings.yaml` (pencil icon) → replace `CHANGE-ME@example.com` in `user_agent` with an
email you are happy for site owners to see. Commit. (Polite bots identify themselves.)

### 4. First data run
**Actions → Collect data → Run workflow**. The first run of each source fetches history
(FX archive for the last 365 days, MEI editions since July 2023, remittance since FY2019-20), so it
takes 15–40 minutes. Later runs take 1–3 minutes.

### 5. Live parser test and geo-block test (do this once)
* **Actions → Probe sources → Run workflow** → result in the run's Summary and
  `data/probe/connectivity_github.json`. Any source that isn't HTTP 200 from GitHub is a
  candidate for the desktop fallback.
* **Actions → Live parser test → Run workflow** → `docs/TEST_LOG_LIVE.md` shows rows and sample
  values per parser. Check a few sample values against the source pages by eye.
* Send me (or fix with `docs/FIX_A_PARSER.md`) anything that failed.

### 6. Publish with Cloudflare Pages (done: spt-intel-desk.pages.dev)
1. Sign up at dash.cloudflare.com (free).
2. **Workers & Pages → Create → Pages → Connect to Git** → authorise GitHub → pick `spt-intel-desk`.
3. Build settings: Framework preset **None**, Build command **(leave empty)**, Build output directory
   **`site`**. **Save and Deploy**.
4. You get `https://spt-intel-desk.pages.dev` (or similar). Every data commit redeploys it.

### 7. Lock it with the team password (done)
The site is protected by `functions/_middleware.js`, a Cloudflare Pages Function that asks for a
password before showing any page (browser sign-in box; any user name, the team password).
* **Set or change the password:** Cloudflare dashboard → Workers & Pages → spt-intel-desk → Settings →
  Variables and secrets → `SITE_PASSWORD` (type Secret). Then redeploy (Deployments → ⋯ → Retry
  deployment, or wait for the next data commit).
* **Fails closed:** with no `SITE_PASSWORD`, nobody gets in. The Functions "Fail open/closed" setting
  is set to **Fail closed**, so if the free daily allowance (100,000 requests) were ever used up the
  site shows an error rather than opening up.
* **Preview deployments are switched off** (Settings → Branch control), so no unprotected copies exist.
* To invite someone, send them the link and the password. To remove someone, change the password.
* Upgrade path: Cloudflare Access (email one-time codes, per-person allow-list) is free for 50 users
  but needs a card on file to activate. If you add one later, create a self-hosted Access application
  for `spt-intel-desk.pages.dev` and `*.spt-intel-desk.pages.dev`, then you can delete the middleware.

The GitHub repository itself is public, so the underlying public data is visible there; the
password protects the dashboard.

Free-plan limits that matter (checked Dec 2026): 50 users for Access; GitHub Actions unlimited
minutes on public repos with standard runners (2,000/month if you switch to private).

---

## Everyday tasks

**See if data is fresh** — open the site. Each source shows a bar: the age of its newest figure
against the age at which it counts as stale.

**When an Issue opens** — follow `docs/FIX_A_PARSER.md`. The site keeps showing the last
verified values (marked STALE) until it is fixed. The issue closes itself on recovery.

**Change the schedule** — edit the `cron:` lines in `.github/workflows/collect.yml`. Cron is in UTC;
Dhaka is UTC+6 (13:00 Dhaka = `0 7 * * *`). Per-source frequency is the `schedule:` field in
`config/sources.yaml` (`every_run`, `daily`, `weekly:SUN`, `window:1-20`).

**Add a source or indicator** — `docs/ADD_A_SOURCE.md`.

**Change a rule or threshold** — edit `config/validation.yaml` (bounds, jump limits) and push. The
"Rebuild site data" workflow re-exports. (Scorecard weights arrive in Phase 2, in the same way.)

**Enter a figure by hand** — `data/manual/README.md`. Every manual row needs an evidence link and
shows as MANUAL.

**Run a single source now** — Actions → Collect data → Run workflow → *Only these source_ids*:
e.g. `bb_mei`. Tick *backfill* to re-read history.

---

## Desktop fallback (if Bangladeshi sites block GitHub)

Some government sites refuse or time out for overseas data-centre addresses. If the Probe shows
that, run the same code from your PC (Bangladesh IP) on a schedule and push the data.

One-time setup on Windows:
1. Install **Git for Windows** and **Python 3.12** (tick "Add python.exe to PATH").
2. `git clone https://github.com/<you>/spt-intel-desk.git` (e.g. into `Documents`), then in that folder
   run `git push` once to sign in (a browser window opens).
3. In PowerShell inside the folder:
   `powershell -ExecutionPolicy Bypass -File desktop\run_desktop.ps1` — check it finishes and pushes.
4. Schedule it: `powershell -ExecutionPolicy Bypass -File desktop\register_task.ps1`
   (13:45 and 19:15, Sunday–Thursday, runs on wake if the PC was asleep).

Switching who collects — `config/settings.yaml`, `runner_mode`:
* `github` (default): GitHub collects everything; the desktop task does nothing.
* `desktop`: only your PC collects; GitHub still rebuilds and publishes the site.
* `both`: each source runs where its `runner:` field in `config/sources.yaml` says — e.g. set
  `runner: desktop` only on the blocked sources.

The desktop commits only `data/`; GitHub's "Rebuild site data" workflow regenerates the site when
that push arrives, so the two never conflict over site files. Database CSVs use a union merge so
simultaneous additions from both are kept. Optional: set `SPT_GITHUB_TOKEN` and
`SPT_GITHUB_REPOSITORY` user environment variables so desktop failures also open Issues.

---

## Run locally / tests

```
pip install -r requirements.txt
python -m pipeline.run --list          # what is due
python -m pipeline.run --only bb_fx    # one source
python -m pipeline.export              # rebuild site/data
cd site && python -m http.server 8000  # open http://localhost:8000
pip install reportlab && python tests/fixtures/make_fixtures.py && python -m pytest -q
```

---

## Known limitations and manual steps

* **Parsers not yet run on live sources** (build environment had no access). Expect one or two
  small fixes after the first Live parser test. The comment at the top of each parser says what
  layout it expects.
* **Monthly Economic Trends workbooks**: harvester paused. On the live files it read ~50,000 values
  but gave some month rows the wrong year, so its output was removed. Phase 2 maps the needed tables
  explicitly (inventory in `data/probe/bb_met_excel.json`).
* **BBS CPI/WRI**: parked. The BBS portal's name does not resolve from GitHub. CPI/WRI arrive via the
  MEI PDF about a month after BBS publishes them.
* **Flags need a human**: e.g. June 2025 BPM6 reserves (+30% in a month, genuine after official
  inflows) is FLAGGED by the 25% jump rule. Raise `max_jump_pct` in `config/validation.yaml` if you
  judge such moves normal; a stored flag stays until the value is revised.
* **MEI WRI table (section 7.2)** layout was not visible; the parser assumes 2 or 4 numbers per month
  row and rejects implausible rows.
* **Call money and policy-rate history** start on the first run (no history download exists);
  monthly history comes from the BB interest-rate page and MEI.
* **T-bill auctions**: only recent auctions are on the page; monthly weighted-average yields
  come from MEI. Bonds are grouped by BB's remaining-maturity column.
* **CoFI units** are not stated by BB; stored as percent with a note.
* **Release dates**: stored only when the publisher shows one; otherwise blank (retrieval time is
  always stored). Release-date fields are never invented.
* **"Next expected release"** is an estimate from frequency + usual lag, not a published calendar.
* **GitHub's 60-day rule**: scheduled workflows stop if a public repo has no activity for 60 days.
  The data commits count as activity; if collection stops entirely, re-enable from the Actions tab.
* **Not built yet** (registered in `sources.yaml` with feasibility ratings): PMI, NSD, MoF/NBR,
  World Bank/IMF/ADB, MFS statistics, competitor rates — Phases 2 and 3.
