// Local, event-sourced portfolio. All prices are entered in USD per unit.
// No token approvals, wallet connections or balance changes on a remote service.
const DAY = 86_400_000;
const ORDER = {
  deposit: 'Пополнение',
  withdraw: 'Вывод',
  transfer: 'Перевод',
  reward: 'Награда',
  fee: 'Комиссия',
  mark: 'Переоценка',
  rate: 'Ставка',
};
const HELP = {
  deposit:
    'Внесённые извне средства или начальный остаток. Для перемещения внутри портфеля выбери «Перевод».',
  withdraw: 'Средства покидают портфель. Комиссию при необходимости запиши отдельно.',
  transfer:
    'Укажи фактически списанное и полученное. Разница их стоимости попадёт в результат. Уже учтённую комиссию повторно не списывай.',
  reward:
    'Только новые начисления. Если они уже учтены в остатке при переоценке, добавлять их ещё раз не нужно.',
  fee: 'Спиши комиссию с позиции, из которой её оплатил. Она уменьшит итоговый результат.',
  mark: 'Укажи новый полный остаток и курс на выбранную дату. Изменение оценки войдёт в результат, сохранив сумму пополнений.',
  rate: 'Личная ставка заменяет ставку рынка в прогнозе. Для возврата к данным рынка оставь поле пустым.',
};
const RANGES = { all: 'Всё время', 30: '30 дней', 90: '90 дней', 365: 'Год' };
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
const prettyDate = (s) => s.split('-').reverse().join('.');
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
    throw Error('Проверь дату, позицию, сумму и курс операции.');
  }
}

