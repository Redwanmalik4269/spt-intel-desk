# Add a source or an indicator

## A new indicator from an existing source
1. Add it to `config/indicators.yaml` (name, category, frequency, unit, definition, sources).
2. Add its id to the source's `indicators:` list in `config/sources.yaml`.
3. Make the parser emit it (`ctx.obs("<indicator_id>", period_date, value, "<unit as published>")`).
4. Optional: add bounds or a jump rule in `config/validation.yaml`.
5. `python -m pytest -q` checks the cross-references.

## A new source
1. Add an entry to `config/sources.yaml` (copy an existing one; set `enabled: false` while building).
2. Create `parsers/<source_id>.py` with a `run(ctx)` function that returns a `ParseResult`.
   Start the file with a comment describing the page as you saw it (headers, date format, units).
   Use `ctx.http.get(url)` for every request - it handles robots.txt, delays and retries.
   Raise `LayoutChanged("...")` when the page does not look as expected; never guess.
3. Try it: `python -m pipeline.run --only <source_id> --no-export`, then look at `data/master/<source_id>.csv`.
4. Add a fixture and a test in `tests/` so later edits cannot break it silently.
5. Set `enabled: true` and push.

## Mapping a raw Monthly Economic Trends series
After the first run, `data/probe/bb_met_excel.json` lists every sheet and the raw `met_cur_*` /
`met_ts_*` series found (also listed in `site/data/raw_series_index.json`). To promote one to a
curated indicator, add it under `mappings:` in `config/parsers/bb_met_excel.yaml` and add
`bb_met_excel` to that indicator's `sources:` list.
