"""Monthly totals: order, shares, days and the budget comparison."""

import unittest
from decimal import Decimal

from spending.analysis import category_totals, in_month, month_of, month_report, months
from spending.model import Expense


def expense(day: str, amount: str, category: str) -> Expense:
    return Expense(f"2026-12-{day}", category, Decimal(amount))


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.expenses = [
            expense("01", "100.00", "أكل وشرب"),
            expense("01", "50.00", "مواصلات"),
            expense("02", "50.00", "أكل وشرب"),
            Expense("2026-11-30", "بيت", Decimal("999.00")),
        ]

    def test_month_of_takes_the_first_seven_characters(self):
        self.assertEqual(month_of("2026-12-01"), "2026-12")

    def test_months_are_newest_first(self):
        self.assertEqual(months(self.expenses), ["2026-12", "2026-11"])

    def test_in_month_keeps_only_that_month(self):
        self.assertEqual(len(in_month(self.expenses, "2026-12")), 3)
        self.assertEqual(len(in_month(self.expenses, "2026-11")), 1)
        self.assertEqual(in_month(self.expenses, "2026-10"), [])

    def test_category_totals_are_largest_first(self):
        rows = category_totals(in_month(self.expenses, "2026-12"))
        self.assertEqual([row.category for row in rows], ["أكل وشرب", "مواصلات"])
        self.assertEqual(rows[0].total, Decimal("150.00"))
        self.assertEqual(rows[0].count, 2)

    def test_shares_add_up_to_a_hundred(self):
        rows = category_totals(in_month(self.expenses, "2026-12"))
        self.assertAlmostEqual(float(sum(row.share for row in rows)), 100.0, places=2)

    def test_a_month_without_expenses_is_empty_not_an_error(self):
        report = month_report(self.expenses, "2026-10")
        self.assertEqual(report.total, Decimal("0.00"))
        self.assertEqual(report.by_category, [])
        self.assertIsNone(report.biggest)
        self.assertEqual(report.average_per_day, Decimal("0.00"))

    def test_report_total_and_biggest(self):
        report = month_report(self.expenses, "2026-12")
        self.assertEqual(report.total, Decimal("200.00"))
        self.assertEqual(report.biggest.category, "أكل وشرب")

    def test_average_is_per_day_that_had_spending(self):
        report = month_report(self.expenses, "2026-12")
        self.assertEqual(len(report.by_day), 2)
        self.assertEqual(report.average_per_day, Decimal("100.00"))

    def test_budget_leaves_money(self):
        report = month_report(self.expenses, "2026-12", Decimal("250.00"))
        self.assertEqual(report.remaining, Decimal("50.00"))
        self.assertFalse(report.overspent)

    def test_budget_can_be_overspent(self):
        report = month_report(self.expenses, "2026-12", Decimal("150.00"))
        self.assertEqual(report.remaining, Decimal("-50.00"))
        self.assertTrue(report.overspent)

    def test_no_budget_means_no_comparison(self):
        report = month_report(self.expenses, "2026-12")
        self.assertIsNone(report.budget)
        self.assertIsNone(report.remaining)
        self.assertFalse(report.overspent)

    def test_by_day_is_sorted_and_adds_up(self):
        report = month_report(self.expenses, "2026-12")
        self.assertEqual(list(report.by_day), ["2026-12-01", "2026-12-02"])
        self.assertEqual(sum(report.by_day.values(), Decimal("0.00")), report.total)


if __name__ == "__main__":
    unittest.main()
