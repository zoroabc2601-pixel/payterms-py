import unittest

from payterms import PaytermsParseError, parse_terms, try_parse_terms


class TestParseTerms(unittest.TestCase):
    def test_net_days(self):
        terms = parse_terms("Net 30")
        self.assertEqual(terms.kind, "net-days")
        self.assertEqual(terms.days, 30)
        self.assertEqual(terms.raw, "Net 30")
        self.assertEqual(terms.normalized, "net 30")

    def test_discount_eom(self):
        terms = parse_terms("2/10 net 30 EOM")
        self.assertEqual(terms.kind, "net-eom")
        self.assertEqual(terms.days, 30)
        self.assertIsNotNone(terms.discount)
        self.assertEqual(terms.discount.percent, 2.0)
        self.assertEqual(terms.discount.percent_text, "2")
        self.assertEqual(terms.discount.basis, "calendar-days")
        self.assertEqual(terms.discount.days, 10)

    def test_business_discount_basis_follows_base(self):
        terms = parse_terms("2/10 net 30 business days")
        self.assertEqual(terms.discount.basis, "business-days")

    def test_explicit_business_discount(self):
        terms = parse_terms("2/10 business days net 30")
        self.assertEqual(terms.kind, "net-days")
        self.assertEqual(terms.discount.basis, "business-days")

    def test_immediate_reasons(self):
        self.assertEqual(parse_terms("Due on receipt").reason, "due-on-receipt")
        self.assertEqual(parse_terms("C.O.D.").reason, "cod")
        self.assertEqual(parse_terms("CIA").reason, "cash-in-advance")
        self.assertEqual(parse_terms("Cash with order").reason, "cash-with-order")
        self.assertEqual(parse_terms("CBS").reason, "cash-before-shipment")

    def test_prox_spellings(self):
        for text in ("15 MFI", "15th prox", "prox 15", "15 of next month"):
            with self.subTest(text=text):
                terms = parse_terms(text)
                self.assertEqual(terms.kind, "prox")
                self.assertEqual(terms.day, 15)

    def test_labels_and_hyphens(self):
        self.assertEqual(parse_terms("Payment terms: Net-30").days, 30)
        self.assertEqual(parse_terms("end-of-month").kind, "eom")

    def test_empty_input(self):
        with self.assertRaises(PaytermsParseError) as caught:
            parse_terms("   ")
        self.assertEqual(caught.exception.code, "parse/empty-input")

    def test_not_a_string(self):
        with self.assertRaises(PaytermsParseError) as caught:
            parse_terms(30)  # type: ignore[arg-type]
        self.assertEqual(caught.exception.code, "parse/not-a-string")

    def test_unknown_token_named(self):
        with self.assertRaises(PaytermsParseError) as caught:
            parse_terms("net thirty")
        self.assertEqual(caught.exception.code, "parse/unknown-terms")
        self.assertEqual(caught.exception.token, "thirty")
        self.assertIn("Net 30", caught.exception.hint)

    def test_discount_exceeds_net(self):
        with self.assertRaises(PaytermsParseError) as caught:
            parse_terms("2/40 net 30")
        self.assertEqual(caught.exception.code, "parse/discount-exceeds-net")

    def test_percent_range(self):
        with self.assertRaises(PaytermsParseError) as caught:
            parse_terms("150/10 net 30")
        self.assertEqual(caught.exception.code, "parse/invalid-number")

    def test_try_parse_terms(self):
        ok, terms = try_parse_terms("Net 14")
        self.assertTrue(ok)
        self.assertEqual(terms.days, 14)
        ok, error = try_parse_terms("whenever")
        self.assertFalse(ok)
        self.assertEqual(error.code, "parse/unknown-terms")


if __name__ == "__main__":
    unittest.main()
