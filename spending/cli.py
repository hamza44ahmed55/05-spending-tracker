"""Command line for the spending tracker."""

import argparse
import datetime
import json
import os
import sys
from decimal import Decimal

from spending import analysis, budgets, store
from spending.formatting import label, money, share_bar, table
from spending.model import Expense, allowed_categories_text, normalise_category
from spending.money import parse_money

COMMANDS = ("add", "list", "report", "months", "budget", "check")
DEFAULT_FILE = os.path.join("data", "ledger.jsonl")
DEFAULT_BUDGETS = os.path.join("data", "budgets.json")


class CliError(Exception):
    """A problem the user can fix, printed without a traceback."""


class Parser(argparse.ArgumentParser):
    """argparse that raises CliError instead of exiting with a usage dump."""

    def error(self, message: str) -> None:  # type: ignore[override]
        raise CliError(message)


def build_parser() -> Parser:
    """The full command line surface."""
    parser = Parser(prog="spend.py")
    sub = parser.add_subparsers(dest="command", parser_class=Parser)

    def common(sp: Parser) -> None:
        sp.add_argument("--file", default=DEFAULT_FILE)
        sp.add_argument("--budgets", default=DEFAULT_BUDGETS)
        sp.add_argument("--json", action="store_true")
        sp.add_argument("--lang", default="en", choices=["ar", "en"])

    add = sub.add_parser("add")
    common(add)
    add.add_argument("--amount", required=True)
    add.add_argument("--category", required=True)
    add.add_argument("--date", default=None)
    add.add_argument("--note", default=None)

    listing = sub.add_parser("list")
    common(listing)
    listing.add_argument("--month", default=None)
    listing.add_argument("--limit", type=int, default=None)

    report = sub.add_parser("report")
    common(report)
    report.add_argument("--month", default=None)
    report.add_argument("--budget", default=None)

    common(sub.add_parser("months"))

    budget = sub.add_parser("budget")
    common(budget)
    budget.add_argument("--month", default=None)
    budget.add_argument("--amount", default=None)

    common(sub.add_parser("check"))
    return parser


def load_ledger(path: str, lang: str) -> list[Expense]:
    """Load the ledger, warning on stderr about an unfinished last line."""
    try:
        result = store.load(path)
    except store.LedgerError as error:
        raise CliError(str(error))
    if result.torn is not None:
        print(f"{label(lang, 'warn')} line {result.torn.line_no}: {label(lang, 'torn')}",
              file=sys.stderr)
    return result.expenses


def today() -> str:
    """Today in the machine's timezone, as YYYY-MM-DD."""
    return datetime.date.today().isoformat()


def cmd_add(args: argparse.Namespace) -> None:
    date = args.date or today()
    expense = Expense(date=date, category=normalise_category(args.category),
                      amount=parse_money(args.amount), note=args.note)
    try:
        store.append(args.file, expense)
    except store.LedgerError as error:
        raise CliError(f"{error}. {label(args.lang, 'torn')}")
    if args.json:
        print(json.dumps(expense.to_dict(), ensure_ascii=False, indent=1))
        return
    print(label(args.lang, "added"))
    print(table([label(args.lang, "date"), label(args.lang, "category"),
                 label(args.lang, "amount"), label(args.lang, "note")],
                [[expense.date, expense.category, money(expense.amount, args.lang),
                  expense.note or ""]]))


def cmd_list(args: argparse.Namespace) -> None:
    expenses = load_ledger(args.file, args.lang)
    if args.month:
        expenses = analysis.in_month(expenses, check_month(args.month))
    expenses = sorted(expenses, key=lambda e: (e.date, e.category))
    if args.limit is not None:
        if args.limit < 0:
            raise CliError("--limit must be zero or more")
        expenses = expenses[-args.limit:] if args.limit else []
    if args.json:
        print(json.dumps([e.to_dict() for e in expenses], ensure_ascii=False, indent=1))
        return
    if not expenses:
        print(label(args.lang, "empty"))
        return
    rows = [[e.date, e.category, money(e.amount, args.lang), e.note or ""] for e in expenses]
    print(table([label(args.lang, "date"), label(args.lang, "category"),
                 label(args.lang, "amount"), label(args.lang, "note")], rows))
    total = sum((e.amount for e in expenses), Decimal("0.00"))
    print(f"{label(args.lang, 'total')}: {money(total, args.lang)}")


def check_month(wanted: str) -> str:
    """Accept only a real YYYY-MM."""
    parts = wanted.split("-")
    if (len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 2
            or not parts[0].isdigit() or not parts[1].isdigit()
            or not 1 <= int(parts[1]) <= 12):
        raise CliError(f"month {wanted!r} must be written YYYY-MM, with a month from 01 to 12")
    return wanted


def pick_month(expenses: list[Expense], wanted: str | None) -> str:
    """The month asked for, or the newest one with expenses."""
    if wanted:
        return check_month(wanted)
    found = analysis.months(expenses)
    if not found:
        raise CliError("no expenses yet, so there is no month to report")
    return found[0]


