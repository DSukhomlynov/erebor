import { ui } from './i18n-ui.js';
import { locale, t, marketTerms } from './i18n.js';
// Formatting and ranking are kept independent of the DOM for repeatable tests.
export const esc = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch],
  );
export function link(s) {
  try {
    const u = new URL(s);
    return u.protocol === 'https:' && !u.username && !u.password ? esc(u.href) : '#';
  } catch {
    return '#';
  }
}
export function merklUrl(m) {
  const campaign = m.quote?.opportunityId || m.merklId || m.incentiveId;
  return typeof campaign === 'string' && /^\d{1,25}$/.test(campaign)
    ? 'https://app.merkl.xyz/opportunities/' + campaign
    : '';
}

// Compare public URLs locally. A campaign page and the deposit page may be
// different, and several exchange offers may share the same product page.
function sourceKey(value) {
  if (!value || link(value) === '#') return null;
  const url = new URL(value);
  let path = url.pathname.replace(/\/$/, '');
  // A vault address can be deployed on more than one chain. Keep the
  // network, while ignoring human-readable vault names and tracking tags.
  if (url.hostname === 'app.morpho.org') {
    const vault = path.match(/^\/[a-z0-9-]+\/vault\/0x[\da-f]{40}(?=\/|$)/i);
    if (vault) path = vault[0].toLowerCase();
  }
  if (url.hostname === 'app.aave.com' && path === '/reserve-overview') {
    const market = url.searchParams.get('marketName') ?? '';
    const asset = url.searchParams.get('underlyingAsset') ?? '';
    path += '?' + market.toLowerCase() + '&' + asset.toLowerCase();
  }
  if (url.hostname === 'app.euler.finance' && /^\/lend\/0x[\da-f]{40}$/i.test(path)) {
    path = path.toLowerCase() + '?network=' + (url.searchParams.get('network') ?? '').toLowerCase();
  }
  if (['app.merkl.xyz', 'app.merkl.fr'].includes(url.host) && /^\/opportunities\//.test(path))
    return 'https://app.merkl.xyz' + path;
  return url.origin + path;
}
export function marketsForUrl(markets, value) {
  const wanted = sourceKey(value);
  if (!wanted) return [];
  const pool = wanted.match(/^https:\/\/defillama\.com\/yields\/pool\/([\da-z-]+)$/i);
  return markets.filter((m) => {
    if (
      [m.url, m.infoUrl, m.depositUrl, m.campaignUrl, merklUrl(m)].some(
        (candidate) => sourceKey(candidate) === wanted,
      )
    )
      return true;
    return pool && m.poolId && pool[1].toLowerCase() === m.poolId.toLowerCase();
  });
}
const numberFormats = new Map();
export function fmt(x, d = 2) {
  if (!Number.isFinite(x)) return '—';
  if (!numberFormats.has(d))
    numberFormats.set(
      d,
      new Intl.NumberFormat(locale, { maximumFractionDigits: d, minimumFractionDigits: d }),
    );
  return numberFormats.get(d).format(x);
}
export const pct = (x) => (Number.isFinite(x) ? fmt(x) + '%' : '—');
export const money = (x) =>
  Number.isFinite(x) ? (x < 0 ? '−' : '') + '$' + fmt(Math.abs(x)) : '—';
export const compact = (x) =>
  !Number.isFinite(x)
    ? '—'
    : x >= 1e9
      ? '$' + fmt(x / 1e9) + t(' ', '') + ui.billions
      : x >= 1e6
        ? '$' + fmt(x / 1e6, 1) + t(' ', '') + ui.millions
        : x >= 1e3
          ? '$' + fmt(x / 1e3, 1) + t(' ', '') + ui.thousands
          : '$' + fmt(x, 0);
const timeOpts = { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' };
const dateOpts = { day: '2-digit', month: 'short' };
const timeOnly = new Intl.DateTimeFormat(locale, timeOpts);
const dateTime = new Intl.DateTimeFormat(locale, { ...dateOpts, ...timeOpts });
const dateOnly = new Intl.DateTimeFormat(locale, dateOpts);
const timestamp = new Intl.DateTimeFormat(locale, { ...dateOpts, year: 'numeric', ...timeOpts });
export const fullDate = (s) =>
  !s || !Number.isFinite(Date.parse(s)) ? '—' : timestamp.format(new Date(s));
export function remaining(s, now = Date.now()) {
  const ms = Date.parse(s) - now;
  if (!(ms > 0)) return '';
  const hours = Math.floor(ms / 3600000);
  if (hours === 0) return t('Меньше часа', 'Less than an hour');
  const days = Math.floor(hours / 24);
  return [days ? days + t(' дн.', 'd') : '', hours % 24 ? (hours % 24) + t(' ч', 'h') : '']
    .filter(Boolean)
    .join(' ');
}

export const canRefresh = (m) => !m.manual && (m.kind === 'defi' || !!m.liveSource);

export const date = (s, short = false) =>
  !s || !Number.isFinite(Date.parse(s)) ? '—' : (short ? timeOnly : dateTime).format(new Date(s));
export const archiveDate = (s) =>
  !s || !Number.isFinite(Date.parse(s)) ? '—' : dateOnly.format(new Date(s));
export const tier = (x) => (x == null ? 'dim' : x >= 8 ? 'good' : x >= 6 ? 'gold' : 'bad');
// Only a reconciled advertised rate can override the personal estimate in the list.
export const published = (q) =>
  q &&
  !q.expired &&
  !q.bonusUnverified &&
  Number.isFinite(q.publicRate) &&
  q.publicBonus >= 0 &&
  q.publicBase >= 0 &&
  ['APR', 'APY'].includes(q.publicUnit) &&
  Number.isFinite(q.publicBase) &&
  Number.isFinite(q.publicBonus) &&
  Math.abs(q.publicBase + q.publicBonus - q.publicRate) < 0.0001;
export const displayUnit = (m) =>
  m.kind === 'defi' && published(m.quote) ? m.quote.publicUnit : m.quote?.unit;
export const displayRate = (m) => {
  const q = m.quote;
  if (q?.source === 'Compound III' && !q.expired && Number.isFinite(q.siteApr)) return q.siteApr;
  if (m.kind === 'defi' && published(q)) return q.publicRate;
  if (m.kind === 'defi' && q?.possible != null && !q.confirmed) return q.base;
  return q?.rate;
};
export const specialStrategy = (m) => ['lp', 'pt'].includes(m.strategy);
export const priority = ['USDC', 'USDT', 'USDT0'];
export function fresh(m) {
  return Number.isFinite(m.quote?.rate) && !m.quote.stale && !m.quote.snapshot;
}
function openMarket(m) {
  const q = m.quote;
  return (
    !m.blocked &&
    !q?.withdrawPaused &&
    !q?.supplyUnavailable &&
    !q?.statusUnverified &&
    !q?.frozen &&
    !q?.deprecated
  );
}
export function eligible(m) {
  return openMarket(m) && m.score >= 6 && !m.indicative && !m.quote?.indicative;
}
export function actionable(m) {
  return !specialStrategy(m) && eligible(m) && fresh(m) && !m.quote.conditional && !m.quote.days;
}
export function fixedException(m, markets) {
  if (!m.term || m.score < 7 || !actionable(m) || m.quote.unit !== 'APR' || m.quote.bonus > 0)
    return false;
  const alternatives = markets.filter(
    (x) =>
      x.asset === m.asset &&
      !x.term &&
      actionable(x) &&
      x.quote.unit === 'APR' &&
      x.kind === m.kind,
  );
  return (
    alternatives.length > 0 &&
    m.quote.rate >= Math.max(...alternatives.map((x) => x.quote.rate)) + 3
  );
}
export function defaults(tab = 'defi') {
  return {
    tab,
    search: '',
    asset: '',
    chain: '',
    protocol: '',
    min: '',
    rate: '',
    unit: '',
    liq: '',
    hasReward: false,
    favoritesOnly: false,
    positiveLiquidity: false,
    includeLP: false,
    includePT: false,
    scope: tab === 'defi' ? 'rated' : 'all',
    term: ['bonus', 'stars', 'hidden'].includes(tab) ? 'all' : 'flex',
    sort: 'score',
    dir: -1,
  };
}
export function selectRows(markets, state, f) {
  const search = f.search.trim().toLowerCase().split(/\s+/);
  const byUrl = /^https:\/\//i.test(f.search.trim())
    ? new Set(marketsForUrl(markets, f.search.trim()))
    : null;
  const rows = markets.filter((m) => {
    const q = m.quote;
    if (f.tab === 'hidden' ? !state.hidden.includes(m.id) : state.hidden.includes(m.id))
      return false;
    if (['defi', 'cex'].includes(f.tab) && m.kind !== f.tab) return false;
    if ((f.tab === 'stars' || f.favoritesOnly) && !state.stars.includes(m.id)) return false;
    const rewarded = q?.intrinsicReward > 0 || (!q?.expired && q?.bonus > 0);
    // An exchange's "up to" rate may just describe a cap or a regional range.
    // A named promotion still belongs here when its rate must be checked manually.
    const promotion =
      m.kind === 'cex' ? m.liveSource === 'OKX Promo' || q?.promoDays > 0 : q?.conditional;
    if (f.tab === 'bonus' && !rewarded && !(promotion && !q?.expired)) return false;
    if (f.hasReward && !rewarded) return false;
    if (
      f.positiveLiquidity &&
      (!fresh(m) || !openMarket(m) || !Number.isFinite(q.available) || q.available <= 0)
    )
      return false;
    if ((m.strategy === 'lp' && !f.includeLP) || (m.strategy === 'pt' && !f.includePT))
      return false;
    if (
      (f.asset && m.asset !== f.asset) ||
      (f.chain && m.chain !== f.chain) ||
      (f.protocol && m.protocol !== f.protocol)
    )
      return false;
    if (
      (f.min && !(m.score >= +f.min)) ||
      (f.rate && !(Number.isFinite(displayRate(m)) && displayRate(m) >= +f.rate)) ||
      (f.unit && displayUnit(m) !== f.unit)
    )
      return false;
    if (f.liq && (q?.available == null || q.available < +f.liq)) return false;
    if (
      (f.scope === 'rated' && !eligible(m)) ||
      (f.scope === 'live' && !(fresh(m) && eligible(m))) ||
      (f.scope === 'risk' && eligible(m))
    )
      return false;
    if (
      (f.term === 'fixed' && !m.term) ||
      (f.term === 'flex' && m.term && !specialStrategy(m) && !fixedException(m, markets))
    )
      return false;
    if (byUrl) return byUrl.has(m);
    if (!search[0]) return true;
    const words = [
      m.protocol,
      m.asset,
      ...marketTerms(m),
      m.assetAddress,
      m.vaultAddress,
      m.poolId,
      m.merklId,
      m.incentiveId,
      q?.opportunityId,
      m.id,
      m.strategy,
    ]
      .join(' ')
      .toLowerCase();
    return search.every((word) => words.includes(word));
  });
  const rank = (m) =>
    ({
      score: m.score,
      rate: displayRate(m),
      available: m.quote?.available,
      delta: m.quote?.delta24,
      protocol: m.protocol,
      asset: m.asset,
      avg: m.quote?.avg30,
    })[f.sort];
  const getRank = (m) => (priority.includes(m.asset) ? priority.indexOf(m.asset) : 4);
  const dataRank = (m) => (m.blocked ? 3 : fresh(m) ? 0 : m.quote ? 1 : 2);
  const reference = (m) => Boolean(m.indicative || m.quote?.indicative);
  return rows.sort((a, b) => {
    const x = rank(a),
      y = rank(b);
    if ((x == null) !== (y == null)) return (x == null) - (y == null);
    if (['rate', 'avg', 'delta'].includes(f.sort)) {
      if (reference(a) !== reference(b)) return reference(a) - reference(b);
      const group = (m) =>
        dataRank(m) * 10 + (displayUnit(m) === 'APR' ? 0 : 3) + (m.quote?.days ? 1 : 0);
      if (group(a) !== group(b)) return group(a) - group(b);
    }
    const diff = typeof x === 'string' ? x.localeCompare(y, locale) : (x ?? 0) - (y ?? 0);
    return (
      f.dir * diff ||
      dataRank(a) - dataRank(b) ||
      getRank(a) - getRank(b) ||
      (b.score ?? 0) - (a.score ?? 0) ||
      a.protocol.localeCompare(b.protocol, locale)
    );
  });
}
export function compare(amount, previous, next, fees, days) {
  const extra = (amount * (next - previous)) / 36500;
  return {
    net: extra * days - fees,
    daily: extra,
    breakEven: extra > 0 ? Math.ceil(fees / extra) : null,
  };
}
export function chartStats(series, days, now = Date.now(), external = false) {
  const data = series
    .filter(
      (d) =>
        Date.parse(d.at) >= now - days * 86400000 &&
        Date.parse(d.at) <= now + 300000 &&
        Number.isFinite(d.rate),
    )
    .sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  const gaps = new Set();
  const maxStepMs = 1.5 * (external ? 24 : 1) * 3600_000;
  for (let n = 1; n < data.length; ++n) {
    if (Date.parse(data[n].at) - Date.parse(data[n - 1].at) > maxStepMs) gaps.add(n);
  }
  if (!data.length) return { data, gaps };
  const rates = data.map((x) => x.rate);
  return {
    data,
    gaps,
    min: Math.min(...rates),
    max: Math.max(...rates),
    avg: rates.reduce((s, x) => s + x, 0) / rates.length,
  };
}

export function exposures(positions, threshold) {
  const total = positions.reduce((sum, p) => sum + p.value, 0);
  if (!total) return [];
  const flags = [];
  for (const [field, label] of [
    ['asset', ui.asset],
    ['protocol', ui.platform],
    ['chain', ui.network],
  ]) {
    const groups = new Map();
    for (const p of positions) {
      if ((field === 'protocol' && p.kind === 'wallet') || (field === 'chain' && p.kind === 'cex'))
        continue;
      const name = field === 'protocol' ? p.protocol.replace(/ V[34]$/, '') : p[field];
      groups.set(name, (groups.get(name) || 0) + p.value);
    }
    for (const [name, value] of groups) {
      const share = (value / total) * 100;
      if (share >= threshold) flags.push({ label, name, share, value });
    }
  }
  return flags;
}
