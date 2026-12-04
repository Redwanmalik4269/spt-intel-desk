"""Polite HTTP client: honest User-Agent, robots.txt, per-host delay, retries, timeouts.

It never tries to get around logins, CAPTCHAs, blocks or robots.txt. If a site refuses,
the source fails with a clear message and the run carries on.

Offline/replay mode: set SPT_FIXTURES=<path to index.json> mapping URL -> local file.
Used by the tests; never used by the scheduled workflow.
"""
from __future__ import annotations

import json
import os
import time
import urllib.robotparser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import config


class FetchError(Exception):
    pass


class RobotsDisallowed(FetchError):
    pass


@dataclass
class Response:
    url: str
    status: int
    content: bytes
    headers: dict

    @property
    def text(self) -> str:
        enc = "utf-8"
        ctype = self.headers.get("content-type", "") if self.headers else ""
        if "charset=" in ctype:
            enc = ctype.split("charset=")[-1].split(";")[0].strip() or "utf-8"
        return self.content.decode(enc, errors="replace")


class PoliteClient:
    def __init__(self, settings: dict | None = None):
        s = (settings or config.settings()).get("http", {})
        self.ua = s.get("user_agent", "SPT-Intel-Desk/1.0")
        self.timeout = s.get("timeout_seconds", 45)
        self.retries = s.get("retries", 2)
        self.backoff = s.get("backoff_seconds", 5)
        self.min_delay = s.get("min_delay_seconds", 3)
        self.respect_robots = s.get("respect_robots_txt", True)
        self.robots_unreachable_ok = s.get("robots_unreachable_means_allowed", True)
        self._last_hit: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.ua, "Accept-Language": "en"})
        self.fixtures = None
        fx = os.environ.get("SPT_FIXTURES")
        if fx:
            p = Path(fx)
            self.fixtures = (p.parent, json.loads(p.read_text(encoding="utf-8")))
        self.requests_made = 0

    # ---------- public ----------
    def get(self, url: str, **params) -> Response:
        if self.fixtures:
            return self._fixture(url)
        host = urlparse(url).netloc
        self._check_robots(url)
        last_err = None
        for attempt in range(self.retries + 1):
            self._wait(host)
            try:
                r = self.session.get(url, timeout=self.timeout, params=params or None)
                self.requests_made += 1
                if r.status_code == 200:
                    return Response(r.url, r.status_code, r.content, {k.lower(): v for k, v in r.headers.items()})
                if r.status_code in (404, 410):
                    raise FetchError(f"HTTP {r.status_code} for {url}")      # missing: retrying will not help
                if r.status_code in (401, 403, 429):
                    # Do not hammer or work around access controls.
                    raise FetchError(f"HTTP {r.status_code} from {host} (access refused or rate-limited; not retried)")
                last_err = FetchError(f"HTTP {r.status_code} for {url}")
            except FetchError:
                raise
            except requests.RequestException as e:
                last_err = FetchError(f"{type(e).__name__}: {e}")
            time.sleep(self.backoff * (attempt + 1))
        raise last_err or FetchError(f"Failed to fetch {url}")

    # ---------- internals ----------
    def _wait(self, host: str) -> None:
        last = self._last_hit.get(host)
        if last is not None:
            gap = time.monotonic() - last
            if gap < self.min_delay:
                time.sleep(self.min_delay - gap)
        self._last_hit[host] = time.monotonic()

    def _check_robots(self, url: str) -> None:
        if not self.respect_robots:
            return
        u = urlparse(url)
        base = f"{u.scheme}://{u.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                self._wait(u.netloc)
                r = self.session.get(base + "/robots.txt", timeout=self.timeout)
                self.requests_made += 1
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                    self._robots[base] = rp
                elif r.status_code >= 500:
                    # RFC 9309: server error on robots.txt -> assume everything is disallowed.
                    self._robots[base] = _deny_all()
                else:
                    # RFC 9309: 4xx on robots.txt (e.g. 404) -> no rules published.
                    self._robots[base] = None
            except requests.RequestException:
                self._robots[base] = None if self.robots_unreachable_ok else _deny_all()
        rp = self._robots[base]
        if rp is not None and not rp.can_fetch(self.ua, url):
            raise RobotsDisallowed(f"robots.txt at {base} disallows {u.path}")

    def _fixture(self, url: str) -> Response:
        root, index = self.fixtures
        name = index.get(url)
        if name is None:
            raise FetchError(f"[offline] no fixture for {url}")
        if name.startswith("HTTP "):
            raise FetchError(f"[offline] simulated {name} for {url}")
        content = (root / name).read_bytes()
        self.requests_made += 1
        ctype = "text/html; charset=utf-8" if name.endswith((".html", ".htm")) else "application/octet-stream"
        return Response(url, 200, content, {"content-type": ctype})


def _deny_all():
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(["User-agent: *", "Disallow: /"])
    return rp
