"""Money parsing: plain decimals only, two places, no floats."""

import unittest
from decimal import Decimal

from spending.money import format_money, parse_money, quantize


class MoneyTests(unittest.TestCase):
    def test_plain_decimal_string(self):
        self.assertEqual(parse_money("12.50"), Decimal("12.50"))
        self.assertEqual(parse_money(" 7 "), Decimal("7.00"))
        self.assertEqual(parse_money("0.005"), Decimal("0.01"), "half a piastre rounds up")

    def test_int_and_decimal_are_accepted(self):
        self.assertEqual(parse_money(7), Decimal("7.00"))
        self.assertEqual(parse_money(Decimal("3.456")), Decimal("3.46"))

    def test_floats_and_bools_are_refused(self):
        for bad in (1.5, 0.1, True, False):
            with self.assertRaises(TypeError):
                parse_money(bad)

    def test_separators_and_exponents_are_refused(self):
        for bad in ("1,5", "1e3", "1 000", "", "abc", "12.", ".5", "٣٤"):
            with self.assertRaises(ValueError):
                parse_money(bad)

    def test_surrounding_whitespace_is_trimmed(self):
        # A value read from a file may arrive with a newline; trim it, then
        # insist on a plain decimal.
        self.assertEqual(parse_money("12\n"), Decimal("12.00"))
        with self.assertRaises(ValueError):
            parse_money("1 2")

    def test_quantize_rounds_half_up(self):
        self.assertEqual(quantize(Decimal("2.345")), Decimal("2.35"))
        self.assertEqual(quantize(Decimal("2.344")), Decimal("2.34"))

    def test_format_is_two_places(self):
        self.assertEqual(format_money(Decimal("7")), "7.00")
        self.assertEqual(format_money(Decimal("7.005")), "7.01")


if __name__ == "__main__":
    unittest.main()
