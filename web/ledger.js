import { ui } from './i18n-ui.js';
import { locale, lang, t, marketName, protocolName, chainName } from './i18n.js';
import { specialStrategy, fmt, esc } from './core.js';
// Local, event-sourced portfolio. All prices are entered in USD per unit.
// No token approvals, wallet connections or balance changes on a remote service.
const DAY = 86_400_000;
const ORDER = {
  deposit: ui.deposit,
  withdraw: ui.withdraw,
  transfer: ui.transfer,
  reward: ui.reward,
  fee: ui.fee,
  mark: ui.revalue,
  rate: ui.rate,
};
const HELP = {
  deposit: ui.depositHelp,
  withdraw: ui.withdrawHelp,
  transfer: ui.transferHelp,
  reward: ui.rewardHelp,
  fee: ui.feeHelp,
  mark: ui.markHelp,
  rate: ui.rateHelp,
};
const RANGES = { all: ui.allTime, 30: ui.month, 90: ui.quarter, 365: ui.year };
const numeric = (x, max = 1e12) => Number.isFinite(x) && x >= 0 && x <= max;
const textOk = (x, limit = 200) => typeof x === 'string' && x.trim().length > 0 && x.length <= limit;
const localDate = (d = new Date()) =>
  [
    d.getFullYear(),
    String(d.getMonth() + 1).padStart(2, '0'),
    String(d.getDate()).padStart(2, '0'),
  ].join('-');
const validDate = (s) =>
  typeof s === 'string' &&
  s > '1970-01-01' &&
  /^\d{4}-\d\d-\d\d$/.test(s) &&
  Number.isFinite(Date.parse(s)) &&
  new Date(s).toISOString().slice(0, 10) === s;
const dayAt = (s) => Date.parse(s + 'T00:00:00Z');
// Ledger dates are calendar days, not instants. Keep them independent of the user's time zone.
const ledgerDate = new Intl.DateTimeFormat(locale, {
  day: '2-digit',
  month: lang === 'en' ? 'short' : '2-digit',
  year: 'numeric',
  timeZone: 'UTC',
});
const prettyDate = (s) => ledgerDate.format(dayAt(s));
const isManual = (p) => p.kind === 'custom' || p.kind === 'cex';
const okAPR = (a) => a === null || (Number.isFinite(a) && a >= -100 && a <= 10000);
const owns = (o, k) => Object.prototype.hasOwnProperty.call(o, k);

function positionOk(p) {
  return (
    p &&
    ['defi', 'cex', 'wallet', 'custom'].includes(p.kind) &&
    textOk(p.id, 250) &&
    textOk(p.asset, 120) &&
    textOk(p.chain) &&
    textOk(p.protocol) &&
    textOk(p.market, 250)
  );
}

function assertEntry(e, today) {
  if (
    !e ||
    !textOk(e.id, 150) ||
    !/^[A-Za-z0-9][A-Za-z0-9._:-]*$/.test(e.id) ||
    ['constructor', 'prototype', 'toString'].includes(e.id) ||
    !validDate(e.date) ||
    e.date > today ||
    !owns(ORDER, e.kind) ||
    !positionOk(e.pos) ||
    !numeric(e.qty) ||
    !numeric(e.price, 1e6) ||
    (e.kind !== 'mark' && e.kind !== 'rate' && e.qty === 0) ||
    (e.qty > 0 && e.qty < 1e-10) ||
    (owns(e, 'note') && (typeof e.note !== 'string' || e.note.length > 200)) ||
    (owns(e, 'apr') && !okAPR(e.apr)) ||
    (e.kind === 'rate' && (!owns(e, 'apr') || e.pos.kind === 'wallet')) ||
    (e.kind === 'transfer' &&
      (!positionOk(e.to) ||
        e.to.id === e.pos.id ||
        !numeric(e.received) ||
        e.received < 1e-10 ||
        !numeric(e.toPrice, 1e6)))
  ) {
    throw Error(ui.invalidTransaction);
  }
}

