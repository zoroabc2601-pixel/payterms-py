import unittest

from payterms import (
    CalendarRangeError,
    PaytermsError,
    get_calendar,
    holiday_on,
    holidays_for_year,
    is_business_day,
    list_calendars,
)
from payterms.money import discount_cents, format_cents, parse_amount_to_cents


class TestCalendars(unittest.TestCase):
    def test_list_calendars(self):
        summaries = list_calendars()
        self.assertEqual([s.id for s in summaries], ["TARGET2", "UK", "US"])
        for summary in summaries:
            self.assertEqual(summary.covered_from, "2024-01-01")
            self.assertEqual(summary.covered_to, "2028-12-31")
            self.assertTrue(summary.source.url.startswith("https://"))

    def test_tables_sorted_unique_sourced(self):
        for calendar_id in ("TARGET2", "UK", "US"):
            definition = get_calendar(calendar_id)
            seen = set()
            for year in range(2024, 2029):
                entries = holidays_for_year(calendar_id, year)
                dates = [e.date for e in entries]
                self.assertEqual(dates, sorted(dates))
                for entry in entries:
                    self.assertTrue(entry.date.startswith(f"{year}-"))
                    self.assertNotIn(entry.date, seen)
                    seen.add(entry.date)
                    self.assertTrue(entry.name)

    def test_holiday_on(self):
        entry = holiday_on("2026-12-28", "UK")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.name, "Boxing Day")
        self.assertIn("Substitute", entry.note)
        self.assertIsNone(holiday_on("2026-12-24", "UK"))

    def test_us_friday_before_saturday_holiday_is_business(self):
        # Federal Reserve Banks are open Fri 2027-06-18 (Juneteenth Sat).
        self.assertTrue(is_business_day("2027-06-18", "US"))
        self.assertFalse(is_business_day("2027-07-05", "US"))

    def test_weekend_without_calendar(self):
        self.assertFalse(is_business_day("2026-03-14"))  # Saturday
        self.assertTrue(is_business_day("2026-03-16"))  # Monday

    def test_out_of_range_raises(self):
        with self.assertRaises(CalendarRangeError):
            holidays_for_year("TARGET2", 2029)
        with self.assertRaises(PaytermsError) as caught:
            is_business_day("2029-01-02", "UK")
        self.assertEqual(caught.exception.code, "calendar/out-of-range")

    def test_weekend_out_of_range_does_not_raise(self):
        # 2029-01-06 is a Saturday: weekend classification needs no table.
        self.assertFalse(is_business_day("2029-01-06", "UK"))


class TestMoney(unittest.TestCase):
    def test_parse_amount(self):
        self.assertEqual(parse_amount_to_cents("10000.00"), 1_000_000)
        self.assertEqual(parse_amount_to_cents("0.01"), 1)
        self.assertEqual(parse_amount_to_cents(250.5), 25050)
        self.assertEqual(parse_amount_to_cents(7), 700)

    def test_reject_bad_amounts(self):
        for bad in ("10.005", "£100", "1,000.00", "-5", ""):
            with self.subTest(bad=bad):
                with self.assertRaises(PaytermsError) as caught:
                    parse_amount_to_cents(bad)
                self.assertEqual(
                    caught.exception.code, "validation/invalid-amount"
                )

    def test_format_cents(self):
        self.assertEqual(format_cents(980000), "9800.00")
        self.assertEqual(format_cents(5), "0.05")
        self.assertEqual(format_cents(0), "0.00")

    def test_discount_half_up(self):
        # 2.5% of 1.00 = 0.025 -> 0.03 half-up (not banker's 0.02).
        self.assertEqual(discount_cents(100, "2.5"), 3)
        self.assertEqual(discount_cents(1_000_000, "2"), 20_000)
        # 0.1-style float trap: 1.005% of 10000.00 = 100.50 exactly.
        self.assertEqual(discount_cents(1_000_000, "1.005"), 10_050)


if __name__ == "__main__":
    unittest.main()
