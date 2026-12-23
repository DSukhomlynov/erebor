import test from 'node:test';
import assert from 'node:assert/strict';
import { lang, t, marketLimit, countLabel, chainName } from '../web/i18n.js';
import {
  fmt,
  money,
  chartStats,
  defaults,
  selectRows,
  displayRate,
  displayUnit,
  published,
  marketsForUrl,
  fresh,
  eligible,
  fixedException,
} from '../web/core.js';
import { parseAmount, computeLedger } from '../web/ledger.js';

const row = {
  kind: 'defi',
  protocol: 'Demo',
  chain: 'Base',
  asset: 'USDC',
  market: 'Lending',
  id: 'one',
  score: 8,
};
const quote = { unit: 'APR', rate: 4, base: 4, bonus: 0, available: 1200 };
const base = { ...row, quote };
const now = Date.parse('2025-08-01T12:00:00Z');
const state = { stars: ['one'], hidden: [] };
const filtered = (list, flags) =>
  selectRows(list, state, { ...defaults(), ...flags }).map((m) => m.id);
const changeQuote = (id, fields) => ({ ...row, id, quote: { ...quote, ...fields } });

test('Russian defaults preserve decimal commas, labels, plural forms and input precision', () => {
  assert.equal(lang, 'ru');
  assert.equal(t('Данные', 'Data'), 'Данные');
  assert.equal(fmt(1.5), '1,50');
  assert.equal(money(null), '—');
  assert.equal(parseAmount('12 345,10'), 12345.1);
  assert.equal(parseAmount('1\u00a0234.1234567890'), 1234.123456789);
  assert.equal(parseAmount('0,0000000001'), 1e-10);
  assert.throws(() => parseAmount('1,2,3'));
  const checks = (n) => countLabel(n, 'ставка', 'ставки', 'ставок');
  assert.equal(checks(1), '1 ставка');
  assert.equal(checks(12), '12 ставок');
  assert.equal(checks(23), '23 ставки');
  assert.equal(chainName({ kind: 'cex', chain: 'Биржа' }), 'Биржа');
  assert.equal(marketLimit({ kind: 'cex', limit: 'До 500 USDT' }), 'До 500 USDT');
});

test('Favorites, rewards and liquidity filters combine without treating a missing balance as zero', () => {
  const bonus = changeQuote('one', { bonus: 2, rate: 6 });
  const intrinsic = changeQuote('two', { intrinsicReward: 0.25 });
  const expired = changeQuote('three', { expired: true, bonus: 4 });
  const markets = [
    bonus,
    intrinsic,
    expired,
    changeQuote('missing', { available: null }),
    changeQuote('zero', { available: 0 }),
    changeQuote('old', { available: 500, stale: true }),
    changeQuote('closed', { withdrawPaused: true }),
  ];
  assert.deepEqual(filtered(markets, { hasReward: true }), ['one', 'two']);
  assert.deepEqual(filtered(markets, { positiveLiquidity: true }), ['one', 'two', 'three']);
  assert.deepEqual(
    filtered(markets, { positiveLiquidity: true, favoritesOnly: true, hasReward: true }),
    ['one'],
  );
  assert.deepEqual(filtered(markets, { tab: 'bonus' }), ['one', 'two']);
  assert.deepEqual(filtered(markets, { positiveLiquidity: true, liq: '2000' }), []);
});

test('LP and PT cards require separate filters across tabs and never qualify as flexible exceptions', () => {
  const lp = { ...base, strategy: 'lp', id: 'lp', manual: true };
  const pt = {
    ...base,
    strategy: 'pt',
    id: 'pt',
    manual: true,
    term: 90,
    quote: { ...quote, rate: 20 },
  };
  const markets = [base, lp, pt];
  assert.deepEqual(filtered(markets, {}), ['one']);
  assert.deepEqual(filtered(markets, { scope: 'all', term: 'all' }), ['one']);
  assert.deepEqual(filtered(markets, { includeLP: true }), ['one', 'lp']);
  assert.deepEqual(filtered(markets, { includePT: true }), ['one', 'pt']);
  assert.deepEqual(filtered(markets, { includeLP: true, includePT: true, term: 'fixed' }), ['pt']);
  assert.equal(fixedException(pt, markets), false);
  assert.equal(
    selectRows(markets, { stars: ['lp', 'pt'], hidden: [] }, defaults('stars')).length,
    0,
  );
});

test('DeFi sorting and minimum-rate filters reflect the primary rate, never the unconfirmed ceiling', () => {
  const promo = changeQuote('one', { bonus: 25, possible: 29, conditional: true });
  const confirmed = changeQuote('one', { rate: 29, bonus: 25, conditional: true, confirmed: true });
  const other = changeQuote('two', { rate: 8, base: 8 });
  assert.equal(displayRate(promo), 4);
  assert.equal(displayRate(confirmed), 29);
  assert.equal(displayRate({ ...promo, kind: 'cex', quote: { ...promo.quote, rate: 29 } }), 29);
  assert.deepEqual(filtered([promo, other], { sort: 'rate' }), ['two', 'one']);
  assert.deepEqual(filtered([promo, other], { rate: '5' }), ['two']);
  assert.deepEqual(filtered([confirmed, other], { rate: '5', sort: 'rate' }), ['one', 'two']);
});

