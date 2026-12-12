/* Page wiring: the form, the month report and the ledger file.
   All the arithmetic lives in tracker.js. The ledger is kept in localStorage
   so the page works on a phone with no server, and can be exported as the
   same one-line-per-expense file the command line reads. */
'use strict';

const TEXT = {
  ar: {
    title: 'مصاريف الشهر',
    subtitle: 'سجّل اللي بتصرفه، وشوف الشهر راح فين وهو لسه ماشي، مش بعد ما الفلوس تخلص.',
    add: 'سجّل مصروف',
    amount: 'المبلغ', date: 'التاريخ', category: 'النوع', note: 'ملاحظة (اختياري)',
    save: 'سجّل',
    month: 'الشهر', total: 'الإجمالي', budget: 'ميزانية الشهر',
    left: 'الفاضل', over: 'زيادة عن الميزانية',
    cats: 'الشهر راح فين', entries: 'المصروفات',
    file: 'الملف', export: 'نزّل الملف', importText: 'افتح ملف', example: 'مثال',
    foot: 'الصفحة بتحفظ في المتصفح. الملف اللي بتنزّله سطر لكل مصروف، وسطر واحد ناقص بيتبلّغ عنه مش بيضيع، سواء جاله من سطر أو من ملف.',
    empty: 'مفيش مصاريف في الشهر ده.',
    noMonths: 'لسه مفيش مصاريف.',
    torn: 'آخر سطر في الملف ناقص، غالباً الحفظ اتقطع. السطور اللي قبله اتقرت.',
    replaceConfirm: 'الملف ده هيحل محل المصاريف اللي على الصفحة. تكمل؟',
    previewConfirm: 'ده مثال. لو عدّلت فيه، هيبقى ده الدفتر المحفوظ بدل دفترك. تكمل؟',
    storageFull: 'المتصفح رافض يحفظ. نزّل الملف قبل ما تقفل الصفحة.',
    readFailed: 'مقدرتش أقرا الملف ده.',
    deleteLabel: 'امسح',
    saved: 'اتسجل',
    badAmount: 'المبلغ لازم يكون أرقام ونقطة، زي 12.50',
    badDate: 'اختار تاريخ صحيح',
    items: (n) => (n === 1 ? 'بند' : n === 2 ? 'بندين' : n + ' بنود'),
    budgetHint: 'مثال 2000',
    avg: 'متوسط اليوم اللي فيه مصاريف',
    lang: 'EN',
  },
  en: {
    title: 'This month’s spending',
    subtitle: 'Record what you spend and see where the month is going while it is still going, not after the money is gone.',
    add: 'Add an expense',
    amount: 'Amount', date: 'Date', category: 'Category', note: 'Note (optional)',
    save: 'Record',
    month: 'Month', total: 'Total', budget: 'Monthly budget',
    left: 'Left', over: 'Over budget',
    cats: 'Where the month went', entries: 'Expenses',
    file: 'The file', export: 'Download the file', importText: 'Open a file', example: 'Example',
    foot: 'The page keeps the ledger in this browser. The file you download is one line per expense, and a single unfinished line is reported rather than lost, whether it came from the browser or from a file.',
    empty: 'No expenses in this month.',
    noMonths: 'No expenses yet.',
    torn: 'The last line of this file is unfinished, probably a save that was cut off. The lines before it were read.',
    replaceConfirm: 'Opening this file replaces the expenses on the page. Continue?',
    previewConfirm: 'This is an example. If you edit it, it becomes your saved ledger instead of yours. Continue?',
    storageFull: 'The browser refused to save. Download the file before you close the page.',
    readFailed: 'That file could not be read.',
    deleteLabel: 'Delete',
    saved: 'Recorded',
    badAmount: 'The amount has to be digits and a dot, like 12.50',
    badDate: 'Pick a real date',
    items: (n) => (n === 1 ? 'item' : 'items'),
    budgetHint: 'e.g. 2000',
    avg: 'Average on days you spent',
    lang: 'ع',
  },
};

