"""The due-date engine: turns parsed terms + an invoice date into exact
due and discount dates, with a trace explaining every step.

Semantics pinned by the conformance vectors (vectors/vectors.json):

- "Net N" counts calendar days from the invoice date (invoice date + N).
- Business-day terms count business days strictly after the invoice
  date; the invoice date itself is never counted.
- "Net N EOM" anchors at the end of the invoice month, then adds N
  calendar days.
- Prox/MFI targets a fixed day of the following month, clamped to
  that month's last day (31 MFI in February lands on 28/29 February).
- Rolling never moves a date before the invoice date (the floor
  rule): a payment cannot fall due before the invoice exists. The
  trace records every floor adjustment.
- A discount deadline after the due date is an error, not a silent
  clamp: those terms are incoherent and a human should fix them.
"""

from __future__ import annotations

from datetime import date

from .calendars import CalendarContext, check_business_day, make_calendar_context
from .civil_date import (
    add_days,
    add_months,
    days_in_month,
    diff_days,
    end_of_month,
    format_iso_date,
    is_valid_civil_date,
    parse_iso_date,
    same_year_month,
    weekday_name,
)
from .errors import PaytermsValidationError
from .explain import explain_terms, format_terms
from .models import (
    IMMEDIATE_REASONS,
    ROLL_CONVENTIONS,
    DiscountTerms,
    DueDateResult,
    Terms,
    TraceEntry,
)
from .money import discount_cents, format_cents, parse_amount_to_cents, parse_percent_scaled
from .parser import parse_terms


def _invalid_option(message: str) -> PaytermsValidationError:
    return PaytermsValidationError("validation/invalid-option", message)


def _resolve_roll(value: object, fallback: str) -> str:
    roll = fallback if value is None else value
    if roll not in ROLL_CONVENTIONS:
        raise _invalid_option(
            f'Unknown roll convention "{roll}". Expected one of: '
            f"{', '.join(ROLL_CONVENTIONS)}."
        )
    return str(roll)


class _ResolvedOptions:
    __slots__ = ("context", "calendar_label", "roll_due", "roll_discount", "amount_cents")

    def __init__(self, context: CalendarContext, calendar_label: str,
                 roll_due: str, roll_discount: str, amount_cents: int | None) -> None:
        self.context = context
        self.calendar_label = calendar_label
        self.roll_due = roll_due
        self.roll_discount = roll_discount
        self.amount_cents = amount_cents


def to_civil_date(value: object) -> date:
    """Converts a string, ``datetime.date``, or date-like object
    (``year``/``month``/``day`` attributes) into a plain date."""
    if isinstance(value, str):
        return parse_iso_date(value)
    if isinstance(value, date):
        return value
    year = getattr(value, "year", None)
    month = getattr(value, "month", None)
    day = getattr(value, "day", None)
    if year is not None or month is not None or day is not None:
        if is_valid_civil_date(year, month, day):
            return date(year, month, day)  # type: ignore[arg-type]
        raise PaytermsValidationError(
            "validation/invalid-date",
            f"Invoice date object {{year: {year}, month: {month}, "
            f"day: {day}}} is not a real calendar date.",
        )
    raise PaytermsValidationError(
        "validation/invalid-date",
        'Invoice date must be an ISO string ("2026-03-12") or a '
        f"datetime.date, got {type(value).__name__}.",
    )


def _invalid_terms_object(message: str) -> PaytermsValidationError:
    return PaytermsValidationError("validation/invalid-terms-object", message)


