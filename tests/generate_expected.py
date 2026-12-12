"""Write tests/expected-report.json from the Python engine.

The browser engine is checked against these numbers so the page and the
command line cannot drift apart silently.

    python3 tests/generate_expected.py
"""

import json
import pathlib
import sys
from decimal import Decimal

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spending.analysis import month_report, months  # noqa: E402
from spending.store import load  # noqa: E402

LEDGER = ROOT / "data" / "example-ledger.jsonl"


def build(month: str, budget: Decimal | None) -> dict:
    """One month's report in the shape the browser test compares against."""
    expenses = load(str(LEDGER)).expenses
    report = month_report(expenses, month, budget)
    return {
        "month": month,
        "budget": None if budget is None else f"{budget:.2f}",
        "total": f"{report.total:.2f}",
        "remaining": None if report.remaining is None else f"{report.remaining:.2f}",
        "overspent": report.overspent,
        "average_per_day": f"{report.average_per_day:.2f}",
        "by_category": [
            {"category": row.category, "total": f"{row.total:.2f}",
             "share": round(float(row.share), 1), "count": row.count}
            for row in report.by_category
        ],
        "by_day": {day: f"{total:.2f}" for day, total in report.by_day.items()},
    }


def main() -> None:
    """Write the fixture."""
    expenses = load(str(LEDGER)).expenses
    payload = {
        "ledger": [expense.to_dict() for expense in expenses],
        "months": months(expenses),
        "reports": [build("2026-12", Decimal("2000.00")), build("2026-12", None),
                    build("2026-11", None)],
    }
    out = ROOT / "tests" / "expected-report.json"
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
