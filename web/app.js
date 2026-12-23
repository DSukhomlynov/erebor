import {
  esc as e,
  link,
  fmt,
  pct,
  money,
  compact,
  date,
  tier,
  priority,
  displayRate,
  fresh,
  eligible,
  selectRows,
  defaults,
  compare,
  chartStats,
  exposures,
} from './core.js';
import { icon as i, mark } from './icons.js';
import { ledgerSummary, renderLedger, validateEntries, computeLedger } from './ledger.js';

const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const token = $('meta[name="erebor"]').content,
  root = $('#main'),
  sheet = $('#sheet');
const sections = {
  markets: 'Обзор ставок',
  wallet: 'Портфель',
  analytics: 'Аналитика',
  settings: 'Настройки',
};
const tabs = { defi: 'DeFi', cex: 'Биржи', stars: 'Избранное', bonus: 'Бонусы', hidden: 'Скрытые' };
let previousSync = 0;
let db,
  page = '',
  filters = defaults(),
  busy = false,
  preselect = '',
  pendingRefresh = false,
  delay,
  drawer = '',
  chartReq = 0;
const all = () => db.markets,
  prefs = () => db.state,
  byId = (id) => all().find((m) => m.id === id);
const isStar = (id) => prefs().stars.includes(id);
function toast(text) {
  clearTimeout(delay);
  $('#toast').textContent = text;
  $('#toast').classList.add('show');
  delay = setTimeout(() => $('#toast').classList.remove('show'), 4200);
}
async function api(name, payload) {
  const req = await fetch('/api/' + name, {
    method: payload ? 'POST' : 'GET',
    cache: 'no-store',
    headers: { 'X-Erebor': token, 'Content-Type': 'application/json' },
    body: payload ? JSON.stringify(payload) : undefined,
  });
  const result = await req.json();
  if (!req.ok) throw Error(result.error || 'Сервер недоступен');
  return result;
}
async function save(patch, backup = null) {
  if (busy) {
    toast('Подожди, сохраняю предыдущую операцию');
    return false;
  }
  busy = true;
  try {
    const next = { ...prefs(), ...patch };
    if (!validateEntries(next.entries)) throw Error('В портфеле есть некорректные операции');
    await api(backup ? 'restore' : 'save', {
      rev: db.rev,
      state: next,
      ...(backup ? { history: backup.history, format: backup.format } : {}),
    });
    db = await api('state');
    render();
    return true;
  } catch (err) {
    toast(err.message);
    return false;
  } finally {
    busy = false;
  }
}
function clock() {
  const { running, offline, lastError } = db.sync,
    last = db.runs[0];
  const color = running ? 'gold' : !offline && !lastError && last?.count ? 'good' : 'dim';
  const label = offline
    ? 'Офлайн'
    : running
      ? 'Обновление…'
      : lastError
        ? 'Ошибка'
        : last
          ? 'Проверка в ' + date(last.at, true)
          : 'Нет проверок';
  $('#syncInfo').innerHTML = `<span class="dot ${color}"></span>${label}`;
  $('#refresh').innerHTML = i('refresh', 16) + '<span>Обновить</span>';
  $('#refresh').disabled = running || offline;
  $('#refresh').classList.toggle('spin', running);
  $('#refresh').title = offline ? 'Запущено в режиме --offline' : 'Проверить все источники';
  $('#refresh').setAttribute('aria-label', 'Обновить ставки');
}
async function refresh() {
  try {
    const sync = await api('refresh', {});
    db.sync = sync;
    clock();
    if (!sync.started && !sync.running)
      toast('Повторное обновление будет доступно через 30 секунд после запуска.');
  } catch (err) {
    toast(err.message);
  }
}
async function poll() {
  if (!db || busy) return;
  try {
    const sync = await api('sync'),
      before = db.sync;
    if ((before.running && !sync.running) || (sync.lastStart !== before.lastStart && !sync.running))
      pendingRefresh = true;
    db.sync = sync;
    clock();
    const aging =
      Date.now() - previousSync > 60000 &&
      all().some((m) => {
        const q = m.quote;
        return (
          q &&
          ((!q.stale && Date.now() - Date.parse(q.at) > (m.manual ? 86400000 : 5400000)) ||
            (q.bonusEnd && !q.expired && Date.now() > Date.parse(q.bonusEnd)))
        );
      });
    if (
      (pendingRefresh || aging) &&
      !$('dialog[open]') &&
      !['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)
    ) {
      const next = await api('state');
      if (busy || $('dialog[open]')) return;
      const completed = pendingRefresh;
      previousSync = Date.now();
      db = next;
      pendingRefresh = false;
      render();
      if (completed)
        toast(
          db.runs[0]?.count
            ? 'Обновлено ставок — ' + db.runs[0].count
            : 'Нет свежих данных. Сохранены последние значения.',
        );
    }
  } catch {
    $('#syncInfo').textContent = 'Нет связи с сервером';
  }
}
function navigate(dest) {
  if (sheet.open) sheet.close();
  if (location.hash === '#' + dest) route();
  else location.hash = dest;
}
function route() {
  if (!db) return;
  if (sheet.open) sheet.close();
  $('.ld-dialog')?.close();
  const name = location.hash.slice(1);
  page = Object.hasOwn(sections, name) ? name : 'markets';
  window.scrollTo(0, 0);
  render();
}
function render() {
  document.title = sections[page] + ' · EREBOR';
  $('#nav').innerHTML = Object.entries(sections)
    .slice(0, 3)
    .map(
      ([k, v]) =>
        `<a href="#${k}" ${page === k ? 'aria-current="page"' : ''}>${i(k, 17)}${k === 'markets' ? 'Рынки' : v}</a>`,
    )
    .join('');
  $('#settings').innerHTML = i('settings', 19);
  clock();
  if (page === 'markets') overview();
  else if (page === 'wallet') {
    if (!$('#ledger')) root.innerHTML = `<h1>Портфель</h1><div id="ledger"></div>`;
    const id = preselect;
    preselect = '';
    renderLedger($('#ledger'), {
      markets: all(),
      entries: prefs().entries,
      preselect: id,
      save: (entries) => save({ entries }),
      toast,
      openMarket: showMarket,
    });
  } else if (page === 'analytics') analytics();
  else settings();
}
function overview() {
  const summary = ledgerSummary(all(), prefs().entries);
  const favs = prefs().stars.length;
  root.innerHTML = `<section class="hero">
    <div class="overline"><span></span>СТЕЙБЛКОИНЫ</div>
    <h1>Обзор ставок</h1>
    <div class="numbers"><button data-goto="settings"><strong>${all().filter(fresh).length}<small> / ${all().length}</small></strong>Обновлено</button>
    <button data-go="best"><strong>${all().filter((m) => m.kind === 'defi' && eligible(m) && m.score >= 8).length}</strong>Tier 1 · DeFi</button>
    <button data-goto="wallet"><strong>${summary.count ? money(summary.balance) : '—'}</strong>Портфель ${i('right', 13)}</button></div></section>
    <section class="book">
    <div class="bookhead"><div class="tabs">${Object.entries(tabs)
      .filter(([k]) => k !== 'hidden' || prefs().hidden.length)
      .map(
        ([k, v]) =>
          `<button data-tab="${k}" aria-pressed="${filters.tab === k}">${i({ defi: 'diamond', cex: 'bank', stars: 'star', bonus: 'gift', hidden: 'eye' }[k], 16)}${v}${k === 'stars' && favs ? '<small>' + favs + '</small>' : ''}</button>`,
      )
      .join('')}</div>
    <button class="btn subtle add" data-go="add" aria-label="Добавить рынок">${i('plus', 16)}Добавить рынок</button></div>
    <div class="controls">
      <label class="search">${i('search', 17)}<input id="query" type="search" aria-label="Поиск по рынкам" placeholder="Площадка, сеть или монета" value="${e(filters.search)}" autocomplete="off"></label>
      <div class="chips">${['', ...priority].map((a) => `<button aria-pressed="${filters.asset === a}" data-asset="${a}">${a ? mark(a, true) + a : 'Все'}</button>`).join('')}</div>
      ${filters.tab !== 'cex' ? `<select class="narrow" id="network" aria-label="Сеть">${options(['', ...unique('chain')], filters.chain, 'Все сети')}</select>` : ''}
      <button class="btn filter" data-go="filters">${i('filters', 17)} Фильтры${filterCount() ? '<b>' + filterCount() + '</b>' : ''}</button>
      <select class="onmobile" id="sortMobile" aria-label="Сортировка">${named({ score: 'По рейтингу', rate: 'По ставке', available: 'По остатку', delta: 'За сутки' }, filters.sort)}</select>
    </div><div id="results"></div></section>`;
  $('#query').oninput = (ev) => {
    filters.search = ev.target.value;
    rows();
  };
  if ($('#network'))
    $('#network').onchange = (ev) => {
      filters.chain = ev.target.value;
      rows();
    };
  $('#sortMobile').onchange = (ev) => {
    filters.sort = ev.target.value;
    filters.dir = -1;
    rows();
  };
  rows();
}
const options = (a, val, blank) =>
  a
    .map((s) => `<option value="${e(s)}" ${s === val ? 'selected' : ''}>${e(s || blank)}</option>`)
    .join('');
const named = (o, v) =>
  Object.entries(o)
    .map(([k, l]) => `<option value="${e(k)}" ${v === k ? 'selected' : ''}>${e(l)}</option>`)
    .join('');
function unique(k) {
  return [
    ...new Set(
      all()
        .filter((m) => !['cex', 'defi'].includes(filters.tab) || filters.tab === m.kind)
        .map((m) => m[k]),
    ),
  ].sort();
}
function filterCount() {
  const d = defaults(filters.tab);
  return (
    ['protocol', 'min', 'rate', 'unit', 'liq', 'term', 'scope'].filter((k) => filters[k] !== d[k])
      .length + (filters.asset && !priority.includes(filters.asset) ? 1 : 0)
  );
}
function sortBtn(k, v) {
  return `<button data-sort="${k}" class="sort ${k === filters.sort ? 'selected' : ''}">${v} ${k === filters.sort ? i(filters.dir === -1 ? 'down' : 'up', 14) : ''}</button>`;
}
function score(m) {
  return m.score == null
    ? '—'
    : `<span class="score ${tier(m.score)}">${i('shield', 14)}${m.score.toFixed(1)}</span>`;
}
function star(m) {
  const on = isStar(m.id);
  return `<button class="star ${on ? 'gold' : ''}" data-star="${e(m.id)}" aria-label="${on ? 'Убрать из избранного' : 'В избранное'} · ${e(m.protocol)} ${e(m.asset)}" aria-pressed="${on}">${i('star', 18, on)}</button>`;
}
function rateCell(m) {
  const q = m.quote;
  if (!q) return '<span class="dim">—</span><small>На площадке</small>';
  let parts =
    q.bonus > 0
      ? `${fmt(q.base)} + ${fmt(q.bonus)}${q.possible != null ? '*' : ''}`
      : q.days
        ? `Среднее · ${q.days} дн.`
        : '';
  if (q.stale) parts = q.snapshot ? 'Архив · ' + date(q.at).split(',')[0] : 'Устарело';
  else if (m.indicative || q.indicative) parts = 'Ориентир';
  else if (q.conditional && m.kind === 'cex') parts = 'По условиям';
  else if (m.manual) parts = 'Вручную';
  const cap = q.possible != null || (q.conditional && !q.confirmed);
  return `<strong class="yield ${q.stale || m.blocked ? 'dim' : 'good'}">${cap ? '<small>до&nbsp;</small>' : ''}${pct(displayRate(m))}</strong> <span class="unit">${e(q.unit)}</span>${parts ? `<small>${parts}</small>` : ''}`;
}
function deltaCell(q) {
  if (!q || q.stale || !Number.isFinite(q.delta24)) return '<span class="dim">—</span>';
  const v = q.delta24;
  return `<span class="${v > 0.004 ? 'good' : v < -0.004 ? 'bad' : 'dim'}">${v > 0.004 ? '+' : ''}${fmt(Math.abs(v) < 0.005 ? 0 : v)}</span>`;
}
function rows() {
  const data = selectRows(all(), prefs(), filters);
  const cex = filters.tab === 'cex',
    mixed = ['bonus', 'stars', 'hidden'].includes(filters.tab);
  const visible =
    filters.scope === 'rated'
      ? 'Рейтинг от 6.0 · без пауз'
      : filters.scope === 'live'
        ? 'Только свежие · от 6.0'
        : filters.scope === 'risk'
          ? 'Требуют проверки'
          : 'Все рейтинги';
  $('#results').innerHTML =
    `<div class="statusline"><span>${data.length} из ${all().filter((m) => !['defi', 'cex'].includes(filters.tab) || m.kind === filters.tab).length} <span class="largeOnly">· ${visible} · ${filters.term === 'flex' ? 'Гибкие и особые' : filters.term === 'fixed' ? 'Срочные' : 'Все сроки'}</span></span>
    <button data-go="reset">${filters.scope === 'rated' ? 'Все рынки' : 'Сбросить фильтры'}</button></div>
    ${
      data.length
        ? `<div class="table ${cex ? 'is-cex' : ''}">
    <div class="tr th"><div>${sortBtn('protocol', 'Площадка')}</div><div>${sortBtn('asset', 'Актив')}</div>
      <div>${sortBtn('rate', 'Ставка')}</div>${cex ? '<div class="limits">Лимиты и условия</div>' : `<div class="day">${sortBtn('delta', '24 ч, п. п.')}</div><div class="month">${sortBtn('avg', '30 дней')}</div><div class="avail">${sortBtn('available', mixed ? 'Остаток / лимит' : 'Свободно')}</div>`}
      <div>${sortBtn('score', 'Рейтинг')}</div><div></div></div>
    ${data
      .map((m) => {
        const q = m.quote,
          limit = e(q?.limit || m.limit || 'Лимит не подтверждён');
        const desc =
          m.status === 'paused'
            ? 'Пауза вкладов'
            : m.status === 'check'
              ? 'Проверить'
              : m.term
                ? m.term + ' дн.'
                : '';
        return `<div class="tr row" data-row="${e(m.id)}">
        <div class="platform">${mark(m.protocol)}<div><button data-open="${e(m.id)}" class="textlink">${e(m.protocol)}</button><small title="${e(m.market)}">${e(m.market)}</small></div></div>
        <div class="asset"><div>${mark(m.asset, true)}${e(m.asset)}</div><small>${e(m.kind === 'cex' ? (m.term ? m.term + ' дн.' : 'Гибкий') : m.chain)}</small></div>
        <div class="rate">${rateCell(m)}</div>
        ${cex ? `<div class="limits">${limit}</div>` : `<div class="day">${deltaCell(q)}</div><div class="month">${pct(q?.avg30)}</div><div class="avail">${m.kind === 'cex' ? limit : compact(q?.available)}</div>`}
        <div class="rating">${score(m)}${desc ? `<small class="${m.blocked ? 'bad' : 'gold'}">${desc}</small>` : ''}</div><div class="pin">${star(m)}</div>
      </div>`;
      })
      .join('')}</div>`
        : `<div class="nores">${i(filters.tab === 'stars' ? 'star' : 'search', 32)}<h3>${filters.tab === 'stars' && !prefs().stars.length ? 'Здесь появятся избранные рынки' : 'Нет подходящих предложений'}</h3><p>${filters.tab === 'stars' && !prefs().stars.length ? 'Нажми на звезду возле ставки, чтобы добавить её сюда.' : 'Попробуй выбрать другую монету или сбросить фильтры.'}</p><button class="btn" data-go="clear">К обзору</button></div>`
    }
    <p class="explain">${cex ? 'Ограничения зависят от региона, суммы и статуса клиента. Уточняй доступность в личном кабинете.' : '* Бонус требует проверки. До подтверждения в портфеле учитывается только база. Прочерк означает отсутствие данных. Изменение за 24 часа и среднее за 30 дней учитывают награды площадки.'} APR и APY сортируются раздельно.</p>`;
}
function modal(title, body, wide = false) {
  drawer = '';
  chartReq++;
  sheet.className = wide ? 'wide' : '';
  sheet.innerHTML = `<header class="sheetHead"><h2 id="sheetTitle">${e(title)}</h2><button class="square btn" data-go="close" aria-label="Закрыть">${i('close')}</button></header>${body}`;
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop = 0;
}
function field(name, label, inner) {
  return `<label class="field"><span>${e(label)}</span><select name="${name}">${inner}</select></label>`;
}
function inp(name, label, value = '', type = 'text', extra = '') {
  return `<label class="field"><span>${e(label)}</span><input name="${name}" value="${e(value)}" type="${type}" ${extra}></label>`;
}
function openFilters() {
  const f = filters;
  modal(
    'Фильтры',
    `<form id="filters"><div class="formgrid">
    ${['asset', 'protocol', 'chain'].map((k, n) => field(k, ['Актив', 'Площадка', 'Сеть'][n], options(['', ...unique(k)], f[k], 'Все'))).join('')}
    ${field('unit', 'Тип ставки', options(['', 'APR', 'APY'], f.unit, 'APR и APY'))}
    ${inp('min', 'Мин. рейтинг', f.min, 'number', 'min="1" max="10" step=".1" placeholder="1.0 – 10.0"')}
    ${inp('rate', 'Мин. ставка без условных бонусов, %', f.rate, 'number', 'min="0" step=".01"')}
    ${field('scope', 'Доступность', named({ rated: 'От 6.0, без пауз', all: 'Все рынки', live: 'Свежие, от 6.0', risk: 'Требуют проверки' }, f.scope))}
    ${field('term', 'Срок', named({ flex: 'Гибкие и особые', fixed: 'Только срочные', all: 'Все сроки' }, f.term))}
    ${f.tab === 'cex' ? '' : inp('liq', 'Свободно от, $', f.liq, 'number', 'min="0" step="1"')}
    </div><p>Особые срочные предложения имеют рейтинг от 7.0 и опубликованный APR минимум на 3 п. п. выше лучшей гибкой ставки по тому же активу в разделе. Лимиты проверь отдельно.</p>
    <div class="actions"><button type="button" class="btn" data-go="resetForm">Сбросить</button><button class="btn primary">Применить</button></div></form>`,
  );
  $('#filters').onsubmit = (ev) => {
    ev.preventDefault();
    filters = { ...filters, ...Object.fromEntries(new FormData(ev.target)) };
    sheet.close();
    overview();
  };
}

function section(name, txt) {
  return `<section class="detail"><h3>${e(name)}</h3>${txt}</section>`;
}
function kv(a, b) {
  return `<div class="kv"><span>${e(a)}</span><b>${e(b)}</b></div>`;
}
function graph(points, days, external) {
  const { data, min, max, avg } = chartStats(points, days);
  if (data.length < 2)
    return `<p>Пока ${data.length ? 'одно наблюдение' : 'нет точек'} за выбранный период. История пополняется при обновлениях.</p>`;
  const spread = max - min || 1,
    t0 = Date.parse(data[0].at),
    t1 = Date.parse(data.at(-1).at);
  const coords = data.map((p) => [
    10 + (460 * (Date.parse(p.at) - t0)) / Math.max(1, t1 - t0),
    max === min ? 64 : 112 - (96 * (p.rate - min)) / spread,
  ]);
  let gaps = 0;
  const line = coords
    .map(([x, y], n) => {
      const gap =
        n > 0 && Date.parse(data[n].at) - Date.parse(data[n - 1].at) > (external ? 40 : 1.6) * 3600000;
      if (gap) gaps++;
      return (!n || gap ? 'M' : 'L') + x.toFixed(2) + ' ' + y.toFixed(2);
    })
    .join(' ');
  return `<svg role="img" aria-label="Ставка от ${pct(min)} до ${pct(max)}" viewBox="0 0 484 130" class="chart">
    <path d="M10 16H470M10 64H470M10 112H470" stroke="var(--line)" fill="none" stroke-dasharray="5 4"/>
    <path d="${line}" stroke="var(--green)" stroke-width="2.2" stroke-linejoin="round" fill="none"/>
    ${coords.map(([x, y], n) => `<circle cx="${x}" cy="${y}" r="${data.length < 90 ? 3 : 1.2}" fill="var(--green)"><title>${date(data[n].at)} · ${pct(data[n].rate)}</title></circle>`).join('')}</svg>
    <div class="spread muted"><span>${date(data[0].at)}</span><span>${date(data.at(-1).at)}</span></div>
    <div class="stats"><div>Мин.<b>${pct(min)}</b></div><div>Средняя<b>${pct(avg)}</b></div><div>Макс.<b>${pct(max)}</b></div></div>
    <small>${external ? 'Дневные данные DefiLlama' : 'Локальные замеры'} · ${data.length} точек${gaps ? ' · есть пропуски' : ''}. Ставки с учётом опубликованных наград.</small>`;
}
async function showChart(m) {
  const req = ++chartReq;
  let series;
  try {
    series = await api('chart/' + encodeURIComponent(m.id));
  } catch {
    if (req === chartReq && $('#chart')) $('#chart').textContent = 'Источник истории не ответил.';
    return;
  }
  if (req !== chartReq || !$('#chart')) return;
  const local = series.local.filter((r) => r.unit === m.quote?.unit);
  let external = series.remote.length > 1,
    days = 30;
  function draw() {
    $('#chart').innerHTML =
      `<div class="spread"><div class="segments">${[1, 7, 30].map((n) => `<button data-days="${n}" class="${days === n ? 'active' : ''}">${n === 1 ? '24 ч' : n + ' дн.'}</button>`).join('')}</div>
    ${series.remote.length > 1 ? `<button id="sourceSwitch" class="gold smallLink">${external ? 'Локальная история' : 'Данные DefiLlama'}</button>` : ''}</div>
    ${graph(external ? series.remote : local, days, external)}${series.warning ? '<small>' + e(series.warning) + '</small>' : ''}`;
    $$('[data-days]').forEach(
      (b) =>
        (b.onclick = () => {
          days = +b.dataset.days;
          if (days === 1) external = false;
          else if (series.remote.length > 1 && local.length < 2) external = true;
          draw();
        }),
    );
    if ($('#sourceSwitch'))
      $('#sourceSwitch').onclick = () => {
        external = !external;
        if (days === 1 && external) days = 7;
        draw();
      };
  }
  draw();
}
function showMarket(id) {
  const m = byId(id);
  if (!m) return;
  const q = m.quote,
    note = prefs().notes[id] || {},
    def = m.kind === 'defi';
  const checks = m.blocked
    ? m.status === 'paused'
      ? 'Площадка приостановила вклады.'
      : 'Проверь доступность вкладов и вывода на площадке.'
    : q?.stale
      ? 'Архив или пропущено обновление. Сверь ставку перед размещением.'
      : !q
        ? 'Нет автоматического подтверждения ставки. Перейди на площадку.'
        : '';
  const factors = String(m.factors || '');
  modal(
    m.asset + ' · ' + m.protocol,
    `<div class="spread"><div class="muted">${e(m.market)} · ${e(m.chain)}</div>${star(m)}</div>
    ${checks ? `<p class="warning">${checks}</p>` : ''}
    <div class="quoteCard"><div>${rateCell(m)}</div>${score(m)}</div>
    <div class="actions compact-actions"><a class="btn primary" rel="noopener noreferrer" target="_blank" href="${link(m.url)}">Открыть источник ${i('exit', 15)}</a>
    <button class="btn" data-go="position">${i('plus', 14)}В портфель</button></div>
    ${section(
      'Условия',
      `${
        q
          ? kv('Источник', q.source) +
            kv(q.snapshot ? 'Снимок' : 'Проверено', date(q.at)) +
            kv('Период', q.days ? 'Среднее за ' + q.days + ' дн.' : 'Текущая ставка') +
            (Number.isFinite(q.base) ? kv('Базовая ставка', pct(q.base)) : '') +
            (q.bonus > 0
              ? kv('Награды ' + (q.reward || ''), '+' + fmt(q.bonus) + ' п. п.') +
                kv('Действуют до', q.bonusEnd ? date(q.bonusEnd) : 'Срок не указан')
              : '') +
            (q.conditional && def ? kv('Без неподтверждённых бонусов', pct(q.rate)) : '') +
            (q.expired ? '<p>Акция завершена. Бонус исключён.</p>' : '') +
            (q.indicative || m.indicative
              ? '<p class="warning">Ориентир рынка займов. Начисления клиента могут отличаться.</p>'
              : '') +
            (q.conditional && !def
              ? '<p>Повышенная ставка доступна при выполнении условий площадки.</p>'
              : '')
          : ''
      }
    ${!def || m.limit ? kv('Лимит', q?.limit || m.limit || 'Уточни на бирже') : ''}
    ${kv('Срок', m.term ? m.term + ' дн.' : 'Гибкий')}
    ${def ? kv('Объём / TVL', compact(q?.volume)) + kv('Свободно для вывода', q?.available == null ? 'Нет данных' : money(q.available)) : ''}
    ${q?.liquiditySource ? kv('Источник остатка', q.liquiditySource) : ''}
    ${m.assetAddress ? `<details><summary>Идентификатор актива</summary><code>${e(m.assetAddress)}</code>${m.vaultAddress ? '<p>Хранилище</p><code>' + e(m.vaultAddress) + '</code>' : ''}</details>` : ''}`,
    )}
    ${q ? section('История ставок', '<div id="chart">Загружаю историю…</div>') : ''}
    ${section(
      'Риски и оценка',
      `<p>${e(m.risk)}</p>
      ${m.dynamic ? kv('Оценка с учётом вывода', m.dynamic) : ''}
      ${kv('Исходный рейтинг', m.editorial != null ? m.editorial.toFixed(1) + ' / 10' : 'Не оценён')}
      ${factors.length === 4 ? ['История · 30%', 'Вывод · 30%', 'Прозрачность · 20%', 'Независимость · 20%'].map((s, k) => kv(s, factors[k] + ' / 10')).join('') : ''}
      ${m.infoUrl ? `<a href="${link(m.infoUrl)}" target="_blank" rel="noreferrer">Подробнее об условиях ${i('exit', 14)}</a>` : ''}
      <p>Рейтинг отражает экспертную оценку на дату исследования. Статус и остаток проверяются отдельно. Влияние общего залога и потери привязки сохраняется.</p>`,
    )}
    <form id="notes" class="detail">
      ${q?.conditional && def && !q.expired ? `<label class="check"><input type="checkbox" name="eligible" ${q.confirmed ? 'checked' : ''}> Я проверил доступность этих наград для своей позиции</label><p>До подтверждения в прогнозе используется база. Для учёта бонуса нужен известный срок действия.</p>` : ''}
      ${inp('score', 'Моя оценка', note.score, 'number', 'step=".1" min="1" max="10" placeholder="Оставь пустым для исходной оценки"')}
      <label class="field"><span>Личная заметка</span><textarea name="note" maxlength="1200" rows="3">${e(note.note)}</textarea></label>
      <button class="btn primary">Сохранить</button>
    </form>
    <div class="actions">${m.manual ? '<button class="btn" data-go="edit">Изменить ставку</button>' : ''}
    <button class="btn" data-go="hide">${prefs().hidden.includes(id) ? 'Вернуть рынок' : 'Скрыть рынок'}</button></div>`,
    true,
  );
  drawer = id;
  if (q) showChart(m);
  $('#notes').onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const item = {
      score: fd.get('score') ? +fd.get('score') : null,
      note: fd.get('note').trim(),
      eligible: fd.has('eligible'),
      campaign: q?.campaign || '',
    };
    if (await save({ notes: { ...prefs().notes, [id]: item } })) {
      sheet.close();
      toast('Сохранено на этом компьютере');
    }
  };
}
function addMarket(old = {}) {
  modal(
    old.id ? 'Изменить рынок' : 'Добавить рынок',
    `<form id="editMarket">
    <p>По ссылке можно найти подключённый рынок. Для остальных площадок ставку можно ввести вручную. Используй публичный URL без ключей и личных параметров.</p>
    ${inp('url', 'Ссылка на продукт', old.url, 'url', 'required maxlength="1000" placeholder="https://"')}
    ${!old.id ? '<button type="button" class="btn" id="find">Найти в каталоге</button>' : ''}
    <div class="formgrid">
    ${field('kind', 'Раздел', named({ defi: 'DeFi', cex: 'Биржи' }, old.kind))}
    ${inp('protocol', 'Площадка', old.protocol, 'text', 'required maxlength="80"')}
    ${inp('asset', 'Монета', old.asset, 'text', 'required maxlength="20"')}
    ${inp('chain', 'Сеть', old.chain, 'text', 'maxlength="70" placeholder="Ethereum"')}
    ${inp('market', 'Продукт', old.market, 'text', 'required maxlength="100"')}
    ${inp('score', 'Мой рейтинг', old.score, 'number', 'min="1" max="10" required step=".1"')}
    ${inp('base', 'Базовый APR, %', old.id ? old.rate - old.bonus : '', 'number', 'min="0" max="10000" step="any" required')}
    ${inp('bonus', 'Бонус, п. п.', old.bonus ?? 0, 'number', 'min="0" step="any" max="10000"')}
    ${inp('reward', 'Токен награды', old.reward, 'text', 'maxlength="40"')}
    ${inp('bonusEnd', 'Последний день бонуса', old.bonusEnd?.slice(0, 10), 'date')}
    ${inp('term', 'Срок в днях · 0 для гибких', old.term ?? 0, 'number', 'min="0" max="3650" required')}
    ${inp('limit', 'Лимит', old.limit, 'text', 'maxlength="160"')}</div>
    <p id="formError" class="bad"></p><button class="btn primary">Сохранить вручную</button></form>`,
  );
  const form = $('#editMarket');
  if ($('#find'))
    $('#find').onclick = () => {
      const url = form.elements.url.value
        .trim()
        .replace(/[?#].*$/, '')
        .replace(/\/$/, '')
        .toLowerCase();
      const found = all().filter(
        (m) =>
          m.url.toLowerCase().split(/[?#]/)[0].replace(/\/$/, '') === url ||
          (m.vaultAddress && url.includes(m.vaultAddress.toLowerCase())) ||
          (m.poolId && url.includes(m.poolId)),
      );
      if (found.length === 1) showMarket(found[0].id);
      else if (found.length > 1)
        modal(
          'Рынки по ссылке',
          found
            .map(
              (m) =>
                `<button class="listitem" data-open="${e(m.id)}">${e(m.asset + ' · ' + m.market + ' · ' + m.chain)} ${i('right')}</button>`,
            )
            .join(''),
        );
      else $('#formError').textContent = 'Совпадений нет. Заполни параметры вручную.';
    };
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const v = Object.fromEntries(new FormData(form));
    const err = $('#formError');
    if (link(v.url) === '#') {
      err.textContent = 'Нужна ссылка HTTPS';
      return;
    }
    if (!v.chain.trim() && v.kind === 'defi') {
      err.textContent = 'Введи сеть';
      return;
    }
    const id = old.id || 'user-' + crypto.randomUUID();
    const item = {
      ...v,
      id,
      chain: v.kind === 'cex' ? 'Биржа' : v.chain.trim(),
      score: +v.score,
      term: +v.term,
      bonus: +v.bonus,
      rate: +v.base + +v.bonus,
      bonusEnd: v.bonusEnd ? v.bonusEnd + 'T23:59:59Z' : null,
      at: new Date().toISOString(),
    };
    delete item.base;
    if (await save({ custom: [...prefs().custom.filter((r) => r.id !== id), item] })) {
      sheet.close();
      filters = { ...defaults(item.kind), term: 'all', scope: 'all', search: item.market };
      overview();
      toast('Рынок сохранён');
    }
  };
}

function settings() {
  const jobs = db.runs,
    latest = jobs[0];
  const sources = [
    ...new Set(
      all()
        .filter((m) => !m.manual)
        .map((m) => (m.kind === 'cex' ? m.protocol : m.protocol.split(' ')[0])),
    ),
  ].sort();
  root.innerHTML = `<h1>Настройки</h1><div class="grid2"><div>
    <section class="card"><h2>Обновление ставок</h2><label class="check"><input type="checkbox" id="auto" ${prefs().auto ? 'checked' : ''} ${db.sync.offline ? 'disabled' : ''}> При запуске и раз в час</label>
    ${kv('Режим', db.sync.offline ? 'Офлайн' : db.sync.running ? 'Проверка…' : prefs().auto ? 'Автоматический' : 'Вручную')}
    ${kv('Последняя проверка', date(latest?.at))}
    ${prefs().auto && !db.sync.offline ? kv('Следующая проверка', date(db.sync.next)) : ''}
    ${kv('Ставок в последнем ответе', latest?.count ?? '—')}
    <p>Для фоновых проверок оставь окно запуска открытым. После сна приложение проверит пропущенное обновление. При выключенном ПК проверок нет.</p>
    ${db.sync.lastError ? '<p class="bad">' + e(db.sync.lastError) + '</p>' : ''}
    <h3>Последние проверки</h3>${jobs.map((j, k) => `<details ${k === 0 ? 'open' : ''}><summary>${date(j.at)} · ${j.count} ставок · ${j.errors.length} замечаний</summary>${j.errors.map((v) => '<p>' + e(v) + '</p>').join('') || '<p>Ошибок получения данных нет.</p>'}</details>`).join('') || '<p>История появится после первой проверки.</p>'}</section>
    <section class="card"><h2>Концентрация капитала</h2>
    <form id="threshold">${inp('threshold', 'Предупреждать при доле от, %', prefs().threshold || 40, 'number', 'min="1" max="100" required')}
    <p>Вкладка «Аналитика» показывает, где доля актива, сети или площадки достигает этого уровня.</p>
    <button class="btn">Сохранить порог</button></form></section>
    <section class="card"><h2>Личные данные</h2><p>Операции, избранное, настройки и заметки хранятся на ПК. Резервная копия включает историю ставок и финансовые данные. Файл JSON не зашифрован.</p>
      <div class="actions"><button class="btn" data-go="export">${i('save')}Экспорт</button><button class="btn" data-go="import">Восстановить</button></div>
      <input type="file" accept=".json" hidden id="file">
    </section></div><div>
    <section class="card"><h2>Источники данных</h2><p>Свежие ставки и общее число предложений. Если источник недоступен, сохранённое значение получает отметку об устаревании.</p>
      ${sources
        .map((name) => {
          const ms = all().filter(
            (m) => !m.manual && (m.kind === 'cex' ? m.protocol : m.protocol.split(' ')[0]) === name,
          );
          return `<div class="kv"><span>${e(name)}</span><b class="${ms.some(fresh) ? 'good' : 'dim'}">${ms.filter(fresh).length} / ${ms.length}</b></div>`;
        })
        .join('')}
      <p>DeFi — DefiLlama и Morpho. Биржи — публичные страницы и API. Часть условий нужно сверять в аккаунте. Доступность продукта в Украине и право на бонус индивидуальны.</p></section></div></div>`;
  $('#threshold').onsubmit = async (ev) => {
    ev.preventDefault();
    if (await save({ threshold: +ev.target.elements.threshold.value })) toast('Порог сохранён');
  };
  $('#auto').onchange = async (ev) => {
    if (!(await save({ auto: ev.target.checked }))) ev.target.checked = !ev.target.checked;
  };
  $('#file').onchange = async (ev) => {
    const file = ev.target.files[0];
    if (!file) return;
    ev.target.value = '';
    try {
      if (file.size > 47000000) throw Error();
      const b = JSON.parse(await file.text());
      if (b.format !== 'erebor-1' || !Array.isArray(b.history) || !validateEntries(b.state.entries))
        throw Error();
      if (
        !confirm(
          `Заменить портфель и настройки данными из копии? Операций в файле — ${b.state.entries.length}. Перед заменой сохрани текущие данные через «Экспорт».`,
        )
      )
        return;
      if (await save(b.state, b)) toast('Копия восстановлена');
    } catch {
      toast('Не удалось проверить резервную копию. Нужен файл EREBOR в формате JSON.');
    }
  };
}
async function exportData() {
  try {
    const data = await api('backup');
    const url = URL.createObjectURL(new Blob([JSON.stringify(data)], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'erebor-backup-' + new Date().toISOString().slice(0, 10) + '.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  } catch (err) {
    toast(err.message);
  }
}
function alerts() {
  const { positions } = computeLedger(all(), prefs().entries);
  if (!positions.length)
    return '<p>Добавь позиции в портфель, чтобы видеть концентрацию по активам, площадкам и сетям.</p>';
  const flagged = exposures(positions, prefs().threshold || 40);
  return (
    (flagged.map((f) => kv(f.label + ' · ' + f.name, fmt(f.share, 1) + '%')).join('') ||
      '<p>Ни одна доля не достигла порога.</p>') +
    '<p>Порог ' +
    (prefs().threshold || 40) +
    '% от общей стоимости портфеля можно поменять в настройках. Доли по разным категориям пересекаются.</p>'
  );
}
function analytics() {
  const tracked = all().filter((m) => !prefs().hidden.includes(m.id));
  const risks = tracked.filter((m) => m.blocked);
  const stand = tracked.filter((m) => fresh(m) && eligible(m) && Number.isFinite(m.quote.delta24));
  const shifts = stand.sort((a, b) => Math.abs(b.quote.delta24) - Math.abs(a.quote.delta24)).slice(0, 7);
  const signals = (list, mover = false) =>
    list
      .map(
        (m) =>
          `<button class="listitem" data-open="${e(m.id)}"><span>${e(m.asset + ' · ' + m.protocol)}<small>${e(m.chain + ' · ' + m.market)}</small></span>${mover ? deltaCell(m.quote) : '<b class="gold">' + (m.status === 'paused' ? 'Пауза' : 'Проверить') + '</b>'}${i('right', 15)}</button>`,
      )
      .join('') || '<p>Нет данных за выбранный период.</p>';
  const obj = ledgerSummary(all(), prefs().entries);
  root.innerHTML = `<h1>Аналитика</h1><div class="grid2"><div>
  <section class="card"><h2>Сравнение размещений</h2><p>Рассчитай, за сколько дней дополнительный доход покроет затраты на перевод. Используй ставки, доступные на всю выбранную сумму.</p>
  <form id="calc" class="formgrid">
    ${inp('amount', 'Сумма, $', obj.free > 0 ? Number(obj.free.toFixed(2)) : 1000, 'number', 'min="0.01" step="any" required')}
    ${inp('days', 'Срок в днях', 30, 'number', 'min="1" max="3650" required')}
    ${inp('before', 'Текущий APR, %', 4, 'number', 'min="0" max="10000" step="any" required')}
    ${inp('after', 'Новый APR, %', 6, 'number', 'min="0" max="10000" step="any" required')}
    ${inp('cost', 'Все расходы, $', 5, 'number', 'step="any" min="0" required')}
  </form><div id="comparison"></div><p>Пример для фиксированных значений APR. Проверь дату завершения акции и обратный перевод. Рост ставки не уменьшает риск.</p></section>
  <section class="card"><h2>Концентрация портфеля</h2>${alerts()}</section>
  <section class="card"><h2>Как оценивается риск</h2>
  ${kv('Tier 1', 'от 8.0') + kv('Tier 2', '6.0 – 7.9') + kv('Вне отбора', 'ниже 6.0')}
  <p>Рейтинг зависит от истории, возможности вывода, прозрачности и внешних зависимостей. Текущая доходность не влияет на него. Исходные оценки датированы 23.12.2026. Личную оценку можно оставить в карточке рынка.</p>
  <p>USDT и USDT0 отслеживаются отдельно. Сравнивай сеть и адрес токена. У разных хранилищ может быть общий залог. Например, у Gauntlet USDC Prime и Steakhouse Prime USDC в Base значительная доля зависит от cbBTC.</p></section></div>
  <div><section class="card"><h2>Изменения за сутки</h2><p>Наибольшие изменения ставок с наградами, в процентных пунктах.</p>${signals(shifts, true)}</section>
  <section class="card"><h2>Требуют проверки · ${risks.length}</h2><p>Пауза, нулевой свободный остаток или ограничения продукта.</p>${signals(risks)}</section></div></div>`;
  const form = $('#calc');
  form.onsubmit = (ev) => ev.preventDefault();
  form.oninput = () => {
    if (!form.checkValidity()) {
      $('#comparison').textContent = 'Проверь значения в полях';
      return;
    }
    const v = Object.fromEntries(new FormData(form)),
      calc = compare(+v.amount, +v.before, +v.after, +v.cost, +v.days);
    $('#comparison').innerHTML =
      kv('Разница в день', money(calc.daily)) +
      kv('После расходов за период', money(calc.net)) +
      kv('Окупаемость', calc.breakEven == null ? 'Нет преимущества' : calc.breakEven + ' дн.');
  };
  form.oninput();
}
function jump(tab, allTerms = false) {
  filters = defaults(tab);
  if (allTerms || ['bonus', 'stars', 'hidden'].includes(tab))
    Object.assign(filters, { scope: 'all', term: 'all' });
  overview();
}
async function toggle(k, id) {
  const arr = prefs()[k],
    on = !arr.includes(id);
  if (k === 'hidden' && filters.tab === 'hidden' && arr.length === 1 && !on) filters = defaults();
  if (!(await save({ [k]: on ? [...arr, id] : arr.filter((v) => v !== id) }))) return;
  if (k === 'stars' && sheet.open && drawer === id)
    sheet.querySelector('[data-star]').outerHTML = star(byId(id));
  toast(
    k === 'stars'
      ? on
        ? 'Добавлено в избранное'
        : 'Убрано из избранного'
      : on
        ? 'Рынок скрыт'
        : 'Рынок возвращён',
  );
}
document.addEventListener('click', async (ev) => {
  const el = ev.target.closest(
    '[data-go],[data-goto],[data-star],[data-open],[data-sort],[data-tab],[data-asset],[data-row]',
  );
  if (!el || !db) return;
  const d = el.dataset;
  if (d.goto) {
    navigate(d.goto);
    return;
  }
  if (d.star) {
    await toggle('stars', d.star);
    return;
  }
  if (d.open || d.row) {
    showMarket(d.open || d.row);
    return;
  }
  if (d.tab) {
    jump(d.tab);
    return;
  }
  if (d.asset != null) {
    filters.asset = d.asset;
    overview();
    return;
  }
  if (d.sort) {
    filters.dir =
      filters.sort === d.sort ? -filters.dir : ['asset', 'protocol'].includes(d.sort) ? 1 : -1;
    filters.sort = d.sort;
    rows();
    if (['rate', 'delta', 'avg'].includes(d.sort))
      toast('Сначала APR, затем APY. Внутри группы ставки отсортированы отдельно.');
    return;
  }
  switch (d.go) {
    case 'close':
      sheet.close();
      break;
    case 'filters':
      openFilters();
      break;
    case 'best':
      filters = defaults();
      filters.min = '8';
      overview();
      break;
    case 'clear':
      jump('defi');
      break;
    case 'reset':
      jump(filters.tab, filters.scope === 'rated');
      break;
    case 'resetForm':
      sheet.close();
      jump(filters.tab);
      break;
    case 'add':
      addMarket();
      break;
    case 'edit':
      addMarket(prefs().custom.find((m) => m.id === drawer));
      break;
    case 'hide': {
      const id = drawer;
      sheet.close();
      await toggle('hidden', id);
      break;
    }
    case 'position':
      preselect = drawer;
      navigate('wallet');
      break;
    case 'export':
      await exportData();
      break;
    case 'import':
      $('#file').click();
      break;
  }
});
$('#syncInfo').onclick = $('#settings').onclick = () => navigate('settings');
$('#refresh').onclick = refresh;
document.addEventListener('keydown', (ev) => {
  if (
    ev.key === '/' &&
    !$('dialog[open]') &&
    $('#query') &&
    !['INPUT', 'TEXTAREA'].includes(ev.target.tagName)
  ) {
    ev.preventDefault();
    $('#query').focus();
  }
});
sheet.addEventListener('click', (ev) => {
  if (ev.target === sheet && ev.clientX < sheet.getBoundingClientRect().left) sheet.close();
});
window.addEventListener('hashchange', route);
try {
  db = await api('state');
  route();
  setInterval(poll, 3000);
} catch (err) {
  root.textContent = 'Не удалось открыть приложение. ' + err.message;
}