test('An unknown or expired promotional rate stays absent in fresh and numeric filters', () => {
  const expired = changeQuote('one', { rate: null, base: null, expired: true, conditional: true });
  assert.equal(fresh(expired), false);
  for (const filter of [
    { scope: 'live' },
    { rate: '0' },
    { positiveLiquidity: true },
    { tab: 'bonus' },
  ])
    assert.deepEqual(filtered([expired], filter), []);
  assert.deepEqual(filtered([base], { rate: '0' }), ['one']);
});

test('An exchange ceiling alone is not a promotion and a borrower reference does not outrank an offer', () => {
  const cex = (id, fields = {}) => ({ ...changeQuote(id, fields), kind: 'cex' });
  const promo = { ...cex('promo'), liveSource: 'OKX Promo' };
  const list = [
    cex('ceiling', { conditional: true }),
    cex('reference', { indicative: true, rate: 22 }),
    promo,
    cex('duration', { promoDays: 1 }),
    cex('intrinsic', { intrinsicReward: 0.1 }),
    cex('bonus', { bonus: 2 }),
    cex('expired', { promoDays: 2, expired: true }),
  ];
  const bonus = selectRows(list, state, defaults('bonus')).map((m) => m.id);
  assert.deepEqual(bonus, ['promo', 'duration', 'intrinsic', 'bonus']);
  const offers = [
    cex('reference', { indicative: true, rate: 22 }),
    cex('apy', { unit: 'APY', rate: 4 }),
    { ...cex('borrower', { rate: 0.8 }), indicative: true },
    cex('apr', { rate: 3 }),
  ];
  for (const dir of [1, -1]) {
    assert.deepEqual(
      selectRows(offers, state, { ...defaults('cex'), sort: 'rate', dir })
        .slice(0, 2)
        .map((m) => m.id),
      ['apr', 'apy'],
    );
  }
});

test('Liquidity and source gates override a high manual rating and exclude automated yield forecasts', () => {
  const tx = { kind: 'deposit', id: 'deposit', pos: row, date: '2025-08-01', qty: 100, price: 1 };
  for (const flag of [
    'withdrawPaused',
    'supplyUnavailable',
    'statusUnverified',
    'frozen',
    'deprecated',
  ]) {
    const m = changeQuote('one', { [flag]: true });
    assert.equal(eligible(m), false, flag);
    assert.deepEqual(filtered([m], {}), [], flag);
    assert.deepEqual(filtered([m], { scope: 'risk' }), ['one'], flag);
    const ledger = computeLedger([m], [tx], { now });
    assert.equal(ledger.year, null, flag);
    assert.ok(ledger.positions[0].warning, flag);
  }
});

test('LP and PT forecasts require an explicit personal APR regardless of the market quote', () => {
  for (const strategy of ['lp', 'pt']) {
    const tx = {
      kind: 'deposit',
      id: 'deposit',
      pos: row,
      date: '2025-08-01',
      qty: 1000,
      price: 1,
    };
    const m = { ...base, strategy };
    assert.equal(computeLedger([m], [tx], { now }).year, null);
    assert.equal(computeLedger([m], [{ ...tx, apr: 5 }], { now }).year, 50);
    assert.equal(computeLedger([base], [{ ...tx, pos: { ...row, strategy } }], { now }).year, null);
  }
});

test('Chart lines break beyond 1.5x the expected hourly or daily sampling interval', () => {
  const point = (hours) => ({ at: new Date(now - hours * 3600000).toISOString(), rate: 3 });
  const local = chartStats([point(0), point(3.01), point(1.5)], 7, now);
  const external = chartStats([point(74), point(36), point(0)], 7, now, true);
  assert.deepEqual([...local.gaps], [1]);
  assert.deepEqual([...external.gaps], [1]);
  assert.equal(chartStats([], 7, now).gaps.size, 0);
  assert.equal(chartStats([point(1), point(0)], 7, now).gaps.size, 0);
});

test('Public token address, vault, pool ID and multiple search words all work', () => {
  const m = { ...base, assetAddress: 'Token-ABC', vaultAddress: 'Vault-012', poolId: 'Pool-345' };
  for (const word of ['token-abc', 'vault-012', 'pool-345', 'usdc BASE Demo'])
    assert.deepEqual(filtered([m], { search: word }), ['one']);
  const item = { ...base, kind: 'cex', chain: 'Биржа', market: 'Simple Earn · акция' };
  assert.deepEqual(filtered([item], { tab: 'cex', search: 'exchange promotion' }), ['one']);
  assert.deepEqual(filtered([{ ...item, manual: true }], { tab: 'cex', search: 'promotion' }), []);
});