def validate_terms_object(value: object) -> Terms:
    """Runtime-validates a terms object (a :class:`Terms` or a mapping
    restored from JSON) so dynamic callers get the same guarantees
    typed callers get. Missing ``raw``/``normalized`` are rebuilt
    canonically."""
    if isinstance(value, Terms):
        candidate: dict = value.to_dict()
        # to_dict uses camelCase discount keys; normalize below.
        if value.discount is not None:
            candidate["discount"] = {
                "percentText": value.discount.percent_text,
                "basis": value.discount.basis,
                "days": value.discount.days,
            }
    elif isinstance(value, dict):
        candidate = value
    else:
        raise _invalid_terms_object(
            "Terms must be an object produced by parse_terms, or a terms string."
        )

    kind = candidate.get("kind")

    def check_days(field: str) -> int:
        days = candidate.get(field)
        if isinstance(days, bool) or not isinstance(days, int) or days < 0 or days > 3650:
            raise _invalid_terms_object(
                f'Terms field "{field}" must be an integer from 0 to 3650.'
            )
        return days

    raw = candidate.get("raw") if isinstance(candidate.get("raw"), str) else ""
    normalized = (
        candidate.get("normalized")
        if isinstance(candidate.get("normalized"), str)
        else ""
    )

    days: int | None = None
    day: int | None = None
    reason: str | None = None
    if kind == "immediate":
        reason_value = candidate.get("reason")
        if not isinstance(reason_value, str) or reason_value not in IMMEDIATE_REASONS:
            raise _invalid_terms_object(
                f'Terms field "reason" must be one of: {", ".join(IMMEDIATE_REASONS)}.'
            )
        reason = reason_value
    elif kind in ("net-days", "net-business-days", "net-eom"):
        days = check_days("days")
    elif kind == "eom":
        pass
    elif kind == "prox":
        day_value = candidate.get("day")
        if isinstance(day_value, bool) or not isinstance(day_value, int) or day_value < 1 or day_value > 31:
            raise _invalid_terms_object(
                'Terms field "day" must be an integer from 1 to 31.'
            )
        day = day_value
    elif kind == "eom-following":
        pass
    else:
        raise _invalid_terms_object(
            f'Unknown terms kind "{kind}". Expected a Terms object from parse_terms.'
        )

    discount: DiscountTerms | None = None
    discount_value = candidate.get("discount")
    if discount_value is not None:
        if not isinstance(discount_value, dict):
            raise _invalid_terms_object('Terms field "discount" must be an object.')
        percent_text = discount_value.get("percentText")
        if percent_text is None:
            percent_text = discount_value.get("percent_text")
        discount_days = discount_value.get("days")
        basis = discount_value.get("basis")
        if not isinstance(percent_text, str):
            raise _invalid_terms_object(
                'Discount field "percentText" must be a decimal string.'
            )
        parse_percent_scaled(percent_text)  # validates format
        percent = float(percent_text)
        if not percent > 0 or percent > 100:
            raise _invalid_terms_object(
                f'Discount percentage "{percent_text}" must be > 0 and <= 100.'
            )
        if (
            isinstance(discount_days, bool)
            or not isinstance(discount_days, int)
            or discount_days < 0
            or discount_days > 3650
        ):
            raise _invalid_terms_object(
                'Discount field "days" must be an integer from 0 to 3650.'
            )
        if basis not in ("calendar-days", "business-days"):
            raise _invalid_terms_object(
                'Discount field "basis" must be "calendar-days" or "business-days".'
            )
        if kind == "immediate":
            raise _invalid_terms_object(
                "An immediate term cannot carry an early-payment discount."
            )
        discount = DiscountTerms(
            percent=percent, percent_text=percent_text, basis=basis, days=discount_days
        )

    terms = Terms(
        kind=str(kind), days=days, day=day, reason=reason,
        discount=discount, raw=raw, normalized=normalized,
    )
    if terms.raw == "":
        terms = Terms(
            kind=terms.kind, days=terms.days, day=terms.day,
            reason=terms.reason, discount=terms.discount,
            raw=format_terms(terms), normalized=terms.normalized,
        )
    if terms.normalized == "":
        terms = Terms(
            kind=terms.kind, days=terms.days, day=terms.day,
            reason=terms.reason, discount=terms.discount,
            raw=terms.raw, normalized=terms.raw.lower(),
        )
    return terms