function rateInfo(p, market, now) {
  if (p.kind === 'wallet') return { rate: 0, base: 0, unit: 'APR', info: ui.available, days: 0 };
  if (Number.isFinite(p.apr)) return { rate: p.apr, base: p.apr, unit: 'APR', info: ui.manual, days: 0 };
  if (specialStrategy(p) || (market && specialStrategy(market))) return { info: ui.personalOnly };
  if (isManual(p)) return { info: p.kind === 'cex' ? ui.personalAprNeeded : ui.enterApr };
  const q = market?.quote;
  if (!q || market.kind !== 'defi' || market.asset !== p.asset || market.chain !== p.chain)
    return { info: ui.noRate };
  if (q.snapshot || q.days > 0) return { info: ui.historicalOnly };
  if (
    q.stale ||
    market.indicative ||
    q.indicative ||
    q.withdrawPaused ||
    q.deprecated ||
    q.supplyUnavailable ||
    q.statusUnverified ||
    q.frozen ||
    q.available === 0 ||
    market.status === 'paused' ||
    market.status === 'check'
  )
    return { info: ui.verifyPosition };
  if (market.term > 0) return { info: ui.enterPersonalApr };
  if (!Number.isFinite(q.rate) || !okAPR(q.rate) || !['APR', 'APY'].includes(q.unit))
    return { info: ui.noRate };
  let base = q.rate,
    days = 0,
    info = ui.marketRate,
    partial = false;
  if (q.conditional && !q.confirmed && !q.expired) {
    if (!Number.isFinite(q.base) || !okAPR(q.base)) return { info: ui.bonusUnverified };
    return { base: q.base, rate: q.base, unit: q.unit, days: 0, info: ui.baseOnly, partial: true };
  }
  if (q.bonus > 0) {
    base = Number.isFinite(q.base) ? q.base : q.rate - q.bonus;
    if (!okAPR(base)) return { info: ui.noBreakdown };
    const end = q.bonusEnd ? Date.parse(q.bonusEnd) : NaN;
    // An unknown reward end date is not permission to extrapolate it for a year.
    if (!Number.isFinite(end)) {
      if (!Number.isFinite(q.base)) return { info: ui.bonusEndUnknown };
      partial = true;
      info = ui.baseOnly;
    } else {
      days = Math.max(0, (end - now) / DAY);
      info = days > 0 ? `${ui.bonusUntil} ` + prettyDate(localDate(new Date(end))) : ui.bonusEnded;
    }
  }
  return { base, rate: days > 0 ? q.rate : base, unit: q.unit, days, info, partial };
}

function forecast(value, rate, days) {
  if (!Number.isFinite(rate.rate)) return null;
  const extra = Math.min(days, rate.days);
  if (rate.unit === 'APY') {
    const growth = (pct, period) => Math.pow(1 + pct / 100, period / 365);
    return value * (growth(rate.rate, extra) * growth(rate.base, days - extra) - 1);
  }
  return (value * (rate.rate * extra + rate.base * (days - extra))) / 36500;
}

