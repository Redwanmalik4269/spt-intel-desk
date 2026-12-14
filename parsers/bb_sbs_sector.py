"""Bangladesh Bank - Scheduled Banks Statistics (quarterly): loans by economic purpose and deposits by type.

Layout checked 2026-12-14 on the five newest releases. Reader: parsers/bb_sector_common.py.
Which rows are kept: config/sectors.yaml, section "bank".
"""
from __future__ import annotations

from .base import Context, ParseResult
from .bb_sector_common import run_kind


def run(ctx: Context) -> ParseResult:
    return run_kind(ctx, "bank")
