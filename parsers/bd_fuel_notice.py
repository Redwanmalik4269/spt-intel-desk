"""Bangladesh pump prices from the Energy and Mineral Resources Division (EMRD) notice.

Home page lists a notice titled like "ডিসেম্বর ২০২৬ মাসে জ্বালানি তেল (...)-এর মূল্য পুনর্নির্ধারণ/সমন্বয়".
The notice page links one PDF. Its extracted text is imperfect Bangla (vowel signs come out before
their consonant, some letters as "(cid:NN)") but the price sentence stays readable:
  ... িডেজল ১৩৫.০০ টাকা/িলটার, অকেটন ১৬৫.০০ টাকা/িলটার, পে(cid:58)াল ১৬০.০০ টাকা/িলটার এবং কেরািসন ১৫৫.০০ টাকা/িলটার
Exactly four "price per litre" figures, each preceded by the expected fuel name, are required.
Anything else raises LayoutChanged: the old prices are kept and nothing is guessed.
The period is the month named in the notice title (stored as the 1st of that month).
A mid-month price change has no month in its title; it is reported for manual entry.
"""
from __future__ import annotations

import io
import re
from datetime import date
from urllib.parse import urljoin

import pdfplumber
from bs4 import BeautifulSoup

from .base import Context, LayoutChanged, ParseResult

DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর",
          "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]
FUELS = [("bd_diesel_retail", r"িডেজল|ডিজেল"), ("bd_octane_retail", r"অকেটন|অকটেন"),
         ("bd_petrol_retail", r"পে(?:\(cid:\d+\))?াল|পেট্রোল"), ("bd_kerosene_retail", r"কেরািসন|কেরোসিন")]
PRICE_RE = re.compile(r"([০-৯]{2,3}\.[০-৯]{2})\s*টাকা\s*/\s*(?:িলটার|লিটার)")
PDF_RE = re.compile(r"https://[^\"'\\\s<>]+\.pdf")


def _nfc(s: str) -> str:
    """One spelling for য় (precomposed or য + nukta)."""
    return s.replace("য়", "য়")


def notice_month(title: str) -> date | None:
    t = _nfc(title)
    for n, name in enumerate(MONTHS, start=1):
        m = re.search(rf"(?:^|\s){_nfc(name)}[\s,]+([০-৯]{{4}})\s*(?:খ্রি[^\s]*\s*)?মাস", t)
        if m:
            return date(int(m.group(1).translate(DIGITS)), n, 1)
    return None


def parse_notice_text(text: str) -> dict[str, float]:
    t = re.sub(r"\s+", " ", text)
    found = list(PRICE_RE.finditer(t))
    if len(found) != len(FUELS):
        raise LayoutChanged(f"fuel notice: expected {len(FUELS)} per-litre prices, found {len(found)}")
    out, start = {}, max(0, found[0].start() - 40)
    for (ind, name), m in zip(FUELS, found):
        before = t[start:m.start()]
        if not re.search(name, before):
            raise LayoutChanged(f"fuel notice: fuel name for {ind} not found before its price")
        out[ind] = float(m.group(1).translate(DIGITS))
        start = m.end()
    return out


def find_notices(html: bytes, base: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.find_all("a", href=True):
        title = a.get_text(" ", strip=True)
        if "জ্বালানি তেল" in title and "মূল্য" in title and "pages/notices/" in a["href"]:
            out.append((title, urljoin(base, a["href"])))
    return list(dict.fromkeys(out))


def pdf_text(content: bytes) -> str:
    with pdfplumber.open(io.BytesIO(content)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


def run(ctx: Context) -> ParseResult:
    home = ctx.http.get(ctx.source["url"])
    if len(BeautifulSoup(home.content, "lxml").find_all("a", href=re.compile("pages/"))) < 5:
        raise LayoutChanged("fuel notice: Energy Division home page no longer looks as expected")
    res = ParseResult()
    notices = find_notices(home.content, ctx.source["url"])
    dated = sorted(((notice_month(t), u, t) for t, u in notices if notice_month(t)), reverse=True)
    if len(dated) < len(notices):
        res.warnings.append("a fuel price notice without a month in its title is listed: check it and enter by hand")
        res.needs_review = True
    if not dated:
        res.unchanged = not res.warnings      # nothing listed; max_age_days marks the source stale
        if res.warnings:
            raise LayoutChanged(res.warnings[0])
        return res
    month, url, _ = dated[0]
    links = list(dict.fromkeys(PDF_RE.findall(ctx.http.get(url).text)))
    if len(links) != 1:
        raise LayoutChanged(f"fuel notice: expected one PDF on the notice page, found {len(links)}")
    prices = parse_notice_text(pdf_text(ctx.http.get(links[0]).content))
    res.observations = [ctx.obs(i, month, v, "bdt_per_litre", source_url=links[0],
                                notes="read from the Energy Division notice") for i, v in prices.items()]
    return res