// Entries are ordered by local date, then by recording order so two same-day
// operations can depend on one another. A backdated edit replays the full ledger.
export function computeLedger(markets, entries, { from = '', now = Date.now() } = {}) {
  if (!Array.isArray(entries) || entries.length > 10000) throw Error(ui.readFailure);
  const today = localDate(new Date(now)),
    seen = new Set(),
    book = new Map();
  const byId = new Map(markets.map((m) => [m.id, m]));
  for (const e of entries) {
    assertEntry(e, today);
    if (seen.has(e.id)) throw Error(ui.duplicateTransaction);
    seen.add(e.id);
  }
  const ordered = entries.slice().sort((a, b) => a.date.localeCompare(b.date));
  let deposits = 0,
    withdrawals = 0,
    rewards = 0,
    fees = 0,
    opening = 0,
    started = false;
  function at(p) {
    let row = book.get(p.id);
    if (!row) {
      row = { ...p, qty: 0, price: 0, apr: null, priced: '', value: 0 };
      book.set(p.id, row);
    }
    if (row.asset !== p.asset || row.chain !== p.chain || row.kind !== p.kind)
      throw Error(ui.positionMismatch);
    return row;
  }
  // Accumulate token quantities as integer 10^-10 units, comparing before
  // rounding. Displayed USD valuations are independent floating-point estimates.
  const amounts = new Map();
  function update(row, delta, price, date, replace = false) {
    const before = replace ? 0n : (amounts.get(row.id) ?? 0n);
    const units = before + BigInt(delta.toFixed(10).replace('.', ''));
    if (units < 0n)
      throw Error(
        `${ui.insufficient} ` +
          row.asset +
          ` ${ui.inPosition}` +
          protocolName(row) +
          `${ui.onDate} ` +
          prettyDate(date) +
          ui.checkOrder,
      );
    amounts.set(row.id, units);
    const digits = units.toString().padStart(11, '0');
    row.qty = Number(digits.slice(0, -10) + '.' + digits.slice(-10));
    row.price = price;
    row.value = row.qty * row.price;
    row.priced = date;
    if (!row.qty) row.apr = null;
  }
  const total = () => Array.from(book.values()).reduce((s, r) => s + r.value, 0);
  for (const e of ordered) {
    const inRange = e.date >= from;
    if (inRange && !started) {
      opening = total();
      started = true;
    }
    const p = at(e.pos),
      amount = e.qty * e.price;
    if (e.kind === 'rate' && p.qty <= 0) throw Error(ui.closedPosition);
    switch (e.kind) {
      case 'deposit':
        if (inRange) deposits += amount;
        update(p, e.qty, e.price, e.date);
        break;
      case 'withdraw':
        if (inRange) withdrawals += amount;
        update(p, -e.qty, e.price, e.date);
        break;
      case 'reward':
        if (inRange) rewards += amount;
        update(p, e.qty, e.price, e.date);
        break;
      case 'fee':
        if (inRange) fees += amount;
        update(p, -e.qty, e.price, e.date);
        break;
      case 'transfer': {
        const t = at(e.to);
        update(p, -e.qty, e.price, e.date);
        update(t, e.received, e.toPrice, e.date);
        break;
      }
      case 'mark':
        if (!p.qty) throw Error(ui.depositFirst);
        update(p, e.qty, e.price, e.date, true);
        break;
    }
    if (owns(e, 'apr')) p.apr = e.apr;
  }
  const balance = total();
  if (!started) opening = balance;
  const profit = balance - opening - deposits + withdrawals;
  const positions = Array.from(book.values())
    .filter((p) => p.qty > 0)
    .sort((a, b) => b.value - a.value);
  let free = 0,
    unknown = 0,
    estimated = 0,
    incomplete = false,
    knownCount = 0;
  const future = [0, 0, 0];
  for (const p of positions) {
    if (p.kind === 'wallet') free += p.value;
    const m = byId.get(p.id);
    p.rate = rateInfo(p, m, now);
    p.old = dayAt(today) - dayAt(p.priced) > 7 * DAY;
    p.warning = m?.quote?.withdrawPaused
      ? ui.withdrawalsPaused
      : m?.quote?.deprecated
        ? ui.deprecated
        : m?.quote?.supplyUnavailable
          ? ui.depositsUnavailable
          : m?.status === 'paused' || m?.quote?.frozen
            ? ui.paused
            : m?.status === 'check' || m?.quote?.available === 0 || m?.quote?.statusUnverified
              ? ui.checkWithdrawal
              : '';
    p.month = forecast(p.value, p.rate, 30);
    if (p.old || p.rate.partial || p.warning) incomplete = true;
    if (p.month === null) {
      unknown += p.value;
      incomplete = true;
    } else {
      if (p.kind !== 'wallet') knownCount++;
      estimated += p.value;
      [1, 30, 365].forEach((d, i) => {
        future[i] += forecast(p.value, p.rate, d);
      });
    }
  }
  const [day, month, year] = knownCount || (!unknown && positions.length) ? future : [null, null, null];
  // Only average comparable annual rates. Never treat an APY as an APR.
  const earning = positions.filter((p) => p.kind !== 'wallet' && p.value > 0);
  const allocated = earning.reduce((s, p) => s + p.value, 0);
  const unit = earning[0]?.rate.unit;
  let average = null;
  if (allocated > 0 && unit && earning.every((p) => p.rate.unit === unit)) {
    average = { unit, rate: earning.reduce((s, p) => s + p.value * p.rate.rate, 0) / allocated };
  }
  return {
    balance,
    profit,
    free,
    day,
    month,
    year,
    average,
    unknown,
    estimated,
    incomplete,
    count: positions.length,
    opening,
    deposits,
    withdrawals,
    rewards,
    fees,
    change: profit - rewards + fees,
    positions,
    history: ordered.filter((e) => e.date >= from).reverse(),
  };
}

export function validateEntries(entries) {
  try {
    computeLedger([], entries);
    return true;
  } catch {
    return false;
  }
}
export function ledgerSummary(markets, entries) {
  try {
    const { balance, month, count, incomplete, free, profit, average } = computeLedger(markets, entries);
    return { balance, month, count, incomplete, free, profit, average };
  } catch {
    return { balance: 0, month: null, count: 0, incomplete: true, free: 0, profit: 0, error: true };
  }
}

// View helpers are pure and encode all strings imported from editable backups.
const usdFmt = new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const unitFmt = new Intl.NumberFormat(locale, { maximumFractionDigits: 10 });
const editFmt = new Intl.NumberFormat(locale, { maximumFractionDigits: 10, useGrouping: false });
const editValue = (x) => (Number.isFinite(x) ? editFmt.format(x) : x);
const qtyStr = (n) => unitFmt.format(n);
function money(n) {
  if (!Number.isFinite(n)) return '—';
  const value = Math.abs(n);
  const tiny = value > 0.000001 && value < 0.005;
  return (n < -0.000001 ? '−' : '') + (tiny ? '&lt;' : '') + '$' + usdFmt.format(tiny ? 0.01 : value);
}
const signed = (n) => (n > 0.000001 ? '+' : '') + money(n);
const amountColor = (n) => (n > 0.000001 ? 'ld-up' : n < -0.000001 ? 'ld-down' : '');
const titleFor = (p) =>
  [p.asset, protocolName(p), chainName(p), marketName(p)].filter(Boolean).join(' · ');
const dateLabel = (s) => '<time datetime="' + s + '">' + prettyDate(s) + '</time>';
const rateLabel = (n) => usdFmt.format(n) + '%';
const selected = (b) => (b ? ' selected' : '');
const button = (label, action, style = '', value = '') =>
  '<button type="button" class="ld-btn ' +
  style +
  '" data-ledger="' +
  action +
  '" data-id="' +
  esc(value) +
  '">' +
  label +
  '</button>';