def _add_business_days(
    start: date, days: int, context: CalendarContext,
    trace: list[TraceEntry], label: str,
) -> date:
    if days == 0:
        trace.append(
            TraceEntry(
                rule="net-business-days",
                message=(
                    f"{label}: 0 business days, so the date stays on the "
                    f"invoice date {format_iso_date(start)}."
                ),
                date=format_iso_date(start),
            )
        )
        return start
    current = start
    remaining = days
    while remaining > 0:
        current = add_days(current, 1)
        check = check_business_day(current, context)
        if check.business:
            remaining -= 1
        else:
            trace.append(
                TraceEntry(
                    rule="skip",
                    message=(
                        f"{label}: skipped {format_iso_date(current)} "
                        f"({weekday_name(current)})."
                    ),
                    date=format_iso_date(current),
                    reason=check.reason or "non-business day",
                )
            )
    trace.append(
        TraceEntry(
            rule="net-business-days",
            message=(
                f"{label}: counted {days} business day"
                f"{'' if days == 1 else 's'} from {format_iso_date(start)} "
                f"to {format_iso_date(current)}."
            ),
            date=format_iso_date(current),
        )
    )
    return current


def _roll_forward(
    value: date, context: CalendarContext,
    trace: list[TraceEntry], label: str,
) -> date:
    current = value
    while True:
        check = check_business_day(current, context)
        if check.business:
            return current
        trace.append(
            TraceEntry(
                rule="skip",
                message=(
                    f"{label}: {format_iso_date(current)} "
                    f"({weekday_name(current)}) is not a business day."
                ),
                date=format_iso_date(current),
                reason=check.reason or "non-business day",
            )
        )
        current = add_days(current, 1)


def _roll_backward(
    value: date, context: CalendarContext,
    trace: list[TraceEntry], label: str,
) -> date:
    current = value
    while True:
        check = check_business_day(current, context)
        if check.business:
            return current
        trace.append(
            TraceEntry(
                rule="skip",
                message=(
                    f"{label}: {format_iso_date(current)} "
                    f"({weekday_name(current)}) is not a business day."
                ),
                date=format_iso_date(current),
                reason=check.reason or "non-business day",
            )
        )
        current = add_days(current, -1)


def _apply_roll(
    value: date, convention: str, context: CalendarContext,
    trace: list[TraceEntry], label: str, floor: date,
) -> date:
    if convention == "none":
        return value

    if convention == "following":
        rolled = _roll_forward(value, context, trace, label)
    elif convention == "preceding":
        rolled = _roll_backward(value, context, trace, label)
    else:
        # modified-following: forward, unless that crosses a month boundary.
        rolled = _roll_forward(value, context, trace, label)
        if not same_year_month(rolled, value):
            trace.append(
                TraceEntry(
                    rule="roll",
                    message=(
                        f"{label}: modified-following would cross into the "
                        f"next month ({format_iso_date(rolled)}), so it "
                        "rolls back instead."
                    ),
                    date=format_iso_date(value),
                )
            )
            rolled = _roll_backward(value, context, trace, label)

    if rolled != value:
        trace.append(
            TraceEntry(
                rule="roll",
                message=(
                    f"{label}: rolled {convention} from "
                    f"{format_iso_date(value)} to {format_iso_date(rolled)}."
                ),
                date=format_iso_date(rolled),
            )
        )

    # Floor rule: a payment date never precedes the invoice date.
    if rolled < floor:
        trace.append(
            TraceEntry(
                rule="floor",
                message=(
                    f"{label}: rolling {convention} would land on "
                    f"{format_iso_date(rolled)}, before the invoice date "
                    f"{format_iso_date(floor)}; kept at the invoice date."
                ),
                date=format_iso_date(floor),
            )
        )
        return floor
    return rolled


