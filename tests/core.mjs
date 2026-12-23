import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  defaults,
  selectRows,
  exposures,
  chartStats,
  compare,
  link,
  esc,
  fixedException,
} from '../web/core.js';
const m = {
  kind: 'defi',
  score: 7.5,
  chain: 'Base',
  protocol: 'Test',
  market: 'Prime',
  id: 'x',
  asset: 'USDC',
  quote: { unit: 'APR', rate: 4 },
};
const prefs = { stars: ['x'], hidden: [] };
test('Priority and gates apply before sorting', () => {
  const rows = [{ ...m, score: 5.9 }, { ...m, blocked: true }, { ...m, asset: 'DAI', id: 'y' }, m];
  assert.deepEqual(
    selectRows(rows, prefs, defaults()).map((a) => a.asset),
    ['USDC', 'DAI'],
  );
  assert.deepEqual(selectRows([m], { ...prefs, hidden: ['x'] }, defaults()), []);
});
test('Sort APR and APY in separate groups', () => {
  const other = { ...m, quote: { unit: 'APY', rate: 12 } };
  assert.deepEqual(selectRows([other, m], prefs, { ...defaults(), sort: 'rate' }), [m, other]);
});
test('Exceptional fixed product needs a flexible baseline', () => {
  const term = { ...m, term: 30, quote: { unit: 'APR', rate: 7 } };
  assert.ok(fixedException(term, [m, term]));
  assert.ok(!fixedException(term, [term]));
  assert.ok(!fixedException({ ...term, score: 6.9 }, [m]));
  assert.ok(!fixedException({ ...term, quote: { unit: 'APR', rate: 15, conditional: true } }, [m]));
});
test('Fee break-even and portfolio threshold', () => {
  assert.equal(compare(10000, 5, 7, 12, 30).breakEven, 22);
  assert.equal(compare(10000, 5, 5, 12, 30).breakEven, null);
  assert.equal(
    exposures(
      [
        { ...m, value: 100 },
        { ...m, asset: 'DAI', value: 100 },
      ],
      60,
    ).length,
    2,
  );
});
test('History respects gaps and valid observations', () => {
  assert.equal(
    chartStats(
      [
        { at: '2000-01-01', rate: 7 },
        { at: new Date().toISOString(), rate: 3 },
      ],
      7,
    ).avg,
    3,
  );
});
test('Imported values are inert in HTML', () => {
  assert.equal(link('javascript:alert(1)'), '#');
  assert.equal(link('https://user:pwd@example.com'), '#');
  assert.ok(!esc('<img onerror="x">').includes('<'));
});
