# Fix a broken parser

When a publisher changes a page, the run log shows the source as **FAILED**, the site shows its
values as **STALE**, and a GitHub Issue titled `[parser-failure] <source_id>` opens.
Nothing else breaks. To fix it:

1. **Look at what was downloaded.** Open the failed run (link in the issue) → *Artifacts* →
   **raw-downloads**. It holds the exact page/file the parser saw (`data/raw/<source_id>/`).
2. **Read the error.** The usual ones:
   * `LayoutChanged: ...` - the page loaded but a table or label moved. Compare the downloaded
     file with the description at the top of `parsers/<source_id>.py`.
   * `HTTP 404` - the URL changed. Find the new link on the publisher's site and update `url:` in
     `config/sources.yaml` (no code change needed).
   * `HTTP 403`, timeouts, `ConnectionError` from GitHub but the page opens in your browser -
     probably blocking of overseas servers. Use the desktop fallback for that source (README).
   * `robots.txt ... disallows` - the site asked bots not to read that page. Do not work around
     it; enter the figure manually in `data/manual/` with an evidence link.
3. **Fix and test on your PC** (needs Python 3.12):
   ```
   pip install -r requirements.txt
   python -m pipeline.run --only <source_id> --no-export
   ```
   Re-run until it says SUCCESS, then `python -m pytest -q`.
4. **Push.** The next scheduled run uses the fix; the issue closes itself when the source works.

Each parser is one small file, and the comment at its top records what the page looked like when
it was written. Update that comment when you change the parser.
