import test from 'node:test';
import assert from 'node:assert/strict';
import { computeLedger, ledgerSummary, validateEntries } from '../web/ledger.js';

const p = { id: 'unit', kind: 'defi', asset: 'USDC', protocol: 'Test', chain: 'Local', market: 'Test' };
const wallet = { ...p, id: 'wallet', kind: 'wallet', market: 'Cash' };
const cex = { ...p, id: 'cex', kind: 'cex', market: 'Fixed' };
const date = '2025-05-15',
  now = Date.parse(date + 'T12:00:00Z');
const tx = (id, kind, qty, fields = {}) => ({ id, kind, date, qty, price: 1, pos: p, ...fields });
const deposit = tx('1', 'deposit', 10000);
const calc = (rows, extra = {}) => computeLedger([], rows, { now, ...extra });
const n = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, `${a} != ${b}`);
function quote(q, other = {}) {
  const market = { ...p, quote: { rate: 10, unit: 'APR', ...q }, ...other };
  return computeLedger([market], [deposit], { now });
}

test('external movements are not investment returns', () => {
  const d = calc(
    [
      { ...deposit, date: '2025-04-07' },
      tx('2', 'deposit', 2000),
      tx('3', 'withdraw', 500),
      tx('4', 'reward', 50),
    ],
    { from: '2025-05-01' },
  );
  assert.equal(d.opening, 10000);
  assert.equal(d.balance, 11550);
  assert.equal(d.profit, 50);
  assert.equal(d.rewards, 50);
  assert.equal(d.change, 0);
  assert.equal(d.history.length, 3);
  assert.equal(d.count, 1);
});

test('no records inside chosen subperiod', () => {
  const d = calc([{ ...deposit, date: '2025-03-10' }], { from: '2025-03-11' });
  assert.equal(d.opening, 10000);
  assert.equal(d.balance, 10000);
  assert.equal(d.profit, 0);
  assert.ok(d.positions[0].old);
});

test('fees, partial withdrawal, valuation delta and reward are separated', () => {
  const d = calc([
    deposit,
    tx('2', 'withdraw', 100),
    tx('3', 'reward', 15),
    tx('4', 'fee', 5),
    tx('5', 'mark', 9910, { price: 0.995 }),
  ]);
  n(d.balance, 9910 * 0.995);
  n(d.rewards, 15);
  n(d.fees, 5);
  n(d.change, -49.55);
  n(d.profit, d.change + d.rewards - d.fees);
});

test('transfers do not inflate deposits, conversion differences remain in performance', () => {
  const d = calc([deposit, tx('2', 'transfer', 523.45, { to: wallet, received: 523.4, toPrice: 1 })]);
  n(d.balance, 9999.95);
  n(d.profit, -0.05);
  n(d.free, 523.4);
  n(d.deposits, 10000);
  assert.equal(d.count, 2);
  assert.equal(d.month, null);
});

test('a fee cannot overdraw a balance or precede a deposit', () => {
  assert.throws(() => calc([deposit, tx('2', 'fee', 10001)]), /Недостаточно/);
  assert.throws(() => calc([deposit, tx('2', 'withdraw', 1, { date: '2025-05-14' })]), /Недостаточно/);
  const paid = calc([tx('1', 'deposit', 0.3), tx('2', 'fee', 0.1), tx('3', 'withdraw', 0.2)]);
  assert.equal(paid.balance, 0);
  assert.equal(paid.count, 0);
});

test('a fixed-duration incentive ends after 12 days', () => {
  const d = quote({ base: 7, bonus: 3, bonusEnd: '2025-05-27T12:00:00Z' });
  n(d.month, (10000 * (0.07 * 30 + 0.03 * 12)) / 365);
  n(d.year, 10000 * (0.07 + (0.03 * 12) / 365));
  n(d.day, (10000 * 0.1) / 365);
  n(quote({ base: 7, bonus: 3, bonusEnd: '2025-05-14T12:00:00Z' }).year, 700);
});

test('unknown or unconfirmed bonus is not extrapolated', () => {
  n(quote({ base: 5, bonus: 5 }).year, 500);
  n(quote({ base: 5, bonus: 5, conditional: true, bonusEnd: '2026-09-01T00:00:00Z' }).year, 500);
  n(
    quote({ base: 5, bonus: 5, conditional: true, confirmed: true, bonusEnd: '2026-09-01T00:00:00Z' })
      .year,
    1000,
  );
  assert.equal(quote({ bonus: 5 }).month, null);
});

