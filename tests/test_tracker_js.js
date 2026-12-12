/* The browser engine must agree with the Python one.
   Run with:  node tests/test_tracker_js.js */
'use strict';

const assert = require('assert');
const path = require('path');

const tracker = require(path.join(__dirname, '..', 'docs', 'tracker.js'));
const expected = require(path.join(__dirname, 'expected-report.json'));

let checks = 0;
function is(actual, want, message) {
  assert.deepStrictEqual(actual, want, message);
  checks += 1;
}

const ledger = expected.ledger;

is(tracker.months(ledger), expected.months, 'months, newest first');

for (const want of expected.reports) {
  const label = want.month + (want.budget ? ' with budget' : ' without budget') + ': ';
  const budget = want.budget === null ? null : tracker.parseCents(want.budget);
  const report = tracker.monthReport(ledger, want.month, budget);

  is(tracker.centsToText(report.total), want.total, label + 'total');
  is(report.remaining === null ? null : tracker.centsToText(report.remaining), want.remaining,
     label + 'remaining');
  is(report.overspent, want.overspent, label + 'overspent');
  is(tracker.centsToText(report.average), want.average_per_day, label + 'average');
  is(report.byCategory.map((row) => [row.category, tracker.centsToText(row.cents),
                                     Number(row.share.toFixed(1)), row.count]),
     want.by_category.map((row) => [row.category, row.total, row.share, row.count]),
     label + 'categories');
  is([...report.byDay.entries()].map(([day, cents]) => [day, tracker.centsToText(cents)]),
     Object.entries(want.by_day), label + 'by day');
}

// The file format is one line per expense, and a damaged last line is reported.
const text = tracker.encodeLedger(ledger);
is(text.split('\n').filter(Boolean).length, ledger.length, 'one line per expense');
const roundTrip = tracker.decodeLedger(text);
is(roundTrip.expenses, ledger, 'a round trip through the file keeps every expense');
is(roundTrip.torn, null, 'a clean file has no torn line');

const damaged = tracker.decodeLedger(text + '{"date":"2026-12-30","categ');
is(damaged.expenses.length, ledger.length, 'the good lines are still read');
is(damaged.torn !== null, true, 'the unfinished last line is reported');
is(damaged.torn.lineNo, ledger.length + 1, 'the torn line number is right');

let refused = null;
try {
  tracker.decodeLedger('not json\n{"date":"2026-12-01","category":"بيت","amount":"1.00"}\n');
} catch (error) {
  refused = error.message;
}
is(/1/.test(refused || ''), true, 'a bad line in the middle is an error naming its number');

// A damaged last line is reported, not thrown, even when it ends in a newline.
const lastBad = tracker.decodeLedger(
  '{"date":"2026-12-01","category":"بيت","amount":"1.00"}\nnot json\n');
is(lastBad.expenses.length, 1, 'the good line before a damaged last line survives');
is(lastBad.torn !== null, true, 'a damaged last line is reported as torn');

// A good record with no newline after it was cut off, so it is torn too.
const unterminated = tracker.decodeLedger('{"date":"2026-12-01","category":"بيت","amount":"1.00"}');
is(unterminated.expenses.length, 0, 'an unterminated record is not trusted');
is(unterminated.torn !== null, true, 'an unterminated record is reported');

// Amounts: plain decimals only, rounded to the piastre.
is(tracker.centsToText(tracker.parseCents('12.505')), '12.51', 'half a piastre rounds up');
is(tracker.centsToText(tracker.parseCents('7')), '7.00', 'a whole number is two places');
let badAmount = null;
try { tracker.parseCents('1,5'); } catch (error) { badAmount = error.message; }
is(/12\.50/.test(badAmount || ''), true, 'a comma is refused with an example');
is(tracker.normaliseCategory('FOOD'), 'أكل وشرب', 'english aliases map to the arabic name');
let badCategory = null;
try { tracker.normaliseCategory('قهوة'); } catch (error) { badCategory = error.message; }
is(/food/.test(badCategory || ''), true, 'an unknown category lists the allowed ones');
is(tracker.isValidDate('2026-02-30'), false, 'an impossible date is refused');
is(tracker.isValidDate('2024-02-29'), true, 'a leap day is a real date');

console.log('browser engine: ' + checks + ' checks passed');