const hint = (t) => '<p class="ld-hint">' + t + '</p>';
const emblem = `<svg class="ld-seal" width="88" height="82" viewBox="0 0 88 82" fill="none" aria-hidden="true">
  <path opacity=".45" d="M44 1 80 21v40L44 81 8 61V21z M44 6 76 24v34L44 76 12 58V24z" stroke="currentColor"/>
  <path d="m21 51 23-34 23 34H21Zm0 0 11-2L44 17l12 32 11 2M31 59h26m-18 5h10" stroke="currentColor" stroke-width="1.8"/>
  <path d="m44 30 8 11-8 15-8-15z" fill="#163c34" stroke="#64dfb6"/><path d="M44 32v22l6-13z" fill="#4dce9e"/>
</svg>`;

function allocation(rows, total, group) {
  const categories = [
    ['protocol', ui.platforms],
    ['asset', ui.assets],
    ['chain', ui.networks],
  ];
  const groups = new Map();
  for (const p of rows) {
    const k =
      group === 'protocol' && p.kind === 'wallet'
        ? ui.cash
        : group === 'chain'
          ? chainName(p)
          : p[group];
    groups.set(k, (groups.get(k) || 0) + p.value);
  }
  const data = Array.from(groups).sort((a, b) => b[1] - a[1]);
  const pct = (n) => (total ? (100 * n) / total : 0);
  const palette = ['#e6bf78', '#65cfaf', '#83aacc', '#baa7dc', '#b59470', '#87999c'];
  return `<div class="ld-card">
    <div class="ld-line"><h3>${ui.allocation}</h3><select class="ld-select" aria-label="${ui.groupPortfolio}" data-ld="group">
      ${categories.map(([k, s]) => '<option value="' + k + '"' + selected(group === k) + '>' + s + '</option>').join('')}
    </select></div>
    <div class="ld-stack" aria-hidden="true">${data.map(([, v], i) => '<i style="width:' + pct(v) + '%;background:' + palette[i % palette.length] + '"></i>').join('')}</div>
    <div class="ld-breakdown">${data.map(([k, v], i) => `<div><i style="background:${palette[i % palette.length]}"></i><span>${esc(k)}</span><strong>${money(v)}</strong><small>${fmt(pct(v), 1)}%</small></div>`).join('')}</div>
  </div>`;
}

function resultDetail(d) {
  const lines = [
    [ui.openingBalance, money(d.opening)],
    [ui.deposits, signed(d.deposits)],
    [ui.withdrawals, signed(-d.withdrawals)],
    [ui.rewards, signed(d.rewards)],
    [ui.valuationChange, signed(d.change)],
    [ui.fees, signed(-d.fees)],
    [ui.endingBalance, money(d.balance)],
  ];
  return `<div class="ld-card">
    <div class="ld-line"><h3>${ui.periodResult}</h3><b class="${amountColor(d.profit)}">${signed(d.profit)}</b></div>
    <div class="ld-result">${lines.map(([label, val]) => '<div><span>' + label + '</span><b>' + val + '</b></div>').join('')}</div>
  </div>`;
}

function balancePanel(d) {
  const partial = d.unknown > 0;
  return `<div class="ld-card ld-balance">
    <div><span>${ui.portfolioValue}</span><strong>${money(d.balance)}</strong><small>${ui.available} ${money(d.free)}</small></div>
    <div><span>${ui.invested}</span><strong>${money(d.balance - d.free)}</strong><small>${d.average ? `${ui.weightedAverage} ` + d.average.unit + ' · ' + rateLabel(d.average.rate) : `${ui.openPositionsCount} ` + d.count}</small></div>
    <div><span>${ui.monthlyForecast}</span><strong class="${amountColor(d.month)}">${money(d.month)}</strong><small>${ui.perDay} ${money(d.day)} ${ui.perYear} ${money(d.year)}</small></div>
  </div>
  ${
    d.incomplete
      ? `<aside class="ld-warn">${[
          partial ? `${ui.missingRateFor} ` + money(d.unknown) + ` ${ui.missingRateHint}` : '',
          d.positions.some((p) => p.old) ? ui.oldPrices : '',
          d.positions.some((p) => p.rate.partial) ? ui.incompleteBonuses : '',
          d.positions.some((p) => p.warning) ? ui.limitedMarkets : '',
        ]
          .filter(Boolean)
          .join(' ')}</aside>`
      : ''
  }
  <details class="ld-how"><summary>${ui.howItWorks}</summary>
    ${hint(ui.valueExplanation)}
    ${hint(ui.forecastExplanation)}
    ${hint(ui.averageExplanation)}
  </details>`;
}

