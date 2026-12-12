"""The Expense record and its categories."""

import unittest
from decimal import Decimal

from spending.model import CATEGORIES, Expense, normalise_category, validate_date


class ExpenseTests(unittest.TestCase):
    def test_amount_is_stored_at_two_places(self):
        expense = Expense("2026-12-01", "أكل وشرب", Decimal("12.5"))
        self.assertEqual(expense.amount, Decimal("12.50"))
        self.assertEqual(expense.to_dict()["amount"], "12.50")

    def test_zero_and_negative_amounts_are_refused(self):
        for bad in ("0", "0.00", "-1", "-0.01"):
            with self.assertRaises(ValueError):
                Expense("2026-12-01", "أكل وشرب", Decimal(bad))

    def test_float_amount_is_refused(self):
        with self.assertRaises(TypeError):
            Expense("2026-12-01", "أكل وشرب", 12.5)

    def test_blank_category_is_refused(self):
        with self.assertRaises(ValueError):
            Expense("2026-12-01", "   ", Decimal("10"))

    def test_impossible_and_malformed_dates_are_refused(self):
        for bad in ("2026-02-30", "12/03/2026", "2026-13-01", "2026-1-5", "20261201"):
            with self.assertRaises(ValueError):
                validate_date(bad)

    def test_a_leap_day_is_a_real_date(self):
        self.assertEqual(validate_date("2024-02-29"), "2024-02-29")

    def test_note_is_trimmed_and_blank_becomes_none(self):
        self.assertEqual(Expense("2026-12-01", "بيت", Decimal("5"), "  صابون ").note, "صابون")
        self.assertIsNone(Expense("2026-12-01", "بيت", Decimal("5"), "   ").note)

    def test_round_trip_through_dict(self):
        expense = Expense("2026-12-03", "مواصلات", Decimal("18.75"), "تاكسي")
        self.assertEqual(Expense.from_dict(expense.to_dict()), expense)

    def test_from_dict_refuses_numbers_and_unknown_keys(self):
        with self.assertRaises(ValueError):
            Expense.from_dict({"date": "2026-12-03", "category": "بيت", "amount": 18.75})
        with self.assertRaises(ValueError):
            Expense.from_dict({"date": "2026-12-03", "category": "بيت",
                               "amount": "18.75", "colour": "red"})
        with self.assertRaises(ValueError):
            Expense.from_dict({"date": "2026-12-03", "amount": "18.75"})


class CategoryTests(unittest.TestCase):
    def test_english_aliases_map_to_arabic(self):
        self.assertEqual(normalise_category("food"), "أكل وشرب")
        self.assertEqual(normalise_category("TRANSPORT"), "مواصلات")

    def test_arabic_names_are_kept(self):
        for name in CATEGORIES:
            self.assertEqual(normalise_category(name), name)

    def test_unknown_category_lists_the_allowed_ones(self):
        with self.assertRaises(ValueError) as caught:
            normalise_category("قهوة")
        message = str(caught.exception)
        self.assertIn("food", message)
        self.assertIn("أكل وشرب", message)


if __name__ == "__main__":
    unittest.main()
