import unittest
from datetime import date

from payterms import (
    PaytermsError,
    due_date,
    explain_terms,
    format_terms,
    parse_terms,
    validate_terms_object,
)


class TestDueDate(unittest.TestCase):
    def test_readme_example(self):
        result = due_date(
            "2/10 net 30 EOM",
            "2026-03-12",
            calendar="TARGET2",
            roll="modified-following",
            amount="10000.00",
        )
        self.assertEqual(result.due_date, "2026-04-30")
        self.assertEqual(result.discount_deadline, "2026-03-23")
        self.assertEqual(result.unrolled_discount_deadline, "2026-03-22")
        self.assertEqual(result.discount_amount, "200.00")
        self.assertEqual(result.amount_due_with_discount, "9800.00")
        self.assertEqual(result.amount_due_net, "10000.00")
        self.assertEqual(result.days_of_credit, 49)

    def test_date_object_invoice(self):
        result = due_date("Net 30", date(2026, 3, 12))
        self.assertEqual(result.due_date, "2026-04-11")

    def test_terms_object_input(self):
        terms = parse_terms("15 MFI")
        result = due_date(terms, "2026-01-31")
        self.assertEqual(result.due_date, "2026-02-15")

    def test_prox_clamp_trace(self):
        result = due_date("31 MFI", "2026-01-15")
        self.assertEqual(result.due_date, "2026-02-28")
        self.assertTrue(any(e.rule == "clamp" for e in result.trace))

    def test_floor_rule(self):
        # Invoice on Sunday 2026-03-15, due on receipt, roll preceding:
        # rolling back would land before the invoice date, so the floor
        # keeps it at the invoice date.
        result = due_date("Due on receipt", "2026-03-15", roll="preceding")
        self.assertEqual(result.due_date, "2026-03-15")
        self.assertTrue(any(e.rule == "floor" for e in result.trace))

    def test_modified_following_month_crossing(self):
        # 2026-05-31 is a Sunday; following would cross into June, so
        # modified-following rolls back to Friday 2026-05-29.
        result = due_date("EOM", "2026-05-10", roll="modified-following")
        self.assertEqual(result.unrolled_due_date, "2026-05-31")
        self.assertEqual(result.due_date, "2026-05-29")

    def test_business_days_skip_trace(self):
        result = due_date("Net 1 business days", "2026-03-13", calendar="UK")
        # Friday 2026-03-13 + 1 business day = Monday 2026-03-16.
        self.assertEqual(result.due_date, "2026-03-16")
        skips = [e for e in result.trace if e.rule == "skip"]
        self.assertEqual(len(skips), 2)

    def test_discount_after_due_is_error(self):
        with self.assertRaises(PaytermsError) as caught:
            due_date("2/40 EOM", "2026-03-12")
        self.assertEqual(caught.exception.code, "validation/discount-after-due")

    def test_invalid_roll(self):
        with self.assertRaises(PaytermsError) as caught:
            due_date("Net 30", "2026-03-12", roll="sideways")
        self.assertEqual(caught.exception.code, "validation/invalid-option")

    def test_unknown_calendar(self):
        with self.assertRaises(PaytermsError) as caught:
            due_date("Net 30", "2026-03-12", calendar="MARS")
        self.assertEqual(caught.exception.code, "calendar/unknown")

    def test_extra_holidays(self):
        result = due_date(
            "Net 1 business days",
            "2026-03-12",
            extra_holidays=["2026-03-13"],
        )
        # Thu 2026-03-12 + 1 business day skips Fri (extra) and the
        # weekend, landing Monday 2026-03-16.
        self.assertEqual(result.due_date, "2026-03-16")

    def test_separate_rolls(self):
        result = due_date(
            "2/10 net 30",
            "2026-03-12",
            calendar="TARGET2",
            roll_due="none",
            roll_discount="following",
            amount="1000.00",
        )
        self.assertEqual(result.due_date, "2026-04-11")
        self.assertEqual(result.discount_deadline, "2026-03-23")

    def test_validate_terms_object_from_dict(self):
        terms = validate_terms_object(
            {
                "kind": "net-days",
                "days": 45,
                "discount": {
                    "percentText": "1.5",
                    "basis": "calendar-days",
                    "days": 10,
                },
            }
        )
        self.assertEqual(terms.days, 45)
        self.assertEqual(terms.raw, "1.5/10 net 45")

    def test_validate_terms_object_rejects_bad_kind(self):
        with self.assertRaises(PaytermsError) as caught:
            validate_terms_object({"kind": "whenever"})
        self.assertEqual(
            caught.exception.code, "validation/invalid-terms-object"
        )


class TestExplainFormat(unittest.TestCase):
    def test_explain(self):
        self.assertEqual(
            explain_terms(parse_terms("2/10 net 30 EOM")),
            "A 2% discount applies if payment is made within 10 calendar "
            "days of the invoice date; otherwise the full amount is due "
            "30 calendar days after the last day of the invoice month.",
        )

    def test_format_round_trip(self):
        samples = [
            "Net 30",
            "2/10 net 30",
            "2/10 net 30 EOM",
            "15 MFI",
            "EOM",
            "Net monthly account",
            "COD",
            "Due on receipt",
            "Net 10 business days",
            "2/10 business days net 30",
            "Cash in advance",
        ]
        for sample in samples:
            with self.subTest(sample=sample):
                terms = parse_terms(sample)
                again = parse_terms(format_terms(terms))
                self.assertEqual(again.kind, terms.kind)
                self.assertEqual(again.days, terms.days)
                self.assertEqual(again.day, terms.day)
                self.assertEqual(again.reason, terms.reason)
                if terms.discount is None:
                    self.assertIsNone(again.discount)
                else:
                    self.assertEqual(again.discount.days, terms.discount.days)
                    self.assertEqual(again.discount.basis, terms.discount.basis)
                    self.assertEqual(
                        again.discount.percent_text, terms.discount.percent_text
                    )


if __name__ == "__main__":
    unittest.main()
