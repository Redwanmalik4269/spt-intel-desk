"""Where the PDFs live: assets on a GitHub Release (never in git).

ReleaseStore uses the `gh` command line tool that GitHub Actions runners already have, with the
workflow's own GITHUB_TOKEN. LocalStore copies into a folder instead; it is used by the tests and
by --dry-run.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


class LocalStore:
    def __init__(self, root: Path, tag: str, repo: str = "local/test"):
        self.dir = Path(root) / tag
        self.dir.mkdir(parents=True, exist_ok=True)
        self.tag = tag
        self.repo = repo

    def ensure_release(self) -> None:
        pass

    def assets(self) -> dict[str, dict]:
        return {p.name: {"name": p.name, "size": p.stat().st_size, "createdAt": ""} for p in self.dir.glob("*.pdf")}

    def upload(self, path: Path, name: str) -> None:
        shutil.copyfile(path, self.dir / name)

    def fetch(self, name: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        out = dest_dir / name
        shutil.copyfile(self.dir / name, out)
        return out

    def asset_url(self, name: str) -> str:
        return f"https://github.com/{self.repo}/releases/download/{self.tag}/{name}"


class ReleaseStore:
    def __init__(self, tag: str, repo: str | None = None):
        self.tag = tag
        self.repo = repo or os.environ.get("GITHUB_REPOSITORY", "")
        if not self.repo:
            raise SystemExit("GITHUB_REPOSITORY is not set; run inside GitHub Actions or pass --repo")

    def _gh(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["gh", *args, "--repo", self.repo], capture_output=True, text=True, check=check)

    def ensure_release(self) -> None:
        r = self._gh("release", "view", self.tag, "--json", "tagName", check=False)
        if r.returncode == 0:
            return
        notes = ("PDF store for the Phase 3 financial statement collection (scripts/fsa). "
                 "Not a software release. Each asset is a public document downloaded from the "
                 "institution's own website; data/fsa/manifest.csv in the repo gives the source URL, "
                 "retrieval time and SHA-256 of every file.")
        self._gh("release", "create", self.tag, "--title", f"FSA PDFs: {self.tag}", "--notes", notes, "--latest=false")

    def assets(self) -> dict[str, dict]:
        r = self._gh("release", "view", self.tag, "--json", "assets", check=False)
        if r.returncode != 0:
            return {}
        return {a["name"]: a for a in json.loads(r.stdout).get("assets", [])}

    def upload(self, path: Path, name: str) -> None:
        # "#name" after the path sets the display label; the asset file name comes from the path,
        # so the file on disk must already carry the final name.
        if path.name != name:
            target = path.with_name(name)
            shutil.move(path, target)
            path = target
        self._gh("release", "upload", self.tag, str(path))

    def fetch(self, name: str, dest_dir: Path) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        self._gh("release", "download", self.tag, "--pattern", name, "--dir", str(dest_dir), "--clobber")
        return dest_dir / name

    def asset_url(self, name: str) -> str:
        return f"https://github.com/{self.repo}/releases/download/{self.tag}/{name}"
