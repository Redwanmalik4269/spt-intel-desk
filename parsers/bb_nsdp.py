"""Bangladesh Bank - National Summary Data Page (NSDP), SDMX 2.1 files.

Page: https://www.bb.org.bd/econdata/nsdp/nsdp_bb.php (IMF e-GDDS data published by Bangladesh Bank)
Files: https://www.bb.org.bd/econdata/nsdp/xml/bgd/<dataset>.xml - one per dataset, e.g. cpi_bgd.xml.

Checked 2026-12-04 from a GitHub runner: 30 files, about 3,000 series, history back to 2005-2016,
latest periods Oct 2026 (monthly), 2026-Q3 (quarterly). Format: StructureSpecificData with
<Series INDICATOR=... FREQ=M|Q|A UNIT_MULT=n COUNTERPART_AREA=...><Obs TIME_PERIOD OBS_VALUE/>.

One parser serves every dataset; each dataset is its own source in config/sources.yaml (field
`dataset:`) so each gets its own database file, status and alert. Series names come from the IMF
code lists saved in config/reference/sdmx_labels.json.

Periods: "2026-10" -> month end; "2026-Q3" -> calendar quarter end; "2026" -> 31 Dec, except
fiscal-year series (code contains "_FY", or the source sets annual_is_fiscal: true - checked for
central government operations, wages, where "2026" annual values exist in Dec 2026) -> 30 June 2026 (= FY2025-26; checked: GDP "2026" equals
BB's FY2025-26 GDP of Tk 61,202,094 million). Values like "51,57.32" (stray grouping commas in
the source) are read without the commas.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from datetime import date
from functools import lru_cache

from pipeline import config
from pipeline.periods import month_end
from .base import Context, LayoutChanged, ParseResult, sha

BASE = "https://www.bb.org.bd/econdata/nsdp/xml/bgd/"
UNIT_SUFFIX = {"XDC": "BDT", "USD": "USD", "PA": "% p.a.", "PT": "%", "IX": "index", "NUM": "number",
               "RATE": "rate", "WT": "weight", "OZT": "troy oz", "RO": "ratio", "Y": "years", "SDR": "SDR"}


@lru_cache(maxsize=1)
def labels() -> dict:
    p = config.CONFIG / "reference" / "sdmx_labels.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"indicator": {}, "area": {}, "unit_mult": {}}


def unit_of(code: str, mult: str | None) -> str:
    suffix = (code or "").rsplit("_", 1)[-1]
    base = UNIT_SUFFIX.get(suffix, suffix.lower())
    m = int(mult) if mult and mult.lstrip("-").isdigit() else 0
    scale = {0: "", 3: " thousand", 6: " million", 9: " billion", 12: " trillion"}.get(m, f" x1e{m}")
    return f"{base}{scale}"


def period_end(tp: str, code: str, fiscal_annual: bool = False) -> date | None:
    if re.fullmatch(r"\d{4}-\d{2}", tp):
        return month_end(int(tp[:4]), int(tp[5:]))
    m = re.fullmatch(r"(\d{4})-Q([1-4])", tp)
    if m:
        return month_end(int(m.group(1)), int(m.group(2)) * 3)
    if re.fullmatch(r"\d{4}", tp):
        y = int(tp)
        return date(y, 6, 30) if ("_FY" in code or fiscal_annual) else date(y, 12, 31)
    return None


def short_name(full: str) -> str:
    """IMF names run 'Domain, Topic, ..., Unit'; drop only the broad domain when the name is long."""
    parts = [p.strip() for p in full.split(",") if p.strip()]
    return ", ".join(parts[1:]) if len(parts) > 4 else ", ".join(parts)


def parse_sdmx(content: bytes, dataset: str, fiscal_annual: bool = False) -> tuple[list[dict], dict]:
    try:
        root = ET.fromstring(content)
    except ET.ParseError as e:
        raise LayoutChanged(f"not valid SDMX XML: {e}")
    lab = labels()
    prepared = None
    for el in root.iter():
        if el.tag.endswith("Prepared") and el.text:
            prepared = el.text[:10]
            break
    series = [s for s in root.iter() if s.tag.endswith("Series")]
    if not series:
        raise LayoutChanged("no <Series> elements found")
    freqs_per_code: dict[str, set] = {}
    for s in series:
        freqs_per_code.setdefault((s.get("INDICATOR"), s.get("COUNTERPART_AREA")), set()).add(s.get("FREQ"))
    out, meta = [], {"series": 0, "prepared": prepared}
    for s in series:
        code = s.get("INDICATOR")
        if not code:
            continue
        cp = s.get("COUNTERPART_AREA") or "_Z"
        freq = s.get("FREQ") or ""
        sid = f"nsdp_{dataset}_{code}".lower()
        if cp not in ("_Z", "W00", "BD"):
            sid += f"_{cp.lower()}"
        if len(freqs_per_code[(code, s.get("COUNTERPART_AREA"))]) > 1:
            sid += f"_{freq.lower()}"
        full = lab["indicator"].get(code, code)
        name = short_name(full)
        if cp not in ("_Z", "W00", "BD"):
            name += f" - {lab['area'].get(cp, cp)}"
        if s.get("BASE_PER"):
            name += f" (base {s.get('BASE_PER')})"
        unit = unit_of(code, s.get("UNIT_MULT"))
        fq = {"M": "monthly", "Q": "quarterly",
              "A": "fiscal_year" if ("_FY" in code or fiscal_annual) else "annual"}.get(freq, freq)
        n = 0
        for o in s:
            if not o.tag.endswith("Obs"):
                continue
            tp, v = o.get("TIME_PERIOD"), o.get("OBS_VALUE")
            if not tp or v is None:
                continue
            v = v.replace(",", "").strip()
            try:
                float(v)
            except ValueError:
                meta["placeholders"] = meta.get("placeholders", 0) + 1     # 'n.a.', '-', '---', 'NA'
                continue
            d = period_end(tp, code, fiscal_annual)
            if d is None:
                continue
            out.append({"indicator_id": sid, "period_date": d, "value": v, "unit": unit,
                        "name": name, "full_name": full, "frequency": fq, "code": code})
            n += 1
        meta["series"] += 1 if n else 0
    return out, meta


def run(ctx: Context) -> ParseResult:
    ds = ctx.source["dataset_file"]
    url = ctx.source.get("url") or f"{BASE}{ds}.xml"
    resp = ctx.http.get(url)
    res = ParseResult()
    if resp.content.lstrip()[:5] != b"<?xml" and b"StructureSpecificData" not in resp.content[:2000]:
        raise LayoutChanged("response is not an SDMX XML file")
    h = sha(resp.content)
    if ctx.state.get("file_hash") == h and not ctx.backfill:
        res.unchanged = True
        return res
    rows, meta = parse_sdmx(resp.content, ds.replace("_bgd", ""), bool(ctx.source.get("annual_is_fiscal")))
    for r in rows:
        res.observations.append(ctx.obs(
            r["indicator_id"], r["period_date"], r["value"], r["unit"], source_url=url,
            release_date=meta["prepared"], notes=f"SDMX {r['code']}",
            indicator_name=r["name"], category=f"nsdp_{ds.replace('_bgd', '')}", frequency=r["frequency"]))
    res.state_updates["file_hash"] = h
    res.probe = {"dataset": ds, "series": meta["series"], "observations": len(rows), "prepared": meta["prepared"],
                 "placeholders_skipped": meta.get("placeholders", 0)}
    return res
