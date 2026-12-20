"""Seeded property checks (no third-party test dependencies): the
invariants the TypeScript suite checks with fast-check-style cases,
replayed here over deterministic pseudo-random inputs.
"""

import random
import unittest
from datetime import date, timedelta

from payterms import PaytermsError, due_date, format_terms, parse_terms

SEED = 20261203
CASES = 400

TERM_SAMPLES = [
    "Net 0", "Net 1", "Net 7", "Net 14", "Net 30", "Net 45", "Net 90",
    "Net 5 business days", "Net 10 business days", "EOM", "Net 30 EOM",
    "Net 15 EOM", "15 MFI", "31 MFI", "1 MFI", "Net monthly account",
    "Due on receipt", "COD", "2/10 net 30", "1.5/7 net 21",
    "2/10 net 30 EOM", "3/5 net 10 business days",
]
CALENDARS = [None, "TARGET2", "UK", "US"]
ROLLS = ["none", "following", "preceding", "modified-following"]


def _random_invoice(rng: random.Random) -> date:
    start = date(2024, 6, 1)
    return start + timedelta(days=rng.randrange(0, 1400))


class TestProperties(unittest.TestCase):
    def test_invariants(self):
        rng = random.Random(SEED)
        checked = 0
        for _ in range(CASES):
            terms_text = rng.choice(TERM_SAMPLES)
            invoice = _random_invoice(rng)
            calendar = rng.choice(CALENDARS)
            roll = rng.choice(ROLLS)
            amount = rng.choice([None, "100.00", "9999.99", "123456.78"])
            try:
                result = due_date(
                    terms_text,
                    invoice.isoformat(),
                    calendar=calendar,
                    roll=roll,
                    amount=amount,
                )
            except PaytermsError:
                continue  # range/discount-after-due cases are vector-pinned
            checked += 1
            due = date.fromisoformat(result.due_date)
            # A payment never falls due before the invoice exists.
            self.assertGreaterEqual(due, invoice)
            self.assertEqual(result.days_of_credit, (due - invoice).days)
            if result.discount_deadline is not None:
                deadline = date.fromisoformat(result.discount_deadline)
                self.assertGreaterEqual(deadline, invoice)
                self.assertLessEqual(deadline, due)
            if roll == "modified-following":
                unrolled = date.fromisoformat(result.unrolled_due_date)
                self.assertEqual(
                    (due.year, due.month), (unrolled.year, unrolled.month)
                )
            if amount is not None and result.discount_amount is not None:
                paid = float(result.amount_due_with_discount)
                saved = float(result.discount_amount)
                self.assertAlmostEqual(paid + saved, float(amount), places=2)
        # The seeded sweep must actually exercise the engine, not skip all.
        self.assertGreater(checked, CASES // 2)

    def test_format_round_trip_property(self):
        for sample in TERM_SAMPLES:
            with self.subTest(sample=sample):
                terms = parse_terms(sample)
                self.assertEqual(
                    parse_terms(format_terms(terms)).to_dict()["kind"],
                    terms.kind,
                )


if __name__ == "__main__":
    unittest.main()