function balances(d, markets) {
  const linked = new Set(markets.map((m) => m.id));
  return `<div class="ld-card ld-list">
    <div class="ld-line"><h3>${ui.openPositions}</h3>${button(ui.moveFunds, 'transfer', 'ld-subtle')}</div>
    <div class="ld-scroller"><table class="ld-table"><thead><tr><th>${ui.position}</th><th>${ui.balance}</th><th>${ui.value}</th><th>${ui.rate}</th><th>${ui.monthProjection}</th><th>${ui.entry}</th></tr></thead>
      <tbody>${d.positions
        .map(
          (p) => `<tr>
        <td>${linked.has(p.id) ? button(esc(p.asset + ' · ' + protocolName(p)), 'market', 'ld-link', p.id) : '<b>' + esc(p.asset + ' · ' + protocolName(p)) + '</b>'}
        <small>${esc(chainName(p))} · ${esc(marketName(p))}</small>${p.warning ? '<small class="ld-down">' + p.warning + '</small>' : ''}</td>
        <td>${qtyStr(p.qty)}<small>${esc(p.asset)}</small></td>
        <td>${money(p.value)}<small class="${p.old ? 'ld-gold' : ''}">${prettyDate(p.priced)}</small></td>
        <td>${p.rate.unit ? rateLabel(p.rate.rate) + ' ' + p.rate.unit : '—'}<small>${p.rate.info}</small></td>
        <td class="${amountColor(p.month)}">${money(p.month)}</td>
        <td>${button(ui.transaction, 'position', 'ld-subtle', p.id)}</td>
      </tr>`,
        )
        .join('')}</tbody></table></div></div>`;
}

function journal(history, show) {
  return `<div class="ld-card ld-list">
    <div class="ld-line"><h3>${ui.historyCount} ${history.length}</h3></div>
    ${
      history.length
        ? `<div class="ld-scroller"><table class="ld-table"><thead><tr><th>${ui.dayDate}</th><th>${ui.transaction}</th><th>${ui.position}</th><th>${ui.amount}</th><th>${ui.actions}</th></tr></thead>
      <tbody>${history
        .slice(0, show)
        .map((e) => {
          const mark = e.kind === 'rate',
            transfer = e.kind === 'transfer';
          const negative = e.kind === 'withdraw' || e.kind === 'fee';
          return `<tr>
          <td>${dateLabel(e.date)}</td>
          <td>${ORDER[e.kind]}${e.note ? '<small>' + esc(e.note) + '</small>' : ''}</td>
          <td>${esc(titleFor(e.pos))}${transfer ? '<small>→ ' + esc(titleFor(e.to)) + '</small>' : ''}</td>
          <td>${mark ? (e.apr === null ? ui.marketRate : rateLabel(e.apr) + ' APR') : (negative ? '−' : '') + money(e.qty * e.price) + '<small>' + qtyStr(e.qty) + ' ' + esc(e.pos.asset) + (transfer ? ' → ' + qtyStr(e.received) + ' ' + esc(e.to.asset) : '') + '</small>'}</td>
          <td>${button(ui.edit, 'edit', 'ld-link', e.id)} ${button(ui.remove, 'remove', 'ld-link ld-remove', e.id)}</td>
        </tr>`;
        })
        .join('')}</tbody></table></div>
      ${show < history.length ? button(ui.more, 'more', 'ld-subtle ld-more') : ''}`
        : `<p class="ld-note">${ui.noTransactions}</p>`
    }
  </div>`;
}

function emptyPortfolio() {
  return `<div class="ld-card ld-empty">${emblem}
    <h3>${ui.firstPosition}</h3>
    <p>${ui.entryHint}</p>
    <div class="ld-choices">${button(ui.pickMarket, 'add', 'ld-main')}${button(ui.cash, 'wallet', 'ld-subtle')}</div>
    <small>${ui.privacyHint}</small>
  </div>`;
}