def _compute_base_due(
    terms: Terms, invoice: date, context: CalendarContext,
    trace: list[TraceEntry],
) -> date:
    if terms.kind == "immediate":
        if terms.reason == "cod":
            trigger_note = (
                " The date supplied as the invoice date is treated as "
                "the delivery (trigger) date."
            )
        elif terms.reason == "due-on-receipt":
            trigger_note = (
                " The date supplied as the invoice date is treated as "
                "the receipt (trigger) date."
            )
        else:
            trigger_note = (
                " The date supplied as the invoice date is treated as "
                "the trigger date."
            )
        trace.append(
            TraceEntry(
                rule="immediate",
                message=(
                    "Immediate term: due on the trigger date "
                    f"{format_iso_date(invoice)}.{trigger_note}"
                ),
                date=format_iso_date(invoice),
            )
        )
        return invoice
    if terms.kind == "net-days":
        days = terms.days or 0
        due = add_days(invoice, days)
        trace.append(
            TraceEntry(
                rule="net-days",
                message=(
                    f"Net {days}: {format_iso_date(invoice)} + {days} "
                    f"calendar day{'' if days == 1 else 's'} = "
                    f"{format_iso_date(due)}."
                ),
                date=format_iso_date(due),
            )
        )
        return due
    if terms.kind == "net-business-days":
        return _add_business_days(
            invoice, terms.days or 0, context, trace, "Due date"
        )
    if terms.kind == "eom":
        due = end_of_month(invoice)
        trace.append(
            TraceEntry(
                rule="eom",
                message=(
                    "EOM: last day of the invoice month is "
                    f"{format_iso_date(due)}."
                ),
                date=format_iso_date(due),
            )
        )
        return due
    if terms.kind == "net-eom":
        days = terms.days or 0
        anchor = end_of_month(invoice)
        due = add_days(anchor, days)
        trace.append(
            TraceEntry(
                rule="anchor",
                message=(
                    f"Net {days} EOM: the count anchors at the end of "
                    f"the invoice month, {format_iso_date(anchor)}."
                ),
                date=format_iso_date(anchor),
            )
        )
        trace.append(
            TraceEntry(
                rule="net-eom",
                message=(
                    f"{format_iso_date(anchor)} + {days} calendar "
                    f"day{'' if days == 1 else 's'} = {format_iso_date(due)}."
                ),
                date=format_iso_date(due),
            )
        )
        return due
    if terms.kind == "prox":
        target = add_months(date(invoice.year, invoice.month, 1), 1)
        month_length = days_in_month(target.year, target.month)
        day = min(terms.day or 1, month_length)
        due = date(target.year, target.month, day)
        if day != terms.day:
            trace.append(
                TraceEntry(
                    rule="clamp",
                    message=(
                        f"Prox/MFI: day {terms.day} does not exist in "
                        f"{target.year}-{target.month:02d} ({month_length} "
                        f"days), so the due date clamps to "
                        f"{format_iso_date(due)}."
                    ),
                    date=format_iso_date(due),
                )
            )
        trace.append(
            TraceEntry(
                rule="prox",
                message=(
                    f"Prox/MFI: day {terms.day} of the month following "
                    f"the invoice month is {format_iso_date(due)}."
                ),
                date=format_iso_date(due),
            )
        )
        return due
    # eom-following
    due = end_of_month(add_months(invoice, 1))
    trace.append(
        TraceEntry(
            rule="eom",
            message=(
                "Net monthly account: last day of the month following "
                f"the invoice month is {format_iso_date(due)}."
            ),
            date=format_iso_date(due),
        )
    )
    return due


def _compute_discount_deadline(
    terms: Terms, invoice: date, context: CalendarContext,
    trace: list[TraceEntry],
) -> date | None:
    discount = terms.discount
    if discount is None:
        return None
    if discount.basis == "business-days":
        return _add_business_days(
            invoice, discount.days, context, trace, "Discount deadline"
        )
    deadline = add_days(invoice, discount.days)
    trace.append(
        TraceEntry(
            rule="discount",
            message=(
                f"Discount deadline: {format_iso_date(invoice)} + "
                f"{discount.days} calendar "
                f"day{'' if discount.days == 1 else 's'} = "
                f"{format_iso_date(deadline)} ({discount.percent_text}% "
                "if paid by then)."
            ),
            date=format_iso_date(deadline),
        )
    )
    return deadline


