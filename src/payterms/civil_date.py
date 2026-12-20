"""Civil (calendar) date arithmetic on :class:`datetime.date` values.

Invoice due dates have no time-of-day and no timezone, so this module
works only with plain dates. ``datetime.date`` arithmetic is proleptic
Gregorian integer math — it cannot drift across DST or timezones. The
strict ISO parser rejects impossibilities such as 2026-02-30 instead of
rolling them into March.
"""

from __future__ import annotations

import calendar as _calendar
import re
from datetime import date, timedelta

from .errors import PaytermsValidationError

_ISO_DATE_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
WEEKDAY_NAMES = (
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
)


def is_leap_year(year: int) -> bool:
    return _calendar.isleap(year)


def days_in_month(year: int, month: int) -> int:
    if month < 1 or month > 12:
        raise PaytermsValidationError(
            "validation/invalid-date",
            f"Month {month} is not a valid month (expected 1-12).",
        )
    return _calendar.monthrange(year, month)[1]


def is_valid_civil_date(year: object, month: object, day: object) -> bool:
    for value in (year, month, day):
        if isinstance(value, bool) or not isinstance(value, int):
            return False
    if month < 1 or month > 12:  # type: ignore[operator]
        return False
    return 1 <= day <= days_in_month(year, month)  # type: ignore[arg-type]


def parse_iso_date(text: str) -> date:
    """Parses a strict ISO ``YYYY-MM-DD`` date."""
    match = _ISO_DATE_PATTERN.match(text)
    if not match:
        raise PaytermsValidationError(
            "validation/invalid-date",
            f'"{text}" is not an ISO date. Expected the format YYYY-MM-DD, '
            'e.g. "2026-03-12".',
        )
    year, month, day = (int(part) for part in match.groups())
    if not is_valid_civil_date(year, month, day):
        raise PaytermsValidationError(
            "validation/invalid-date",
            f'"{text}" is not a real calendar date.',
        )
    return date(year, month, day)


def format_iso_date(value: date) -> str:
    return value.isoformat()


def add_days(value: date, days: int) -> date:
    return value + timedelta(days=days)


def diff_days(start: date, end: date) -> int:
    """Signed day count from ``start`` to ``end``."""
    return (end - start).days


def weekday(value: date) -> int:
    """0 = Sunday, 1 = Monday, ..., 6 = Saturday (TypeScript parity)."""
    return (value.weekday() + 1) % 7


def weekday_name(value: date) -> str:
    return WEEKDAY_NAMES[weekday(value)]


def is_weekend(value: date) -> bool:
    return weekday(value) in (0, 6)


def end_of_month(value: date) -> date:
    return date(value.year, value.month, days_in_month(value.year, value.month))


def add_months(value: date, months: int) -> date:
    """Moves a date by whole months, clamping the day to the target
    month's length (31 Jan + 1 month = 28/29 Feb)."""
    total = value.year * 12 + (value.month - 1) + months
    year, month_zero = divmod(total, 12)
    month = month_zero + 1
    day = min(value.day, days_in_month(year, month))
    return date(year, month, day)


def same_year_month(a: date, b: date) -> bool:
    return a.year == b.year and a.month == b.month