const CATEGORY_EN = {
  'أكل وشرب': 'food', 'مواصلات': 'transport', 'فواتير': 'bills',
  'بيت': 'home', 'صحة': 'health', 'تعليم': 'education', 'أخرى': 'other',
};

const STORAGE_KEY = 'spending-ledger-v1';
const BUDGET_KEY = 'spending-budgets-v1';

const state = {
  lang: 'ar',
  preview: false,
  expenses: [],
  budgets: {},
  month: null,
  torn: null,
};

const $ = (id) => document.getElementById(id);
const T = () => TEXT[state.lang];
const categoryLabel = (name) => (state.lang === 'en' ? name + ' (' + (CATEGORY_EN[name] || name) + ')' : name);
const money = (cents) => {
  if (cents === null || cents === undefined) return '-';
  const number = '\u2066' + tracker.centsToText(cents) + '\u2069';
  return state.lang === 'ar' ? number + ' ج.م' : 'EGP ' + tracker.centsToText(cents);
};

function today() {
  const now = new Date();
  const pad = (value) => String(value).padStart(2, '0');
  return now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate());
}

function saveState() {
  if (state.preview) return;  // the example is a preview, not their ledger
  // Keep an unfinished last line exactly as it was: saving must not quietly
  // delete the one thing that says a write was interrupted.
  const text = tracker.encodeLedger(state.expenses) + (state.torn ? state.torn.raw + '\n' : '');
  try {
    localStorage.setItem(STORAGE_KEY, text);
    localStorage.setItem(BUDGET_KEY, JSON.stringify(state.budgets));
  } catch (error) {
    $('add-note').textContent = T().storageFull;
  }
}

function leavePreview() {
  /* Editing the example asks once before it becomes the saved ledger. */
  if (!state.preview) return true;
  const ok = window.confirm(T().previewConfirm);
  if (ok) {
    state.preview = false;
    state.torn = null;
  }
  return ok;
}

function loadState() {
  let raw = '';
  try {
    raw = localStorage.getItem(STORAGE_KEY) || '';
  } catch (error) {
    raw = '';
  }
  try {
    const decoded = tracker.decodeLedger(raw);
    state.expenses = decoded.expenses;
    state.torn = decoded.torn;
  } catch (error) {
    state.expenses = [];
    state.torn = { lineNo: 0, raw: '', reason: error.message };
  }
  try {
    state.budgets = JSON.parse(localStorage.getItem(BUDGET_KEY) || '{}');
  } catch (error) {
    state.budgets = {};
  }
}

function budgetCentsFor(month) {
  const value = state.budgets[month];
  if (!value) return null;
  try {
    return tracker.parseCents(value);
  } catch (error) {
    return null;
  }
}

function applyLanguage() {
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === 'ar' ? 'rtl' : 'ltr';
  document.title = T().title;
  $('title').textContent = T().title;
  $('subtitle').textContent = T().subtitle;
  $('add-heading').textContent = T().add;
  $('l-amount').textContent = T().amount;
  $('l-date').textContent = T().date;
  $('l-category').textContent = T().category;
  $('l-note').textContent = T().note;
  $('add-btn').textContent = T().save;
  $('month-heading').textContent = T().month;
  $('l-total').textContent = T().total;
  $('l-budget').textContent = T().budget;
  $('cats-heading').textContent = T().cats;
  $('entries-heading').textContent = T().entries;
  $('file-heading').textContent = T().file;
  $('export-btn').textContent = T().export;
  $('import-text').textContent = T().importText;
  $('example-btn').textContent = T().example;
  $('foot').textContent = T().foot;
  $('lang-btn').textContent = T().lang;
  $('f-budget').placeholder = T().budgetHint;
  fillCategories();
  render();
}

function renderMonths() {
  const select = $('month-select');
  select.textContent = '';
  const found = tracker.months(state.expenses);
  if (state.month && !found.includes(state.month)) found.unshift(state.month);
  if (!found.length) found.push(today().slice(0, 7));
  if (!state.month) state.month = found[0];
  for (const month of found) {
    const option = document.createElement('option');
    option.value = month;
    option.textContent = month;
    option.selected = month === state.month;
    select.appendChild(option);
  }
}

