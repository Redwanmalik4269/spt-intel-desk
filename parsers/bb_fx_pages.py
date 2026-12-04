"""Bangladesh Bank FX pages (one source each; `page:` in sources.yaml). Checked 2026-12-04 from a
GitHub runner.

  interbank   fxmarket/interbank_fxmarket  three tables, in the order of the page's selector
              (SPOT, FORWARD, SWAP): Date | Number of Deals | Volume ($m) [| Highest | Lowest | WAR]
  auction     fxmarket/fx_auction_result   Auction Date | Settlement Date | Auction Type (Buy/Sell) |
              ... | Accepted Amount ($m) | Cutoff Rate | Weighted Average Rate  (back to Jul 2025)
  refrate     econdata/rfrexrate           Date | Operation till 11:00 AM | Operation till 05:00 PM
              (rows sit inside <thead>, so the table is read row by row)
Same-day auctions of one type are combined: amounts added, rates averaged by accepted amount.
"""
from __future__ import annotations

from collections import defaultdict

from pipeline.periods import parse_date_any
from .base import Context, LayoutChanged, ParseResult, num, soup_tables

MARKETS = ["spot", "forward", "swap"]


def interbank(content: bytes) -> list[tuple]:
    out, k = [], 0
    for rows in soup_tables(content):
        if not rows or "Date" not in rows[0][0] or not any("Volume" in c for c in rows[0]):
            continue
        hdr = rows[0]
        mk = MARKETS[k] if k < len(MARKETS) else f"market{k + 1}"
        k += 1
        idx = {name: next((i for i, c in enumerate(hdr) if c.startswith(name)), None)
               for name in ("Number of Deals", "Volume", "Highest", "Lowest", "WAR")}
        for r in rows[1:]:
            d = parse_date_any(r[0]) if r else None
            if d is None:
                continue
            for key, col, unit, label in (("deals", idx["Number of Deals"], "number", "number of deals"),
                                          ("volume", idx["Volume"], "USD million", "volume (USD mn)"),
                                          ("high", idx["Highest"], "BDT per USD", "highest rate"),
                                          ("low", idx["Lowest"], "BDT per USD", "lowest rate"),
                                          ("war", idx["WAR"], "BDT per USD", "weighted average rate")):
                if col is None or col >= len(r) or num(r[col]) is None:
                    continue
                out.append((f"fxib_{mk}_{key}", d, num(r[col]), unit, f"Interbank FX {mk}: {label}"))
    return out


def auction(content: bytes) -> list[tuple]:
    for rows in soup_tables(content):
        if not rows or not any("Cutoff" in c for c in rows[0]):
            continue
        hdr = rows[0]
        c = {name: next((i for i, x in enumerate(hdr) if name in x), None)
             for name in ("Auction Date", "Auction Type", "Accepted Amount", "Cutoff", "Weighted Average")}
        agg: dict[tuple, list] = defaultdict(list)
        for r in rows[1:]:
            if len(r) <= c["Accepted Amount"]:
                continue
            d = parse_date_any(r[c["Auction Date"]])
            typ = r[c["Auction Type"]].strip().lower()
            amt, cut = num(r[c["Accepted Amount"]]), num(r[c["Cutoff"]]) if c["Cutoff"] < len(r) else None
            war = num(r[c["Weighted Average"]]) if c["Weighted Average"] is not None and c["Weighted Average"] < len(r) else None
            if d and typ in ("buy", "sell") and amt is not None:
                agg[(d, typ)].append((amt, cut, war))
        out = []
        for (d, typ), items in agg.items():
            tot = sum(a for a, _, _ in items)
            out.append((f"fxauc_{typ}_amount", d, tot, "USD million", f"BB FX auction (type: {typ}): accepted amount"))
            cuts = [(a, x) for a, x, _ in items if x is not None]
            if cuts and tot:
                out.append((f"fxauc_{typ}_cutoff", d, round(sum(a * x for a, x in cuts) / sum(a for a, _ in cuts), 4),
                            "BDT per USD", f"BB FX auction (type: {typ}): cut-off rate"))
            wars = [(a, x) for a, _, x in items if x is not None]
            if wars and tot:
                out.append((f"fxauc_{typ}_war", d, round(sum(a * x for a, x in wars) / sum(a for a, _ in wars), 4),
                            "BDT per USD", f"BB FX auction (type: {typ}): weighted average rate"))
        return out
    return []


def refrate(content: bytes) -> list[tuple]:
    out = []
    for rows in soup_tables(content):
        if not rows or not any("11:00" in c for c in rows[0]):
            continue
        for r in rows[1:]:
            d = parse_date_any(r[0]) if r else None
            if d is None or len(r) < 3:
                continue
            if num(r[1]) is not None:
                out.append(("fx_usd_bdt_ref_11am", d, num(r[1]), "BDT per USD", "FX reference rate USD/BDT, 11:00"))
            if num(r[2]) is not None:
                out.append(("fx_usd_bdt_ref_5pm", d, num(r[2]), "BDT per USD", "FX reference rate USD/BDT, 17:00"))
    return out


PAGES = {"interbank": interbank, "auction": auction, "refrate": refrate}


def run(ctx: Context) -> ParseResult:
    page = ctx.source["page"]
    resp = ctx.http.get(ctx.source["url"])
    res = ParseResult(raw={"page.html": resp.content})
    rows = PAGES[page](resp.content)
    if not rows:
        raise LayoutChanged(f"{page}: expected table not found")
    for sid, d, v, unit, name in rows:
        res.observations.append(ctx.obs(sid, d, v, unit, indicator_name=name, category=f"fx_{page}",
                                        frequency="daily", release_date=d))
    return res
