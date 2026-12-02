"""Paths and config loading. All tunable logic lives in config/*.yaml."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(os.environ.get("SPT_ROOT", Path(__file__).resolve().parent.parent))
CONFIG = ROOT / "config"
DATA = ROOT / "data"
MASTER = DATA / "master"
STATE = DATA / "state"
MANUAL = DATA / "manual"
PROBE = DATA / "probe"
RAW = DATA / "raw"          # git-ignored; uploaded as a workflow artifact for debugging
SITE_DATA = ROOT / "site" / "data"
REFRESH_LOG = DATA / "refresh_log.csv"


def _load(name: str) -> dict:
    with open(CONFIG / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@lru_cache(maxsize=None)
def settings() -> dict:
    return _load("settings.yaml")


@lru_cache(maxsize=None)
def sources() -> list[dict]:
    return _load("sources.yaml").get("sources", [])


def source(source_id: str) -> dict:
    for s in sources():
        if s["source_id"] == source_id:
            return s
    raise KeyError(source_id)


@lru_cache(maxsize=None)
def indicators() -> dict:
    return _load("indicators.yaml").get("indicators", {})


@lru_cache(maxsize=None)
def categories() -> dict:
    return _load("indicators.yaml").get("categories", {})


@lru_cache(maxsize=None)
def validation() -> dict:
    return _load("validation.yaml")


@lru_cache(maxsize=None)
def parser_config(name: str) -> dict:
    p = CONFIG / "parsers" / f"{name}.yaml"
    if not p.exists():
        return {}
    with open(p, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def clear_caches() -> None:
    for fn in (settings, sources, indicators, categories, validation, parser_config):
        fn.cache_clear()