test('APY compounds, APR accrues linearly, partial forecasts flagged', () => {
  const apy = quote({ unit: 'APY' });
  n(apy.month, 10000 * (Math.pow(1.1, 30 / 365) - 1));
  n(apy.year, 1000);
  n(quote({}).month, (10000 * 0.1 * 30) / 365);
  for (const invalid of [{ days: 7 }, { snapshot: true }, { stale: true }, { unit: 'x' }]) {
    const d = quote(invalid);
    assert.equal(d.incomplete, true);
    assert.equal(d.unknown, 10000);
    assert.equal(d.month, null);
  }
  assert.equal(quote({}, { status: 'paused' }).year, null);
  assert.equal(quote({}, { term: 30 }).year, null);
});

test('listed exchange ceilings are excluded, manual position rates may be overridden and cleared', () => {
  const entries = [tx('a', 'deposit', 800, { pos: cex })];
  const markets = [{ ...cex, quote: { rate: 79, unit: 'APR' } }];
  assert.equal(computeLedger(markets, entries, { now }).month, null);
  entries.push(tx('b', 'rate', 0, { pos: cex, apr: 4 }));
  n(computeLedger(markets, entries, { now }).year, 32);
  entries.push(tx('c', 'rate', 0, { pos: cex, apr: null }));
  assert.equal(computeLedger(markets, entries, { now }).year, null);
  const d = calc([{ ...deposit, apr: 2.5 }, tx('2', 'deposit', 1000, { pos: cex })]);
  n(d.year, 250);
  n(d.unknown, 1000);
  assert.ok(d.incomplete);
});

test('empty, corrupted and malicious-looking import fields cannot alter event logic', () => {
  assert.equal(ledgerSummary([], []).count, 0);
  assert.equal(validateEntries([deposit]), true);
  assert.equal(validateEntries([deposit, deposit]), false);
  assert.equal(validateEntries([{ ...deposit, kind: 'constructor' }]), false);
  assert.equal(validateEntries([{ ...deposit, date: '2025-02-30' }]), false);
  assert.equal(validateEntries([{ ...deposit, qty: Infinity }]), false);
  assert.equal(validateEntries([{ ...deposit, price: -1 }]), false);
  assert.equal(validateEntries([{ ...deposit, note: '<b>cash</b>' }]), true);
  assert.equal(
    validateEntries([deposit, tx('2', 'transfer', 10, { to: p, received: 10, toPrice: 1 })]),
    false,
  );
  assert.equal(
    validateEntries([deposit, tx('2', 'deposit', 1, { pos: { ...p, asset: 'not-usdc' } })]),
    false,
  );
});

test('weighted annual rate is available only for comparable positions, excluding cash', () => {
  const rows = [
    { ...deposit, apr: 5 },
    tx('2', 'deposit', 5000, { pos: cex, apr: 8 }),
    tx('3', 'deposit', 10000, { pos: wallet }),
  ];
  const d = calc(rows);
  n(d.average.rate, 6);
  assert.equal(d.average.unit, 'APR');
  const unknown = [deposit, ...rows.slice(1)];
  assert.equal(calc(unknown).average, null);
  const mixed = computeLedger([{ ...p, quote: { rate: 5, unit: 'APY' } }], unknown, { now });
  assert.equal(mixed.average, null);
  n(mixed.year, 900);
});

test('partial withdrawal keeps precise token units and a closed position resets its manual rate', () => {
  const tiny = tx('2', 'withdraw', 0.0000000001);
  const row = calc([deposit, tiny]);
  assert.equal(row.positions[0].qty, 9999.9999999999);
  const rows = [
    { ...deposit, apr: 1 },
    tiny,
    tx('3', 'withdraw', 9999.9999999999),
    tx('4', 'deposit', 5),
  ];
  const restarted = calc(rows);
  assert.equal(restarted.balance, 5);
  assert.equal(restarted.month, null);
  assert.throws(() => calc([deposit, tiny, tx('3', 'withdraw', 10000)]), /Недостаточно/);
});
