"""Date and period helpers for Bangladeshi publications (fiscal year = July-June)."""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10,
    "nov": 11, "november": 11, "dec": 12, "december": 12,
}
MONTH_RE = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"


def month_num(token: str) -> int | None:
    t = re.sub(r"[^a-z]", "", str(token).lower())
    return MONTHS.get(t)


def month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def fy_start_from_label(label: str) -> int | None:
    """'2026-2027', '2026-27', 'FY27', 'FY2026-27' -> 2026 (July 2026 starts the year)."""
    s = str(label).strip()
    m = re.search(r"(19|20)(\d{2})\s*[-–/]\s*(\d{2,4})", s)
    if m:
        return int(m.group(1) + m.group(2))
    m = re.fullmatch(r"FY\s*(\d{2})", s, flags=re.I)
    if m:
        return 2000 + int(m.group(1)) - 1
    return None


def fy_month_year(fy_start: int, month: int) -> int:
    """Calendar year of `month` inside the fiscal year starting July `fy_start`."""
    return fy_start if month >= 7 else fy_start + 1


def fy_start_for(d: date) -> int:
    return d.year if d.month >= 7 else d.year - 1


def parse_date_any(text: str) -> date | None:
    """Parse the date styles seen on BB/BBS pages. Returns None if nothing matches."""
    if text is None:
        return None
    s = str(text).strip()
    s = re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", s)
    # 02/12/2026 or 15.02.2026 or 02-12-2026 (day first, as BB publishes)
    m = re.search(r"\b(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})\b", s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d)
        except ValueError:
            return None
    # 2026-12-02 ISO
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    # 01 December, 2026 / 2 December 2026
    m = re.search(r"\b(\d{1,2})\s+" + MONTH_RE + r",?\s+(\d{4})", s, flags=re.I)
    if m:
        return _safe(int(m.group(3)), month_num(m.group(2)), int(m.group(1)))
    # Dec 02, 2026 / December 2, 2026
    m = re.search(MONTH_RE + r"\s+(\d{1,2}),?\s+(\d{4})", s, flags=re.I)
    if m:
        return _safe(int(m.group(3)), month_num(m.group(1)), int(m.group(2)))
    return None


def parse_month_year(text: str) -> date | None:
    """'Sep, 2025' / 'September 2025' / 'Sep-25' / "Sep'25" -> month-end date."""
    s = str(text).strip()
    m = re.search(MONTH_RE + r"[\s,'\-]*(\d{4}|\d{2})\b", s, flags=re.I)
    if not m:
        return None
    mo = month_num(m.group(1))
    y = int(m.group(2))
    if y < 100:
        y += 2000 if y < 70 else 1900
    if mo is None:
        return None
    return month_end(y, mo)


def _safe(y: int, mo: int | None, d: int) -> date | None:
    if mo is None:
        return None
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def iso(d: date | datetime | None) -> str | None:
    if d is None:
        return None
    return d.isoformat()
