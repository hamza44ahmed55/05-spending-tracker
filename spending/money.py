"""Money helpers built on Decimal.

Floats are never accepted: 0.1 + 0.2 is not 0.3 in binary floating point,
and a ledger must add up exactly. Amounts are written as plain decimal
strings such as "12.50" and kept at two decimal places.
"""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

ZERO = Decimal("0.00")
CENT = Decimal("0.01")

# Plain decimal: optional sign, digits, optional fraction. No exponent,
# no thousands separator, no comma as decimal point.
_PLAIN_DECIMAL = re.compile(r"^[+-]?[0-9]+(\.[0-9]+)?$")


def quantize(value: Decimal) -> Decimal:
    """Round a Decimal to two places, halves rounded away from zero."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def parse_money(value: "str | int | Decimal") -> Decimal:
    """Turn a plain decimal string (or int/Decimal) into a 2dp Decimal.

    Raises TypeError for floats, bools and other types, and ValueError for
    strings that are not plain decimals ("1,5", "1e3", "", "abc").
    """
    # bool is a subclass of int, so it must be checked first.
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError(f"amount must be a decimal string, not {type(value).__name__}")
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError(f"amount must be a finite number, got {value}")
        return quantize(value)
    if isinstance(value, int):
        return quantize(Decimal(value))
    if not isinstance(value, str):
        raise TypeError(f"amount must be a decimal string, not {type(value).__name__}")

    text = value.strip()
    # fullmatch, because "$" alone would also accept a trailing newline.
    if not _PLAIN_DECIMAL.fullmatch(text):
        raise ValueError(
            f"amount {value!r} is not a plain decimal number (use digits and '.', e.g. 12.50)"
        )
    try:
        number = Decimal(text)
    except InvalidOperation:
        # '\d' in a str pattern also matches Arabic-Indic digits, which
        # Decimal refuses; turn that into the same error as any bad string.
        raise ValueError(f"amount {value!r} is not a plain decimal number") from None
    return quantize(number)


def format_money(value: Decimal) -> str:
    """Return the canonical 2dp string for an amount, e.g. "12.50"."""
    return str(quantize(value))