function renderReport() {
  const budget = budgetCentsFor(state.month);
  const report = tracker.monthReport(state.expenses, state.month, budget);
  $('total').textContent = money(report.total);

  const left = $('left');
  if (report.remaining === null) {
    left.textContent = '';
    left.className = 'left';
  } else {
    left.textContent = T().left + ': ' + money(report.remaining);
    left.className = report.overspent ? 'left over' : 'left';
    if (report.overspent) {
      left.textContent = T().over + ': ' + money(-report.remaining);
    }
  }
  $('f-budget').value = state.budgets[state.month] || '';

  const host = $('cats');
  host.textContent = '';
  if (!report.byCategory.length) {
    const empty = document.createElement('p');
    empty.className = 'empty';
    empty.textContent = T().empty;
    host.appendChild(empty);
  }
  for (const row of report.byCategory) {
    const box = document.createElement('div');
    box.className = 'cat';
    const top = document.createElement('div');
    top.className = 'cat-top';
    const name = document.createElement('span');
    name.textContent = categoryLabel(row.category);
    const amount = document.createElement('span');
    amount.className = 'amount';
    amount.textContent = money(row.cents);
    top.append(name, amount);
    const bar = document.createElement('div');
    bar.className = 'bar';
    const fill = document.createElement('i');
    fill.style.width = Math.max(2, Math.round(row.share)) + '%';
    bar.appendChild(fill);
    const meta = document.createElement('div');
    meta.className = 'cat-meta';
    meta.textContent = row.share.toFixed(0) + '% · ' + row.count + ' ' + T().items(row.count);
    box.append(top, bar, meta);
    host.appendChild(box);
  }

  const entries = $('entries');
  entries.textContent = '';
  const picked = [...report.picked].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  if (!picked.length) {
    const empty = document.createElement('p');
    empty.className = 'empty';
    empty.textContent = T().empty;
    entries.appendChild(empty);
  }
  for (const expense of picked) {
    const row = document.createElement('div');
    row.className = 'entry';
    const who = document.createElement('div');
    who.className = 'who';
    const name = document.createElement('bdi');
    name.textContent = categoryLabel(expense.category);
    who.appendChild(name);
    const small = document.createElement('small');
    small.textContent = expense.date + (expense.note ? ' · ' + expense.note : '');
    who.appendChild(small);
    const amount = document.createElement('span');
    amount.className = 'amount';
    amount.textContent = money(tracker.parseCents(expense.amount));
    const del = document.createElement('button');
    del.className = 'del';
    del.type = 'button';
    del.textContent = '×';
    del.setAttribute('aria-label', T().deleteLabel + ' ' + categoryLabel(expense.category));
    del.addEventListener('click', () => {
      if (!leavePreview()) return;
      const index = state.expenses.indexOf(expense);
      if (index >= 0) {
        state.expenses.splice(index, 1);
        saveState();
        render();
      }
    });
    row.append(who, amount, del);
    entries.appendChild(row);
  }

  $('torn').textContent = state.torn ? T().torn : '';
}

function render() {
  renderMonths();
  renderReport();
}

function fillCategories() {
  const select = $('f-category');
  const chosen = select.value;
  select.textContent = '';
  for (const name of tracker.CATEGORIES) {
    const option = document.createElement('option');
    option.value = name;
    option.textContent = categoryLabel(name);
    select.appendChild(option);
  }
  if (chosen) select.value = chosen;
}

function addExpense() {
  const note = $('add-note');
  if (!leavePreview()) return;
  try {
    const expense = tracker.makeExpense($('f-date').value, $('f-category').value,
                                        $('f-amount').value, $('f-note').value);
    state.expenses.push(expense);
    state.month = tracker.monthOf(expense.date);
    saveState();
    note.textContent = '';
    $('f-amount').value = '';
    $('f-note').value = '';
    render();
  } catch (error) {
    note.textContent = error.message;
  }
}

