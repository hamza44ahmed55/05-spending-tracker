/* The browser engine: the same rules as the Python package.
   Amounts are handled as whole piastres (BigInt) so nothing drifts, a ledger
   line is one JSON object, and a damaged last line is reported, never hidden. */
'use strict';

const CATEGORIES = ['أكل وشرب', 'مواصلات', 'فواتير', 'بيت', 'صحة', 'تعليم', 'أخرى'];
const CATEGORY_KEYS = {
  food: 'أكل وشرب', transport: 'مواصلات', bills: 'فواتير',
  home: 'بيت', health: 'صحة', education: 'تعليم', other: 'أخرى',
};

function parseCents(text) {
  const raw = String(text).trim();
  if (!/^[0-9]+(\.[0-9]+)?$/.test(raw)) {
    throw new Error('المبلغ لازم يكون أرقام ونقطة، زي 12.50');
  }
  const [whole, frac = ''] = raw.split('.');
  const padded = (frac + '00').slice(0, 2);
  const rest = frac.length > 2 ? frac.slice(2) : '';
  let cents = BigInt(whole) * 100n + BigInt(padded);
  // Round half up on the third decimal.
  if (rest.length && Number(rest[0]) >= 5) cents += 1n;
  return cents;
}

function centsToText(cents) {
  const negative = cents < 0n;
  const abs = negative ? -cents : cents;
  return (negative ? '-' : '') + (abs / 100n).toString() + '.' + (abs % 100n).toString().padStart(2, '0');
}

function normaliseCategory(text) {
  const cleaned = String(text).trim();
  if (!cleaned) throw new Error('اختار نوع');
  if (CATEGORIES.includes(cleaned)) return cleaned;
  const alias = cleaned.toLowerCase();
  // hasOwnProperty, so a name like "constructor" cannot match the prototype.
  if (Object.prototype.hasOwnProperty.call(CATEGORY_KEYS, alias)) return CATEGORY_KEYS[alias];
  throw new Error('نوع مش معروف: ' + text + '. المتاح: ' + Object.keys(CATEGORY_KEYS).join(', '));
}

function isValidDate(text) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return false;
  const [year, month, day] = text.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function makeExpense(date, category, amountText, note, options) {
  /* The form insists on a known category; a file may carry any non-blank name,
     which is what the Python record accepts too. */
  const strict = !options || options.strict !== false;
  if (!isValidDate(date)) throw new Error('التاريخ لازم يكون يوم حقيقي بصيغة 2026-12-01');
  const cents = parseCents(amountText);
  if (cents <= 0n) throw new Error('المبلغ لازم يكون أكبر من صفر');
  const name = String(category === undefined || category === null ? '' : category).trim();
  if (!name) throw new Error('النوع مطلوب');
  return {
    date,
    category: strict ? normaliseCategory(name) : name,
    amount: centsToText(cents),
    note: (note || '').trim() || null,
  };
}

function monthOf(date) {
  return date.slice(0, 7);
}

function months(expenses) {
  return [...new Set(expenses.map((e) => monthOf(e.date)))].sort().reverse();
}

function inMonth(expenses, month) {
  return expenses.filter((e) => monthOf(e.date) === month);
}

function categoryTotals(expenses) {
  const totals = new Map();
  const counts = new Map();
  for (const expense of expenses) {
    const cents = parseCents(expense.amount);
    totals.set(expense.category, (totals.get(expense.category) || 0n) + cents);
    counts.set(expense.category, (counts.get(expense.category) || 0) + 1);
  }
  let overall = 0n;
  for (const value of totals.values()) overall += value;
  const rows = [...totals.keys()].map((category) => {
    const cents = totals.get(category);
    // Percent to two places, half up, exactly like the Python quantise().
    let scaled = 0n;
    if (overall !== 0n) {
      const numerator = cents * 10000n;
      scaled = numerator / overall;
      if ((numerator % overall) * 2n >= overall) scaled += 1n;
    }
    const share = Number(scaled) / 100;
    return { category, cents, share, count: counts.get(category) };
  });
  rows.sort((a, b) => (a.cents === b.cents ? (a.category < b.category ? -1 : 1)
                                           : a.cents > b.cents ? -1 : 1));
  return rows;
}

function monthReport(expenses, month, budgetCents) {
  const picked = inMonth(expenses, month);
  let total = 0n;
  const byDay = new Map();
  for (const expense of picked) {
    const cents = parseCents(expense.amount);
    total += cents;
    byDay.set(expense.date, (byDay.get(expense.date) || 0n) + cents);
  }
  const rows = categoryTotals(picked);
  const budget = budgetCents === null || budgetCents === undefined ? null : budgetCents;
  return {
    month,
    picked,
    total,
    byCategory: rows,
    byDay,
    budget,
    remaining: budget === null ? null : budget - total,
    overspent: budget !== null && budget - total < 0n,
    average: byDay.size === 0 ? 0n : total / BigInt(byDay.size),
  };
}

/* One line per expense, exactly like the file the command line writes. */
function encodeLedger(expenses) {
  return expenses.map((e) => JSON.stringify(e)).join('\n') + (expenses.length ? '\n' : '');
}

function decodeLedger(text) {
  /* One line per expense. The last non-blank line may be damaged (a save that
     was cut off) and is reported; a damaged line anywhere else is an error
     naming its number. A record with no newline after it is damaged too,
     because that is what an interrupted write leaves. */
  const rawLines = text.split('\n');
  const entries = [];
  rawLines.forEach((line, index) => {
    if (line.trim()) {
      entries.push({ lineNo: index + 1, line, terminated: index < rawLines.length - 1 });
    }
  });

  const expenses = [];
  let torn = null;
  entries.forEach((entry, index) => {
    const isLast = index === entries.length - 1;
    try {
      const record = JSON.parse(entry.line);
      if (record === null || typeof record !== 'object' || Array.isArray(record)) {
        throw new Error('record must be a JSON object');
      }
      const extra = Object.keys(record).filter((key) => !['date', 'category', 'amount', 'note'].includes(key));
      if (extra.length) throw new Error('unexpected keys: ' + extra.join(', '));
      if (typeof record.amount !== 'string') throw new Error('amount must be a string');
      const expense = makeExpense(record.date, record.category, record.amount, record.note,
                                  { strict: false });
      if (!entry.terminated) {
        throw new Error('the line has no newline after it (the write was interrupted)');
      }
      expenses.push(expense);
    } catch (error) {
      if (!isLast) throw new Error('السطر ' + entry.lineNo + ': ' + error.message);
      torn = { lineNo: entry.lineNo, raw: entry.line, reason: error.message };
    }
  });
  return { expenses, torn };
}

const tracker = {
  CATEGORIES, CATEGORY_KEYS, parseCents, centsToText, normaliseCategory, isValidDate,
  makeExpense, monthOf, months, inMonth, categoryTotals, monthReport, encodeLedger, decodeLedger,
};

if (typeof module !== 'undefined' && module.exports) {
  module.exports = tracker;
}
