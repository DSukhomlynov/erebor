// Research snapshot, 23 December 2026. These labels document dependencies
// identified in the individual market notes, not live allocation percentages.
import { date, fullDate, esc as e, fmt, money, pct, fresh } from './core.js';
import { t, marketName, translate } from './i18n.js';
import { watchSelector } from './watch-ui.js';

const dependencies = {
  'morpho-v2-050ce30b': ['cbBTC'],
  'morpho-v2-beef0e08': ['cbBTC'],
  'morpho-v2-beef0880': ['cbBTC', 'wstETH', 'WBTC'],
  'morpho-v2-8c106eed': ['cbBTC', 'WBTC'],
  'morpho-v2-beef003c': ['wstETH'],
  'morpho-v2-b576765f': ['kBTC'],
  'morpho-v2-6dc58a0f': ['USDe'],
  'morpho-v2-beeff033': ['USDe'],
  'morpho-v2-beeff249': ['USDe', 'mGLO'],
  'morpho-v2-390c1bb0': ['syrupUSDG'],
  'morpho-v2-8c3250f0': ['weETH'],
  'fluid-35410fb0': ['hBTC'],
  'kamino-lend-d2141a59': ['SOL/BTC'],
  'kamino-lend-546b3c0c': ['SOL/BTC'],
  'kamino-lend-cfced7e4': ['syrupUSDC'],
  'kamino-lend-ca537616': ['ONyc'],
  'sky-d8c4eff5': ['sUSDS'],
  'sky-3637ce7b': ['sUSDS'],
  'sky-aa2d08c0': ['sUSDS'],
  'sky-9f71f0fd': ['SKY'],
  'suilend-44bc96c2': ['PPLUS'],
  'suilend-ffd5fc4e': ['eEARN'],
};
export function sharedExposure(positions) {
  const groups = new Map();
  for (const p of positions) {
    if (!(p.value > 0)) continue;
    for (const label of dependencies[p.id] || []) {
      if (!groups.has(label)) groups.set(label, new Map());
      groups.get(label).set(p.id, p);
    }
  }
  return Array.from(groups, ([label, rows]) => ({ label, rows: [...rows.values()] }))
    .filter(({ rows }) => rows.length > 1)
    .sort((a, b) => b.rows.length - a.rows.length);
}

const kv = (k, v, cl = '') =>
  `<div class="kv"><span>${e(k)}</span><b class="${cl}">${e(v)}</b></div>`;
const localDate = (value) => date(new Date(value * 1000).toISOString());
export function isOffPeg(p, threshold) {
  return !!p && !p.stale && Number.isFinite(p.deviation) && Math.abs(p.deviation) >= threshold;
}
export function chainRisk(m) {
  if (m.kind === 'cex')
    return t(
      'Проверь доступные сети и статус вывода на бирже.',
      'Check supported transfer networks and withdrawal status on the exchange.',
    );
  if (m.chain === 'Ethereum')
    return t(
      'Проверь стоимость газа для входа и выхода, включая обмен.',
      'Check gas for deposits, swaps and withdrawals.',
    );
  if (['Base', 'Arbitrum'].includes(m.chain))
    return t(
      'Уточни доступность сети, путь через мост и сроки выхода в Ethereum.',
      'Check network availability, the bridge route and the time needed to return to Ethereum.',
    );
  return t(
    'Проверь работоспособность сети, токен для комиссий и обратный маршрут вывода.',
    'Check network availability, the gas token and your return route.',
  );
}
export function assetRisk(asset) {
  if (asset === 'USDT0')
    return t(
      'USDT0 зависит от межсетевой инфраструктуры. Сверь адрес контракта и доступность маршрута обмена на USDT.',
      'USDT0 depends on cross-chain infrastructure. Verify the contract and the route back to USDT.',
    );
  if (['EURC', 'EURCV'].includes(asset))
    return t(
      'Ориентир — один евро. Курс EUR/USD влияет на результат в долларах.',
      'The reference is one euro. EUR/USD movements affect returns measured in dollars.',
    );
  if (asset === 'USDe')
    return t(
      'Синтетический доллар. Учитывай риск хеджирования, хранения активов и контрагентов.',
      'Synthetic dollar. Review the risks of hedging, asset custody and counterparties.',
    );
  return t(
    'Проверь обеспечение, доступность погашения и цену обмена на площадке.',
    'Review backing, redemption access and the price obtainable on the venue.',
  );
}

const cause = {
  personal: t('Личная оценка', 'Personal rating'),
  reset: t('Возврат к исходной', 'Restored default'),
  pause: t('Пауза вкладов', 'Deposits paused'),
  liquidity: t('Низкая ликвидность', 'Low liquidity'),
  status: t('Ограничение или неизвестный статус', 'Restricted or unconfirmed'),
  recovered: t('Ограничение снято', 'Restriction cleared'),
  stale: t('Данные устарели', 'Data expired'),
  restore: t('Восстановление копии', 'Backup restored'),
  change: t('Изменение условий', 'Terms changed'),
};