function rateInfo(p, market, now) {
  if (p.kind === 'wallet') return { rate: 0, base: 0, unit: 'APR', info: 'Свободно', days: 0 };
  if (Number.isFinite(p.apr)) return { rate: p.apr, base: p.apr, unit: 'APR', info: 'Вручную', days: 0 };
  if (isManual(p)) return { info: p.kind === 'cex' ? 'Нужен личный APR' : 'Введи APR' };
  const q = market?.quote;
  if (!q || market.kind !== 'defi' || market.asset !== p.asset || market.chain !== p.chain)
    return { info: 'Нет ставки' };
  if (q.snapshot || q.days > 0) return { info: 'Только история' };
  if (
    q.stale ||
    market.indicative ||
    q.indicative ||
    q.available === 0 ||
    market.status === 'paused' ||
    market.status === 'check'
  )
    return { info: 'Нужна проверка' };
  if (market.term > 0) return { info: 'Введи личный APR' };
  if (!Number.isFinite(q.rate) || !okAPR(q.rate) || !['APR', 'APY'].includes(q.unit))
    return { info: 'Нет ставки' };
  let base = q.rate,
    days = 0,
    info = 'С рынка',
    partial = false;
  if (q.conditional && !q.confirmed && !q.expired) {
    if (!Number.isFinite(q.base) || !okAPR(q.base)) return { info: 'Бонус не подтверждён' };
    return { base: q.base, rate: q.base, unit: q.unit, days: 0, info: 'Только база', partial: true };
  }
  if (q.bonus > 0) {
    base = Number.isFinite(q.base) ? q.base : q.rate - q.bonus;
    if (!okAPR(base)) return { info: 'Нет разбивки' };
    const end = q.bonusEnd ? Date.parse(q.bonusEnd) : NaN;
    // An unknown reward end date is not permission to extrapolate it for a year.
    if (!Number.isFinite(end)) {
      if (!Number.isFinite(q.base)) return { info: 'Срок бонуса неизвестен' };
      partial = true;
      info = 'Только база';
    } else {
      days = Math.max(0, (end - now) / DAY);
      info = days > 0 ? 'Бонус до ' + prettyDate(localDate(new Date(end))) : 'Бонус завершён';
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
  if (!Array.isArray(entries) || entries.length > 10000) throw Error('Не удалось прочитать операции.');
  const today = localDate(new Date(now)),
    seen = new Set(),
    book = new Map();
  const byId = new Map(markets.map((m) => [m.id, m]));
  for (const e of entries) {
    assertEntry(e, today);
    if (seen.has(e.id)) throw Error('Обнаружена повторная запись операции.');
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
      throw Error('У одной позиции разные активы или сети.');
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
        'Недостаточно ' +
          row.asset +
          ' в позиции «' +
          row.protocol +
          '» на ' +
          prettyDate(date) +
          '. Проверь порядок операций.',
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
    if (e.kind === 'rate' && p.qty <= 0)
      throw Error('На выбранную дату позиция ещё не открыта или уже закрыта.');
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
        if (!p.qty) throw Error('Сначала нужно записать начальный остаток через «Пополнение».');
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
    p.warning =
      m?.status === 'paused'
        ? 'Пауза вкладов'
        : m?.status === 'check' || m?.quote?.available === 0
          ? 'Проверь вывод'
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
const esc = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
const usdFmt = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const unitFmt = new Intl.NumberFormat('ru-RU', { maximumFractionDigits: 10 });
const qtyStr = (n) => unitFmt.format(n);
function money(n) {
  if (!Number.isFinite(n)) return '—';
  const value = Math.abs(n);
  const tiny = value > 0.000001 && value < 0.005;
  return (n < -0.000001 ? '−' : '') + (tiny ? '&lt;' : '') + '$' + usdFmt.format(tiny ? 0.01 : value);
}
const signed = (n) => (n > 0.000001 ? '+' : '') + money(n);
const amountColor = (n) => (n > 0.000001 ? 'ld-up' : n < -0.000001 ? 'ld-down' : '');
const titleFor = (p) => [p.asset, p.protocol, p.chain, p.market].filter(Boolean).join(' · ');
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
    ['protocol', 'Площадки'],
    ['asset', 'Активы'],
    ['chain', 'Сети'],
  ];
  const groups = new Map();
  for (const p of rows) {
    const k = group === 'protocol' && p.kind === 'wallet' ? 'Свободные средства' : p[group];
    groups.set(k, (groups.get(k) || 0) + p.value);
  }
  const data = Array.from(groups).sort((a, b) => b[1] - a[1]);
  const pct = (n) => (total ? (100 * n) / total : 0);
  const palette = ['#e6bf78', '#65cfaf', '#83aacc', '#baa7dc', '#b59470', '#87999c'];
  return `<div class="ld-card">
    <div class="ld-line"><h3>Распределение</h3><select class="ld-select" aria-label="Группировка портфеля" data-ld="group">
      ${categories.map(([k, s]) => '<option value="' + k + '"' + selected(group === k) + '>' + s + '</option>').join('')}
    </select></div>
    <div class="ld-stack" aria-hidden="true">${data.map(([, v], i) => '<i style="width:' + pct(v) + '%;background:' + palette[i % palette.length] + '"></i>').join('')}</div>
    <div class="ld-breakdown">${data.map(([k, v], i) => `<div><i style="background:${palette[i % palette.length]}"></i><span>${esc(k)}</span><strong>${money(v)}</strong><small>${pct(v).toFixed(1).replace('.', ',')}%</small></div>`).join('')}</div>
  </div>`;
}

function resultDetail(d) {
  const lines = [
    ['На начало', money(d.opening)],
    ['Пополнения', signed(d.deposits)],
    ['Выводы', signed(-d.withdrawals)],
    ['Награды', signed(d.rewards)],
    ['Переоценка и обмен', signed(d.change)],
    ['Комиссии', signed(-d.fees)],
    ['На конец', money(d.balance)],
  ];
  return `<div class="ld-card">
    <div class="ld-line"><h3>Результат за период</h3><b class="${amountColor(d.profit)}">${signed(d.profit)}</b></div>
    <div class="ld-result">${lines.map(([label, val]) => '<div><span>' + label + '</span><b>' + val + '</b></div>').join('')}</div>
  </div>`;
}

function balancePanel(d) {
  const partial = d.unknown > 0;
  return `<div class="ld-card ld-balance">
    <div><span>Стоимость портфеля</span><strong>${money(d.balance)}</strong><small>Свободно ${money(d.free)}</small></div>
    <div><span>Размещено</span><strong>${money(d.balance - d.free)}</strong><small>${d.average ? 'Средний ' + d.average.unit + ' · ' + rateLabel(d.average.rate) : 'Открытых позиций · ' + d.count}</small></div>
    <div><span>Прогноз за 30 дней</span><strong class="${amountColor(d.month)}">${money(d.month)}</strong><small>За день ${money(d.day)} · за год ${money(d.year)}</small></div>
  </div>
  ${
    d.incomplete
      ? `<aside class="ld-warn">${[
          partial
            ? 'Для ' + money(d.unknown) + ' нет ставки. Введи личный APR или обнови данные рынка.'
            : '',
          d.positions.some((p) => p.old)
            ? 'Есть ручные оценки старше 7 дней. Проверь остатки и курс.'
            : '',
          d.positions.some((p) => p.rate.partial)
            ? 'Не все бонусы подтверждены. В прогнозе по этим позициям учтена только база.'
            : '',
          d.positions.some((p) => p.warning)
            ? 'Есть ограничения рынка. Перед операцией сверь статус вывода.'
            : '',
        ]
          .filter(Boolean)
          .join(' ')}</aside>`
      : ''
  }
  <details class="ld-how"><summary>Как считается результат и прогноз</summary>
    ${hint('Стоимость рассчитана по последней введённой цене каждой позиции в USD. Период влияет на результат и историю. Результат равен изменению баланса за вычетом внешних пополнений и с учётом выводов. Разница сумм переводов, изменения курсов и ручные корректировки остатка входят в переоценку.')}
    ${hint('Прогноз предполагает неизменность цены, ставок и состава портфеля. APR считается пропорционально числу дней из 365, для APY применяется сложный процент. Бонус учитывается до его окончания. Личный APR заменяет ставку с рынка целиком до ручного изменения.')}
    ${hint('Деньги в кошельке считаются свободными с доходностью 0%. Средняя ставка учитывает размер каждого размещения. Она доступна, если у всех размещений известен APR или у всех известен APY. Без личной ставки из расчёта исключены биржи, срочные продукты, а также исторические, устаревшие и недоступные ставки. Суммы округлены до центов.')}
  </details>`;
}

function balances(d, markets) {
  const linked = new Set(markets.map((m) => m.id));
  return `<div class="ld-card ld-list">
    <div class="ld-line"><h3>Открытые позиции</h3>${button('Перевести', 'transfer', 'ld-subtle')}</div>
    <div class="ld-scroller"><table class="ld-table"><thead><tr><th>Позиция</th><th>Остаток</th><th>Стоимость</th><th>Ставка</th><th>За 30 дней</th><th>Запись</th></tr></thead>
      <tbody>${d.positions
        .map(
          (p) => `<tr>
        <td>${linked.has(p.id) ? button(esc(p.asset + ' · ' + p.protocol), 'market', 'ld-link', p.id) : '<b>' + esc(p.asset + ' · ' + p.protocol) + '</b>'}
        <small>${esc(p.chain)} · ${esc(p.market)}</small>${p.warning ? '<small class="ld-down">' + p.warning + '</small>' : ''}</td>
        <td>${qtyStr(p.qty)}<small>${esc(p.asset)}</small></td>
        <td>${money(p.value)}<small class="${p.old ? 'ld-gold' : ''}">${prettyDate(p.priced)}</small></td>
        <td>${p.rate.unit ? rateLabel(p.rate.rate) + ' ' + p.rate.unit : '—'}<small>${p.rate.info}</small></td>
        <td class="${amountColor(p.month)}">${money(p.month)}</td>
        <td>${button('Операция', 'position', 'ld-subtle', p.id)}</td>
      </tr>`,
        )
        .join('')}</tbody></table></div></div>`;
}

function journal(history, show) {
  return `<div class="ld-card ld-list">
    <div class="ld-line"><h3>История операций · ${history.length}</h3></div>
    ${
      history.length
        ? `<div class="ld-scroller"><table class="ld-table"><thead><tr><th>Дата</th><th>Операция</th><th>Позиция</th><th>Сумма</th><th>Действия</th></tr></thead>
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
          <td>${mark ? (e.apr === null ? 'С рынка' : rateLabel(e.apr) + ' APR') : (negative ? '−' : '') + money(e.qty * e.price) + '<small>' + qtyStr(e.qty) + ' ' + esc(e.pos.asset) + (transfer ? ' → ' + qtyStr(e.received) + ' ' + esc(e.to.asset) : '') + '</small>'}</td>
          <td>${button('Изменить', 'edit', 'ld-link', e.id)} ${button('Удалить', 'remove', 'ld-link ld-remove', e.id)}</td>
        </tr>`;
        })
        .join('')}</tbody></table></div>
      ${show < history.length ? button('Показать ещё', 'more', 'ld-subtle ld-more') : ''}`
        : '<p class="ld-note">В этом периоде нет операций.</p>'
    }
  </div>`;
}

function emptyPortfolio() {
  return `<div class="ld-card ld-empty">${emblem}
    <h3>Добавь первую позицию</h3>
    <p>Укажи, где хранятся средства, количество монет и их цену в долларах. EREBOR рассчитает баланс и прогноз по доступным ставкам.</p>
    <div class="ld-choices">${button('Выбрать рынок', 'add', 'ld-main')}${button('Свободные средства', 'wallet', 'ld-subtle')}</div>
    <small>Ручной учёт без подключения кошелька. Данные сохраняются на этом устройстве.</small>
  </div>`;
}

function pickMarket(m) {
  const { id, asset, market, chain, protocol, kind } = m;
  return { id, asset, market, chain, protocol, kind };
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
    <div class="ld-line"><h2 id="ld-title">${current ? 'Изменить операцию' : 'Добавить операцию'}</h2>
    <button class="ld-x" type="button" aria-label="Закрыть" data-close>×</button></div>
    <div class="ld-cols">
      <label>Операция<select name="kind">${Object.entries(ORDER)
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
      <label>Дата<input required name="date" type="date" min="1970-01-02" max="${today}" value="${current?.date || today}"></label>
    </div>
    <p data-help class="ld-hint"></p>
    <div data-pos></div>
    <div data-inputs></div>
    <div data-dest></div>
    <label>Заметка<input name="note" maxlength="200" value="${esc(current?.note)}" placeholder="Необязательно"></label>
    <div role="alert" class="ld-error"></div>
    <div class="ld-foot">${button('Отмена', 'cancel', 'ld-subtle')}<button type="submit" class="ld-btn ld-main">Сохранить</button></div>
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
    `<label>${label}<input inputmode="decimal" maxlength="24" name="${k}" value="${esc(x)}" placeholder="${esc(hint)}" ${attrs}></label>`;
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
    const existing = options([...open], 'Открытые позиции');
    const closed = options(
      [...allPositions].filter(([k]) => !open.has(k) && recorded.has(k)),
      'Другие записи',
    );
    const catalogue = [...allPositions]
      .filter(([k]) => !recorded.has(k))
      .sort(([, a], [, b]) => titleFor(a).localeCompare(titleFor(b)));
    const choices = allowNew
      ? '<option value="@wallet">+ Свободные средства</option><option value="@custom">+ Своя позиция</option>'
      : '';
    const marketOptions = allowNew
      ? options(
          catalogue.filter(([, p]) => p.kind === 'defi'),
          'Рынки DeFi',
        ) +
        options(
          catalogue.filter(([, p]) => p.kind === 'cex'),
          'Биржи',
        )
      : '';
    return `<label>${name === 'to' ? 'Куда зачислить' : kind === 'transfer' ? 'Откуда списать' : 'Позиция'}<select name="${name}" required>
      <option value="">Выбери актив и рынок</option>${existing}${choices}${marketOptions}${closed}</select></label>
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
        <label>Актив<input name="${k}Asset" maxlength="24" placeholder="USDC" value="${k === 'to' ? esc(allPositions.get(val('pos'))?.asset) : ''}" required></label>
        <label>Сеть<input name="${k}Chain" maxlength="80" placeholder="Ethereum" required></label>
      </div>
      <label>${custom ? 'Площадка' : 'Название кошелька'}<input name="${k}Protocol" maxlength="80" placeholder="${custom ? 'Название протокола' : 'Например, Основной'}" ${custom ? 'required' : ''}></label>
      ${custom ? '<label>Рынок или продукт<input name="' + k + 'Market" maxlength="120" placeholder="Вариант размещения" required></label>' : ''}`
      : prior
        ? hint('Сейчас ' + qtyStr(prior.qty) + ' ' + esc(prior.asset) + ' · ' + money(prior.value))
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
      form.elements.toPrice.value = guess(val('to'));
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
        ? 'Сохранить ' + rateLabel(holding.apr)
        : 'Необязательно';
    const rateTip =
      allPositions.get(pos)?.kind === 'cex'
        ? 'На бирже укажи личную ставку с учётом лимитов. Публичный максимум в прогноз не входит.'
        : kind === 'rate'
          ? 'Оставь пустым для возврата к рыночной ставке.'
          : 'Можно оставить пустым. Прогноз появится при наличии актуальной ставки.';
    $('[data-inputs]').innerHTML =
      (kind === 'rate'
        ? ''
        : `
      <div class="ld-cols">
        ${inp('qty', kind === 'mark' ? 'Новый остаток' : kind === 'transfer' ? 'Списано, монет' : 'Количество монет', q, '0,00', 'required')}
        ${inp('price', 'Цена за 1 монету, $', price, 'Например, 1', 'required')}
      </div>
      ${hint('Проверь курс в USD. Он применяется ко всему остатку позиции на выбранную дату.')}`) +
      (showRate ? inp('apr', 'Личный APR, %', actualAPR, aprPlaceholder) + hint(rateTip) : '');
    const target = $('[data-dest]');
    target.innerHTML =
      kind === 'transfer'
        ? availablePositions(kind, 'to', pos) +
          `
      <div class="ld-cols">${inp('received', 'Получено, монет', same ? current.received : '', '0,00', 'required')}${inp('toPrice', 'Цена получения, $', same ? current.toPrice : '', 'За 1 монету', 'required')}</div>
      ${hint('Для новой биржевой или своей позиции при необходимости отдельно добавь операцию «Ставка».')}`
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
      market: custom ? val(k + 'Market') : 'Свободные средства',
      kind: custom ? 'custom' : 'wallet',
    };
  }
  function parse(k) {
    const input = val(k).replace(/\s/g, '').replace(',', '.');
    if (!/^-?(?:\d+|\d*\.\d{1,10})$/.test(input))
      throw Error('Введи число с точностью до 10 знаков после запятой.');
    return Number(input);
  }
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
        if (!okAPR(op.apr)) throw Error('Допустимый APR от −100% до 10 000%.');
      }
      if (op.kind !== 'rate' && op.kind !== 'mark' && !(op.qty > 0))
        throw Error('Количество должно быть больше нуля.');
      const next = current ? entries.map((e) => (e.id === id ? op : e)) : entries.concat(op);
      computeLedger(markets, next);
      submit.disabled = true;
      if (await ctx.save(next)) {
        dlg.close();
        ctx.toast(current ? 'Операция изменена' : 'Операция добавлена');
      } else error('Не удалось сохранить изменения. Проверь соединение с приложением.');
    } catch (e) {
      error(e.message || 'Не удалось сохранить операцию.');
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
        '<div class="ld-root"><p class="ld-error">' +
        esc(e.message) +
        ' Проверь резервную копию.</p></div>';
      return;
    }
    const top = `<div class="ld-top">
      <span>Ручной учёт · в долларах США</span>
      <div class="ld-choices"><select class="ld-select" aria-label="Период результата" data-ld="range">
        ${Object.entries(RANGES)
          .map(
            ([key, s]) =>
              '<option value="' + key + '"' + selected(view.from === key) + '>' + s + '</option>',
          )
          .join('')}</select>
      ${button('+ Добавить операцию', 'add', 'ld-main')}</div>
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
            'Удалить запись «' +
              ORDER[e.kind] +
              '» от ' +
              prettyDate(e.date) +
              ' для ' +
              e.pos.asset +
              ' · ' +
              e.pos.protocol +
              '? Баланс будет пересчитан.',
          )
        )
          return;
        const next = entries.filter((r) => r.id !== id);
        try {
          computeLedger(markets, next);
          el.disabled = true;
          if (await ctx.save(next)) ctx.toast('Операция удалена');
          else ctx.toast('Не удалось удалить запись');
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