function downloadLedger() {
  const text = tracker.encodeLedger(state.expenses);
  const blob = new Blob([text], { type: 'application/x-ndjson;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'ledger.jsonl';
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function importLedger(file) {
  const reader = new FileReader();
  reader.onload = () => {
    const note = $('add-note');
    // Opening a file replaces what is on the page, so ask first when there is
    // something to lose.
    if (state.expenses.length && !window.confirm(T().replaceConfirm)) return;
    try {
      const decoded = tracker.decodeLedger(String(reader.result));
      state.expenses = decoded.expenses;
      state.torn = decoded.torn;
      state.month = tracker.months(state.expenses)[0] || today().slice(0, 7);
      saveState();
      note.textContent = '';
      render();
    } catch (error) {
      note.textContent = error.message;
    }
  };
  reader.onerror = () => {
    $('add-note').textContent = T().readFailed;
  };
  reader.readAsText(file);
}

const EXAMPLE = [
  ['2026-12-01', 'أكل وشرب', '185.00', 'سوق الأسبوع'],
  ['2026-12-01', 'مواصلات', '45.00', 'تاكسي من السوق'],
  ['2026-12-02', 'فواتير', '310.00', 'كهرباء'],
  ['2026-12-03', 'أكل وشرب', '62.50', 'عيش وجبن'],
  ['2026-12-04', 'بيت', '120.00', 'صابون ومنظفات'],
  ['2026-12-05', 'أكل وشرب', '240.00', 'لحمة وفراخ'],
  ['2026-12-06', 'صحة', '95.00', 'دواء برد'],
  ['2026-12-07', 'مواصلات', '30.00', 'مشاوير'],
  ['2026-12-08', 'أكل وشرب', '78.00', 'خضار'],
  ['2026-12-09', 'تعليم', '150.00', 'كتب'],
  ['2026-12-10', 'فواتير', '180.00', 'نت'],
  ['2026-12-11', 'أكل وشرب', '96.50', 'فطار برة'],
  ['2026-12-12', 'مواصلات', '55.00', 'بنزين'],
];

function loadExample() {
  /* A preview: it never touches the saved ledger, so pressing the button on a
     phone cannot wipe the month someone has been recording. */
  state.preview = true;
  state.expenses = EXAMPLE.map((row) => tracker.makeExpense(row[0], row[1], row[2], row[3]));
  state.budgets = Object.assign({}, state.budgets, { '2026-12': '2000' });
  state.month = '2026-12';
  state.torn = null;
  render();
}

function init() {
  const wanted = new URLSearchParams(window.location.search).get('lang');
  if (wanted === 'en' || wanted === 'ar') state.lang = wanted;
  loadState();
  fillCategories();
  $('f-date').value = today();
  $('add-btn').addEventListener('click', addExpense);
  $('month-select').addEventListener('change', (event) => {
    state.month = event.target.value;
    render();
  });
  $('f-budget').addEventListener('change', (event) => {
    const raw = event.target.value.trim();
    if (!raw) {
      delete state.budgets[state.month];
    } else {
      try {
        tracker.parseCents(raw);
        state.budgets[state.month] = raw;
      } catch (error) {
        $('add-note').textContent = T().badAmount;
        event.target.value = state.budgets[state.month] || '';
        return;
      }
    }
    saveState();
    render();
  });
  $('export-btn').addEventListener('click', downloadLedger);
  $('import-input').addEventListener('change', (event) => {
    const file = event.target.files[0];
    if (file) importLedger(file);
    event.target.value = '';
  });
  $('example-btn').addEventListener('click', loadExample);
  // ?example=1 opens the page on the bundled example, for a link or a screenshot.
  if (new URLSearchParams(window.location.search).get('example') === '1') loadExample();
  $('lang-btn').addEventListener('click', () => {
    state.lang = state.lang === 'ar' ? 'en' : 'ar';
    applyLanguage();
  });
  applyLanguage();
}

document.addEventListener('DOMContentLoaded', init);
