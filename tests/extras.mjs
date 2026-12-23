import { test } from 'node:test';
import assert from 'node:assert/strict';
import { offer, projection } from '../web/compare.js';
import { eventList, follows, watchSelector, eventText } from '../web/watch-ui.js';
import {
  assetRisk,
  chainRisk,
  historyItems,
  isOffPeg,
  priceCard,
  sharedCard,
  sharedExposure,
  statusDetails,
  summaryStrip,
} from '../web/risks.js';

const now = Date.parse('2026-01-01T00:00:00Z');
const q = {
  unit: 'APR',
  rate: 6,
  base: 4,
  bonus: 2,
  bonusEnd: '2026-01-13T00:00:00Z',
  available: 1000,
};
const market = {
  id: 'one',
  kind: 'defi',
  asset: 'USDC',
  protocol: 'Example',
  chain: 'Example',
  market: 'Main',
  score: 8,
  quote: q,
};
const state = { alerts: { scope: 'stars', deviation: 1 }, hidden: [], stars: ['one'], notes: {} };
const price = { deviation: -1.2, price: 0.988, currency: 'USD', timestamp: now / 1000 };
const db = { state, markets: [market], prices: { USDC: price }, notifications: { events: [] } };
const flat = (base) => ({ base, bonus: 0, duration: 0 });
const epsilon = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, `${a} vs ${b}`);

