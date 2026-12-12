"""The command line, including what it says when the ledger is damaged."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = os.path.join(ROOT, "spend.py")
EXAMPLE = os.path.join(ROOT, "data", "example-ledger.jsonl")


def run(*args: str):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, ENTRY, *args], capture_output=True, text=True,
                          encoding="utf-8", cwd=ROOT, env=env)
    return done.returncode, done.stdout, done.stderr


class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ledger = os.path.join(self.dir, "ledger.jsonl")
        self.budgets = os.path.join(self.dir, "budgets.json")
        shutil.copy(EXAMPLE, self.ledger)

    def tearDown(self):
        shutil.rmtree(self.dir)

    def assertFails(self, code, err):
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)
        self.assertEqual(len(err.strip().splitlines()), 1)

    def test_help_lists_the_commands_and_categories(self):
        code, out, err = run("--help")
        self.assertEqual(code, 0, err)
        self.assertIn("report", out)
        self.assertIn("food", out)

    def test_report_on_the_example(self):
        code, out, err = run("report", "--file", self.ledger)
        self.assertEqual(code, 0, err)
        self.assertIn("EGP 1647.00", out)
        self.assertIn("أكل وشرب", out)
        self.assertIn("40%", out)

    def test_report_in_arabic(self):
        code, out, err = run("report", "--file", self.ledger, "--lang", "ar")
        self.assertEqual(code, 0, err)
        self.assertIn("الإجمالي", out)
        self.assertIn("ج.م", out)

    def test_add_then_report_and_json(self):
        code, out, err = run("add", "--file", self.ledger, "--amount", "25.50",
                             "--category", "health", "--date", "2026-12-20", "--note", "دوا")
        self.assertEqual(code, 0, err)
        self.assertIn("25.50", out)
        code, out, err = run("report", "--file", self.ledger, "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["month"], "2026-12")
        self.assertTrue(any(row["category"] == "صحة" for row in data["by_category"]))

    def test_unknown_category_names_the_allowed_ones(self):
        code, _, err = run("add", "--file", self.ledger, "--amount", "5", "--category", "قهوة")
        self.assertFails(code, err)
        self.assertIn("food", err)

    def test_bad_amount_is_refused(self):
        code, _, err = run("add", "--file", self.ledger, "--amount", "1,5", "--category", "food")
        self.assertFails(code, err)
        self.assertIn("decimal", err)

    def test_impossible_date_is_refused(self):
        code, _, err = run("add", "--file", self.ledger, "--amount", "5", "--category", "food",
                           "--date", "2026-02-30")
        self.assertFails(code, err)

    def test_unknown_command(self):
        code, _, err = run("frobnicate")
        self.assertFails(code, err)
        self.assertIn("frobnicate", err)

    def test_a_torn_last_line_warns_but_the_report_still_works(self):
        with open(self.ledger, "ab") as handle:
            handle.write(b'{"date":"2026-12-30","category":"')
        code, out, err = run("report", "--file", self.ledger)
        self.assertEqual(code, 0, err)
        self.assertIn("unfinished", err, "the warning goes to stderr")
        self.assertIn("EGP 1647.00", out, "the good records are still reported")

    def test_check_quarantines_the_torn_line(self):
        with open(self.ledger, "ab") as handle:
            handle.write(b'{"date":"2026-12-30","category":"')
        code, out, err = run("check", "--file", self.ledger)
        self.assertEqual(code, 0, err)
        self.assertIn(".torn", out)
        self.assertTrue(os.path.exists(self.ledger + ".torn"))
        code, out, err = run("check", "--file", self.ledger)
        self.assertEqual(code, 0, err)
        self.assertIn("clean", out)

    def test_a_bad_line_in_the_middle_is_an_error_without_a_traceback(self):
        with open(self.ledger, "rb") as handle:
            lines = handle.read().split(b"\n")
        lines.insert(1, b"not json")
        with open(self.ledger, "wb") as handle:
            handle.write(b"\n".join(lines))
        code, _, err = run("report", "--file", self.ledger)
        self.assertFails(code, err)
        self.assertIn("line 2", err)

    def test_budget_is_saved_and_used(self):
        code, out, err = run("budget", "--file", self.ledger, "--budgets", self.budgets,
                             "--amount", "2000", "--month", "2026-12")
        self.assertEqual(code, 0, err)
        code, out, err = run("report", "--file", self.ledger, "--budgets", self.budgets)
        self.assertEqual(code, 0, err)
        self.assertIn("EGP 353.00", out, "2000 minus 1647")

    def test_overspent_budget_is_named(self):
        code, out, err = run("report", "--file", self.ledger, "--budget", "1000")
        self.assertEqual(code, 0, err)
        self.assertIn("Over budget", out)
        self.assertIn("EGP 647.00", out)

    def test_months_lists_what_is_there(self):
        code, out, err = run("months", "--file", self.ledger)
        self.assertEqual(code, 0, err)
        self.assertIn("2026-12", out)

    def test_missing_ledger_is_empty_not_an_error(self):
        code, out, err = run("months", "--file", os.path.join(self.dir, "nope.jsonl"))
        self.assertEqual(code, 0, err)
        self.assertIn("no expenses yet", out)

    def test_a_record_with_a_float_amount_is_refused(self):
        with open(self.ledger, "w", encoding="utf-8") as handle:
            handle.write('{"date":"2026-12-01","category":"بيت","amount":12.5}\n')
            handle.write('{"date":"2026-12-02","category":"بيت","amount":"1.00"}\n')
        code, _, err = run("report", "--file", self.ledger)
        self.assertFails(code, err)
        self.assertIn("line 1", err)


if __name__ == "__main__":
    unittest.main()
