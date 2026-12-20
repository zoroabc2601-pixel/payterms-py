"""Command-line interface: ``payterms "2/10 net 30" 2026-03-12``."""

from __future__ import annotations

import argparse
import json
import sys

from .engine import due_date
from .errors import PaytermsError
from .explain import explain_terms
from .parser import parse_terms


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="payterms",
        description=(
            "Compute the due date (and discount deadline) for invoice "
            "payment terms."
        ),
    )
    parser.add_argument("terms", help='payment terms, e.g. "2/10 net 30 EOM"')
    parser.add_argument("invoice_date", help="invoice date, YYYY-MM-DD")
    parser.add_argument(
        "--calendar",
        choices=("TARGET2", "UK", "US"),
        default=None,
        help="business-day calendar (default: weekends only)",
    )
    parser.add_argument(
        "--roll",
        choices=("none", "following", "preceding", "modified-following"),
        default="none",
        help="roll convention for non-business days (default: none)",
    )
    parser.add_argument(
        "--amount",
        default=None,
        help='invoice total as a plain decimal, e.g. "10000.00"',
    )
    parser.add_argument(
        "--json", action="store_true", help="print the full result as JSON"
    )
    args = parser.parse_args(argv)

    try:
        terms = parse_terms(args.terms)
        result = due_date(
            terms,
            args.invoice_date,
            calendar=args.calendar,
            roll=args.roll,
            amount=args.amount,
        )
    except PaytermsError as error:
        print(f"payterms: {error} [{error.code}]", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return 0

    print(explain_terms(terms))
    print(f"Invoice date:      {result.invoice_date}")
    print(f"Due date:          {result.due_date} ({result.days_of_credit} days of credit)")
    if result.discount_deadline is not None:
        print(
            f"Discount deadline: {result.discount_deadline} "
            f"({result.discount_percent:g}% if paid by then)"
        )
    if result.discount_amount is not None:
        print(
            f"Discount amount:   {result.discount_amount} "
            f"(pay {result.amount_due_with_discount} by the deadline)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