test('confirmed bonus applies to the first twelve days only', () => {
  const rate = offer(market, now);
  assert.deepEqual(rate, { base: 4, bonus: 2, duration: 12 });
  const r = projection(36500, 30, flat(3), rate, [1, 2, 3, 4]);
  epsilon(r.before, 90);
  epsilon(r.after, 144);
  epsilon(r.fees, 10);
  epsilon(r.net, 44);
  assert.equal(r.breakEven, 4);
});
test('break-even is bounded by the investment horizon, including a temporary reversal', () => {
  const r = projection(36500, 30, flat(5), { base: 2, bonus: 6, duration: 5 }, [5]);
  assert.equal(r.breakEven, 2);
  assert.ok(r.lostAdvantage);
  assert.ok(r.net < 0);
  assert.equal(projection(1000, 1, flat(3), flat(5), [1]).breakEven, null);
  assert.equal(projection(1000, 30, flat(5), flat(5), [0]).breakEven, null);
  assert.equal(projection(36500, 10, flat(0), flat(1), [10]).breakEven, 10);
});
test('one-time fees and fractional expiry durations', () => {
  const a = projection(36500, 12, { base: 2, bonus: 2, duration: 0.5 }, flat(4), [1, 0, 0]);
  epsilon(a.net, 22);
  epsilon(a.daily, 1);
  assert.equal(a.breakEven, 1);
  const b = projection(10000, 30, flat(4), flat(6), [5]);
  epsilon(b.net, 600000 / 36500 - 5);
});
test('invalid amounts, horizons or rates cannot produce a forecast', () => {
  for (const v of [Infinity, -1, 0, NaN, '1', 1e20])
    assert.equal(projection(v, 12, flat(1), flat(2), [0]), null);
  for (const d of [0, 1.1, 3651, NaN]) assert.equal(projection(1, d, flat(1), flat(2), [0]), null);
  for (const n of [null, {}, flat(-101), { ...flat(3), bonus: -1 }])
    assert.equal(projection(1, 1, flat(1), n, [0]), null);
  assert.equal(projection(1, 1, flat(1), flat(2), [-2]), null);
});
test('no public ceiling, LP, APY, unknown liquidity or stale data in comparison', () => {
  for (const data of [
    { blocked: true },
    { term: 30 },
    { manual: true },
    { kind: 'cex' },
    { strategy: 'lp' },
    { strategy: 'pt' },
    { score: 4 },
  ]) {
    assert.equal(offer({ ...market, ...data }), null);
  }
  for (const v of [
    { available: null },
    { available: 0 },
    { unit: 'APY' },
    { stale: true },
    { days: 7 },
    { indicative: true },
    { rate: 7 },
  ])
    assert.equal(offer({ ...market, quote: { ...q, ...v } }), null);
  assert.deepEqual(offer({ ...market, quote: { ...q, conditional: true } }, now), {
    ...flat(4),
    baseOnly: true,
  });
  assert.deepEqual(offer({ ...market, quote: { ...q, bonusEnd: null } }, now), {
    ...flat(4),
    baseOnly: true,
  });
});
test('watch scope and explicit market preferences respect hidden/custom markets', () => {
  assert.equal(follows(market, state), true);
  assert.equal(follows(market, { ...state, notes: { one: { watch: false } } }), false);
  assert.equal(follows(market, { ...state, stars: [], notes: { one: { watch: true } } }), true);
  assert.equal(follows(market, { ...state, hidden: ['one'] }), false);
  assert.equal(follows({ ...market, manual: true }, state), false);
  assert.equal(watchSelector({ ...market, manual: true }, state), '');
  assert.match(watchSelector(market, state), /name="watch"/);
});
test('event render escapes markup in custom and archived content', () => {
  const data = {
    ...db,
    markets: [{ ...market, market: '<img src=x>' }],
    notifications: {
      events: [
        {
          timestamp: now / 1000,
          status: 'local',
          event: { code: 'above', market: 'one', previous: 4, value: 6 },
        },
        {
          timestamp: now / 1000,
          status: 'local',
          event: {
            code: 'digest',
            leads: [{ market: 'one', value: 6 }],
            watched: 1,
            fresh: 1,
            blocked: 0,
          },
        },
      ],
    },
  };
  const html = eventList(data);
  assert.match(html, /&lt;img/);
  assert.doesNotMatch(html, /<img/);
  assert.match(eventText({ code: 'depth', pct: 20 }), /20/);
  assert.match(
    eventText({ code: 'depeg', value: 0.98, pct: -2, asset: 'USDC', currency: 'USD' }),
    /USD/,
  );
  assert.doesNotMatch(
    historyItems([{ timestamp: now, old: 7.1, new: 6, cause: 'status', source: '<svg/>' }]),
    /<svg/,
  );
});
test('a shared reference is not counted twice within a single position', () => {
  const p1 = { id: 'morpho-v2-050ce30b', value: 1 };
  const p2 = { id: 'morpho-v2-beef0e08', value: 2 };
  assert.equal(sharedExposure([p1, p1]).length, 0);
  assert.equal(sharedExposure([p1, { ...p2, value: 0 }]).length, 0);
  const result = sharedExposure([p1, p2]);
  assert.equal(result[0].label, 'cbBTC');
  assert.equal(result[0].rows.length, 2);
  assert.match(sharedCard(db, [p1, p2]), /cbBTC/);
});
test('peg warning triggers on both sides, never on an old price', () => {
  for (const deviation of [-1.1, -1, 1, 1.1]) assert.ok(isOffPeg({ ...price, deviation }, 1));
  assert.ok(!isOffPeg({ ...price, stale: true }, 1));
  assert.ok(!isOffPeg({}, 1));
  assert.match(priceCard(db), /CoinGecko/);
  assert.match(summaryStrip(db, { count: 0 }), /USDC/);
  assert.equal(summaryStrip({ ...db, prices: {} }, { count: 0 }), '');
  assert.ok(assetRisk('USDT0').includes('USDT'));
  assert.ok(chainRisk(market));
  assert.ok(statusDetails(market));
});

test('The home page renders available cash, forecasts and realized results with a nonempty ledger', () => {
  const html = summaryStrip(db, { count: 1, free: 101, month: 11, profit: -17, incomplete: true });
  assert.match(html, /101,00/);
  assert.match(html, /11,00/);
  assert.match(html, /−\$17,00/);
  assert.match(html, /Данные неполные/);
});

test('Rates in local events and digests always display the original unit', () => {
  const ev = { code: 'above', value: 6, previous: 4, unit: 'APY' };
  assert.match(eventText(ev), /6,00% APY/);
  assert.match(eventText({ ...ev, unit: 'APR' }), /6,00% APR/);
  const digest = {
    code: 'digest',
    fresh: 1,
    watched: 1,
    blocked: 0,
    leads: [{ unit: 'APY', value: 5, market: 'one' }],
  };
  const html = eventList({
    ...db,
    notifications: { events: [{ timestamp: now / 1000, status: 'local', event: digest }] },
  });
  assert.match(html, /5,00% APY/);
  assert.doesNotMatch(html, /APR/);
});
