"""The ledger on disk, including what a crash in the middle of a save leaves behind."""

import os
import shutil
import tempfile
import unittest
from decimal import Decimal

from spending.model import Expense
from spending.store import LedgerError, append, load, quarantine, save_all


def expense(day: str, amount: str, category: str = "أكل وشرب", note: str | None = None) -> Expense:
    return Expense(f"2026-12-{day}", category, Decimal(amount), note)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "ledger.jsonl")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_a_missing_file_is_an_empty_ledger(self):
        result = load(self.path)
        self.assertEqual(result.expenses, [])
        self.assertIsNone(result.torn)

    def test_append_then_load_round_trip(self):
        append(self.path, expense("01", "12.50", note="فطار"))
        append(self.path, expense("02", "18.00", category="مواصلات"))
        result = load(self.path)
        self.assertIsNone(result.torn)
        self.assertEqual([e.amount for e in result.expenses], [Decimal("12.50"), Decimal("18.00")])
        self.assertEqual(result.expenses[0].note, "فطار")

    def test_one_record_per_line(self):
        append(self.path, expense("01", "12.50"))
        append(self.path, expense("02", "3.00"))
        with open(self.path, "rb") as handle:
            raw = handle.read()
        self.assertEqual(raw.count(b"\n"), 2, "each expense is its own line")
        self.assertTrue(raw.endswith(b"\n"), "the file ends on a line boundary")

    def test_a_torn_last_line_is_reported_and_the_good_records_survive(self):
        append(self.path, expense("01", "12.50"))
        append(self.path, expense("02", "18.00"))
        with open(self.path, "ab") as handle:  # what a crash mid-write leaves
            handle.write(b'{"date":"2026-12-03","category":"\xd8\xa8')

        result = load(self.path)

        self.assertEqual(len(result.expenses), 2, "the good records are still readable")
        self.assertIsNotNone(result.torn)
        self.assertEqual(result.torn.line_no, 3)
        self.assertIn("2026-12-03", result.torn.raw)

    def test_a_torn_first_line_is_also_a_torn_tail(self):
        with open(self.path, "wb") as handle:
            handle.write(b'{"date":"2026-12-0')
        result = load(self.path)
        self.assertEqual(result.expenses, [])
        self.assertEqual(result.torn.line_no, 1)

    def test_a_bad_line_in_the_middle_is_a_hard_error_naming_its_number(self):
        append(self.path, expense("01", "12.50"))
        # Written by hand: append() refuses to add anything after a bad line,
        # so a middle bad line can only come from something else editing the file.
        with open(self.path, "ab") as handle:
            handle.write(b'not json\n')
            handle.write(b'{"date":"2026-12-03","category":"\xd8\xa8\xd9\x8a\xd8\xaa","amount":"18.00","note":null}\n')

        with self.assertRaises(LedgerError) as caught:
            load(self.path)
        self.assertEqual(caught.exception.line_no, 2)

    def test_appending_onto_a_torn_line_is_refused(self):
        append(self.path, expense("01", "12.50"))
        with open(self.path, "ab") as handle:
            handle.write(b'{"date":"2026-12-0')
        with self.assertRaises(LedgerError):
            append(self.path, expense("02", "18.00"))

    def test_append_refuses_after_a_terminated_but_unusable_final_line(self):
        # Even with its newline in place: appending would turn a reported tail
        # into corruption in the middle of the file.
        append(self.path, expense("01", "12.50"))
        with open(self.path, "ab") as handle:
            handle.write(b'{"date":"2026-12-02"}\n')
        with self.assertRaises(LedgerError):
            append(self.path, expense("03", "18.00"))
        self.assertEqual(len(load(self.path).expenses), 1)

    def test_writers_lock_a_sibling_file_not_the_ledger(self):
        append(self.path, expense("01", "12.50"))
        self.assertTrue(os.path.exists(self.path + ".lock"))
        append(self.path, expense("02", "3.00"))
        self.assertEqual(len(load(self.path).expenses), 2, "two writes in a row still work")

    def test_quarantine_keeps_the_torn_text_and_leaves_a_clean_ledger(self):
        append(self.path, expense("01", "12.50"))
        with open(self.path, "ab") as handle:
            handle.write(b'{"date":"2026-12-0')

        torn = quarantine(self.path)

        self.assertIsNotNone(torn)
        with open(self.path + ".torn", "rb") as handle:
            self.assertIn(b'{"date":"2026-12-0', handle.read())
        result = load(self.path)
        self.assertIsNone(result.torn, "the ledger is clean afterwards")
        self.assertEqual(len(result.expenses), 1)
        append(self.path, expense("02", "18.00"))
        self.assertEqual(len(load(self.path).expenses), 2, "appending works again")

    def test_quarantine_on_a_clean_ledger_does_nothing(self):
        append(self.path, expense("01", "12.50"))
        self.assertIsNone(quarantine(self.path))
        self.assertFalse(os.path.exists(self.path + ".torn"))

    def test_save_all_replaces_the_whole_file_atomically(self):
        append(self.path, expense("01", "12.50"))
        save_all(self.path, [expense("05", "7.00"), expense("06", "9.00")])
        result = load(self.path)
        self.assertEqual([e.date for e in result.expenses], ["2026-12-05", "2026-12-06"])
        leftovers = [name for name in os.listdir(self.dir) if name.endswith(".tmp")]
        self.assertEqual(leftovers, [], "no temp file is left behind")
        self.assertIn("ledger.jsonl", os.listdir(self.dir))

    def test_save_all_can_empty_the_ledger(self):
        append(self.path, expense("01", "12.50"))
        save_all(self.path, [])
        self.assertEqual(load(self.path).expenses, [])

    @unittest.skipIf(os.name == "nt", "POSIX permissions only")
    def test_a_new_ledger_gets_a_normal_file_mode(self):
        append(self.path, expense("01", "12.50"))
        umask = os.umask(0)
        os.umask(umask)
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o666 & ~umask)

    def test_a_record_with_a_json_number_amount_is_refused(self):
        # In the middle of the file it is a hard error, not a torn tail.
        with open(self.path, "wb") as handle:
            handle.write(b'{"date":"2026-12-01","category":"\xd8\xa8\xd9\x8a\xd8\xaa","amount":12.5}\n')
            handle.write(b'{"date":"2026-12-02","category":"\xd8\xa8\xd9\x8a\xd8\xaa","amount":"18.00","note":null}\n')
        with self.assertRaises(LedgerError) as caught:
            load(self.path)
        self.assertEqual(caught.exception.line_no, 1)
        self.assertIn("string", str(caught.exception))

    def test_a_bad_final_line_is_a_torn_tail_not_a_crash(self):
        append(self.path, expense("01", "12.50"))
        with open(self.path, "ab") as handle:
            handle.write(b'{"date":"2026-12-02","category":"\xd8\xa8\xd9\x8a\xd8\xaa","amount":12.5}\n')
        result = load(self.path)
        self.assertIsNotNone(result.torn)
        self.assertEqual(result.torn.line_no, 2)
        self.assertEqual(len(result.expenses), 1)
        self.assertIsNotNone(result.torn)


if __name__ == "__main__":
    unittest.main()
