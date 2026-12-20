"""Public data model for payterms.

Dates cross the API boundary as ISO ``YYYY-MM-DD`` strings or
:class:`datetime.date` objects. Internally everything is computed on
plain calendar dates — there is no time-of-day or timezone anywhere in
this library.
"""

from __future__ import annotations

from dataclasses import dataclass, field

CALENDAR_IDS = ("TARGET2", "UK", "US")
ROLL_CONVENTIONS = ("none", "following", "preceding", "modified-following")
IMMEDIATE_REASONS = (
    "due-on-receipt",
    "cod",
    "cash-in-advance",
    "cash-with-order",
    "cash-before-shipment",
)
TERM_KINDS = (
    "immediate",
    "net-days",
    "net-business-days",
    "eom",
    "net-eom",
    "prox",
    "eom-following",
)


@dataclass(frozen=True)
class DiscountTerms:
    """Early-payment discount part, e.g. the ``2/10`` in ``2/10 net 30``."""

    percent: float
    """Discount percentage as a number, e.g. ``2`` for 2%, ``1.5`` for 1.5%."""

    percent_text: str
    """The exact decimal text the percentage was parsed from ("2", "1.5").
    Money math uses this text, never the float, so binary rounding can
    never leak into a discount amount."""

    basis: str  # "calendar-days" | "business-days"
    days: int


@dataclass(frozen=True)
class Terms:
    """A fully parsed payment term. Produced by :func:`payterms.parse_terms`.

    ``kind`` is one of ``immediate``, ``net-days``, ``net-business-days``,
    ``eom``, ``net-eom``, ``prox``, ``eom-following``. ``days`` applies to
    the net kinds, ``day`` to ``prox``, ``reason`` to ``immediate``.
    """

    kind: str
    days: int | None = None
    day: int | None = None
    reason: str | None = None
    discount: DiscountTerms | None = None
    raw: str = ""
    normalized: str = ""

    def to_dict(self) -> dict:
        out: dict = {"kind": self.kind}
        if self.kind == "immediate":
            out["reason"] = self.reason
        elif self.kind in ("net-days", "net-business-days", "net-eom"):
            out["days"] = self.days
        elif self.kind == "prox":
            out["day"] = self.day
        if self.discount is not None:
            out["discount"] = {
                "percent": self.discount.percent,
                "percentText": self.discount.percent_text,
                "basis": self.discount.basis,
                "days": self.discount.days,
            }
        out["raw"] = self.raw
        out["normalized"] = self.normalized
        return out


@dataclass(frozen=True)
class TraceEntry:
    """One step of the explanation trace returned with every calculation."""

    rule: str
    message: str
    date: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict:
        out: dict = {"rule": self.rule, "message": self.message}
        if self.date is not None:
            out["date"] = self.date
        if self.reason is not None:
            out["reason"] = self.reason
        return out


@dataclass
class DueDateResult:
    """Result of :func:`payterms.due_date`. All dates are ISO strings."""

    invoice_date: str
    due_date: str
    unrolled_due_date: str
    days_of_credit: int
    terms: Terms
    trace: list[TraceEntry] = field(default_factory=list)
    discount_deadline: str | None = None
    unrolled_discount_deadline: str | None = None
    discount_days_of_credit: int | None = None
    discount_percent: float | None = None
    discount_amount: str | None = None
    amount_due_with_discount: str | None = None
    amount_due_net: str | None = None

    def to_dict(self) -> dict:
        """JSON-ready dict with the TypeScript implementation's key names,
        so cross-language consumers see one shape."""
        out: dict = {
            "invoiceDate": self.invoice_date,
            "dueDate": self.due_date,
            "unrolledDueDate": self.unrolled_due_date,
            "daysOfCredit": self.days_of_credit,
        }
        if self.discount_deadline is not None:
            out["discountDeadline"] = self.discount_deadline
            out["unrolledDiscountDeadline"] = self.unrolled_discount_deadline
            out["discountDaysOfCredit"] = self.discount_days_of_credit
            out["discountPercent"] = self.discount_percent
        if self.discount_amount is not None:
            out["discountAmount"] = self.discount_amount
            out["amountDueWithDiscount"] = self.amount_due_with_discount
        if self.amount_due_net is not None:
            out["amountDueNet"] = self.amount_due_net
        out["terms"] = self.terms.to_dict()
        out["trace"] = [entry.to_dict() for entry in self.trace]
        return out