export function historyItems(rows) {
  return (
    rows
      .map(
        (
          x,
        ) => `<div class="rating-line"><span>${e(fullDate(new Date(x.timestamp).toISOString()))}</span>
    <strong>${x.old.toFixed(1)} → ${x.new.toFixed(1)}</strong>
    <small>${e(cause[x.cause])} · ${e(translate(x.source))}</small></div>`,
      )
      .join('') ||
    `<p>${t('С начала наблюдения изменений нет.', 'No changes since tracking began.')}</p>`
  );
}

export function statusDetails(m) {
  if (m.manual || m.kind !== 'defi') return '';
  const q = m.quote;
  if (!fresh(m))
    return kv(
      t('Статус операций', 'Operation status'),
      t('Нет свежих данных', 'No current data'),
      'gold',
    );
  const check = t('Проверь на площадке', 'Check on the platform');
  const locked = t('Пауза', 'Paused');
  const deposits =
    m.status === 'paused' || q.frozen
      ? locked
      : q.supplyUnavailable
        ? t('Сейчас недоступны', 'Currently unavailable')
        : check;
  const withdrawals = q.withdrawPaused
    ? locked
    : q.available === 0
      ? t('Нулевой остаток', 'Zero free liquidity')
      : q.available == null
        ? t('Нет данных об остатке', 'Liquidity unknown')
        : check;
  return (
    kv(t('Вклады', 'Deposits'), deposits, deposits === check ? '' : 'bad') +
    kv(t('Вывод', 'Withdrawals'), withdrawals, q.withdrawPaused || q.available === 0 ? 'bad' : '') +
    (q.statusUnverified
      ? `<p class="warning">${t('Прямая проверка статуса не удалась. Ставка служит ориентиром.', 'Direct status check failed. The rate is for reference only.')}</p>`
      : '')
  );
}

export function marketExtras({ db, id, api }) {
  const m = db.markets.find((x) => x.id === id);
  const form = document.querySelector('#notes');
  if (!m || !form) return;
  const price = !m.manual && db.prices[m.asset],
    q = m.quote;
  const tags = dependencies[m.id] || [];
  const status = statusDetails(m);
  const priceInfo = price
    ? kv(
        `${m.asset} · CoinGecko`,
        `${fmt(price.price, 5)} ${price.currency} (${pct(price.deviation)})`,
        isOffPeg(price, db.state.alerts.deviation) ? 'bad' : price.stale ? 'dim' : '',
      ) +
      kv(
        price.stale ? t('Цена устарела', 'Stale price') : t('Дата цены', 'Price as of'),
        localDate(price.timestamp),
      )
    : '';
  const extra = [
    q?.minAmount != null ? kv(t('Минимум', 'Minimum'), fmt(q.minAmount) + ' ' + m.asset) : '',
    q?.maxAmount != null
      ? kv(
          t('Лимит продукта или акции', 'Product or campaign cap'),
          fmt(q.maxAmount) + ' ' + m.asset,
        )
      : '',
    q?.promoDays ? kv(t('Срок акции, дней', 'Promotion length, days'), q.promoDays) : '',
    q?.localDelta
      ? kv(
          t('Источник изменения за сутки', '24h change source'),
          t('Часовая история на ПК', 'Local hourly history'),
        )
      : '',
    q?.localAverage
      ? kv(
          t('Источник среднего за 30 дней', '30-day average source'),
          t('Часовая история на ПК', 'Local hourly history'),
        )
      : '',
    status,
  ].join('');
  if (extra) document.querySelector('#sheet .detail')?.insertAdjacentHTML('beforeend', extra);
  form.insertAdjacentHTML(
    'beforebegin',
    `
    <section class="detail risk-data">
      ${m.manual ? '' : kv(t('Дата обзора', 'Review date'), t('23 декабря 2026', '23 December 2026'))}
      ${m.kind === 'cex' && !m.manual ? `<p>${t('Балл относится к бирже. Условия конкретного продукта проверяются отдельно.', 'The rating applies to the venue. Check the individual product terms separately.')}</p>` : ''}
      ${priceInfo}
      <p><b>${e(m.asset)}</b> · ${assetRisk(m.asset)}</p>
      <p><b>${e(m.kind === 'cex' ? m.protocol : m.chain)}</b> · ${chainRisk(m)}</p>
      ${tags.length ? kv(t('Зависимости по обзору', 'Dependencies at review'), tags.join(' · ')) : ''}
      <details id="rating-audit"><summary>${t('История рейтинга', 'Rating history')}</summary><div></div></details>
    </section>`,
  );
  form.insertAdjacentHTML('afterbegin', watchSelector(m, db.state));
  const history = document.querySelector('#rating-audit');
  history.ontoggle = async () => {
    if (!history.open || history.dataset.loaded) return;
    const container = history.querySelector('div');
    container.textContent = t('Загрузка…', 'Loading…');
    try {
      const data = await api('ratings/' + encodeURIComponent(id));
      container.innerHTML = historyItems(data.history);
      history.dataset.loaded = '1';
    } catch {
      container.textContent = t('Не удалось загрузить историю.', 'Could not load rating history.');
    }
  };
}

