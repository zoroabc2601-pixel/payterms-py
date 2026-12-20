"""Payment-terms parser.

The grammar is deliberately closed: it recognizes the enumerated term
shapes used on real invoices (see the README table) and rejects
everything else with a structured error naming the offending token.
There is no fuzzy matching and no guessing — a term payterms cannot
read exactly is a term a human should look at, because the alternative
is a silently wrong due date on somebody's invoice.

Parsing is case- and whitespace-tolerant and normalizes common
spellings ("30 days from invoice date", "n/30", "Terms: Net 30", ...)
into the structured :class:`~payterms.models.Terms` model. Grammar and
error codes are identical to the TypeScript implementation.
"""

from __future__ import annotations

import re

from .errors import PaytermsParseError
from .models import DiscountTerms, Terms

SUPPORTED_HINT = (
    'Supported patterns include "Net 30", "Net 10 business days", '
    '"2/10 net 30", "EOM", "Net 30 EOM", "15 MFI", "10th prox", '
    '"Net monthly account", "Due on receipt" and "COD".'
)

MAX_DAYS = 3650

KNOWN_WORDS = frozenset(
    {
        "net", "eom", "mfi", "prox", "proximo", "due", "on", "upon",
        "receipt", "payable", "payment", "pay", "immediately",
        "immediate", "cod", "cash", "delivery", "collect", "cia",
        "pia", "cwo", "cbs", "advance", "prepaid", "prepayment",
        "before", "shipment", "with", "order", "in", "days", "day",
        "business", "working", "end", "of", "month", "monthly",
        "account", "within", "from", "after", "invoice", "date",
        "the", "next", "following", "terms", "n",
    }
)


def _normalize(text: str) -> str:
    s = text.strip().lower()
    # Optional "Terms:" / "Payment terms:" label copied from an invoice field.
    s = re.sub(r"^(payment\s+)?terms\s*:\s*", "", s)
    s = re.sub(r"\bc\.o\.d\.?\b", "cod", s)
    s = re.sub(r"\be\.o\.m\.?\b", "eom", s)
    # Hyphens join words/numbers ("net-30", "end-of-month") but a leading
    # hyphen ("net -5") must survive so the parser can reject it.
    s = re.sub(r"([a-z])-(?=[a-z0-9])", r"\1 ", s)
    s = s.replace(",", " ")
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\.$", "", s).strip()
    return s


def _offending_token(normalized: str) -> str:
    for token in normalized.split(" "):
        bare = re.sub(r"[^a-z0-9.%/-]", "", token)
        if bare == "":
            continue
        if re.match(r"^\d+(\.\d+)?%?$", bare):
            continue
        if re.match(r"^\d+(st|nd|rd|th)$", bare):
            continue
        if re.match(r"^\d+/\d+$", bare):
            continue
        if bare not in KNOWN_WORDS:
            return bare
    return normalized


def _unknown_terms(raw: str, normalized: str) -> PaytermsParseError:
    token = _offending_token(normalized)
    return PaytermsParseError(
        "parse/unknown-terms",
        f'Unrecognized payment terms: "{raw}". Offending token: '
        f'"{token}". {SUPPORTED_HINT}',
        input=raw,
        token=token,
        hint=SUPPORTED_HINT,
    )


def _invalid_number(raw: str, token: str, message: str) -> PaytermsParseError:
    return PaytermsParseError(
        "parse/invalid-number", message, input=raw, token=token, hint=SUPPORTED_HINT
    )


def _parse_days(raw: str, text: str, what: str) -> int:
    days = int(text)
    if days < 0 or days > MAX_DAYS:
        raise _invalid_number(
            raw,
            text,
            f'{what} "{text}" is out of range. Expected a whole number '
            f"of days from 0 to {MAX_DAYS}.",
        )
    return days


def _parse_prox_day(raw: str, text: str) -> int:
    day = int(text)
    if day < 1 or day > 31:
        raise _invalid_number(
            raw,
            text,
            f'Day-of-month "{text}" is out of range. Expected a day '
            "from 1 to 31.",
        )
    return day


_DISCOUNT_SLASH = re.compile(
    r"^(\d+(?:\.\d+)?)\s*%?\s*/\s*(\d+)\s*"
    r"(business days|working days|business day|working day)?\s+(.+)$"
)
_DISCOUNT_PERCENT_SPACE = re.compile(
    r"^(\d+(?:\.\d+)?)\s*%\s+(\d+)\s*"
    r"(business days|working days|business day|working day)?\s+(.+)$"
)
_DISCOUNT_ONLY = re.compile(
    r"^\d+(?:\.\d+)?\s*%?\s*/\s*\d+\s*(business days|working days)?$"
)


