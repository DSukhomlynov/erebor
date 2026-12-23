import { ui } from './i18n-ui.js';
import {
  lang,
  t,
  changeLanguage,
  translate,
  marketName,
  marketLimit,
  chainName,
  dayCount,
  countLabel,
} from './i18n.js';
import { captureDrafts, restoreDrafts } from './drafts.js';
import { enhance } from './extras.js';
import {
  statusTitle,
  updateBody,
  updateControls,
  updateGroup,
  redrawUpdates,
} from './update-status.js';
import {
  esc as e,
  link,
  merklUrl,
  marketsForUrl,
  fmt,
  pct,
  money,
  compact,
  date,
  archiveDate,
  remaining,
  fullDate,
  canRefresh,
  tier,
  priority,
  displayRate,
  displayUnit,
  published,
  fresh,
  eligible,
  specialStrategy,
  selectRows,
  defaults,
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
  markets: ui.ratesOverview,
  wallet: ui.portfolio,
  analytics: ui.analytics,
  settings: ui.settings,
};
const tabs = {
  defi: 'DeFi',
  cex: ui.exchanges,
  stars: ui.favorites,
  bonus: ui.bonuses,
  hidden: ui.hidden,
};
const strategies = { standard: ui.standard, lp: ui.lp, pt: ui.pt };
const filterFlags = ['hasReward', 'favoritesOnly', 'positiveLiquidity', 'includeLP', 'includePT'];
const smallScreen = matchMedia('(max-width: 430px)');
const searchHint = () => (smallScreen.matches ? ui.searchMarkets : ui.searchPrompt);
smallScreen.addEventListener('change', () => {
  if ($('#query')) $('#query').placeholder = searchHint();
});