function pickMarket(m) {
  const { id, asset, market, chain, protocol, kind } = m;
  return {
    id,
    asset,
    market,
    chain,
    protocol,
    kind,
    ...(m.defaultWallet ? { defaultWallet: true } : {}),
    ...(specialStrategy(m) ? { strategy: m.strategy } : {}),
  };
}
export function parseAmount(raw) {
  let input = raw.trim();
  // Allow a standard grouped amount to be copied from the current UI.
  // Reject malformed groups instead of silently deleting arbitrary separators.
  if (/^-?\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?$/.test(input))
    input = input.replace(/[ \u00a0\u202f]/g, '');
  if (lang === 'en' && /^-?\d{1,3}(?:,\d{3})+(?:\.\d+)?$/.test(input)) input = input.replace(/,/g, '');
  if (lang === 'ru') input = input.replace(',', '.');
  if (!/^-?(?:\d+|\d*\.\d{1,10})$/.test(input) || !Number.isFinite(Number(input)))
    throw Error(ui.decimalError);
  return Number(input);
}
function entryForm(ctx, initial) {
  const { entries, markets } = ctx;
  const data = computeLedger(markets, entries);
  const allPositions = new Map(markets.filter(positionOk).map((m) => [m.id, pickMarket(m)]));
  const recorded = new Set(),
    open = new Map(data.positions.map((p) => [p.id, p]));
  for (const e of entries) {
    for (const p of [e.pos, e.to].filter(positionOk)) {
      allPositions.set(p.id, pickMarket(p));
      recorded.add(p.id);
    }
  }
  const current = initial.edit;
  const id = current?.id ?? crypto.randomUUID();
  const today = localDate();
  const dlg = document.createElement('dialog');
  dlg.className = 'ld-dialog';
  dlg.setAttribute('aria-labelledby', 'ld-title');
  dlg.innerHTML = `<form class="ld-sheet" autocomplete="off">
    <div class="ld-line"><h2 id="ld-title">${current ? ui.editTransaction : ui.addTransaction}</h2>
    <button class="ld-x" type="button" aria-label="${ui.close}" data-close>×</button></div>
    <div class="ld-cols">
      <label>${ui.transaction}<select name="kind">${Object.entries(ORDER)
        .map(
          ([k, s]) =>
            '<option value="' +
            k +
            '"' +
            selected((current?.kind || initial.kind || 'deposit') === k) +
            '>' +
            s +
            '</option>',
        )
        .join('')}</select></label>
      <label>${ui.dayDate}<input required name="date" type="date" min="1970-01-02" max="${today}" value="${current?.date || today}"></label>
    </div>
    <p data-help class="ld-hint"></p>
    <div data-pos></div>
    <div data-inputs></div>
    <div data-dest></div>
    <label>${ui.note}<input name="note" maxlength="200" value="${esc(current?.note)}" placeholder="${ui.optional}"></label>
    <div role="alert" class="ld-error"></div>
    <div class="ld-foot">${button(ui.cancel, 'cancel', 'ld-subtle')}<button type="submit" class="ld-btn ld-main">${ui.save}</button></div>
  </form>`;
  const $ = (s) => dlg.querySelector(s);
  const form = $('form');
  const val = (k) => form.elements.namedItem(k)?.value.trim() ?? '';
  const error = (s) => {
    $('[role=alert]').textContent = s;
  };
  const newIds = { pos: 'local-' + crypto.randomUUID(), to: 'local-' + crypto.randomUUID() };
  const manual = (k) => ['@wallet', '@custom'].includes(k);
  const inp = (k, label, x = '', hint = '', attrs = '') =>
    `<label>${label}<input inputmode="decimal" maxlength="24" name="${k}" value="${esc(editValue(x))}" placeholder="${esc(hint)}" ${attrs}></label>`;
  const availablePositions = (kind, name, except) => {
    const allowNew = name === 'to' || ['deposit', 'reward'].includes(kind);
    const options = (pairs, title) => {
      const list = pairs.filter(
        ([key, p]) => key !== except && !(name === 'pos' && kind === 'rate' && p.kind === 'wallet'),
      );
      return list.length
        ? '<optgroup label="' +
            title +
            '">' +
            list
              .map(([key, p]) => '<option value="' + esc(key) + '">' + esc(titleFor(p)) + '</option>')
              .join('') +
            '</optgroup>'
        : '';
    };
    const existing = options([...open], ui.openPositions);
    const closed = options(
      [...allPositions].filter(([k]) => !open.has(k) && recorded.has(k)),
      ui.otherPositions,
    );
    const catalogue = [...allPositions]
      .filter(([k]) => !recorded.has(k))
      .sort(([, a], [, b]) => titleFor(a).localeCompare(titleFor(b), locale));
    const choices = allowNew
      ? `<option value="@wallet">${ui.addCash}</option><option value="@custom">${ui.addCustom}</option>`
      : '';
    const marketOptions = allowNew
      ? options(
          catalogue.filter(([, p]) => p.kind === 'defi'),
          ui.defiMarkets,
        ) +
        options(
          catalogue.filter(([, p]) => p.kind === 'cex'),
          ui.exchanges,
        )
      : '';
    return `<label>${name === 'to' ? ui.transferTo : kind === 'transfer' ? ui.transferFrom : ui.position}<select name="${name}" required>
      <option value="">${ui.choosePosition}</option>${existing}${choices}${marketOptions}${closed}</select></label>
      <div data-new="${name}"></div>`;
  };
  function extra(k) {
    const key = val(k),
      holder = $('[data-new="' + k + '"]');
    const custom = key === '@custom';
    const prior = open.get(key);
    holder.innerHTML = manual(key)
      ? `
      <div class="ld-cols">
        <label>${ui.asset}<input name="${k}Asset" maxlength="24" placeholder="USDC" value="${k === 'to' ? esc(allPositions.get(val('pos'))?.asset) : ''}" required></label>
        <label>${ui.network}<input name="${k}Chain" maxlength="80" placeholder="Ethereum" required></label>
      </div>
      <label>${custom ? ui.platform : ui.walletName}<input name="${k}Protocol" maxlength="80" placeholder="${custom ? ui.protocolName : ui.exampleName}" ${custom ? 'required' : ''}></label>
      ${custom ? `<label>${ui.marketOrProduct}<input name="` + k + `Market" maxlength="120" placeholder="${ui.productName}" required></label>` : ''}`
      : prior
        ? hint(
            `${ui.current} ` + qtyStr(prior.qty) + ' ' + esc(prior.asset) + ' · ' + money(prior.value),
          )
        : '';
  }
  const guess = (key) => {
    const p = allPositions.get(key);
    if (open.has(key)) return open.get(key).price;
    return p && /^(USDT0?|USDC|DAI|USD|USDG|PYUSD|USDS|RLUSD)$/i.test(p.asset) ? 1 : '';
  };
  function setIfExists(name, value) {
    const field = form.elements.namedItem(name);
    if (field && value && [...field.options].some((o) => o.value === value)) field.value = value;
  }
  function dest() {
    extra('to');
    if (!current || current.to?.id !== val('to')) {
      form.elements.toPrice.value = editValue(guess(val('to')));
      form.elements.received.value =
        allPositions.get(val('pos'))?.asset === allPositions.get(val('to'))?.asset ? val('qty') : '';
    }
  }
  function fields() {
    error('');
    const kind = val('kind'),
      pos = val('pos');
    extra('pos');
    const same = current?.kind === kind && current?.pos.id === pos;
    const holding = open.get(pos);
    const q = same ? current.qty : kind === 'mark' ? (holding?.qty ?? '') : '';
    const price = same ? current.price : guess(pos);
    const isWallet = pos === '@wallet' || allPositions.get(pos)?.kind === 'wallet';
    const showRate = (kind === 'rate' || kind === 'deposit') && !isWallet;
    const actualAPR = same ? (current.apr ?? '') : kind === 'rate' ? (holding?.apr ?? '') : '';
    const aprPlaceholder =
      kind === 'deposit' && holding?.apr != null
        ? t('Сохранить ', 'Keep ') + rateLabel(holding.apr)
        : ui.optional;
    const rateTip = specialStrategy(allPositions.get(pos) || {})
      ? ui.specialWarning
      : allPositions.get(pos)?.kind === 'cex'
        ? ui.exchangeAprHelp
        : kind === 'rate'
          ? ui.clearAprHint
          : ui.optionalAprHint;
    $('[data-inputs]').innerHTML =
      (kind === 'rate'
        ? ''
        : `
      <div class="ld-cols">
        ${inp('qty', kind === 'mark' ? ui.newBalance : kind === 'transfer' ? ui.debited : ui.quantity, q, fmt(0), 'required')}
        ${inp('price', ui.unitPrice, price, ui.examplePrice, 'required')}
      </div>
      ${hint(ui.verifyPrice)}`) +
      (showRate ? inp('apr', ui.personalApr, actualAPR, aprPlaceholder) + hint(rateTip) : '');
    const target = $('[data-dest]');
    target.innerHTML =
      kind === 'transfer'
        ? availablePositions(kind, 'to', pos) +
          `
      <div class="ld-cols">${inp('received', ui.received, same ? current.received : '', fmt(0), 'required')}${inp('toPrice', ui.receivingPrice, same ? current.toPrice : '', ui.perCoin, 'required')}</div>
      ${hint(ui.transferAprHint)}`
        : '';
    if (kind === 'transfer') {
      if (same) setIfExists('to', current.to.id);
      dest();
      form.elements.to.onchange = dest;
    }
  }
  function changeKind() {
    const old = val('pos') || current?.pos.id || initial.pos;
    const kind = val('kind');
    $('[data-help]').textContent = HELP[kind];
    $('[data-pos]').innerHTML = availablePositions(kind, 'pos');
    setIfExists('pos', old);
    fields();
    form.elements.pos.onchange = fields;
  }
  function resolve(k) {
    const key = val(k);
    if (!manual(key)) return allPositions.get(key);
    const custom = key === '@custom';
    return {
      id: newIds[k],
      asset: val(k + 'Asset'),
      chain: val(k + 'Chain'),
      protocol: val(k + 'Protocol') || 'Кошелёк',
      ...(!custom && !val(k + 'Protocol') ? { defaultWallet: true } : {}),
      market: custom ? val(k + 'Market') : 'Свободные средства',
      kind: custom ? 'custom' : 'wallet',
    };
  }
  const parse = (k) => parseAmount(val(k));
  changeKind();
  form.elements.kind.onchange = changeKind;
  dlg
    .querySelectorAll('[data-close],[data-ledger="cancel"]')
    .forEach((b) => (b.onclick = () => dlg.close()));
  dlg.onclose = () => dlg.remove();
  form.onsubmit = async (evt) => {
    evt.preventDefault();
    const submit = $('[type=submit]');
    if (submit.disabled) return;
    error('');
    try {
      const kind = val('kind');
      const op = {
        id,
        date: val('date'),
        kind,
        pos: resolve('pos'),
        qty: kind === 'rate' ? 0 : parse('qty'),
        price: kind === 'rate' ? 0 : parse('price'),
        note: val('note'),
      };
      if (kind === 'transfer')
        Object.assign(op, { to: resolve('to'), received: parse('received'), toPrice: parse('toPrice') });
      if (form.elements.apr && (kind === 'rate' || val('apr'))) {
        op.apr = val('apr') ? parse('apr') : null;
        if (!okAPR(op.apr)) throw Error(ui.aprRange);
      }
      if (op.kind !== 'rate' && op.kind !== 'mark' && !(op.qty > 0)) throw Error(ui.quantityError);
      const next = current ? entries.map((e) => (e.id === id ? op : e)) : entries.concat(op);
      computeLedger(markets, next);
      submit.disabled = true;
      if (await ctx.save(next)) {
        dlg.close();
        ctx.toast(current ? ui.transactionEdited : ui.transactionAdded);
      } else error(ui.transactionSaveError);
    } catch (e) {
      error(e.message || ui.writeFailure);
    } finally {
      submit.disabled = false;
    }
  };
  document.body.append(dlg);
  dlg.showModal();
  if (!val('pos')) form.elements.pos.focus();
  else form.elements.qty?.focus();
}