export function sharedCard(db, positions) {
  const groups = sharedExposure(positions);
  const index = new Map(db.markets.map((m) => [m.id, m]));
  return `<section class="card" id="dependencies"><h2>${t('Общие зависимости', 'Shared dependencies')}</h2>
    ${
      groups
        .map(
          ({ label, rows }) => `<details open><summary>${e(label)} · ${rows.length}</summary>
      ${rows.map((p) => `<button class="risk-link" data-open="${e(p.id)}">${e(p.asset + ' · ' + p.chain + ' · ' + marketName(index.get(p.id) || p))} ↗</button>`).join('')}</details>`,
        )
        .join('') ||
      `<p>${t('Для текущих позиций совпадений в справочнике нет.', 'No matches in the reference data for your current holdings.')}</p>`
    }
    <p>${t('Частичный список залогов и общих продуктов на 23.12.2026. Состав хранилищ может меняться. Отсутствие совпадения не доказывает независимость.', 'Partial list of collateral and shared products as of 23 Dec 2026. Vault allocations can change. A missing match does not imply independent risk.')}</p></section>`;
}

export function priceCard(db) {
  const symbols = [...new Set(db.markets.filter((m) => !m.manual).map((m) => m.asset))];
  const threshold = db.state.alerts.deviation;
  const rank = (s) =>
    isOffPeg(db.prices[s], threshold) ? -1 : ['USDC', 'USDT', 'USDT0'].includes(s) ? 0 : 1;
  symbols.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b));
  const priority = symbols.filter((s) => rank(s) < 1);
  const listing = (s) => {
    const p = db.prices[s];
    if (!p) return kv(s, t('Нет данных', 'No data'), 'dim');
    const risk = isOffPeg(p, threshold);
    return `<div class="peg-line ${p.stale ? 'dim' : ''}">
      <b>${e(s)}</b><span>${fmt(p.price, 5)} ${e(p.currency)}</span>
      <span class="${risk ? 'bad' : p.stale ? 'dim' : 'good'}">${pct(p.deviation)}</span>
      <small>${p.stale ? t('Устарело · ', 'Stale · ') : ''}${localDate(p.timestamp)}</small></div>`;
  };
  return `<section class="card" id="peg-data"><h2>${t('Контроль привязки', 'Peg monitor')}</h2>
  <p>CoinGecko · ${t('порог отклонения', 'deviation threshold')} ±${pct(threshold)}</p>
  ${priority.map(listing).join('')}
  <details><summary>${t('Остальные активы', 'Other assets')} · ${symbols.length - priority.length}</summary>
    ${symbols
      .filter((s) => rank(s) > 0)
      .map(listing)
      .join('')}</details>
  <p>${t('Ориентир по активу в целом. Цена в конкретной сети может отличаться. Переоценка портфеля остаётся ручной.', 'Asset-wide reference. A specific network may trade at a different price. Portfolio valuations stay manual.')}</p></section>`;
}

export function summaryStrip(db, ledger) {
  const impacted = Object.entries(db.prices)
    .filter(([, p]) => isOffPeg(p, db.state.alerts.deviation))
    .map(([asset]) => asset);
  const headline = ledger.count
    ? `<a href="#wallet" class="quick-balances">
    ${[
      [t('Свободно', 'Available'), money(ledger.free)],
      [
        t('Прогноз на 30 дней', '30-day estimate') + (ledger.incomplete ? ' *' : ''),
        money(ledger.month),
      ],
      [t('Результат за всё время', 'All-time result'), money(ledger.profit)],
    ]
      .map(([k, v]) => `<div><small>${e(k)}</small><b>${e(v)}</b></div>`)
      .join('')}
    ${ledger.incomplete ? `<small class="warning">${t('* Данные неполные. Проверь ставки и оценку позиций.', '* Incomplete data. Check rates and position values.')}</small>` : ''}</a>`
    : '';
  return (
    headline +
    (impacted.length
      ? `<a class="peg-alert" href="#analytics">${t('Отклонение цены от привязки', 'Peg deviation')} · ${e(impacted.join(' · '))} →</a>`
      : '')
  );
}
