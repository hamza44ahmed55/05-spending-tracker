"""Monthly budgets, stored beside the ledger as small JSON with atomic writes."""

import json
import os
from decimal import Decimal
from typing import Optional

from spending.money import format_money, parse_money
from spending.store import atomic_write_bytes


def load_budgets(path: str) -> dict[str, Decimal]:
    """Read {month: budget}. A missing file is simply no budgets yet."""
    if not os.path.exists(path):
        return {}
    with open(path, "rb") as handle:
        data = json.loads(handle.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected an object of month -> budget")
    budgets: dict[str, Decimal] = {}
    for month, value in data.items():
        if not isinstance(value, str):
            raise ValueError(f"{path}: budget for {month} must be a decimal string")
        budgets[month] = parse_money(value)
    return budgets


def save_budget(path: str, month: str, budget: Decimal) -> None:
    """Set one month's budget, keeping the other months as they are."""
    budgets = load_budgets(path)
    budgets[month] = parse_money(budget)
    payload = {key: format_money(budgets[key]) for key in sorted(budgets)}
    atomic_write_bytes(path, (json.dumps(payload, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def budget_for(path: str, month: str) -> Optional[Decimal]:
    """That month's budget, or None when none was set."""
    return load_budgets(path).get(month)
