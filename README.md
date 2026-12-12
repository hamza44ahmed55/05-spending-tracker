# مصاريف الشهر / Monthly spending tracker

Project 5 of 100. The idea: **files and saving**.

A household in Aswan starts the month with 2,000 EGP for everything that is not rent. By the 25th
there are 300 left and nobody can say which week took the money: the shopping felt normal, the
electricity bill came, someone was ill, there were three taxi rides that were each "only thirty
pounds". The month is a story told after the money is gone.

**One idea: the ledger is one expense per line, appended with a single write and fsync, so a crash
can only ever damage the last line, and the program reports that line instead of losing the file.**
It would be used for real by whoever keeps the household money, and by a small shop owner who
wants to see what the month actually cost rather than what it felt like.

The ledger in `data/example-ledger.jsonl` is made up: one December, thirteen expenses, six
categories. It is there to show the shape of the data, not to claim what anything costs.

## The rules it applies

| Question | Rule used here |
| --- | --- |
| Amounts | whole piastres, rounded half-up, never floating point; `1,5` and `1e3` are refused with an example of what to write |
| Dates | a real calendar date written `YYYY-MM-DD`; `2026-02-30` and `12/03/2026` are refused |
| Categories | seven fixed household categories; English aliases (`food`, `transport`) map to the Arabic names, anything else is refused and the list is printed |
| Saving | one line per expense, one `write`, then `fsync`, on a file opened for append, all under a lock file so two writers cannot interleave |
| A crash mid-save | leaves at most one unfinished last line; `load` returns the good records plus that line, and `append` refuses to write after it until `check` has moved it aside |
| A damaged line anywhere else | a hard error naming the line number, because that is not a crash, that is a broken file |
| Rewriting the file | `save_all` writes a temp file in the same directory, fsyncs it, then renames it over the ledger, so the old file is never half-written; the lock lives on `ledger.jsonl.lock`, not on the ledger, because the rename swaps the ledger's inode |

The last line is also treated as damaged when it has no newline after it, because that is exactly
what an interrupted write leaves behind. Nothing is thrown away silently: `check` moves the torn
bytes into `ledger.jsonl.torn` and only then rewrites the ledger.

## Command line

```bash
python3 spend.py add --amount 62.50 --category food --note "عيش وجبن"
python3 spend.py report --month 2026-12 --budget 2000
python3 spend.py report --lang ar
python3 spend.py list --month 2026-12 --limit 5
python3 spend.py months
python3 spend.py budget --month 2026-12 --amount 2000
python3 spend.py check
```

Every command takes `--file` (default `data/ledger.jsonl`), `--json`, and `--lang ar|en`. On the
bundled example the report reads 1,647.00 EGP for December across six categories, with food the
biggest at 662.00 (40%), an average of 137.25 on the twelve days that had spending, and 353.00
left of a 2,000.00 budget.

If the ledger ends in an unfinished line, every command that reads it still works and prints one
warning on stderr; `add` refuses until `check` has moved the line aside, and `check` is what does
that.

## The page

`docs/index.html` is the same tracker in one page: add an expense, pick a month, set a budget and
watch the category bars. It opens in Arabic, right to left, with an English toggle (and `?lang=en`
in the URL), keeps the ledger in the browser's own storage so it works on a phone with no server,
and exports or imports the same one-line-per-expense file the command line reads. Importing a file
whose last line is unfinished says so instead of quietly dropping it, and an import asks before it
replaces what is on the page. `?example=1` (or the Example button) shows the bundled example as a
preview that never touches the saved ledger; editing it asks once before it becomes the ledger.

Live: <https://hamza44ahmed55.github.io/05-spending-tracker/>

## Tests

```bash
python3 -m unittest discover -s tests -p 'test_*.py'   # 61 tests: money, model, store, analysis, command line
node tests/test_tracker_js.js                          # browser engine, 37 checks
python3 tests/generate_expected.py                     # rewrites tests/expected-report.json
```

The browser suite replays `tests/expected-report.json`, which the Python engine generates from the
example ledger (with and without a budget, an empty month, category shares, per-day totals), so the
page and the command line cannot drift apart without a test failing. The store tests write the
damaged files by hand: a torn last line, a bad line in the middle, a record with a JSON number for
the amount, and a `save_all` that must leave no temp file behind.

## Licence

MIT.
