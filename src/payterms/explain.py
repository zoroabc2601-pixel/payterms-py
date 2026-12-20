"""Plain-English explanations of parsed terms.

``explain_terms`` is what a "terms decoder" UI shows next to a raw
terms string; ``format_terms`` renders the canonical short form
("2/10 net 30 EOM") and round-trips through the parser.
"""

from __future__ import annotations

from .models import DiscountTerms, Terms


def _day_word(days: int) -> str:
    return "day" if days == 1 else "days"


def _base_explanation(terms: Terms) -> str:
    if terms.kind == "immediate":
        return {
            "due-on-receipt": "payment is due on receipt",
            "cod": "payment is due on delivery",
            "cash-in-advance": "payment is due in advance, before shipment or performance",
            "cash-with-order": "payment is due when the order is placed",
            "cash-before-shipment": "payment is due before shipment",
        }[terms.reason or "due-on-receipt"]
    if terms.kind == "net-days":
        days = terms.days or 0
        if days == 0:
            return "the full amount is due on the invoice date"
        return (
            f"the full amount is due {days} calendar {_day_word(days)} "
            "after the invoice date"
        )
    if terms.kind == "net-business-days":
        days = terms.days or 0
        return f"the full amount is due after {days} business {_day_word(days)}"
    if terms.kind == "eom":
        return "the full amount is due on the last day of the invoice month"
    if terms.kind == "net-eom":
        days = terms.days or 0
        return (
            f"the full amount is due {days} calendar {_day_word(days)} after "
            "the last day of the invoice month"
        )
    if terms.kind == "prox":
        return (
            f"the full amount is due on day {terms.day} of the month "
            "following the invoice month"
        )
    # eom-following
    return "the full amount is due on the last day of the month following the invoice month"


def _discount_explanation(discount: DiscountTerms) -> str:
    basis = "business" if discount.basis == "business-days" else "calendar"
    return (
        f"a {discount.percent_text}% discount applies if payment is made "
        f"within {discount.days} {basis} {_day_word(discount.days)} of "
        "the invoice date"
    )


def explain_terms(terms: Terms) -> str:
    """Explains parsed terms in one sentence, e.g. "A 2% discount applies
    if payment is made within 10 calendar days of the invoice date;
    otherwise the full amount is due 30 calendar days after the last
    day of the invoice month."
    """
    base = _base_explanation(terms)
    sentence = (
        f"{_discount_explanation(terms.discount)}; otherwise {base}"
        if terms.discount is not None
        else base
    )
    return sentence[0].upper() + sentence[1:] + "."


def _base_canonical(terms: Terms) -> str:
    if terms.kind == "immediate":
        return {
            "due-on-receipt": "Due on receipt",
            "cod": "COD",
            "cash-in-advance": "Cash in advance",
            "cash-with-order": "Cash with order",
            "cash-before-shipment": "Cash before shipment",
        }[terms.reason or "due-on-receipt"]
    if terms.kind == "net-days":
        return f"Net {terms.days}"
    if terms.kind == "net-business-days":
        return f"Net {terms.days} business days"
    if terms.kind == "eom":
        return "EOM"
    if terms.kind == "net-eom":
        return f"Net {terms.days} EOM"
    if terms.kind == "prox":
        return f"{terms.day} MFI"
    return "Net monthly account"


def format_terms(terms: Terms) -> str:
    """Renders terms in canonical short form. ``parse_terms(format_terms(t))``
    reproduces ``t`` (same kind, days and discount) for every valid ``t``.
    """
    base = _base_canonical(terms)
    if terms.discount is None:
        return base
    discount = terms.discount
    # The business-days marker is only needed when the base term would
    # not already imply it; the parser derives the basis from the base
    # otherwise.
    marker = (
        " business days"
        if discount.basis == "business-days" and terms.kind != "net-business-days"
        else ""
    )
    return (
        f"{discount.percent_text}/{discount.days}{marker} "
        f"{base[0].lower()}{base[1:]}"
    )
