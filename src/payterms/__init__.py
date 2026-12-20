"""payterms — parse invoice payment terms into exact due dates.

Turns terms like "Net 30", "2/10 net 30 EOM", "15 MFI" or
"Net 10 business days" into a due date, discount deadline and
discount amount, computed over TARGET2, UK and US Federal Reserve
business-day calendars with following / preceding /
modified-following roll conventions — and a trace explaining every
step.

Python port of the TypeScript ``payterms`` package. Both
implementations are pinned to the same language-neutral conformance
vectors (``vectors/vectors.json``) and must produce identical
results.

>>> from payterms import parse_terms, due_date
>>> result = due_date(parse_terms("2/10 net 30 EOM"), "2026-03-12",
...                   calendar="TARGET2", roll="modified-following",
...                   amount="10000.00")
>>> result.due_date
'2026-04-30'
>>> result.discount_deadline
'2026-03-23'
>>> result.discount_amount
'200.00'
"""

from __future__ import annotations

from .calendars import (
    CALENDARS,
    CalendarDefinition,
    CalendarSource,
    CalendarSummary,
    HolidayEntry,
    get_calendar,
    holiday_on,
    holidays_for_year,
    is_business_day,
    list_calendars,
)
from .engine import due_date, validate_terms_object
from .errors import (
    CalendarRangeError,
    PaytermsError,
    PaytermsParseError,
    PaytermsValidationError,
)
from .explain import explain_terms, format_terms
from .models import CALENDAR_IDS, DiscountTerms, DueDateResult, Terms, TraceEntry
from .parser import parse_terms, try_parse_terms

__version__ = "0.1.0"

__all__ = [
    "CALENDARS",
    "CALENDAR_IDS",
    "CalendarDefinition",
    "CalendarRangeError",
    "CalendarSource",
    "CalendarSummary",
    "DiscountTerms",
    "DueDateResult",
    "HolidayEntry",
    "PaytermsError",
    "PaytermsParseError",
    "PaytermsValidationError",
    "Terms",
    "TraceEntry",
    "__version__",
    "due_date",
    "explain_terms",
    "format_terms",
    "get_calendar",
    "holiday_on",
    "holidays_for_year",
    "is_business_day",
    "list_calendars",
    "parse_terms",
    "try_parse_terms",
    "validate_terms_object",
]