document.documentElement.lang = lang;
document.title = ui.pageTitle;
$('#nav').setAttribute('aria-label', ui.mainMenu);
$('#settings').setAttribute('aria-label', ui.settings);
$('#refresh').textContent = ui.refresh;
$('#language').textContent = t('EN', 'RU');
$('#language').setAttribute('aria-label', ui.languageToggle);
$('#language').title = ui.languageToggle;
$('#disclaimer').textContent = ui.disclaimer;
$('.foot [data-go="updates"]').textContent = statusTitle;
$('#syncInfo').title = statusTitle;
$('#syncInfo').dataset.go = 'updates';
$('#syncInfo').setAttribute('aria-haspopup', 'dialog');
$('.loading').textContent = ui.opening;
$('#language').onclick = () => {
  if (busy) return toast(ui.saveInProgress);
  if ($('#watch-form[data-dirty], #calc[data-dirty]') && !confirm(ui.resetOnLanguageChange)) return;
  if (page === 'markets') history.replaceState({ ...history.state, ereborView: filters }, '');
  changeLanguage(t('en', 'ru'));
};
// Carry just the market view over the language reload. Do not put search
// terms in an outgoing URL or retain them as a saved preference.
function initialFilters() {
  if (!history.state?.ereborView) return defaults();
  const { ereborView: previous, ...rest } = history.state;
  history.replaceState(rest, '');
  if (!Object.hasOwn(tabs, previous.tab)) return defaults();
  const view = defaults(previous.tab);
  for (const key of Object.keys(view)) {
    if (typeof previous[key] === typeof view[key]) view[key] = previous[key];
  }
  return view;
}
let previousSync = 0;
let db,
  page = '',
  filters = initialFilters(),
  busy = false,
  preselect = '',
  pendingRefresh = false,
  pendingNotice = false,
  polling = false,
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
  if (!req.ok) throw Error(translate(result.error) || ui.offlineError);
  return result;
}
async function save(patch, backup = null) {
  if (busy) {
    toast(ui.saveInProgress);
    return false;
  }
  busy = true;
  try {
    const next = backup ? patch : { ...prefs(), ...patch };
    if (!validateEntries(next.entries)) throw Error(ui.invalidEntries);
    await api(backup ? 'restore' : 'save', {
      rev: db.rev,
      state: next,
      ...(backup
        ? { history: backup.history, ratings: backup.ratings, format: backup.format }
        : {}),
    });
    const drafts = backup
      ? []
      : captureDrafts(patch.alerts ? '#watch-form' : patch.threshold != null ? '#threshold' : '');
    db = await api('state');
    render();
    restoreDrafts(drafts);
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
  const color = running
    ? 'gold'
    : !offline && !lastError && last?.count
      ? last.errors.length || all().some((m) => canRefresh(m) && updateGroup(m) !== 'updated')
        ? 'gold'
        : 'good'
      : 'dim';
  const label = offline
    ? ui.offline
    : running
      ? ui.refreshing
      : lastError
        ? ui.error
        : last
          ? `${ui.lastCheckAt} ` + date(last.at, true)
          : ui.notChecked;
  $('#syncInfo').innerHTML = `<span class="dot ${color}"></span>${label}`;
  $('#refresh').innerHTML = i('refresh', 16) + `<span>${ui.refresh}</span>`;
  $('#refresh').disabled = running || offline;
  $('#refresh').classList.toggle('spin', running);
  $('#refresh').title = offline ? ui.offlineFlag : ui.checkSources;
  $('#refresh').setAttribute('aria-label', ui.refreshRates);
  if (sheet.open) updateControls(sheet, db.sync);
}
async function refresh(retry = false) {
  const button = retry && sheet.querySelector('[data-go="retry"]');
  const report = (message) => {
    const notice = retry && $('#sheet[open] #updateNotice');
    if (notice) notice.textContent = message;
    else toast(message);
  };
  if (button) button.disabled = true;
  try {
    const sync = await api('refresh', retry ? { retry: true } : {});
    // Some checks finish before the POST response reaches this tab.
    if (sync.started && !sync.running) pendingRefresh = true;
    db.sync = sync;
    clock();
    if (!sync.started && !sync.running) report(ui.refreshCooldown);
  } catch (err) {
    if (button) button.disabled = false;
    report(err.message);
  }
}
function editing() {
  return (
    (!!$('dialog[open]') && !$('#sheet[open] #updateStatus')) ||
    ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)
  );
}
async function poll() {
  if (!db || busy || polling) return;
  polling = true;
  try {
    const current = db,
      before = current.sync,
      sync = await api('sync');
    if (busy || db !== current || before !== current.sync) return;
    if ((before.running && !sync.running) || (sync.lastStart !== before.lastStart && !sync.running))
      pendingRefresh = true;
    if (sync.notifyTick !== before.notifyTick) pendingNotice = true;
    db.sync = sync;
    clock();
    const aging =
      Date.now() - previousSync > 60000 &&
      (Object.values(db.prices).some(
        (p) =>
          !p.stale &&
          (Date.now() / 1000 - p.timestamp > 5400 || p.timestamp > Date.now() / 1000 + 120),
      ) ||
        all().some((m) => {
          const q = m.quote;
          return (
            q &&
            ((!q.stale && Date.now() - Date.parse(q.at) > (m.manual ? 86400000 : 5400000)) ||
              (q.bonusEnd && !q.expired && Date.now() > Date.parse(q.bonusEnd)))
          );
        }));
    if ((pendingRefresh || aging || (pendingNotice && !sync.running)) && !editing()) {
      const next = await api('state');
      if (busy || db !== current || current.sync !== sync || editing()) return;
      const drafts = captureDrafts();
      const completed = pendingRefresh;
      previousSync = Date.now();
      db = next;
      pendingRefresh = false;
      pendingNotice = false;
      render();
      redrawUpdates(sheet, db);
      restoreDrafts(drafts);
      if (completed)
        toast(db.runs[0]?.count ? `${ui.ratesUpdated} ` + db.runs[0].count : ui.noFreshRates);
    }
  } catch {
    $('#syncInfo').textContent = ui.disconnected;
    const notice = $('#sheet[open] #updateNotice');
    if (notice) notice.textContent = ui.disconnected;
  } finally {
    polling = false;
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
        `<a href="#${k}" ${page === k ? 'aria-current="page"' : ''}>${i(k, 17)}${k === 'markets' ? ui.markets : v}</a>`,
    )
    .join('');
  $('#settings').innerHTML = i('settings', 19);
  clock();
  if (page === 'markets') overview();
  else if (page === 'wallet') {
    if (!$('#ledger')) root.innerHTML = `<h1>${ui.portfolio}</h1><div id="ledger"></div>`;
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
  if (page !== 'markets') enhance({ page, db, api, save, toast, showMarket });
}
function overview() {
  const summary = ledgerSummary(all(), prefs().entries);
  const favs = prefs().stars.length;
  const monitored = all().filter(canRefresh);
  if (filters.tab === 'hidden' && !prefs().hidden.length) filters = defaults();
  const sorts = {
    score: ui.byRating,
    rate: ui.byRate,
    ...(filters.tab !== 'cex'
      ? { available: ui.byLiquidity, delta: ui.dailyChange, avg: ui.month }
      : {}),
    protocol: ui.platform,
    asset: ui.asset,
  };
  root.innerHTML = `<section class="hero">
    <div class="overline"><span></span>${ui.stablecoins}</div>
    <h1>${ui.ratesOverview}</h1>
    <div class="numbers"><button data-go="updates" aria-haspopup="dialog" title="${statusTitle}"><strong>${monitored.filter((m) => updateGroup(m) === 'updated').length}<small> / ${monitored.length}</small></strong>${ui.updated}</button>
    <button data-go="best"><strong>${selectRows(all(), prefs(), { ...defaults(), min: '8' }).length}</strong>Tier 1 · DeFi</button>
    <button data-goto="wallet"><strong>${summary.count ? money(summary.balance) : '—'}</strong>${ui.portfolio} ${i('right', 13)}</button></div></section>
    <section class="book">
    <div class="bookhead"><div class="tabs">${Object.entries(tabs)
      .filter(([k]) => k !== 'hidden' || prefs().hidden.length)
      .map(
        ([k, v]) =>
          `<button data-tab="${k}" aria-pressed="${filters.tab === k}">${i({ defi: 'diamond', cex: 'bank', stars: 'star', bonus: 'gift', hidden: 'eye' }[k], 16)}${v}${k === 'stars' && favs ? '<small>' + favs + '</small>' : ''}</button>`,
      )
      .join('')}</div>
    <button class="btn subtle add" data-go="add" aria-label="${ui.addMarket}">${i('plus', 16)}${ui.addMarket}</button></div>
    <div class="controls">
      <label class="search">${i('search', 17)}<input id="query" type="search" aria-label="${ui.searchMarkets}" placeholder="${searchHint()}" value="${e(filters.search)}" autocomplete="off"></label>
      <div class="chips">${['', ...priority].map((a) => `<button aria-pressed="${filters.asset === a}" data-asset="${a}">${a ? mark(a, true) + a : ui.all}</button>`).join('')}</div>
      ${filters.tab !== 'cex' ? `<select class="narrow" id="network" aria-label="${ui.network}">${options(['', ...unique('chain')], filters.chain, ui.allNetworks, 'chain')}</select>` : ''}
      <button class="btn filter" data-go="filters">${i('filters', 17)} ${ui.filters}${filterCount() ? '<b>' + filterCount() + '</b>' : ''}</button>
      <select class="onmobile" id="sortMobile" aria-label="${ui.sort}">${named(sorts, filters.sort)}</select>
    </div><div id="results"></div></section>`;
  const tabBar = $('.tabs');
  const active = tabBar.querySelector('[aria-pressed="true"]');
  if (active && tabBar.scrollWidth > tabBar.clientWidth) {
    tabBar.scrollLeft = Math.max(
      0,
      active.getBoundingClientRect().left - tabBar.getBoundingClientRect().left - 12,
    );
  }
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
    filters.dir = ['asset', 'protocol'].includes(filters.sort) ? 1 : -1;
    rows();
  };
  rows();
  enhance({ page: 'markets', db, api, save, toast, showMarket });
}
const options = (a, val, blank, key) =>
  a
    .map((s) => {
      const exchange = key === 'chain' && all().some((m) => m.kind === 'cex' && s === m.chain);
      const label = exchange ? chainName({ kind: 'cex', chain: s }) : s;
      return `<option value="${e(s)}" ${s === val ? 'selected' : ''}>${e(label || blank)}</option>`;
    })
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
    ['protocol', 'min', 'rate', 'unit', 'liq', 'term', 'scope', ...filterFlags].filter(
      (k) => filters[k] !== d[k],
    ).length + (filters.asset && !priority.includes(filters.asset) ? 1 : 0)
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
  return `<button class="star ${on ? 'gold' : ''}" data-star="${e(m.id)}" aria-label="${on ? ui.unfavorite : ui.favorite} · ${e(m.protocol)} ${e(m.asset)}" aria-pressed="${on}">${i('star', 18, on)}</button>`;
}
function rateCell(m) {
  const q = m.quote;
  if (!q) return `<span class="dim">—</span><small>${ui.checkSite}</small>`;
  const hints = [];
  if (q.stale) hints.push(q.snapshot ? ui.archive + ' ' + archiveDate(q.at) : ui.stale);
  if (m.indicative || q.indicative) hints.push(ui.indicative);
  else if (q.conditional && m.kind === 'cex') hints.push(ui.conditional);
  else if (m.manual) hints.push(ui.manual);
  if (q.days) hints.push(`${ui.avgLabel} ${dayCount(q.days)}`);
  const advertised = m.kind === 'defi' && published(q);
  if (q.crossCheck === 'conflict') hints.push(t('Ставки расходятся', 'Conflicting rates'));
  if (q.bonusUnverified || q.coverage === 'base_only')
    hints.push(t('Бонусы не проверены', 'Rewards unverified'));
  if (advertised && q.publicBonus > 0) {
    const part = (v) => fmt(q.source === 'Compound III' ? Math.floor(v * 100 + 1e-8) / 100 : v);
    hints.push(`${part(q.publicBase)} + ${part(q.publicBonus)}`);
    if (q.publicSource === 'Merkl') hints.push('Merkl');
  } else if (m.kind === 'defi' && q.possible != null && !q.confirmed) {
    hints.push(`${ui.upTo} ${pct(q.possible)}*`);
    if (q.bonus > 0 && Number.isFinite(q.base)) hints.push(`${fmt(q.base)} + ${fmt(q.bonus)}*`);
  } else if (q.bonus > 0 && Number.isFinite(q.base)) hints.push(`${fmt(q.base)} + ${fmt(q.bonus)}`);
  if (Number.isFinite(q.vaultNet7d) && q.publicSource === 'Merkl')
    hints.push(
      'Morpho · ' + (q.vaultBase7d !== q.vaultNet7d ? '≈' : '') + pct(q.vaultNet7d) + ' APY · 7d',
    );
  if (Number.isFinite(q.siteApy)) hints.push(pct(q.siteApy) + ' APY');
  if (q.intrinsicReward > 0 && !q.bonus)
    hints.push(fmt(q.base - q.intrinsicReward) + ' + ' + fmt(q.intrinsicReward));
  const cap =
    m.kind === 'cex' && q.conditional && !q.expired && !q.confirmed && Number.isFinite(q.rate);
  return `<strong class="yield ${q.stale || m.blocked ? 'dim' : 'good'}">${cap ? `<small>${ui.upTo}&nbsp;</small>` : ''}${pct(displayRate(m))}${advertised && !q.confirmed && q.conditional ? '*' : ''}</strong> <span class="unit">${e(displayUnit(m))}</span>${hints.map((label) => `<small>${e(label)}</small>`).join('')}`;
}
function deltaCell(q) {
  if (!q || q.stale || !Number.isFinite(q.delta24)) return '<span class="dim">—</span>';
  const v = q.delta24;
  return `<span class="${v > 0.004 ? 'good' : v < -0.004 ? 'bad' : 'dim'}">${v > 0.004 ? '+' : ''}${fmt(Math.abs(v) < 0.005 ? 0 : v)}</span>`;
}
function marketLinks(markets) {
  return markets
    .map((m) => {
      const hidden = prefs().hidden.includes(m.id) ? ' · ' + ui.hidden : '';
      const label = [m.asset, m.protocol, chainName(m), marketName(m)].join(' · ') + hidden;
      return `<button class="listitem" data-open="${e(m.id)}"><span>${e(label)}</span>${score(m)} ${i('right', 15)}</button>`;
    })
    .join('');
}
function rows() {
  const data = selectRows(all(), prefs(), filters);
  const missed = /^https:\/\//i.test(filters.search.trim())
    ? marketsForUrl(all(), filters.search.trim()).filter((m) => !data.includes(m))
    : [];
  const filteredLinks = missed.length
    ? `<div class="filteredLinks"><p>${t('По ссылке нашлись рынки вне текущего отбора. Открой карточку, чтобы проверить условия и ограничения.', 'This link matches markets outside your current filters. Open a card to check its terms and restrictions.')}</p>${marketLinks(missed)}</div>`
    : '';
  const cex = filters.tab === 'cex',
    mixed = ['bonus', 'stars', 'hidden'].includes(filters.tab);
  const excluded = all().some(
    (m) =>
      specialStrategy(m) &&
      !(m.strategy === 'lp' ? filters.includeLP : filters.includePT) &&
      (mixed || filters.tab === m.kind),
  );
  const visible =
    filters.scope === 'rated'
      ? ui.rated
      : filters.scope === 'live'
        ? ui.freshOnly
        : filters.scope === 'risk'
          ? ui.needsReview
          : ui.allRatings;
  $('#results').innerHTML =
    `<div class="statusline"><span>${data.length} ${ui.of} ${all().filter((m) => !['defi', 'cex'].includes(filters.tab) || m.kind === filters.tab).length} <span class="largeOnly">· ${visible} · ${filters.term === 'flex' ? ui.flexiblePlus : filters.term === 'fixed' ? ui.fixed : ui.allTerms}</span></span>
    <button data-go="reset">${filters.scope === 'rated' ? ui.allMarkets : ui.clearFilters}</button></div>
    ${filteredLinks}
    ${
      data.length
        ? `<div class="table ${cex ? 'is-cex' : ''}">
    <div class="tr th"><div>${sortBtn('protocol', ui.platform)}</div><div>${sortBtn('asset', ui.asset)}</div>
      <div>${sortBtn('rate', ui.rate)}</div>${cex ? `<div class="limits">${ui.limits}</div>` : `<div class="day">${sortBtn('delta', ui.delta)}</div><div class="month">${sortBtn('avg', ui.month)}</div><div class="avail">${sortBtn('available', mixed ? ui.liquidityLimit : ui.available)}</div>`}
      <div>${sortBtn('score', ui.rating)}</div><div></div></div>
    ${data
      .map((m) => {
        const q = m.quote,
          limit = e(marketLimit(m) || ui.unknownLimit);
        const desc = q?.deprecated
          ? ui.deprecated
          : m.status === 'paused'
            ? ui.paused
            : m.status === 'check'
              ? ui.verify
              : m.term
                ? dayCount(m.term)
                : '';
        return `<div class="tr row" data-row="${e(m.id)}">
        <div class="platform">${mark(m.protocol)}<div><button data-open="${e(m.id)}" class="textlink">${e(m.protocol)}</button><small title="${e(marketName(m))}">${specialStrategy(m) ? m.strategy.toUpperCase() + ' · ' : ''}${e(marketName(m))}</small></div></div>
        <div class="asset"><div>${mark(m.asset, true)}${e(m.asset)}</div><small>${e(m.kind === 'cex' ? (m.term ? dayCount(m.term) : ui.flexible) : m.chain)}</small></div>
        <div class="rate">${rateCell(m)}</div>
        ${cex ? `<div class="limits">${limit}</div>` : `<div class="day">${deltaCell(q)}</div><div class="month">${pct(q?.avg30)}</div><div class="avail${m.kind === 'cex' ? ' cex-limit' : ''}">${m.kind === 'cex' ? limit : compact(q?.available)}</div>`}
        <div class="rating">${score(m)}${desc ? `<small class="${m.blocked ? 'bad' : 'gold'}">${desc}</small>` : ''}</div><div class="pin">${star(m)}</div>
      </div>`;
      })
      .join('')}</div>`
        : missed.length
          ? ''
          : `<div class="nores">${i(filters.tab === 'stars' ? 'star' : 'search', 32)}<h3>${filters.tab === 'stars' && !prefs().stars.length ? ui.noFavorites : ui.noMatches}</h3><p>${filters.tab === 'stars' && !prefs().stars.length ? ui.starHint : ui.filterHint}</p><button class="btn" data-go="clear">${ui.backToRates}</button></div>`
    }
    ${excluded ? `<p class="explain"><button class="gold" data-go="filters">${ui.specialHidden}</button></p>` : ''}
    <p class="explain">${cex ? ui.exchangeTerms : ui.bonusTerms} ${ui.rateSortInfo}</p>`;
}
function modal(title, body, wide = false) {
  drawer = '';
  chartReq++;
  sheet.className = wide ? 'wide' : '';
  sheet.innerHTML = `<header class="sheetHead"><h2 id="sheetTitle">${e(title)}</h2><button class="square btn" data-go="close" aria-label="${ui.close}">${i('close')}</button></header>${body}`;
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
  const check = (key, label) =>
    `<label class="check"><input type="checkbox" name="${key}" ${f[key] ? 'checked' : ''}> ${label}</label>`;
  modal(
    ui.filters,
    `<form id="filters"><div class="formgrid">
    ${['asset', 'protocol', 'chain'].map((k, n) => field(k, [ui.asset, ui.platform, ui.network][n], options(['', ...unique(k)], f[k], ui.all, k))).join('')}
    ${field('unit', ui.rateType, options(['', 'APR', 'APY'], f.unit, ui.bothUnits))}
    ${inp('min', ui.minRating, f.min, 'number', 'min="1" max="10" step=".1" placeholder="1.0 – 10.0"')}
    ${inp('rate', ui.minRate, f.rate, 'number', 'min="0" step=".01"')}
    ${field('scope', ui.availability, named({ rated: ui.ratedOnly, all: ui.allMarkets, live: ui.freshRated, risk: ui.needsReview }, f.scope))}
    ${field('term', ui.term, named({ flex: ui.flexiblePlus, fixed: ui.fixedOnly, all: ui.allTerms }, f.term))}
    ${f.tab === 'cex' ? '' : inp('liq', ui.minAvailable, f.liq, 'number', 'min="0" step="1"')}
    </div>
    <div class="filterChecks">
      ${f.tab !== 'cex' ? check('hasReward', ui.hasReward) : ''}
      ${f.tab !== 'stars' ? check('favoritesOnly', ui.favoritesOnly) : ''}
      ${f.tab !== 'cex' ? check('positiveLiquidity', ui.positiveLiquidity) : ''}
      ${check('includeLP', ui.lpFilter)}
      ${check('includePT', ui.ptFilter)}
    </div>
    <p>${ui.specialWarning}</p>
    <p>${ui.exceptionalTerms}</p>
    <div class="actions"><button type="button" class="btn" data-go="resetForm">${ui.reset}</button><button class="btn primary">${ui.apply}</button></div></form>`,
  );
  $('#filters').onsubmit = (ev) => {
    ev.preventDefault();
    const data = new FormData(ev.target);
    filters = { ...filters, ...Object.fromEntries(data) };
    for (const key of filterFlags) filters[key] = data.has(key);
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
  const { data, min, max, avg, gaps } = chartStats(points, days, Date.now(), external);
  if (data.length < 2)
    return `<p>${data.length ? ui.oneObservation : ui.noObservations} ${ui.chartExplanation}</p>`;
  const spread = max - min || 1,
    t0 = Date.parse(data[0].at),
    t1 = Date.parse(data.at(-1).at);
  const coords = data.map((p) => [
    10 + (460 * (Date.parse(p.at) - t0)) / Math.max(1, t1 - t0),
    max === min ? 64 : 112 - (96 * (p.rate - min)) / spread,
  ]);
  const line = coords
    .map(([x, y], n) => {
      return (!n || gaps.has(n) ? 'M' : 'L') + x.toFixed(2) + ' ' + y.toFixed(2);
    })
    .join(' ');
  return `<svg role="img" aria-label="${ui.rateFrom} ${pct(min)} ${ui.to} ${pct(max)}" viewBox="0 0 484 130" class="chart">
    <path d="M10 16H470M10 64H470M10 112H470" stroke="var(--line)" fill="none" stroke-dasharray="5 4"/>
    <path d="${line}" stroke="var(--green)" stroke-width="2.2" stroke-linejoin="round" fill="none"/>
    ${coords.map(([x, y], n) => `<circle cx="${x}" cy="${y}" r="${data.length < 90 ? 3 : 1.2}" fill="var(--green)"><title>${date(data[n].at)} · ${pct(data[n].rate)}</title></circle>`).join('')}</svg>
    <div class="spread muted"><span>${date(data[0].at)}</span><span>${date(data.at(-1).at)}</span></div>
    <div class="stats"><div>${ui.min}<b>${pct(min)}</b></div><div>${ui.avg}<b>${pct(avg)}</b></div><div>${ui.max}<b>${pct(max)}</b></div></div>
    <small>${external ? ui.remoteHistory : ui.localHistory} · ${e(data[0].unit)} · ${countLabel(data.length, t('точка', 'point'), 'точки', ui.observations)}${ui.historyRewards}</small>
    ${gaps.size ? `<p class="gold">${ui.gapWarning}</p>` : ''}`;
}
async function showChart(m) {
  const req = ++chartReq;
  let series;
  try {
    series = await api('chart/' + encodeURIComponent(m.id));
  } catch {
    if (req === chartReq && $('#chart')) $('#chart').textContent = ui.historyOffline;
    return;
  }
  if (req !== chartReq || !$('#chart')) return;
  // Keep incompatible providers, periods and units on separate series.
  const matches = (r) => r.unit === m.quote?.unit;
  const local = series.local.filter(
    (r) =>
      matches(r) &&
      (r.source == null || r.source === m.quote?.source) &&
      (r.days ?? 0) === (m.quote?.days ?? 0),
  );
  const remote = series.remote.filter(matches);
  let external = remote.length > 1,
    days = 30;
  function draw() {
    $('#chart').innerHTML =
      `<div class="spread"><div class="segments">${[1, 7, 30].map((n) => `<button data-days="${n}" class="${days === n ? 'active' : ''}">${n === 1 ? ui.day : dayCount(n)}</button>`).join('')}</div>
    ${remote.length > 1 ? `<button id="sourceSwitch" class="gold smallLink">${external ? ui.localChart : ui.remoteChart}</button>` : ''}</div>
    ${graph(external ? remote : local, days, external)}${series.warning ? '<small>' + e(translate(series.warning)) + '</small>' : ''}`;
    $$('[data-days]').forEach(
      (b) =>
        (b.onclick = () => {
          days = +b.dataset.days;
          if (days === 1) external = false;
          else if (remote.length > 1 && local.length < 2) external = true;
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
      ? ui.depositsPaused
      : ui.checkStatus
    : q?.stale
      ? ui.checkStale
      : !q
        ? ui.verifyAtSource
        : '';
  const factors = String(m.factors || '');
  modal(
    m.asset + ' · ' + m.protocol,
    `<div class="spread"><div class="muted">${e(marketName(m))} · ${e(chainName(m))}</div>${star(m)}</div>
    ${q?.withdrawPaused ? `<p class="warning">${ui.withdrawalsPaused}</p>` : ''}
    ${q?.deprecated ? `<p class="warning">${ui.deprecatedWarning}</p>` : ''}
    ${q?.supplyUnavailable ? `<p class="warning">${ui.depositsUnavailable}</p>` : ''}
    ${checks && !q?.withdrawPaused && !q?.supplyUnavailable && !q?.deprecated ? `<p class="warning">${checks}</p>` : ''}
    ${m.merklWhitelist ? `<p class="warning">${e(translate(m.risk))}</p>` : ''}
    ${specialStrategy(m) ? `<p class="warning"><b>${strategies[m.strategy]}</b> · ${ui.specialWarning}</p>` : ''}
    <div class="quoteCard"><div>${rateCell(m)}</div>${score(m)}</div>
    <div class="actions compact-actions"><a class="btn primary" rel="noopener noreferrer" target="_blank" href="${link(m.depositUrl || m.url)}">${ui.openSource} ${i('exit', 15)}</a>
    <button class="btn" data-go="position">${i('plus', 14)}${ui.addToPortfolio}</button></div>
    ${section(
      ui.terms,
      `${
        q
          ? kv(ui.source, translate(q.source)) +
            kv(q.snapshot ? ui.snapshot : ui.checked, fullDate(q.at)) +
            (q.days || fresh(m)
              ? kv(ui.period, q.days ? `${ui.averageFor} ` + dayCount(q.days) : ui.currentRate)
              : '') +
            (published(q)
              ? kv(
                  t('Ставка на площадке', 'Advertised rate') +
                    (q.publicSource ? ' · ' + q.publicSource : ''),
                  pct(displayRate(m)) + ' ' + q.publicUnit,
                )
              : '') +
            (Number.isFinite(q.vaultRewardNow)
              ? kv(
                  t('Текущие награды Morpho', 'Current Morpho rewards'),
                  '+' + fmt(q.vaultRewardNow) + ' ' + ui.points + ' · ' + fullDate(q.vaultRewardAt),
                )
              : '') +
            (Number.isFinite(q.vaultBase7d)
              ? kv(t('База Morpho за 7 дней', 'Morpho 7-day base'), pct(q.vaultBase7d) + ' APY')
              : '') +
            (Number.isFinite(q.vaultNet7d) && q.vaultBase7d !== q.vaultNet7d
              ? kv(
                  t(
                    'Оценка Morpho с текущими наградами',
                    'Morpho estimate with current incentives',
                  ),
                  '≈' + pct(q.vaultNet7d) + ' APY',
                )
              : '') +
            (q.rewardAsOf
              ? kv(t('Дата данных Merkl', 'Merkl data timestamp'), fullDate(q.rewardAsOf))
              : '') +
            (Number.isFinite(q.merklApr) ? kv('Merkl · APR', pct(q.merklApr)) : '') +
            (Number.isFinite(q.apiBase) ? kv(t('База API', 'API base'), pct(q.apiBase)) : '') +
            (q.crossCheck === 'conflict'
              ? kv(
                  t('Расхождение с другим источником', 'Other source disagrees'),
                  pct(q.listingRate ?? q.storefrontRate),
                )
              : '') +
            (Number.isFinite(q.siteBaseApy)
              ? kv(t('Базовый APY площадки', 'Venue base APY'), pct(q.siteBaseApy))
              : '') +
            (published(q) && q.publicUnit !== q.unit
              ? kv(
                  t('С капитализацией', 'With compounding'),
                  pct(q.possible ?? q.rate) + ' ' + q.unit,
                )
              : '') +
            (Number.isFinite(q.base) ? kv(ui.baseRate + ' · ' + q.unit, pct(q.base)) : '') +
            (q.intrinsicReward > 0
              ? kv(
                  t('В том числе встроенные награды', 'Of which built-in rewards'),
                  fmt(q.intrinsicReward) + ' ' + ui.points,
                )
              : '') +
            (q.bonus > 0
              ? kv(
                  `${ui.rewards} ` + ((m.manual ? q.reward : translate(q.reward)) || ''),
                  '+' + fmt(q.bonus) + ` ${ui.points}`,
                ) +
                (q.bonusStart
                  ? kv(t('Начало наград', 'Rewards start'), fullDate(q.bonusStart))
                  : '') +
                kv(ui.validUntil, q.bonusEnd ? fullDate(q.bonusEnd) : ui.noExpiry) +
                (remaining(q.bonusEnd) ? kv(t('Осталось', 'Time left'), remaining(q.bonusEnd)) : '')
              : '') +
            (q.conditional && def ? kv(ui.excludingBonuses, pct(q.base) + ' ' + q.unit) : '') +
            (q.expired ? `<p>${ui.expiredBonus}</p>` : '') +
            (q.indicative || m.indicative ? `<p class="warning">${ui.loanReference}</p>` : '') +
            (q.conditional && !def ? `<p>${ui.conditionalOffer}</p>` : '')
          : ''
      }
    ${!def || m.limit ? kv(ui.limit, marketLimit(m) || ui.checkExchange) : ''}
    ${kv(ui.term, m.term ? dayCount(m.term) : ui.flexible)}
    ${def ? kv(ui.volume, compact(q?.volume)) + kv(ui.withdrawable, q?.available == null ? ui.noData : money(q.available)) : ''}
    ${q?.liquiditySource ? kv(ui.liquiditySource, translate(q.liquiditySource)) : ''}
    ${merklUrl(m) ? `<a class="rewardSource" href="${link(merklUrl(m))}" target="_blank" rel="noreferrer">${t('Условия наград Merkl', 'Merkl reward terms')} ${i('exit', 14)}</a>` : ''}
    ${m.assetAddress ? `<details><summary>${ui.assetId}</summary><code>${e(m.assetAddress)}</code>${m.vaultAddress ? `<p>${ui.vault}</p><code>` + e(m.vaultAddress) + '</code>' : ''}</details>` : ''}`,
    )}
    ${q ? section(ui.rateHistory, `<div id="chart">${ui.loadingHistory}</div>`) : ''}
    ${section(
      ui.riskScore,
      `${m.merklWhitelist ? '' : '<p>' + e(translate(m.risk)) + '</p>'}
      ${m.dynamic ? kv(ui.withdrawalEffect, translate(m.dynamic)) : ''}
      ${kv(ui.initialScore, m.editorial != null ? m.editorial.toFixed(1) + ' / 10' : ui.unrated)}
      ${factors.length === 4 ? [ui.trackRecord, ui.withdrawalsFactor, ui.transparency, ui.independence].map((s, k) => kv(s, factors[k] + ' / 10')).join('') : ''}
      ${m.infoUrl && m.infoUrl !== merklUrl(m) && m.infoUrl !== m.depositUrl ? `<a href="${link(m.infoUrl)}" target="_blank" rel="noreferrer">${ui.moreInfo} ${i('exit', 14)}</a>` : ''}
      <p>${ui.ratingExplanation}</p>`,
    )}
    <form id="notes" class="detail">
      ${q?.conditional && def && !q.expired ? `<label class="check"><input type="checkbox" name="eligible" ${q.confirmed ? 'checked' : ''}> ${ui.confirmEligibility}</label><p>${ui.bonusForecast}</p>` : ''}
      ${inp('score', ui.myScore, note.score, 'number', `step=".1" min="1" max="10" placeholder="${ui.originalScoreHint}"`)}
      <label class="field"><span>${ui.personalNote}</span><textarea name="note" maxlength="1200" rows="3">${e(note.note)}</textarea></label>
      <button class="btn primary">${ui.save}</button>
    </form>
    <div class="actions">${m.manual ? `<button class="btn" data-go="edit">${ui.editRate}</button>` : ''}
    <button class="btn" data-go="hide">${prefs().hidden.includes(id) ? ui.unhideMarket : ui.hideMarket}</button></div>`,
    true,
  );
  drawer = id;
  enhance({ page: 'detail', id, db, api, save, toast, showMarket });
  if (q) showChart(m);
  $('#notes').onsubmit = async (ev) => {
    ev.preventDefault();
    const fd = new FormData(ev.target);
    const item = {
      ...(prefs().notes[id] || note),
      score: fd.get('score') ? +fd.get('score') : null,
      note: fd.get('note').trim(),
      eligible: fd.has('eligible'),
      campaign: q?.campaign || '',
    };
    if (fd.has('watch')) {
      if (fd.get('watch') === '') delete item.watch;
      else item.watch = fd.get('watch') === 'yes';
    }
    if (await save({ notes: { ...prefs().notes, [id]: item } })) {
      sheet.close();
      toast(ui.savedLocally);
    }
  };
}
function addMarket(old = {}) {
  modal(
    old.id ? ui.editMarket : ui.addMarket,
    `<form id="editMarket">
    <p>${ui.findHint}</p>
    ${inp('url', ui.productLink, old.url, 'url', 'required maxlength="1000" placeholder="https://"')}
    ${!old.id ? `<button type="button" class="btn" id="find">${ui.findInCatalog}</button>` : ''}
    <div class="formgrid">
    ${field('kind', ui.section, named({ defi: 'DeFi', cex: ui.exchanges }, old.kind))}
    ${field('strategy', ui.strategy, named(strategies, old.strategy || 'standard'))}
    ${inp('protocol', ui.platform, old.protocol, 'text', 'required maxlength="80"')}
    ${inp('asset', ui.coin, old.asset, 'text', 'required maxlength="20"')}
    ${inp('chain', ui.network, old.kind === 'cex' ? '' : old.chain, 'text', 'maxlength="70" placeholder="Ethereum"')}
    ${inp('market', ui.product, old.market, 'text', 'required maxlength="100"')}
    ${inp('score', ui.manualScore, old.score, 'number', 'min="1" max="10" required step=".1"')}
    ${inp('base', ui.baseApr, old.id ? +(old.rate - (old.bonus || 0)).toFixed(10) : '', 'number', 'min="0" max="10000" step="any" required')}
    ${inp('bonus', ui.bonusPoints, old.bonus ?? 0, 'number', 'min="0" step="any" max="10000"')}
    ${inp('reward', ui.rewardToken, old.reward, 'text', 'maxlength="40"')}
    ${inp('bonusEnd', ui.lastBonusDay, old.bonusEnd?.slice(0, 10), 'date')}
    ${inp('term', ui.termDays, old.term ?? 0, 'number', 'min="0" max="3650" required')}
    ${inp('limit', ui.limit, old.limit, 'text', 'maxlength="160"')}</div>
    <p id="strategyWarning" class="warning" hidden>${ui.specialWarning}</p>
    <p id="formError" class="bad"></p><button class="btn primary">${ui.saveManual}</button></form>`,
  );
  const form = $('#editMarket');
  const updateFields = () => {
    const isExchange = form.elements.kind.value === 'cex';
    form.elements.chain.closest('label').hidden = isExchange;
    form.elements.chain.required = !isExchange;
    $('#strategyWarning').hidden = form.elements.strategy.value === 'standard';
  };
  form.elements.kind.onchange = form.elements.strategy.onchange = updateFields;
  updateFields();
  if ($('#find'))
    $('#find').onclick = () => {
      const found = marketsForUrl(all(), form.elements.url.value.trim());
      if (found.length === 1) showMarket(found[0].id);
      else if (found.length > 1) modal(ui.marketsByLink, marketLinks(found));
      else $('#formError').textContent = ui.noMatch;
    };
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    const v = Object.fromEntries(new FormData(form));
    const err = $('#formError');
    if (link(v.url) === '#') {
      err.textContent = ui.httpsRequired;
      return;
    }
    if (!v.chain.trim() && v.kind === 'defi') {
      err.textContent = ui.networkRequired;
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
      filters = {
        ...defaults(item.kind),
        term: 'all',
        scope: 'all',
        search: item.market,
        includeLP: item.strategy === 'lp',
        includePT: item.strategy === 'pt',
      };
      if (page === 'markets') overview();
      else navigate('markets');
      toast(ui.marketSaved);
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
  root.innerHTML = `<h1>${ui.settings}</h1><div class="grid2"><div>
    <section class="card"><h2>${ui.rateRefresh}</h2><label class="check"><input type="checkbox" id="auto" ${prefs().auto ? 'checked' : ''} ${db.sync.offline ? 'disabled' : ''}> ${ui.refreshInterval}</label>
    ${kv(ui.mode, db.sync.offline ? ui.offline : db.sync.running ? ui.checking : prefs().auto ? ui.automatic : ui.manual)}
    ${kv(ui.lastCheck, date(latest?.at))}
    ${kv(t('Последний успешный ответ', 'Last successful response'), fullDate(db.lastSuccess))}
    ${prefs().auto && !db.sync.offline ? kv(ui.nextCheck, date(db.sync.next)) : ''}
    ${kv(ui.lastResponse, latest?.count ?? '—')}
    <p>${ui.backgroundHint}</p>
    ${db.sync.lastError ? '<p class="bad">' + e(translate(db.sync.lastError)) + '</p>' : ''}
    <h3>${ui.recentChecks}</h3>${jobs.map((j, k) => `<details ${k === 0 ? 'open' : ''}><summary>${date(j.at)} · ${countLabel(j.count, t('ставка', 'rate'), 'ставки', t('ставок', 'rates'))} · ${countLabel(j.errors.length, t('замечание', 'issue'), 'замечания', ui.issueCount)}</summary>${j.errors.map((v) => '<p>' + e(translate(v)) + '</p>').join('') || `<p>${ui.sourceOK}</p>`}</details>`).join('') || `<p>${ui.firstCheck}</p>`}</section>
    <section class="card"><h2>${ui.concentration}</h2>
    <form id="threshold">${inp('threshold', ui.thresholdLabel, prefs().threshold || 40, 'number', 'min="1" max="100" required')}
    <p>${ui.thresholdHint}</p>
    <button class="btn">${ui.saveThreshold}</button></form></section>
    <section class="card"><h2>${ui.personalData}</h2><p>${ui.backupHint}</p>
      <div class="actions"><button class="btn" data-go="export">${i('save')}${ui.export}</button><button class="btn" data-go="import">${ui.restore}</button></div>
      <input type="file" accept=".json" hidden id="file">
    </section></div><div>
    <section class="card"><h2>${ui.sources}</h2><p>${ui.sourceHint}</p>
      ${sources
        .map((name) => {
          const ms = all().filter(
            (m) => !m.manual && (m.kind === 'cex' ? m.protocol : m.protocol.split(' ')[0]) === name,
          );
          const tracked = ms.filter(canRefresh);
          const linked = ms.length - tracked.length;
          const checked = tracked.filter((m) => updateGroup(m) === 'updated').length;
          const hint = linked ? `<small> · ${linked} ${t('по ссылке', 'via link')}</small>` : '';
          return `<div class="kv"><span>${e(name)}${hint}</span><b class="${checked ? (checked === tracked.length ? 'good' : 'gold') : 'dim'}">${tracked.length ? checked + ' / ' + tracked.length : ui.checkSite}</b></div>`;
        })
        .join('')}
      <p>${ui.coverageHint}</p></section></div></div>`;
  $('#threshold').oninput = (ev) => {
    ev.currentTarget.dataset.dirty = 'true';
  };
  $('#threshold').onsubmit = async (ev) => {
    ev.preventDefault();
    if (await save({ threshold: +ev.target.elements.threshold.value })) toast(ui.thresholdSaved);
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
      if (!confirm(`${ui.confirmRestore} ${b.state.entries.length}${ui.exportBeforeRestore}`))
        return;
      if (await save(b.state, b)) toast(ui.restored);
    } catch {
      toast(ui.invalidBackup);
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
  if (!positions.length) return `<p>${ui.concentrationHint}</p>`;
  const flagged = exposures(positions, prefs().threshold || 40);
  return (
    (flagged.map((f) => kv(f.label + ' · ' + f.name, fmt(f.share, 1) + '%')).join('') ||
      `<p>${ui.belowThreshold}</p>`) +
    `<p>${ui.threshold} ` +
    (prefs().threshold || 40) +
    `${ui.changeThreshold}</p>`
  );
}
function analytics() {
  const tracked = all().filter((m) => !prefs().hidden.includes(m.id));
  const risks = tracked.filter((m) => m.blocked);
  const stand = tracked.filter((m) => fresh(m) && eligible(m) && Number.isFinite(m.quote.delta24));
  const shifts = stand
    .sort((a, b) => Math.abs(b.quote.delta24) - Math.abs(a.quote.delta24))
    .slice(0, 7);
  const signals = (list, mover = false) =>
    list
      .map(
        (m) =>
          `<button class="listitem" data-open="${e(m.id)}"><span>${e(m.asset + ' · ' + m.protocol)}<small>${e(chainName(m) + ' · ' + marketName(m))}</small></span>${mover ? deltaCell(m.quote) : '<b class="gold">' + (m.status === 'paused' ? ui.pause : ui.verify) + '</b>'}${i('right', 15)}</button>`,
      )
      .join('') || `<p>${ui.emptyPeriod}</p>`;
  root.innerHTML = `<h1>${ui.analytics}</h1><div class="grid2"><div>
  <section class="card"><h2>${ui.compare}</h2><p>${ui.compareHint}</p>
  <form id="calc" class="formgrid"></form><div id="comparison"></div><p>${ui.comparisonCaveat}</p></section>
  <section class="card"><h2>${ui.portfolioConcentration}</h2>${alerts()}</section>
  <section class="card"><h2>${ui.ratingMethod}</h2>
  ${kv('Tier 1', ui.tierOne) + kv('Tier 2', '6.0 – 7.9') + kv(ui.unranked, ui.tierLow)}
  <p>${ui.ratingMethodNote}</p>
  <p>${ui.collateralNote}</p></section></div>
  <div><section class="card"><h2>${ui.biggestMoves}</h2><p>${ui.changesNote}</p>${signals(shifts, true)}</section>
  <section class="card"><h2>${ui.riskCount} ${risks.length}</h2><p>${ui.restrictionsNote}</p>${signals(risks)}</section></div></div>`;
}
function jump(tab, allTerms = false) {
  filters = defaults(tab);
  if (allTerms) Object.assign(filters, { scope: 'all', term: 'all' });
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
    k === 'stars' ? (on ? ui.addedStar : ui.removedStar) : on ? ui.marketHidden : ui.marketShown,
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
    $('#sortMobile').value = filters.sort;
    rows();
    if (['rate', 'delta', 'avg'].includes(d.sort)) toast(ui.sortNotice);
    return;
  }
  switch (d.go) {
    case 'close':
      sheet.close();
      break;
    case 'updates':
      modal(statusTitle, updateBody(db), true);
      updateControls(sheet, db.sync);
      break;
    case 'retry':
      await refresh(true);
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
$('#settings').onclick = () => navigate('settings');
$('#refresh').onclick = () => refresh();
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
  root.textContent = `${ui.openFailed} ` + err.message;
}
