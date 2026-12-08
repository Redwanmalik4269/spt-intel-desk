"""Provisional CPI inflation from news reports, used only until Bangladesh Bank publishes.

BBS releases a month's inflation early in the next month; BB's PDF (our official source) follows
later. In between, this reads the news reports of the BBS release. Fixed rules, no AI.
A figure is stored only when ALL of these hold:
  * the article names the target month and the BBS,
  * it quotes the previous month's official figure (the anchor),
  * at least `min_outlets` different outlets give exactly the same number, and none gives another.
Stored as PROVISIONAL. In exports bb_mei ranks above this source, so the official figure takes
over by itself. Outlets and their listing pages are set in sources.yaml; each is read only if its
robots.txt and server allow it. If BB already has the target month, nothing is requested.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from pipeline import store
from .base import Context, ParseResult

PCT = r"(\d{1,2}\.\d{1,2})\s*(?:%|pc\b|per\s?cent(?!age))"
FROM_RE = re.compile(PCT + r"[^0-9.]{0,40}?\b(?:from|against|compared (?:with|to))\s+(?:the\s+)?" + PCT, re.I)
TO_RE = re.compile(r"\b(?:to|at)\s+" + PCT, re.I)
LOCAL_RE = re.compile(r"rural|urban|village|\bcit(?:y|ies)\b|agricultur|industr|services|sector", re.I)
METRICS = ["cpi_general_p2p", "cpi_food_p2p", "cpi_nonfood_p2p", "cpi_general_12ma", "wri_growth_p2p"]


def _subject(text: str) -> str | None:
    """Which series the text before a figure is talking about (the closest mention wins)."""
    found = re.findall(r"non-?\s?food|food|wage|inflation", text, re.I)
    if not found:
        return None
    for word in reversed(found):
        w = word.lower().replace(" ", "").replace("-", "")
        if w != "inflation":
            return {"nonfood": "cpi_nonfood_p2p", "food": "cpi_food_p2p", "wage": "wri_growth_p2p"}[w]
    return "cpi_general_p2p"


def extract(paragraphs: list[str], month: date, anchors: dict[str, float]) -> dict[str, float]:
    """-> {indicator: value} that this one article states for `month`."""
    whole = " ".join(paragraphs)
    name = month.strftime("%B")
    if name not in whole or not re.search(r"\bBBS\b|Bureau of Statistics", whole):
        return {}
    quoted = {float(x) for x in re.findall(PCT, whole)}
    found: dict[str, set] = {}
    for para in paragraphs:
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", para):
            if LOCAL_RE.search(sentence):
                continue
            for clause in re.split(r"\bwhile\b", sentence):
                if re.search(r"average", clause, re.I):
                    if re.search(r"12[- ]month|twelve[- ]month|12 months", clause, re.I) and not re.search("food|wage", clause, re.I):
                        m = TO_RE.search(clause)
                        prev = anchors.get("cpi_general_12ma")
                        if m and prev and abs(float(m.group(1)) - prev) <= 0.4:
                            found.setdefault("cpi_general_12ma", set()).add(float(m.group(1)))
                    continue
                for m in FROM_RE.finditer(clause):                      # "to X from <previous month>"
                    ind = _subject(clause[: m.start()])
                    if ind and anchors.get(ind) == float(m.group(2)):
                        found.setdefault(ind, set()).add(float(m.group(1)))
                head = re.search(r"point-to-point|overall|general", clause, re.I)
                prev = anchors.get("cpi_general_p2p")
                if head and name in sentence and prev in quoted and not re.search("food|wage", clause, re.I):
                    m = TO_RE.search(clause, head.end())
                    if m and float(m.group(1)) != prev and abs(float(m.group(1)) - prev) <= 2:
                        found.setdefault("cpi_general_p2p", set()).add(float(m.group(1)))
    return {k: v.pop() for k, v in found.items() if len(v) == 1}


def agree(per_outlet: dict[str, dict[str, tuple[float, str]]], min_outlets: int) -> tuple[dict, list[str]]:
    out, conflicts = {}, []
    for ind in METRICS:
        said = {o: v[ind] for o, v in per_outlet.items() if ind in v}
        values = {v for v, _ in said.values()}
        if len(values) > 1:
            conflicts.append(f"{ind}: outlets disagree {sorted(values)}")
        elif len(said) >= min_outlets:
            out[ind] = (values.pop(), [url for _, url in said.values()])
    return out, conflicts


def article_links(html: bytes, base: str, limit: int) -> list[str]:
    host = urlparse(base).netloc
    links = []
    for a in BeautifulSoup(html, "lxml").find_all("a", href=True):
        url = urljoin(base, a["href"]).split("#")[0]
        text = url + " " + a.get_text(" ", strip=True)
        if urlparse(url).netloc == host and re.search("inflation", text, re.I) and re.search(r"\d", urlparse(url).path + a.get_text()) \
                and not re.search(r"/(topic|tags?|columns|opinions|features)/", url):
            links.append(url)
    return list(dict.fromkeys(links))[:limit]


def paragraphs_of(html: bytes) -> list[str]:
    return [re.sub(r"\s+", " ", p.get_text(" ", strip=True)) for p in BeautifulSoup(html, "lxml").find_all("p")]


def _official(source_id: str) -> dict[tuple[str, str], float]:
    return {(r["indicator_id"], r["period_date"]): float(r["value"])
            for (_, _, _), r in store.latest_vintages(store.read_source(source_id)).items() if r["status"] != "FLAGGED"}


def run(ctx: Context) -> ParseResult:
    month = ctx.today_dhaka.replace(day=1) - timedelta(days=1)           # last day of the previous month
    before = (month.replace(day=1) - timedelta(days=1)).isoformat()
    official = _official("bb_mei")
    res = ParseResult()
    if ("cpi_general_p2p", month.isoformat()) in official:
        res.unchanged = True
        return res
    own = _official(ctx.source["source_id"])
    anchors = {i: official.get((i, before), own.get((i, before))) for i in METRICS}
    if anchors["cpi_general_p2p"] is None:
        res.unchanged = True
        return res

    per_outlet: dict[str, dict] = {}
    reached = 0
    for listing in ctx.source["outlets"]:
        host = urlparse(listing).netloc
        try:
            links = article_links(ctx.http.get(listing).content, listing, int(ctx.source.get("max_articles", 4)))
            reached += 1
        except Exception as e:  # one outlet must not stop the others
            res.warnings.append(f"{host}: {e}")
            continue
        for url in links:
            try:
                values = extract(paragraphs_of(ctx.http.get(url).content), month, anchors)
            except Exception as e:
                res.warnings.append(f"{host}: {e}")
                continue
            for ind, v in values.items():
                per_outlet.setdefault(host, {}).setdefault(ind, (v, url))
    if not reached:
        raise RuntimeError("no news outlet could be read: " + "; ".join(res.warnings)[:300])

    agreed, conflicts = agree(per_outlet, int(ctx.source.get("min_outlets", 2)))
    res.warnings += conflicts
    res.needs_review = bool(conflicts)
    for ind, (value, urls) in agreed.items():
        res.observations.append(ctx.obs(ind, month, value, "percent", source_url=urls[0], provisional=True,
                                        notes=f"news reports of the BBS release, {len(urls)} outlets agree: " + " ".join(urls)))
    res.unchanged = not res.observations
    return res
