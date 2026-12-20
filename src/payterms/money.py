"""Exact decimal money handling for discount amounts.

Amounts are parsed into integer cents and percentages into integers
scaled by 10^4, so every discount computation is exact integer
arithmetic. The single rounding step — to whole cents — is half-up
("commercial rounding"): 1.005 rounds to 1.01. Binary floating point
never touches an amount.
"""

from __future__ import annotations

import re
from decimal import Decimal

from .errors import PaytermsValidationError

_AMOUNT_PATTERN = re.compile(r"^\d+(\.\d{1,2})?$")
_PERCENT_PATTERN = re.compile(r"^\d+(\.\d{1,4})?$")


def _number_to_decimal_text(amount: float) -> str:
    if amount != amount or amount in (float("inf"), float("-inf")) or amount < 0:
        raise PaytermsValidationError(
            "validation/invalid-amount",
            f"Amount {amount} is not a finite, non-negative number.",
        )
    # repr(250.5) is "250.5"; repr(1.005) is "1.005" and will be rejected
    # by the pattern for having 3 decimal places — exactly what we want,
    # since a float like 1.005 is not the decimal it appears to be.
    text = repr(amount)
    if "e" in text or "E" in text:
        text = format(Decimal(text), "f")
    return text


def parse_amount_to_cents(amount: str | int | float | Decimal) -> int:
    """Parses an invoice amount into integer cents.

    Accepts plain decimals only ("10000", "10000.00", 250.5) — no
    currency symbols, thousands separators, or more than 2 decimal
    places, because silently reinterpreting money text is how billing
    bugs happen.
    """
    if isinstance(amount, bool):
        raise PaytermsValidationError(
            "validation/invalid-amount",
            f'Amount "{amount}" is not a plain decimal. Expected digits '
            'with at most 2 decimal places, e.g. "10000.00" (no currency '
            "symbols or thousands separators).",
        )
    if isinstance(amount, float):
        text = _number_to_decimal_text(amount)
    elif isinstance(amount, Decimal):
        text = format(amount, "f")
    elif isinstance(amount, int):
        text = str(amount)
    elif isinstance(amount, str):
        text = amount.strip()
    else:
        raise PaytermsValidationError(
            "validation/invalid-amount",
            f'Amount "{amount}" is not a plain decimal. Expected digits '
            'with at most 2 decimal places, e.g. "10000.00" (no currency '
            "symbols or thousands separators).",
        )
    if not _AMOUNT_PATTERN.match(text):
        raise PaytermsValidationError(
            "validation/invalid-amount",
            f'Amount "{amount}" is not a plain decimal. Expected digits '
            'with at most 2 decimal places, e.g. "10000.00" (no currency '
            "symbols or thousands separators).",
        )
    whole, _, fraction = text.partition(".")
    return int(whole) * 100 + int((fraction + "00")[:2] or "0")


def format_cents(cents: int) -> str:
    """Formats integer cents as a 2-decimal string ("9800.00")."""
    negative = cents < 0
    absolute = -cents if negative else cents
    whole, fraction = divmod(absolute, 100)
    return f"{'-' if negative else ''}{whole}.{fraction:02d}"


def parse_percent_scaled(percent_text: str) -> int:
    """Validates a discount percentage's exact decimal text; returns it
    scaled by 10^4."""
    if not _PERCENT_PATTERN.match(percent_text):
        raise PaytermsValidationError(
            "validation/invalid-amount",
            f'Discount percentage "{percent_text}" is not a plain decimal '
            "with at most 4 decimal places.",
        )
    whole, _, fraction = percent_text.partition(".")
    return int(whole) * 10000 + int((fraction + "0000")[:4] or "0")


def discount_cents(amount_cents: int, percent_text: str) -> int:
    """Discount in cents for an amount: amount * percent / 100, rounded
    half-up to whole cents."""
    scaled = parse_percent_scaled(percent_text)
    divisor = 1_000_000
    numerator = amount_cents * scaled
    # Half-up for non-negative values: add half the divisor before dividing.
    return (numerator + divisor // 2) // divisor
