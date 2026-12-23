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
export const fmt = (x, d = 2) =>
  Number.isFinite(x)
    ? x.toLocaleString('ru-RU', { maximumFractionDigits: d, minimumFractionDigits: d })
    : '—';
export const pct = (x) => (Number.isFinite(x) ? fmt(x) + '%' : '—');
export const money = (x) => (Number.isFinite(x) ? (x < 0 ? '−' : '') + '$' + fmt(Math.abs(x)) : '—');
export const compact = (x) =>
  x == null
    ? '—'
    : x >= 1e9
      ? '$' + fmt(x / 1e9) + ' млрд'
      : x >= 1e6
        ? '$' + fmt(x / 1e6, 1) + ' млн'
        : x >= 1e3
          ? '$' + fmt(x / 1e3, 1) + ' тыс.'
          : '$' + fmt(x, 0);
export const date = (s, short = false) =>
  !s || !Number.isFinite(Date.parse(s))
    ? '—'
    : new Date(s).toLocaleString(
        'ru-RU',
        short
          ? { hour: '2-digit', minute: '2-digit' }
          : { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' },
      );
export const tier = (x) => (x == null ? 'dim' : x >= 8 ? 'good' : x >= 6 ? 'gold' : 'bad');
export const displayRate = (m) => m.quote?.possible ?? m.quote?.rate;
export const priority = ['USDC', 'USDT', 'USDT0'];
export function fresh(m) {
  return !!m.quote && !m.quote.stale && !m.quote.snapshot;
}
export function eligible(m) {
  return !m.blocked && m.score >= 6 && !m.indicative && !m.quote?.indicative;
}
export function actionable(m) {
  return eligible(m) && fresh(m) && !m.quote.conditional && !m.quote.days;
}
export function fixedException(m, markets) {
  if (!m.term || m.score < 7 || !actionable(m) || m.quote.unit !== 'APR' || m.quote.bonus > 0)
    return false;
  const alternatives = markets.filter(
    (x) =>
      x.asset === m.asset && !x.term && actionable(x) && x.quote.unit === 'APR' && x.kind === m.kind,
  );
  return (
    alternatives.length > 0 && m.quote.rate >= Math.max(...alternatives.map((x) => x.quote.rate)) + 3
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
    scope: tab === 'defi' ? 'rated' : 'all',
    term: 'flex',
    sort: 'score',
    dir: -1,
  };
}
export function selectRows(markets, state, f) {
  const search = f.search.trim().toLowerCase().split(/\s+/);
  const rows = markets.filter((m) => {
    const q = m.quote;
    if (f.tab === 'hidden' ? !state.hidden.includes(m.id) : state.hidden.includes(m.id)) return false;
    if (['defi', 'cex'].includes(f.tab) && m.kind !== f.tab) return false;
    if (f.tab === 'stars' && !state.stars.includes(m.id)) return false;
    if (f.tab === 'bonus' && !(q?.bonus > 0 || q?.conditional)) return false;
    if (
      (f.asset && m.asset !== f.asset) ||
      (f.chain && m.chain !== f.chain) ||
      (f.protocol && m.protocol !== f.protocol)
    )
      return false;
    if (
      (f.min && !(m.score >= +f.min)) ||
      (f.rate && !(q?.rate >= +f.rate)) ||
      (f.unit && q?.unit !== f.unit)
    )
      return false;
    if (f.liq && (q?.available == null || q.available < +f.liq)) return false;
    if (
      (f.scope === 'rated' && !eligible(m)) ||
      (f.scope === 'live' && !(fresh(m) && eligible(m))) ||
      (f.scope === 'risk' && eligible(m))
    )
      return false;
    if ((f.term === 'fixed' && !m.term) || (f.term === 'flex' && m.term && !fixedException(m, markets)))
      return false;
    const words = [m.protocol, m.asset, m.market, m.chain, m.assetAddress, m.id].join(' ').toLowerCase();
    return search.every((word) => words.includes(word));
  });
  const rank = (m) =>
    ({
      score: m.score,
      rate: m.quote?.rate,
      available: m.quote?.available,
      delta: m.quote?.delta24,
      protocol: m.protocol,
      asset: m.asset,
      avg: m.quote?.avg30,
    })[f.sort];
  const getRank = (m) => (priority.includes(m.asset) ? priority.indexOf(m.asset) : 4);
  const dataRank = (m) => (m.blocked ? 3 : fresh(m) ? 0 : m.quote ? 1 : 2);
  return rows.sort((a, b) => {
    const x = rank(a),
      y = rank(b);
    if (x == null || y == null) {
      if (x !== y) return (x == null) - (y == null);
    }
    if (['rate', 'avg', 'delta'].includes(f.sort)) {
      const group = (m) =>
        dataRank(m) * 10 + (m.quote?.unit === 'APR' ? 0 : 3) + (m.quote?.days ? 1 : 0);
      if (group(a) !== group(b)) return group(a) - group(b);
    }
    const diff = typeof x === 'string' ? x.localeCompare(y) : (x ?? 0) - (y ?? 0);
    return (
      f.dir * diff ||
      dataRank(a) - dataRank(b) ||
      getRank(a) - getRank(b) ||
      (b.score ?? 0) - (a.score ?? 0) ||
      a.protocol.localeCompare(b.protocol)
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
export function chartStats(series, days, now = Date.now()) {
  const data = series
    .filter(
      (d) =>
        Date.parse(d.at) >= now - days * 86400000 &&
        Date.parse(d.at) <= now + 300000 &&
        Number.isFinite(d.rate),
    )
    .sort((a, b) => Date.parse(a.at) - Date.parse(b.at));
  if (!data.length) return { data };
  const rates = data.map((x) => x.rate);
  return {
    data,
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
    ['asset', 'Актив'],
    ['protocol', 'Площадка'],
    ['chain', 'Сеть'],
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
