// Comparisons use simple APR and full-amount costs. No APY conversion.
import { esc as e, money, fmt, pct, fresh, eligible, specialStrategy } from './core.js';
import { t, marketName, dayCount } from './i18n.js';
import { isOffPeg } from './risks.js';

const DAY = 86400000;
export function offer(m, now = Date.now()) {
  if (
    !m ||
    m.kind !== 'defi' ||
    m.term ||
    specialStrategy(m) ||
    m.manual ||
    !eligible(m) ||
    !fresh(m) ||
    m.quote.unit !== 'APR' ||
    m.quote.days ||
    !(m.quote.available > 0)
  )
    return null;
  const q = m.quote;
  const conditional = q.conditional && !q.confirmed && !q.expired;
  const end = Date.parse(q.bonusEnd);
  if (conditional || (q.bonus > 0 && !Number.isFinite(end))) {
    return Number.isFinite(q.base) ? { base: q.base, bonus: 0, duration: 0, baseOnly: true } : null;
  }
  if (!(q.bonus > 0)) return { base: q.rate, bonus: 0, duration: 0 };
  if (!Number.isFinite(q.base) || Math.abs(q.base + q.bonus - q.rate) > 0.025) return null;
  return { base: q.base, bonus: q.bonus, duration: Math.max(0, (end - now) / DAY) };
}

export function projection(amount, days, current, next, costs) {
  const valid = (x, low, high) => Number.isFinite(x) && x >= low && x <= high;
  const validOffer = (x) =>
    x &&
    valid(x.base, -100, 10000) &&
    valid(x.bonus, 0, 10000) &&
    valid(x.duration, 0, 100000) &&
    x.bonus + x.base <= 10000;
  if (
    !valid(amount, 0.01, 1e12) ||
    !Number.isInteger(days) ||
    !valid(days, 1, 3650) ||
    !validOffer(current) ||
    !validOffer(next) ||
    !Array.isArray(costs) ||
    !costs.every((x) => valid(x, 0, 1e12))
  )
    return null;
  const fees = costs.reduce((a, b) => a + b, 0);
  const earned = (q, d) => (amount * (q.base * d + q.bonus * Math.min(q.duration, d))) / 36500;
  const difference = (d) => earned(next, d) - earned(current, d) - fees;
  let breakEven = null;
  // A temporary bonus can expire before the selected horizon. Track the
  // first full profitable day and flag any subsequent reversal.
  let lostAdvantage = false;
  for (let d = 1; d <= days; d++) {
    const net = difference(d);
    if (breakEven == null && net >= -1e-9 && (fees > 0 || net > 1e-9)) breakEven = d;
    if (breakEven && net < -1e-9) lostAdvantage = true;
  }
  return {
    fees,
    before: earned(current, days),
    after: earned(next, days),
    net: difference(days),
    daily: difference(1) + fees,
    breakEven,
    lostAdvantage,
  };
}

const kv = (k, v, c = '') =>
  `<div class="kv"><span>${e(k)}</span><b class="${c}">${e(v)}</b></div>`;
const input = (name, label, value, max = 1e12, min = 0, step = 'any') => `<label class="field">
  <span>${label}</span><input name="${name}" type="number" min="${min}" max="${max}" step="${step}" required value="${value}"></label>`;
const manual = t('Ввести ставку', 'Enter a rate');
function risk(m, price, amount) {
  if (!m) return '';
  return `<div class="compare-risk">${e(m.asset)} · ${e(m.protocol)} · ${e(m.chain)} · ${m.score.toFixed(1)}/10
    ${price?.stale || !price ? `<p class="gold">${t('Цена не подтверждена', 'Price unverified')}</p>` : ''}
    ${m.quote.available < amount ? `<p class="bad">${t('Свободная ликвидность меньше суммы перевода.', 'Free liquidity is below the transfer amount.')}</p>` : ''}
    <button type="button" data-open="${e(m.id)}">${t('Проверить условия вывода', 'Review withdrawal terms')} ↗</button></div>`;
}

