"""Plain-text output helpers: labels, money and a share bar."""

from decimal import ROUND_HALF_UP, Decimal

MAX_WIDTH = 80

LABELS = {
    "ar": {
        "date": "التاريخ", "category": "النوع", "amount": "المبلغ", "note": "ملاحظة",
        "month": "الشهر", "total": "الإجمالي", "share": "النسبة", "count": "عدد",
        "count_unit": "بند", "biggest": "أكبر بند", "budget": "الميزانية",
        "remaining": "الفاضل", "over": "زيادة عن الميزانية", "average": "متوسط اليوم اللي فيه مصاريف",
        "empty": "(مفيش مصاريف في الشهر ده)",
        "added": "تم التسجيل:",
        "no_months": "(مفيش أي مصاريف لسه)",
        "torn": "آخر سطر في الملف ناقص (غالباً البرنامج قفل في نص الحفظ). السطور الصحيحة اتقرت، شغّل check لتنضيفه.",
        "checked_clean": "الملف سليم، مفيش سطر ناقص.",
        "checked_moved": "اتنقل السطر الناقص إلى",
        "budget_saved": "تم حفظ الميزانية:",
        "budget_none": "مفيش ميزانية متسجلة للشهر ده.",
        "no_expenses": "مفيش مصاريف لسه.",
        "warn": "تنبيه:",
    },
    "en": {
        "date": "Date", "category": "Category", "amount": "Amount", "note": "Note",
        "month": "Month", "total": "Total", "share": "Share", "count": "Items",
        "count_unit": "items", "biggest": "Biggest", "budget": "Budget",
        "remaining": "Left", "over": "Over budget", "average": "Average on days you spent",
        "empty": "(no expenses in this month)",
        "added": "Recorded:",
        "no_months": "(no expenses yet)",
        "torn": "the last line of the ledger is unfinished (the program stopped mid-save). The good lines were read; run check to clean it.",
        "checked_clean": "The ledger is clean; no unfinished line.",
        "checked_moved": "Moved the unfinished line to",
        "budget_saved": "Budget saved:",
        "budget_none": "No budget recorded for this month.",
        "no_expenses": "No expenses yet.",
        "warn": "warning:",
    },
}


def label(lang: str, key: str) -> str:
    """One label in the chosen language."""
    return LABELS[lang][key]


def money(amount: Decimal | None, lang: str) -> str:
    """An amount with its currency, or a dash when there is nothing to show."""
    if amount is None:
        return "-"
    text = f"{amount:.2f}"
    return f"{text} ج.م" if lang == "ar" else f"EGP {text}"


def share_bar(share: Decimal, width: int = 10) -> str:
    """A small text bar for a share given in percent (0..100)."""
    filled = int((share / Decimal(100) * width).to_integral_value(rounding=ROUND_HALF_UP))
    filled = max(0, min(width, filled))
    return "\u2588" * filled + "\u2591" * (width - filled)


def _cut(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return text[: max(width - 1, 0)] + "\u2026"


def table(headers: list[str], rows: list[list[str]], max_width: int = MAX_WIDTH) -> str:
    """Fixed-width table that never runs past max_width characters."""
    cols = len(headers)
    widths = [len(str(h)) for h in headers]
    for row in rows:
        for index in range(cols):
            widths[index] = max(widths[index], len(str(row[index])))
    while sum(widths) + 2 * (cols - 1) > max_width:
        widest = widths.index(max(widths))
        if widths[widest] <= 4:
            break
        widths[widest] -= 1

    def fmt(row: list[str]) -> str:
        return "  ".join(_cut(str(row[i]), widths[i]).ljust(widths[i]) for i in range(cols)).rstrip()

    lines = [fmt(headers), "  ".join("-" * w for w in widths)]
    lines.extend(fmt(row) for row in rows)
    return "\n".join(lines)
