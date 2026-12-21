"""Polite fetching for the PDF collector: pages, link discovery and streamed PDF downloads.

Built on pipeline.http.PoliteClient, so robots.txt, the per-host delay, the honest User-Agent
and the "never retry 401/403/429" rule are the same as the rest of the pipeline. A challenge or
block page (CAPTCHA, WAF) is recorded and the site goes to the manual queue; nothing tries to get
past it.
"""
from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from pipeline.http import FetchError, PoliteClient, RobotsDisallowed

from .common import rules


class ChallengePage(FetchError):
    """The site answered with a CAPTCHA / WAF / block page instead of the content."""


class NotPdf(FetchError):
    pass


class TooLarge(FetchError):
    pass


def looks_like_challenge(body: bytes) -> bool:
    head = body[:20000].decode("utf-8", errors="ignore").lower()
    return any(m in head for m in rules().get("download", {}).get("challenge_markers", []))


@dataclass
class Link:
    url: str
    text: str
    row_text: str
    heading: str
    page: str


@dataclass
class Download:
    path: Path
    sha256: str
    bytes: int
    final_url: str
    last_modified: str


@dataclass
class PageResult:
    url: str
    links: list[Link] = field(default_factory=list)
    subpages: list[tuple[str, str]] = field(default_factory=list)   # (url, link text)


class PdfClient(PoliteClient):
    def page(self, url: str) -> str:
        r = self.get(url)
        body = r.content
        if r.content[:5] == b"%PDF-":
            raise FetchError(f"{url} is a PDF, not a page")
        if looks_like_challenge(body) and len(body) < 60000:
            raise ChallengePage(f"challenge or block page at {url}")
        return r.text

    def download(self, url: str, dest: Path, max_bytes: int) -> Download:
        """Stream a PDF to dest. Checks robots.txt, delay, size limit and the %PDF- signature."""
        if self.fixtures:
            r = self._fixture(url)
            return self._finish(r.content, url, dest, "", max_bytes)
        host = urlparse(url).netloc
        self._check_robots(url)
        last_err: Exception | None = None
        for attempt in range(self.retries + 1):
            self._wait(host)
            try:
                with self.session.get(url, timeout=self.timeout, stream=True) as r:
                    self.requests_made += 1
                    if r.status_code in (404, 410):
                        raise FetchError(f"HTTP {r.status_code} for {url}")
                    if r.status_code in (401, 403, 429):
                        raise FetchError(f"HTTP {r.status_code} from {host} (access refused or rate-limited; not retried)")
                    if r.status_code != 200:
                        last_err = FetchError(f"HTTP {r.status_code} for {url}")
                    else:
                        clen = int(r.headers.get("content-length") or 0)
                        if clen > max_bytes:
                            raise TooLarge(f"{clen} bytes > limit {max_bytes}")
                        h = hashlib.sha256()
                        n = 0
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        first = b""
                        with open(dest, "wb") as f:
                            for chunk in r.iter_content(chunk_size=1 << 16):
                                if not chunk:
                                    continue
                                if not first:
                                    first = chunk[:20000]
                                    if not chunk.startswith(b"%PDF-"):
                                        break
                                n += len(chunk)
                                if n > max_bytes:
                                    raise TooLarge(f"more than {max_bytes} bytes")
                                h.update(chunk)
                                f.write(chunk)
                        if not first.startswith(b"%PDF-"):
                            dest.unlink(missing_ok=True)
                            if looks_like_challenge(first):
                                raise ChallengePage(f"challenge or block page instead of PDF at {url}")
                            raise NotPdf(f"not a PDF (starts {first[:16]!r}) at {url}")
                        return Download(dest, h.hexdigest(), n, r.url, r.headers.get("last-modified", ""))
            except FetchError:
                dest.unlink(missing_ok=True)
                raise
            except requests.RequestException as e:
                dest.unlink(missing_ok=True)
                last_err = FetchError(f"{type(e).__name__}: {e}")
            time.sleep(self.backoff * (attempt + 1))
        raise last_err or FetchError(f"Failed to download {url}")

    def _finish(self, content: bytes, url: str, dest: Path, lm: str, max_bytes: int) -> Download:
        if not content.startswith(b"%PDF-"):
            if looks_like_challenge(content):
                raise ChallengePage(f"challenge or block page instead of PDF at {url}")
            raise NotPdf(f"not a PDF at {url}")
        if len(content) > max_bytes:
            raise TooLarge(f"{len(content)} bytes > limit {max_bytes}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(content)
        return Download(dest, hashlib.sha256(content).hexdigest(), len(content), url, lm)


# ---------- link discovery ----------
HEADINGS = ["h1", "h2", "h3", "h4", "h5", "h6"]


def _clean(s: str, limit: int = 240) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:limit]