class _DiscountPrefix:
    __slots__ = ("percent_text", "days_text", "explicit_business", "rest")

    def __init__(self, percent_text: str, days_text: str,
                 explicit_business: bool, rest: str) -> None:
        self.percent_text = percent_text
        self.days_text = days_text
        self.explicit_business = explicit_business
        self.rest = rest


def _extract_discount_prefix(
    raw: str, normalized: str
) -> _DiscountPrefix | None:
    match = _DISCOUNT_SLASH.match(normalized) or _DISCOUNT_PERCENT_SPACE.match(
        normalized
    )
    if match is None:
        if _DISCOUNT_ONLY.match(normalized):
            raise PaytermsParseError(
                "parse/missing-net-term",
                f'Payment terms "{raw}" give a discount window but no '
                'net term. Add the full-payment term, e.g. "2/10 net 30".',
                input=raw,
                token=normalized,
                hint=SUPPORTED_HINT,
            )
        return None
    percent_text, days_text, business_text, rest = match.groups()
    return _DiscountPrefix(
        percent_text=percent_text,
        days_text=days_text,
        explicit_business=business_text is not None,
        rest=rest.strip(),
    )


def _build_discount(
    raw: str, prefix: _DiscountPrefix, base: Terms
) -> DiscountTerms:
    percent = float(prefix.percent_text)
    fraction = prefix.percent_text.partition(".")[2]
    if len(fraction) > 4:
        raise _invalid_number(
            raw,
            prefix.percent_text,
            f'Discount percentage "{prefix.percent_text}" has more than '
            "4 decimal places.",
        )
    if not percent > 0 or percent > 100:
        raise _invalid_number(
            raw,
            prefix.percent_text,
            f'Discount percentage "{prefix.percent_text}" is out of '
            "range. Expected more than 0 and at most 100.",
        )
    days = _parse_days(raw, prefix.days_text, "Discount window")
    if base.kind == "immediate":
        raise PaytermsParseError(
            "parse/conflicting-terms",
            f'Payment terms "{raw}" combine an early-payment discount '
            "with an immediate term (due on receipt / COD / cash in "
            'advance). A discount needs a net term, e.g. "2/10 net 30".',
            input=raw,
            token=prefix.percent_text,
            hint=SUPPORTED_HINT,
        )
    # Discount basis: explicit "business days" wins; otherwise the
    # discount window follows the base term's basis.
    basis = (
        "business-days"
        if prefix.explicit_business or base.kind == "net-business-days"
        else "calendar-days"
    )
    # Statically decidable "discount window longer than the credit
    # period": same-basis day counts can be compared right here.
    if (
        base.kind == "net-days" and basis == "calendar-days" and days > (base.days or 0)
    ) or (
        base.kind == "net-business-days"
        and basis == "business-days"
        and days > (base.days or 0)
    ):
        raise PaytermsParseError(
            "parse/discount-exceeds-net",
            f'Payment terms "{raw}" offer a {days}-day discount window '
            f"inside a {base.days}-day credit period. The discount "
            "window cannot be longer than the time allowed to pay in full.",
            input=raw,
            token=prefix.days_text,
            hint=SUPPORTED_HINT,
        )
    return DiscountTerms(
        percent=percent, percent_text=prefix.percent_text, basis=basis, days=days
    )


_IMMEDIATE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (re.compile(pattern), reason)
    for pattern, reason in (
        (r"^(due |payable |payment )?(on|upon) receipt$", "due-on-receipt"),
        (r"^immediate(ly)?$", "due-on-receipt"),
        (r"^pay immediately$", "due-on-receipt"),
        (r"^cod$", "cod"),
        (r"^(cash|collect|payment|payable|due) on delivery$", "cod"),
        (r"^(cia|pia)$", "cash-in-advance"),
        (r"^(cash|payment|payable|pay) in advance$", "cash-in-advance"),
        (r"^prepaid$", "cash-in-advance"),
        (r"^prepayment$", "cash-in-advance"),
        (r"^cwo$", "cash-with-order"),
        (r"^cash with order$", "cash-with-order"),
        (r"^cbs$", "cash-before-shipment"),
        (r"^cash before shipment$", "cash-before-shipment"),
    )
)