export function comparison(db, balance) {
  const form = document.querySelector('#calc');
  const choices = db.markets.filter(
    (m) =>
      !db.state.hidden.includes(m.id) &&
      offer(m) &&
      !isOffPeg(db.prices[m.asset], db.state.alerts.deviation),
  );
  const selector = (key, label) => `<label class="field"><span>${label}</span><select name="${key}">
    <option value="">${manual}</option>
    ${choices.map((m) => `<option value="${e(m.id)}">${e([m.asset, m.protocol, m.chain, marketName(m)].join(' · '))}</option>`).join('')}</select></label>`;
  const out = document.getElementById('comparison');
  out.setAttribute('aria-live', 'polite');
  form.innerHTML =
    input(
      'amount',
      t('Сумма, $', 'Amount, $'),
      balance.free > 0 ? Math.max(0.01, Number(balance.free.toFixed(2))) : 1000,
      1e12,
      0.01,
    ) +
    input('days', t('Срок в днях', 'Days'), 30, 3650, 1, 1) +
    selector('origin', t('Сейчас', 'Current placement')) +
    selector('target', t('После перехода', 'New placement')) +
    input('before', t('База сейчас, % APR', 'Current base, % APR'), 4, 10000, -100) +
    input('after', t('Новая база, % APR', 'New base, % APR'), 6, 10000, -100) +
    `<details class="compare-fees" open><summary>${t('Расходы на переход, $', 'Switching costs, $')}</summary>
      <div class="formgrid">${input('entry', t('Вход', 'Entry'), 0)}${input('swap', t('Обмен', 'Swap'), 0)}
      ${input('cost', t('Комиссии сети', 'Network fees'), 5)}${input('exit', t('Выход', 'Exit'), 0)}</div></details>`;
  const chosen = (key) => choices.find((m) => m.id === form.elements[key].value);
  const report = () => {
    const a = chosen('origin'),
      b = chosen('target');
    const rate = (m, key) => {
      const field = form.elements[key];
      field.readOnly = !!m;
      if (m) {
        const q = offer(m);
        if (q) field.value = q.base;
        return q;
      }
      return { base: field.valueAsNumber, bonus: 0, duration: 0 };
    };
    const old = rate(a, 'before'),
      next = rate(b, 'after');
    const { amount, days, entry, swap, cost, exit } = Object.fromEntries(new FormData(form));
    const result = projection(+amount, +days, old, next, [+entry, +swap, +cost, +exit]);
    if (!form.checkValidity() || !result) {
      out.textContent = t('Проверь значения в полях.', 'Check the supplied values.');
      return;
    }
    const bonus = (q, title) =>
      q.baseOnly
        ? kv(title, t('Учитывается только база', 'Base only'), 'gold')
        : q.bonus > 0
          ? kv(
              title,
              '+' + pct(q.bonus) + ' · ' + fmt(Math.min(+days, q.duration), 1) + t(' дн.', ' days'),
            )
          : '';
    const sameCurrency =
      !(a && b) || ['EURC', 'EURCV'].includes(a.asset) === ['EURC', 'EURCV'].includes(b.asset);
    out.innerHTML =
      bonus(old, t('Текущий бонус', 'Current bonus')) +
      bonus(next, t('Новый бонус', 'New bonus')) +
      kv(t('Доход сейчас', 'Current earnings'), money(result.before)) +
      kv(t('Доход после перехода до расходов', 'New earnings before costs'), money(result.after)) +
      kv(t('Затраты', 'Total costs'), money(result.fees)) +
      kv(
        t('Разница после расходов', 'Net difference'),
        money(result.net),
        result.net > 0 ? 'good' : result.net < 0 ? 'bad' : '',
      ) +
      kv(
        t('Окупаемость в пределах срока', 'Break-even within term'),
        result.breakEven ? dayCount(result.breakEven) : t('Не достигнута', 'Not reached'),
      ) +
      (result.lostAdvantage
        ? `<p class="bad">${t('Преимущество временное. После окончания бонуса результат может стать отрицательным.', 'The advantage is temporary. It may reverse after a bonus expires.')}</p>`
        : '') +
      (a && b && a.score > b.score
        ? `<p class="gold">${t('У нового рынка ниже рейтинг.', 'The new market has a lower rating.')}</p>`
        : '') +
      (!sameCurrency
        ? `<p class="gold">${t('Разные валюты привязки. Изменение курса EUR/USD не учтено.', 'Different peg currencies. EUR/USD fluctuations are excluded.')}</p>`
        : '') +
      risk(a, db.prices[a?.asset], +amount) +
      risk(b, db.prices[b?.asset], +amount);
  };
  form.oninput = () => {
    form.dataset.dirty = 'true';
    report();
  };
  form.onsubmit = (ev) => ev.preventDefault();
  report();
}