test('Merkl incentive references resolve locally without losing precision', async () => {
  const { merklUrl, marketsForUrl } = await import('../web/core.js');
  const market = { ...base, incentiveId: '11955964678328285026' };
  const link = 'https://app.merkl.xyz/opportunities/11955964678328285026';
  assert.equal(merklUrl(market), link);
  assert.deepEqual(marketsForUrl([market], link), [market]);
  assert.deepEqual(filtered([market], { search: market.incentiveId }), ['one']);
  assert.equal(merklUrl({ incentiveId: '12/x' }), '');
});

test('Campaign dates retain the year, duration rounds down and ended offers have no countdown', async () => {
  const { fullDate, remaining, canRefresh } = await import('../web/core.js');
  assert.match(fullDate('2026-07-01T14:00:00Z'), /2026/);
  assert.match(fullDate('2027-07-01T14:00:00Z'), /2027/);
  assert.equal(fullDate('no date'), '—');
  assert.equal(remaining('2025-08-03T14:11:23Z', now), '2 дн. 2 ч');
  assert.equal(remaining('2025-08-01T12:01:00Z', now), 'Меньше часа');
  assert.equal(remaining('2025-08-01T12:00:00Z', now), '');
  assert.equal(remaining(undefined, now), '');
  assert.equal(canRefresh(base), true);
  assert.equal(canRefresh({ ...base, manual: true }), false);
  assert.equal(canRefresh({ kind: 'cex' }), false);
  assert.equal(canRefresh({ kind: 'cex', liveSource: 'Example' }), true);
});

test('advertised APR governs list ranking and filters without rewriting personal APY', () => {
  const offer = changeQuote('one', {
    unit: 'APY',
    rate: 3.1,
    base: 3.1,
    bonus: 4.3,
    possible: 7.4,
    publicBase: 3.1,
    publicBonus: 4.21,
    publicRate: 7.31,
    publicUnit: 'APR',
  });
  const other = changeQuote('two', { rate: 7 });
  assert.equal(displayRate(offer), 7.31);
  assert.equal(displayUnit(offer), 'APR');
  assert.deepEqual(filtered([other, offer], { sort: 'rate' }), ['one', 'two']);
  assert.deepEqual(filtered([offer, other], { unit: 'APR', rate: '7.3' }), ['one']);
  assert.deepEqual(filtered([offer, other], { unit: 'APY' }), []);
  assert.equal(offer.quote.rate, 3.1);
  assert.equal(offer.quote.unit, 'APY');
  for (const fields of [
    { expired: true },
    { bonusUnverified: true },
    { publicUnit: 'unknown' },
    { publicBase: null },
    { publicRate: 7.45 },
    { publicBonus: -1, publicRate: 2.1 },
  ]) {
    const item = { ...offer, quote: { ...offer.quote, ...fields } };
    assert.equal(published(item.quote), false);
    assert.equal(displayRate(item), 3.1);
    assert.equal(displayUnit(item), 'APY');
  }
  assert.equal(displayRate({ ...offer, kind: 'cex' }), 3.1);
  assert.equal(displayUnit({ ...offer, kind: 'cex' }), 'APY');
});

test('deposit and current campaign URLs locate the same asset without a static ID', () => {
  const item = {
    ...base,
    depositUrl: 'https://fluid.io/sui/lending/usdc?mode=deposit',
    quote: { ...quote, opportunityId: '9209895411456244339' },
  };
  for (const url of [
    item.depositUrl,
    'https://app.merkl.fr/opportunities/9209895411456244339',
    'https://app.merkl.xyz/opportunities/9209895411456244339?utm=campaign',
  ]) {
    assert.deepEqual(marketsForUrl([otherRow(), item], url), [item]);
  }
  function otherRow() {
    return { ...base, id: 'other', depositUrl: 'https://fluid.io/1/lending/usdc' };
  }
  assert.deepEqual(marketsForUrl([item], 'https://app.merkl.xyz/opportunities/123456'), []);
});

test('Aave reserve links preserve market and underlying while ignoring tracking parameters', () => {
  const stem = 'https://app.aave.com/reserve-overview/?';
  const asset = '0x' + 'AF'.repeat(20);
  const rows = ['proto_mainnet_v3', 'proto_base_v3'].map((m) => ({
    ...base,
    id: m,
    depositUrl: stem + 'marketName=' + m + '&underlyingAsset=' + asset,
  }));
  const query = stem + 'underlyingAsset=' + asset.toLowerCase() + '&marketName=proto_base_v3&ref=1';
  assert.deepEqual(marketsForUrl(rows, query), [rows[1]]);
  assert.deepEqual(marketsForUrl(rows, query.replace('0xaf', '0xab')), []);
});

test('Compound displays its two-decimal Net APR but preserves precision for estimates', () => {
  const item = changeQuote('one', { rate: 2.55784507, siteApr: 2.55, source: 'Compound III' });
  assert.equal(displayRate(item), 2.55);
  assert.equal(item.quote.rate, 2.55784507);
  item.quote.expired = true;
  item.quote.rate = 2.49;
  assert.equal(displayRate(item), 2.49);
});
