"""Structured errors.

Every failure this library can produce is a :class:`PaytermsError` with a
stable machine-readable ``code``. Callers can branch on ``code`` (or on the
subclass) instead of matching message text. Messages are written for
humans and always say what was wrong and, where useful, what to do
instead. Codes are identical to the TypeScript implementation so the
shared conformance vectors pin both.
"""

from __future__ import annotations


class PaytermsError(Exception):
    """Base class for every error raised by payterms."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message

    def __str__(self) -> str:  # keep the human message front and centre
        return self.message


class PaytermsParseError(PaytermsError):
    """Raised by :func:`payterms.parse_terms` when a terms string cannot
    be understood. ``token`` names the offending part of the input when
    one can be identified; ``hint`` lists the supported shapes so a UI
    can show it verbatim.
    """

    def __init__(
        self,
        code: str,
        message: str,
        *,
        input: str,
        token: str | None = None,
        hint: str | None = None,
    ) -> None:
        super().__init__(code, message)
        self.input = input
        self.token = token
        self.hint = hint


class PaytermsValidationError(PaytermsError):
    """Raised when an argument (date, amount, option, terms object) is invalid."""


class CalendarRangeError(PaytermsError):
    """Raised when a calculation needs holiday data outside the bundled
    table range. payterms refuses to guess holidays: a silently wrong due
    date is worse than a loud error telling the maintainer to extend the
    tables.
    """

    def __init__(
        self,
        *,
        calendar: str,
        date: str,
        covered_from: str,
        covered_to: str,
    ) -> None:
        super().__init__(
            "calendar/out-of-range",
            f"The {calendar} calendar table covers {covered_from} to "
            f"{covered_to}, but this calculation needs {date}. "
            "Extend the calendar tables (see CONTRIBUTING.md) or choose a "
            "date inside the covered range.",
        )
        self.calendar = calendar
        self.date = date
        self.covered_from = covered_from
        self.covered_to = covered_to
