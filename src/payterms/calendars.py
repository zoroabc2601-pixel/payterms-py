"""Bundled business-day calendars: TARGET2 (euro settlement), UK
(England & Wales bank holidays) and US (Federal Reserve).

The tables are data, transcribed from the official publications named
in each calendar's source (see ``_calendar_data.py``). They cover
2024-2028. Maintenance rule: extend them every December for the year
after next (see CONTRIBUTING.md).

Substitution rules differ per calendar and are already reflected in
the dates:

- TARGET2 never substitutes: a closing day that falls on a weekend
  creates no weekday closure.
- UK moves a weekend bank holiday to a substitute weekday (usually
  the following Monday); the table lists the substitute date.
- The Federal Reserve Banks stay OPEN on the Friday before a Saturday
  holiday (only the Board of Governors closes), and close on the
  Monday after a Sunday holiday. This table follows the Reserve
  Banks' settlement schedule (K.8), so e.g. Friday 2027-06-18 is a US
  business day even though US federal offices close that day. Callers
  who need the federal-government observance can add those Fridays via
  the ``extra_holidays`` option.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ._calendar_data import ACCESSED, HOLIDAYS, SOURCES
from .civil_date import format_iso_date, is_weekend, parse_iso_date, weekday_name
from .errors import CalendarRangeError, PaytermsValidationError
from .models import CALENDAR_IDS

COVERED_FROM = "2024-01-01"
COVERED_TO = "2028-12-31"


@dataclass(frozen=True)
class HolidayEntry:
    date: str
    name: str
    note: str | None = None


@dataclass(frozen=True)
class CalendarSource:
    publisher: str
    title: str
    url: str
    accessed: str


@dataclass(frozen=True)
class CalendarDefinition:
    id: str
    name: str
    weekend_days: tuple[int, ...]
    covered_from: str
    covered_to: str
    source: CalendarSource
    holidays_by_year: dict[int, tuple[HolidayEntry, ...]]


def _build() -> dict[str, CalendarDefinition]:
    definitions: dict[str, CalendarDefinition] = {}
    for calendar_id in CALENDAR_IDS:
        name, publisher, title, url = SOURCES[calendar_id]
        by_year = {
            year: tuple(
                HolidayEntry(date=d, name=n, note=note)
                for d, n, note in entries
            )
            for year, entries in HOLIDAYS[calendar_id].items()
        }
        definitions[calendar_id] = CalendarDefinition(
            id=calendar_id,
            name=name,
            weekend_days=(0, 6),
            covered_from=COVERED_FROM,
            covered_to=COVERED_TO,
            source=CalendarSource(
                publisher=publisher, title=title, url=url, accessed=ACCESSED
            ),
            holidays_by_year=by_year,
        )
    return definitions


CALENDARS: dict[str, CalendarDefinition] = _build()

_HOLIDAY_INDEX: dict[str, dict[str, HolidayEntry]] = {
    calendar_id: {
        entry.date: entry
        for entries in definition.holidays_by_year.values()
        for entry in entries
    }
    for calendar_id, definition in CALENDARS.items()
}


def get_calendar(calendar_id: str) -> CalendarDefinition:
    """Returns the definition for a calendar id, or raises for an unknown id."""
    definition = CALENDARS.get(calendar_id)
    if definition is None:
        raise PaytermsValidationError(
            "calendar/unknown",
            f'Unknown calendar "{calendar_id}". Supported calendars: '
            f"{', '.join(CALENDAR_IDS)}.",
        )
    return definition


@dataclass(frozen=True)
class CalendarSummary:
    id: str
    name: str
    covered_from: str
    covered_to: str
    source: CalendarSource


def list_calendars() -> list[CalendarSummary]:
    """Lists the bundled calendars with their coverage and sources."""
    return [
        CalendarSummary(
            id=definition.id,
            name=definition.name,
            covered_from=definition.covered_from,
            covered_to=definition.covered_to,
            source=definition.source,
        )
        for definition in (CALENDARS[cid] for cid in CALENDAR_IDS)
    ]


def _assert_covered(definition: CalendarDefinition, value: date) -> None:
    iso = format_iso_date(value)
    if iso < definition.covered_from or iso > definition.covered_to:
        raise CalendarRangeError(
            calendar=definition.id,
            date=iso,
            covered_from=definition.covered_from,
            covered_to=definition.covered_to,
        )


def holidays_for_year(calendar_id: str, year: int) -> tuple[HolidayEntry, ...]:
    """Holiday entries for one calendar year. Raises outside the covered range."""
    definition = get_calendar(calendar_id)
    _assert_covered(definition, date(year, 1, 1))
    return definition.holidays_by_year.get(year, ())


def holiday_on(date_iso: str, calendar_id: str) -> HolidayEntry | None:
    """The holiday entry for a date, if the calendar closes that day."""
    definition = get_calendar(calendar_id)
    value = parse_iso_date(date_iso)
    _assert_covered(definition, value)
    return _HOLIDAY_INDEX[calendar_id].get(date_iso)


@dataclass(frozen=True)
class CalendarContext:
    """Internal evaluation context: an optional named calendar plus any
    caller-supplied extra holidays. With no named calendar, only
    weekends (and extras) are non-business days."""

    calendar_id: str | None
    extra_holiday_serials: frozenset[int]


def make_calendar_context(
    calendar_id: str | None,
    extra_holidays: object = None,
) -> CalendarContext:
    if calendar_id is not None:
        get_calendar(calendar_id)  # validates the id
    serials: set[int] = set()
    if extra_holidays is not None:
        if isinstance(extra_holidays, (str, bytes)) or not hasattr(
            extra_holidays, "__iter__"
        ):
            raise PaytermsValidationError(
                "validation/invalid-option",
                "extra_holidays must be an iterable of ISO date strings.",
            )
        for iso in extra_holidays:  # type: ignore[union-attr]
            serials.add(parse_iso_date(iso).toordinal())
    return CalendarContext(
        calendar_id=calendar_id, extra_holiday_serials=frozenset(serials)
    )


@dataclass(frozen=True)
class BusinessDayCheck:
    business: bool
    reason: str | None = None


def check_business_day(value: date, context: CalendarContext) -> BusinessDayCheck:
    """Classifies one day, explaining non-business days for the trace.

    Order matters and matches the TypeScript implementation: extra
    holidays first, then weekends, then the named calendar (whose
    coverage check therefore never fires for a weekend day).
    """
    if value.toordinal() in context.extra_holiday_serials:
        return BusinessDayCheck(False, "extra holiday (caller-supplied)")
    if is_weekend(value):
        return BusinessDayCheck(False, f"weekend ({weekday_name(value)})")
    if context.calendar_id is not None:
        definition = get_calendar(context.calendar_id)
        _assert_covered(definition, value)
        entry = _HOLIDAY_INDEX[context.calendar_id].get(format_iso_date(value))
        if entry is not None:
            return BusinessDayCheck(False, f"{entry.name} ({definition.id} holiday)")
    return BusinessDayCheck(True)


def is_business_day(
    date_iso: str,
    calendar: str | None = None,
    extra_holidays: object = None,
) -> bool:
    """Whether an ISO date is a business day on a calendar. Without a
    calendar, only weekends are non-business days. Raises
    :class:`CalendarRangeError` when a named calendar is asked about a
    date outside its table."""
    value = parse_iso_date(date_iso)
    return check_business_day(value, make_calendar_context(calendar, extra_holidays)).business
