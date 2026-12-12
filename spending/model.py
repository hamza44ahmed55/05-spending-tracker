"""The Expense record and the category list."""

import datetime
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from spending.money import ZERO, format_money, parse_money

CATEGORIES: tuple[str, ...] = (
    "أكل وشرب",  # food & drink
    "مواصلات",  # transport
    "فواتير",  # bills
    "بيت",  # home
    "صحة",  # health
    "تعليم",  # education
    "أخرى",  # other
)

# Lowercased English alias -> Arabic category name.
CATEGORY_KEYS: dict[str, str] = {
    "food": "أكل وشرب",
    "transport": "مواصلات",
    "bills": "فواتير",
    "home": "بيت",
    "health": "صحة",
    "education": "تعليم",
    "other": "أخرى",
}

_DATE_SHAPE = re.compile(r"\d{4}-\d{2}-\d{2}")


def allowed_categories_text() -> str:
    """Return a human-readable list of the allowed categories and aliases."""
    return ", ".join(f"{key} ({name})" for key, name in CATEGORY_KEYS.items())


def normalise_category(text: str) -> str:
    """Map an English alias (any case) or an Arabic name to the Arabic name.

    Raises ValueError listing the allowed categories if nothing matches.
    """
    cleaned = text.strip()
    if cleaned in CATEGORIES:
        return cleaned
    alias = cleaned.lower()
    if alias in CATEGORY_KEYS:
        return CATEGORY_KEYS[alias]
    raise ValueError(f"unknown category {text!r}; allowed: {allowed_categories_text()}")


def validate_date(text: str) -> str:
    """Check that text is a real calendar date written exactly YYYY-MM-DD."""
    if not isinstance(text, str) or not _DATE_SHAPE.fullmatch(text):
        raise ValueError(f"date {text!r} must be written YYYY-MM-DD")
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"date {text!r} is not a real calendar date") from None
    return text


@dataclass(frozen=True)
class Expense:
    """One household expense. Validated on creation, immutable after."""

    date: str
    category: str
    amount: Decimal
    note: str | None = None

    def __post_init__(self) -> None:
        """Validate fields and store amount as a 2dp Decimal."""
        validate_date(self.date)

        if not isinstance(self.category, str) or not self.category.strip():
            raise ValueError("category must not be blank")
        object.__setattr__(self, "category", self.category.strip())

        amount = parse_money(self.amount)
        if amount <= ZERO:
            raise ValueError(f"amount must be greater than zero, got {amount}")
        object.__setattr__(self, "amount", amount)

        if self.note is not None:
            if not isinstance(self.note, str):
                raise TypeError("note must be text or None")
            note = self.note.strip()
            object.__setattr__(self, "note", note or None)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-ready dict; the amount is a string, never a float."""
        return {
            "date": self.date,
            "category": self.category,
            "amount": format_money(self.amount),
            "note": self.note,
        }

    @classmethod
    def from_dict(cls, data: Any) -> "Expense":
        """Build an Expense from a dict produced by to_dict().

        Raises ValueError for missing or unexpected keys, or a non-string
        amount (a JSON number would arrive as a float).
        """
        if not isinstance(data, dict):
            raise ValueError("record must be a JSON object")
        required = {"date", "category", "amount"}
        allowed = required | {"note"}
        missing = required - data.keys()
        extra = data.keys() - allowed
        if missing:
            raise ValueError(f"record is missing {sorted(missing)}")
        if extra:
            raise ValueError(f"record has unexpected keys {sorted(extra)}")
        if not isinstance(data["amount"], str):
            raise ValueError("amount must be stored as a string")
        return cls(
            date=data["date"],
            category=data["category"],
            amount=data["amount"],
            note=data.get("note"),
        )