const views = new WeakMap();
export function renderLedger(root, ctx) {
  const { markets, entries, preselect } = ctx;
  const view = views.get(root) || { from: 'all', group: 'protocol', show: 15 };
  views.set(root, view);
  const paint = () => {
    const start = dayAt(localDate()) - (Number(view.from) - 1) * DAY;
    const from = view.from === 'all' ? '' : new Date(start).toISOString().slice(0, 10);
    let d;
    try {
      d = computeLedger(markets, entries, { from });
    } catch (e) {
      root.innerHTML =
        '<div class="ld-root"><p class="ld-error">' + esc(e.message) + ` ${ui.verifyBackup}</p></div>`;
      return;
    }
    const top = `<div class="ld-top">
      <span>${ui.manualTracking}</span>
      <div class="ld-choices"><select class="ld-select" aria-label="${ui.periodSelect}" data-ld="range">
        ${Object.entries(RANGES)
          .map(
            ([key, s]) =>
              '<option value="' + key + '"' + selected(view.from === key) + '>' + s + '</option>',
          )
          .join('')}</select>
      ${button(ui.addEntry, 'add', 'ld-main')}</div>
    </div>`;
    root.innerHTML =
      '<section class="ld-root">' +
      (!entries.length
        ? emptyPortfolio()
        : top +
          balancePanel(d) +
          '<div class="ld-two">' +
          resultDetail(d) +
          allocation(d.positions, d.balance, view.group) +
          '</div>' +
          (d.count ? balances(d, markets) : '') +
          journal(d.history, view.show)) +
      '</section>';
    const ledger = root.querySelector('.ld-root');
    ledger.onchange = (evt) => {
      const field = evt.target.dataset.ld;
      if (field === 'range') {
        view.from = evt.target.value;
        view.show = 15;
      }
      if (field === 'group') view.group = evt.target.value;
      paint();
    };
    ledger.onclick = async (evt) => {
      const el = evt.target.closest('[data-ledger]');
      if (!el) return;
      const { ledger: action, id } = el.dataset;
      if (action === 'market') return ctx.openMarket(id);
      if (action === 'more') {
        view.show += 25;
        paint();
        return;
      }
      const e = entries.find((r) => r.id === id);
      if (action === 'remove' && e) {
        if (
          !window.confirm(
            ui.deleteEntry +
              ORDER[e.kind] +
              `${ui.recordedOn} ` +
              prettyDate(e.date) +
              ` ${ui.for} ` +
              e.pos.asset +
              ' · ' +
              protocolName(e.pos) +
              ui.recalculateWarning,
          )
        )
          return;
        const next = entries.filter((r) => r.id !== id);
        try {
          computeLedger(markets, next);
          el.disabled = true;
          if (await ctx.save(next)) ctx.toast(ui.transactionRemoved);
          else ctx.toast(ui.deleteError);
        } catch (err) {
          ctx.toast(err.message);
        } finally {
          el.disabled = false;
        }
        return;
      }
      entryForm(ctx, {
        kind: action === 'transfer' ? 'transfer' : 'deposit',
        pos: action === 'wallet' ? '@wallet' : id,
        edit: action === 'edit' ? e : null,
      });
    };
  };
  paint();
  if (preselect && !document.querySelector('.ld-dialog[open]')) entryForm(ctx, { pos: preselect });
}
