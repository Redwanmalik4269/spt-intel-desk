"""Rule-based classification of a report link: fiscal year, period, document type, scope.

No AI: only the regular expressions in config/fsa_collect.yaml. Anything that cannot be
classified is logged in data/fsa/candidates.csv as "unclassified" for a person to look at.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlparse

from .common import rules

YEAR_RE = re.compile(r"(?<!\d)(20[12]\d)(?!\d)")


def normalise(text: str) -> str:
    t = unquote(text or "").lower()
    t = re.sub(r"[_+.\-]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def url_file_name(url: str) -> str:
    return unquote(urlparse(url).path.rsplit("/", 1)[-1])


@dataclass
class Classification:
    doc_type: str | None
    fiscal_year: int | None
    period: str | None
    scope: str
    skipped: bool

    @property
    def complete(self) -> bool:
        return bool(self.doc_type and self.fiscal_year and self.period)


def _first(levels: list[str], patterns: dict[str, list[str]]) -> str | None:
    """Return the first key whose patterns match, checking levels in order of trust."""
    for text in levels:
        if not text:
            continue
        for key, pats in patterns.items():
            if any(re.search(p, text, re.I) for p in pats):
                return key
    return None


def scope_of(text: str) -> str:
    sc = rules().get("scope", {})
    t = normalise(text)
    cons = any(re.search(p, t, re.I) for p in sc.get("consolidated", []))
    solo = any(re.search(p, t, re.I) for p in sc.get("standalone", []))
    if cons and solo:
        return "combined"
    if cons:
        return "consolidated"
    if solo:
        return "standalone"
    return "unspecified"


def classify(link_text: str, url: str, row_text: str = "", heading: str = "") -> Classification:
    r = rules()
    levels = [normalise(link_text), normalise(url_file_name(url)), normalise(row_text), normalise(heading)]
    own = " ".join(levels[:2])
    skipped = any(re.search(p, own, re.I) for p in r.get("skip_patterns", []))

    doc_type = _first(levels, r.get("doc_types", {}))

    fiscal_year = None
    for text in levels:
        years = [int(y) for y in YEAR_RE.findall(text)]
        if years:
            fiscal_year = max(years)
            break

    # Period: quarter patterns first across all levels, then FY. A quarter named only in a
    # heading should not override "annual" in the link text, so we go level by level.
    period = None
    per = r.get("periods", {})
    for text in levels:
        if not text:
            continue
        for key in ("Q1", "Q2", "Q3", "FY"):
            if any(re.search(p, text, re.I) for p in per.get(key, [])):
                period = key
                break
        if period:
            break
    if doc_type in (r.get("default_period") or {}):
        if period is None or (doc_type == "annual_report" and period != "FY"):
            period = r["default_period"][doc_type]

    scope = scope_of(" ".join(levels[:3]))
    return Classification(doc_type, fiscal_year, period, scope, skipped)


def matches_rule(rule: dict, fiscal_year, period, doc_type) -> bool:
    def ok(field, value):
        allowed = rule.get(field)
        if allowed is None:
            return True
        if not isinstance(allowed, list):
            allowed = [allowed]
        return value in allowed
    return ok("fiscal_year", fiscal_year) and ok("period", period) and ok("doc_type", doc_type)


def priority_of(c: Classification) -> str | None:
    """'A', 'B' or None (not wanted)."""
    if not c.complete or c.skipped:
        return None
    if c.fiscal_year not in rules().get("fiscal_years", []):
        return None
    for prio in ("A", "B"):
        for rule in rules().get("wanted", {}).get(prio, []):
            if matches_rule(rule, c.fiscal_year, c.period, c.doc_type):
                return prio
    return None