def due_date(
    terms_input: str | Terms | dict,
    invoice_date: str | date | object,
    *,
    calendar: str | None = None,
    roll: str | None = None,
    roll_due: str | None = None,
    roll_discount: str | None = None,
    amount: str | int | float | object | None = None,
    extra_holidays: object = None,
) -> DueDateResult:
    """Computes the due date (and discount deadline/amount) for payment terms.

    ``terms_input`` is a terms string ("2/10 net 30 EOM") or a
    :class:`Terms` object from :func:`parse_terms`.
    ``invoice_date`` is an ISO ``YYYY-MM-DD`` string or a
    ``datetime.date``.

    >>> due_date("2/10 net 30 EOM", "2026-03-12", calendar="TARGET2",
    ...          roll="modified-following", amount="10000.00").due_date
    '2026-04-30'
    """
    terms = (
        parse_terms(terms_input)
        if isinstance(terms_input, str)
        else validate_terms_object(terms_input)
    )
    invoice = to_civil_date(invoice_date)

    context = make_calendar_context(calendar, extra_holidays)
    base_roll = _resolve_roll(roll, "none")
    resolved = _ResolvedOptions(
        context=context,
        calendar_label=(
            "weekend-only (no holiday calendar supplied)"
            if calendar is None
            else calendar
        ),
        roll_due=_resolve_roll(roll_due, base_roll),
        roll_discount=_resolve_roll(roll_discount, base_roll),
        amount_cents=(
            parse_amount_to_cents(amount) if amount is not None else None  # type: ignore[arg-type]
        ),
    )

    trace: list[TraceEntry] = [
        TraceEntry(
            rule="parse",
            message=(
                f'Terms "{terms.raw}" ({format_terms(terms)}): '
                f"{explain_terms(terms)}"
            ),
        ),
        TraceEntry(
            rule="calendar",
            message=f"Business-day calendar: {resolved.calendar_label}.",
        ),
    ]

    unrolled_due = _compute_base_due(terms, invoice, resolved.context, trace)
    due = _apply_roll(
        unrolled_due, resolved.roll_due, resolved.context, trace, "Due date", invoice
    )

    result = DueDateResult(
        invoice_date=format_iso_date(invoice),
        due_date=format_iso_date(due),
        unrolled_due_date=format_iso_date(unrolled_due),
        days_of_credit=diff_days(invoice, due),
        terms=terms,
        trace=trace,
    )

    unrolled_discount = _compute_discount_deadline(
        terms, invoice, resolved.context, trace
    )
    if unrolled_discount is not None and terms.discount is not None:
        discount_deadline = _apply_roll(
            unrolled_discount,
            resolved.roll_discount,
            resolved.context,
            trace,
            "Discount deadline",
            invoice,
        )
        if discount_deadline > due:
            raise PaytermsValidationError(
                "validation/discount-after-due",
                f'Terms "{terms.raw}" put the discount deadline '
                f"({format_iso_date(discount_deadline)}) after the due "
                f"date ({format_iso_date(due)}) for an invoice dated "
                f"{format_iso_date(invoice)}. The discount window cannot "
                "extend beyond the date full payment is due; check the "
                "terms or the roll conventions.",
            )
        result.discount_deadline = format_iso_date(discount_deadline)
        result.unrolled_discount_deadline = format_iso_date(unrolled_discount)
        result.discount_days_of_credit = diff_days(invoice, discount_deadline)
        result.discount_percent = terms.discount.percent
        if resolved.amount_cents is not None:
            discount = discount_cents(
                resolved.amount_cents, terms.discount.percent_text
            )
            result.discount_amount = format_cents(discount)
            result.amount_due_with_discount = format_cents(
                resolved.amount_cents - discount
            )
            trace.append(
                TraceEntry(
                    rule="discount",
                    message=(
                        f"Discount amount: {terms.discount.percent_text}% "
                        f"of {format_cents(resolved.amount_cents)} = "
                        f"{result.discount_amount} (rounded half-up to "
                        f"cents); amount due with discount "
                        f"{result.amount_due_with_discount}."
                    ),
                )
            )

    if resolved.amount_cents is not None:
        result.amount_due_net = format_cents(resolved.amount_cents)

    return result