def same_site(a: str, b: str) -> bool:
    ha, hb = urlparse(a).netloc.lower(), urlparse(b).netloc.lower()
    strip = lambda h: h[4:] if h.startswith("www.") else h
    return strip(ha) == strip(hb)


def is_pdf_url(url: str) -> bool:
    path = urlparse(url).path.lower()
    return path.endswith(".pdf") or ".pdf/" in path


def parse_page(html: str, page_url: str) -> PageResult:
    """Find PDF links (with context) and same-site sub-pages worth following."""
    soup = BeautifulSoup(html, "lxml")
    base = soup.find("base", href=True)
    base_url = urljoin(page_url, base["href"]) if base else page_url
    crawl = rules().get("crawl", {})
    follow = [re.compile(p, re.I) for p in crawl.get("follow_patterns", [])]
    never = [re.compile(p, re.I) for p in crawl.get("never_follow", [])]
    out = PageResult(page_url)
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href or href.startswith("#") or any(p.search(href) for p in never):
            continue
        url = urldefrag(urljoin(base_url, href))[0]
        if not url.startswith(("http://", "https://")):
            continue
        text = _clean(" ".join([a.get_text(" "), a.get("title", ""), a.get("aria-label", "")]))
        if is_pdf_url(url):
            if url in seen:
                continue
            seen.add(url)
            row = a.find_parent(["tr", "li"])
            heading = a.find_previous(HEADINGS)
            out.links.append(Link(url, text, _clean(row.get_text(" ")) if row else "",
                                  _clean(heading.get_text(" ")) if heading else "", page_url))
        elif same_site(url, page_url) and url != page_url:
            probe = f"{url} {text}"
            if any(p.search(probe) for p in follow) and not any(p.search(probe) for p in never):
                if url not in {u for u, _ in out.subpages}:
                    out.subpages.append((url, text))
    return out


def crawl(client: PdfClient, start_pages: list[str], log) -> tuple[list[Link], list[str], list[tuple[str, str]]]:
    """Breadth-first over start pages and same-site sub-pages, up to the configured depth.

    Returns (pdf links, pages fetched, page errors as (url, message)).
    """
    c = rules().get("crawl", {})
    depth_limit = int(c.get("depth", 1))
    max_pages = int(c.get("max_pages_per_institution", 20))
    visited: list[str] = []
    errors: list[tuple[str, str]] = []
    links: dict[str, Link] = {}
    frontier = []
    for u in dict.fromkeys(urldefrag(s)[0] for s in start_pages if s):
        if is_pdf_url(u):        # a "reports page" that is really a PDF (DSE sometimes links one directly)
            links.setdefault(u, Link(u, "", "", "", "start page"))
        else:
            frontier.append((u, 0))
    while frontier and len(visited) < max_pages:
        url, depth = frontier.pop(0)
        if url in visited:
            continue
        visited.append(url)
        try:
            html = client.page(url)
        except RobotsDisallowed as e:
            errors.append((url, f"robots: {e}"))
            continue
        except ChallengePage as e:
            errors.append((url, f"challenge: {e}"))
            continue
        except FetchError as e:
            errors.append((url, str(e)))
            continue
        res = parse_page(html, url)
        log(f"    page {url}: {len(res.links)} PDF links, {len(res.subpages)} sub-pages")
        for l in res.links:
            links.setdefault(l.url, l)
        if depth < depth_limit:
            for sub, _ in res.subpages:
                if sub not in visited and all(sub != f for f, _ in frontier):
                    frontier.append((sub, depth + 1))
    return list(links.values()), visited, errors