def cmd_report(args: argparse.Namespace) -> None:
    expenses = load_ledger(args.file, args.lang)
    month = pick_month(expenses, args.month)
    budget = parse_money(args.budget) if args.budget is not None else budgets.budget_for(args.budgets, month)
    report = analysis.month_report(expenses, month, budget)
    if args.json:
        payload = {
            "month": report.month,
            "total": str(report.total),
            "budget": None if report.budget is None else str(report.budget),
            "remaining": None if report.remaining is None else str(report.remaining),
            "overspent": report.overspent,
            "average_per_day": str(report.average_per_day),
            "by_category": [
                {"category": row.category, "total": str(row.total),
                 "share": str(row.share), "count": row.count}
                for row in report.by_category
            ],
            "by_day": {day: str(total) for day, total in report.by_day.items()},
        }
        print(json.dumps(payload, ensure_ascii=False, indent=1))
        return
    if not report.by_category:
        print(label(args.lang, "empty"))
        return
    rows = [[row.category, money(row.total, args.lang), share_bar(row.share),
             f"{row.share:.0f}%", str(row.count)] for row in report.by_category]
    print(table([label(args.lang, "category"), label(args.lang, "amount"),
                 label(args.lang, "share"), "%", label(args.lang, "count")], rows))
    print(f"{label(args.lang, 'month')} {report.month}: "
          f"{label(args.lang, 'total')} {money(report.total, args.lang)}")
    biggest = report.biggest
    if biggest is not None:
        print(f"{label(args.lang, 'biggest')}: {biggest.category} "
              f"({money(biggest.total, args.lang)}, {biggest.share:.0f}%)")
    print(f"{label(args.lang, 'average')}: {money(report.average_per_day, args.lang)}")
    if report.budget is not None:
        print(f"{label(args.lang, 'budget')}: {money(report.budget, args.lang)}")
        key = "over" if report.overspent else "remaining"
        print(f"{label(args.lang, key)}: {money(abs(report.remaining), args.lang)}")
    else:
        print(label(args.lang, "budget_none"))


def cmd_months(args: argparse.Namespace) -> None:
    expenses = load_ledger(args.file, args.lang)
    found = analysis.months(expenses)
    if args.json:
        print(json.dumps(found, ensure_ascii=False))
        return
    if not found:
        print(label(args.lang, "no_months"))
        return
    for month in found:
        total = sum((e.amount for e in analysis.in_month(expenses, month)), Decimal("0.00"))
        print(f"{month}  {money(total, args.lang)}")


def cmd_budget(args: argparse.Namespace) -> None:
    expenses = load_ledger(args.file, args.lang)
    month = pick_month(expenses, args.month)
    if args.amount is None:
        current = budgets.budget_for(args.budgets, month)
        if args.json:
            print(json.dumps({"month": month,
                              "budget": None if current is None else str(current)}))
            return
        if current is None:
            print(label(args.lang, "budget_none"))
        else:
            print(f"{month}: {money(current, args.lang)}")
        return
    amount = parse_money(args.amount)
    budgets.save_budget(args.budgets, month, amount)
    if args.json:
        print(json.dumps({"month": month, "budget": str(amount)}))
        return
    print(f"{label(args.lang, 'budget_saved')} {month} {money(amount, args.lang)}")


def cmd_check(args: argparse.Namespace) -> None:
    torn = store.quarantine(args.file)
    if args.json:
        print(json.dumps({"torn": None if torn is None else
                          {"line_no": torn.line_no, "raw": torn.raw, "reason": torn.reason}},
                         ensure_ascii=False, indent=1))
        return
    if torn is None:
        print(label(args.lang, "checked_clean"))
        return
    print(f"{label(args.lang, 'checked_moved')} {args.file}.torn "
          f"(line {torn.line_no})")


HANDLERS = {
    "add": cmd_add, "list": cmd_list, "report": cmd_report,
    "months": cmd_months, "budget": cmd_budget, "check": cmd_check,
}


def main(argv: list[str] | None = None) -> int:
    """Run one command and return the process exit code."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        if argv and argv[0] in ("-h", "--help", "help"):
            print("usage: spend.py <command> [--file ledger.jsonl] [--lang ar|en] [--json]")
            print("commands: " + ", ".join(COMMANDS))
            print(f"categories: {allowed_categories_text()}")
            return 0
        if not argv:
            raise CliError("no command given (use one of: " + ", ".join(COMMANDS) + ")")
        if argv[0] not in COMMANDS:
            raise CliError(f"unknown command: {argv[0]} (use one of: " + ", ".join(COMMANDS) + ")")
        args = build_parser().parse_args(argv)
        HANDLERS[args.command](args)
        return 0
    except CliError as error:
        message = str(error)
    except store.LedgerError as error:
        message = f"the ledger is damaged at {error}"
    except ValueError as error:
        message = str(error)
    except OSError as error:
        message = f"cannot read or write a file: {error.filename or error}"
    except Exception as error:  # never show a traceback to the person using it
        message = f"unexpected error: {error}"
    print(f"error: {' '.join(message.split())}", file=sys.stderr)
    return 2
