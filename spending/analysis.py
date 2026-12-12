"""Totals for one month: by category, by day, and against a budget."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Optional

from spending.money import ZERO, quantize
from spending.model import Expense


@dataclass(frozen=True)
class CategoryTotal:
    """What one category cost in the month."""

    category: str
    total: Decimal
    share: Decimal  # 0..1 of the month's spending, at four places
    count: int


@dataclass(frozen=True)
class MonthReport:
    """Everything the report command prints for one month."""

    month: str
    total: Decimal
    by_category: list[CategoryTotal]
    by_day: dict[str, Decimal]
    budget: Optional[Decimal]
    remaining: Optional[Decimal]  # budget - total, may be negative
    overspent: bool

    @property
    def biggest(self) -> Optional[CategoryTotal]:
        """The category that took the largest part of the month."""
        return self.by_category[0] if self.by_category else None

    @property
    def average_per_day(self) -> Decimal:
        """Average per day on which something was spent, at two places."""
        if not self.by_day:
            return ZERO
        days = len(self.by_day)
        return quantize(self.total / Decimal(days))


def month_of(date: str) -> str:
    """The YYYY-MM part of an ISO date."""
    return date[:7]


def months(expenses: Iterable[Expense]) -> list[str]:
    """Every month with at least one expense, newest first."""
    return sorted({month_of(expense.date) for expense in expenses}, reverse=True)


def in_month(expenses: Iterable[Expense], month: str) -> list[Expense]:
    """Only the expenses dated in that YYYY-MM."""
    return [expense for expense in expenses if month_of(expense.date) == month]


def category_totals(expenses: Iterable[Expense]) -> list[CategoryTotal]:
    """Totals per category, largest first, then by name for a stable order."""
    expenses = list(expenses)
    totals: dict[str, Decimal] = {}
    counts: dict[str, int] = {}
    for expense in expenses:
        totals[expense.category] = totals.get(expense.category, ZERO) + expense.amount
        counts[expense.category] = counts.get(expense.category, 0) + 1
    overall = sum(totals.values(), ZERO)
    rows = [
        CategoryTotal(
            category=category,
            total=quantize(total),
            share=quantize(total / overall * Decimal(100)) if overall else ZERO,
            count=counts[category],
        )
        for category, total in totals.items()
    ]
    return sorted(rows, key=lambda row: (-row.total, row.category))


def month_report(
    expenses: Iterable[Expense], month: str, budget: Optional[Decimal] = None
) -> MonthReport:
    """Build the report for one month, with the budget comparison if given."""
    picked = in_month(expenses, month)
    by_day: dict[str, Decimal] = {}
    for expense in picked:
        by_day[expense.date] = by_day.get(expense.date, ZERO) + expense.amount
    by_day = {day: quantize(total) for day, total in sorted(by_day.items())}
    total = quantize(sum((expense.amount for expense in picked), ZERO))
    remaining = None if budget is None else quantize(budget - total)
    return MonthReport(
        month=month,
        total=total,
        by_category=category_totals(picked),
        by_day=by_day,
        budget=budget,
        remaining=remaining,
        overspent=remaining is not None and remaining < ZERO,
    )
