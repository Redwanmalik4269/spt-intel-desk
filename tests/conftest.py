"""Test sandbox: a throw-away copy of config + empty data folders, offline fixtures, fixed clock."""
from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    shutil.copytree(REPO / "config", root / "config")
    for d in ("data/master", "data/state", "data/manual", "data/probe", "site/data"):
        (root / d).mkdir(parents=True)
    s = yaml.safe_load((root / "config/settings.yaml").read_text())
    s["backfill"]["mei_start"] = "2026-09"
    s["http"]["min_delay_seconds"] = 0
    s["http"]["backoff_seconds"] = 0
    (root / "config/settings.yaml").write_text(yaml.safe_dump(s))
    fx = tmp_path / "fixtures"
    shutil.copytree(REPO / "tests/fixtures", fx)
    # Offline: switch off sources that have no fixture (e.g. the large NSDP files).
    import json
    index = json.loads((fx / "index.json").read_text())
    srcs = yaml.safe_load((root / "config/sources.yaml").read_text())
    for src in srcs["sources"]:
        u = str(src.get("url", ""))
        if src.get("enabled") and u.startswith("http") and "{" not in u and u not in index:
            src["enabled"] = False
    (root / "config/sources.yaml").write_text(yaml.safe_dump(srcs, sort_keys=False))
    monkeypatch.setenv("SPT_ROOT", str(root))
    monkeypatch.setenv("SPT_FIXTURES", str(fx / "index.json"))
    monkeypatch.setenv("SPT_NOW", "2026-12-03T07:15:00")
    import pipeline.config as config
    importlib.reload(config)
    config.clear_caches()
    yield {"root": root, "fixtures": fx, "config": config}
    config.clear_caches()