def _match_base(raw: str, s: str) -> Terms | None:
    for pattern, reason in _IMMEDIATE_PATTERNS:
        if pattern.match(s):
            return Terms(kind="immediate", reason=reason)

    # "Net monthly account": due at the end of the month following the invoice.
    if re.match(r"^(net )?monthly account$", s) or re.match(r"^net monthly$", s):
        return Terms(kind="eom-following")

    # Net N EOM: the day count starts at the end of the invoice month.
    net_eom = (
        re.match(r"^net (\d+) (?:days )?eom$", s)
        or re.match(r"^(\d+) days eom$", s)
        or re.match(r"^(\d+) eom$", s)
        or re.match(r"^eom (\d+)$", s)
        or re.match(r"^net eom (\d+)$", s)
        or re.match(r"^(\d+) days after (?:the )?end of (?:the )?month$", s)
    )
    if net_eom:
        return Terms(
            kind="net-eom", days=_parse_days(raw, net_eom.group(1), "Net-EOM days")
        )

    if re.match(r"^(net )?eom$", s) or re.match(r"^end of (the )?month$", s):
        return Terms(kind="eom")

    # Prox / MFI: a fixed day of the month following the invoice month.
    prox = (
        re.match(r"^(?:net )?(\d{1,2})(?:st|nd|rd|th)? (?:mfi|prox|proximo)$", s)
        or re.match(r"^(?:mfi|prox|proximo) (\d{1,2})(?:st|nd|rd|th)?$", s)
        or re.match(r"^(\d{1,2})(?:st|nd|rd|th)? of (?:the )?(?:next|following) month$", s)
    )
    if prox:
        return Terms(kind="prox", day=_parse_prox_day(raw, prox.group(1)))

    # Business-day terms.
    business = (
        re.match(r"^net (\d+) (?:business|working) days?$", s)
        or re.match(r"^(\d+) (?:business|working) days?$", s)
        or re.match(r"^(\d+) (?:business|working) days (?:from|after) (?:the )?invoice(?: date)?$", s)
        or re.match(r"^(?:payable |payment due |due )?within (\d+) (?:business|working) days$", s)
    )
    if business:
        return Terms(
            kind="net-business-days",
            days=_parse_days(raw, business.group(1), "Business days"),
        )

    # Calendar-day net terms, including common free-text spellings.
    net = (
        re.match(r"^net (\d+)(?: days)?$", s)
        or re.match(r"^(\d+) days net$", s)
        or re.match(r"^n ?/ ?(\d+)$", s)
        or re.match(r"^(\d+) days$", s)
        or re.match(r"^(?:net )?(\d+) days (?:from|after) (?:the )?invoice(?: date)?$", s)
        or re.match(r"^(\d+) days from (?:the )?date of invoice$", s)
        or re.match(r"^(?:payable |payment due |due )?within (\d+) days(?: of (?:the )?invoice(?: date)?)?$", s)
    )
    if net:
        return Terms(
            kind="net-days", days=_parse_days(raw, net.group(1), "Net days")
        )

    return None


def parse_terms(text: str) -> Terms:
    """Parses a payment-terms string into structured :class:`Terms`.

    Raises :class:`~payterms.errors.PaytermsParseError` with a stable
    ``code``, the offending ``token`` and a ``hint`` when the string is
    not a supported term shape.

    >>> parse_terms("2/10 net 30 EOM").kind
    'net-eom'
    """
    if not isinstance(text, str):
        got = "null" if text is None else type(text).__name__
        raise PaytermsParseError(
            "parse/not-a-string",
            f"Payment terms must be a string, got {got}.",
            input=str(text),
            hint=SUPPORTED_HINT,
        )
    normalized = _normalize(text)
    if normalized == "":
        raise PaytermsParseError(
            "parse/empty-input",
            "Payment terms are empty.",
            input=text,
            hint=SUPPORTED_HINT,
        )

    prefix = _extract_discount_prefix(text, normalized)
    base_text = prefix.rest if prefix is not None else normalized
    base = _match_base(text, base_text)
    if base is None:
        raise _unknown_terms(text, normalized)

    discount = _build_discount(text, prefix, base) if prefix is not None else None
    return Terms(
        kind=base.kind,
        days=base.days,
        day=base.day,
        reason=base.reason,
        discount=discount,
        raw=text,
        normalized=normalized,
    )


def try_parse_terms(text: str) -> tuple[bool, Terms | PaytermsParseError]:
    """Non-raising variant of :func:`parse_terms` for validation-style
    call sites. Returns ``(True, terms)`` or ``(False, error)``."""
    try:
        return True, parse_terms(text)
    except PaytermsParseError as error:
        return False, error
