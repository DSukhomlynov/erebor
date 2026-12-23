import test from 'node:test';
import assert from 'node:assert/strict';
import { updateBody, updateGroup } from '../web/update-status.js';

const at = '2026-12-23T11:30:00Z';
const market = (id, quote = {}) => ({
  id,
  asset: 'USDC',
  protocol: 'Fluid',
  chain: 'Sui',
  market: 'Lending',
  kind: 'defi',
  quote: { rate: 0.65, at, ...quote },
});

test('a fresh response may still need a retry', () => {
  assert.equal(updateGroup(market('good')), 'updated');
  for (const fields of [
    { bonusUnverified: true },
    { campaignScan: 'partial' },
    { vaultRewardUnverified: true },
    { statusUnverified: true },
    { crossCheck: 'conflict' },
    { coverage: 'base_only' },
  ]) {
    assert.equal(updateGroup(market('partial', fields)), 'partial');
    assert.equal(updateGroup(market('stale', { stale: true, ...fields })), 'missing');
  }
  for (const fields of [{ snapshot: true }, { rate: null }, { rate: NaN }])
    assert.equal(updateGroup(market('x', fields)), 'missing');
  assert.equal(updateGroup({ quote: null }), 'missing');
});

test('monitoring excludes manual products and keeps snapshots out of successful history', () => {
  const db = {
    runs: [{ at, errors: ['<bad error>'] }],
    markets: [
      market('1', { snapshot: true }),
      market('2', { bonusUnverified: true, statusUnverified: true }),
      market('3', { rate: 0, source: '<source>' }),
      { ...market('4'), manual: true },
      { ...market('5'), kind: 'cex' },
      { ...market('6'), kind: 'cex', liveSource: 'Bybit', quote: null },
    ],
  };
  const content = updateBody(db);
  assert.match(content, /<strong>1 \/ 4<\/strong>/);
  assert.match(content, /data-count="3"/);
  assert.match(content, /База обновлена/);
  assert.match(content, /Статус рынка не подтверждён/);
  assert.equal(content.match(/Последняя ставка · —/g).length, 2);
  assert.equal(content.match(/class="update-row"/g).length, 4);
  assert.doesNotMatch(content, /<bad error>|<source>/);
  assert.match(content, /&lt;source&gt;/);
  assert.match(content, /&lt;bad error&gt;/);
});

test('unrated discoveries are escaped, separate from monitored offers and retry counts', () => {
  const db = { markets: [market('ok'), market('missing', { stale: true })], runs: [] };
  const group = 'data-update-group="discoveries"';
  assert.ok(!updateBody(db).includes(group));
  assert.ok(!updateBody({ ...db, discoveries: [] }).includes(group));
  const offer = {
    protocol: '<protocol>',
    chain: 'Sui & <other>',
    asset: '"USDC"',
    rate: 5.75,
    unit: 'APR',
    conditional: true,
    at,
    receiptAddress: '0x12345678901234567890abcdef',
  };
  const extra = {
    ...offer,
    receiptAddress: 'a"><img>',
    at: '<date>',
    unit: '<unit>',
    rate: 0,
    conditional: false,
  };
  const html = updateBody({ ...db, discoveries: [offer, extra] });
  assert.match(html, /<strong>1 \/ 2<\/strong>/);
  assert.match(html, /data-count="1"/);
  assert.equal(html.match(/class="update-row"/g).length, 2);
  const section = html.split(group)[1];
  assert.match(section, /Новые предложения вне каталога · 2/);
  assert.match(section, /нет оценки надёжности/);
  assert.match(section, /До 5,75% APR/);
  assert.match(section, /0,00% &lt;unit&gt;/);
  assert.doesNotMatch(section, /До 0,00%/);
  assert.match(section, /Проверено · [^<]*2026/);
  assert.match(section, /title="0x12345678901234567890abcdef">0x123456…abcdef/);
  assert.match(section, /title="a&quot;&gt;&lt;img&gt;"/);
  assert.match(section, /&lt;protocol&gt; · &quot;USDC&quot;/);
  assert.match(section, /Sui &amp; &lt;other&gt;/);
  assert.doesNotMatch(section, /<img|<date>|<unit>|<other>|<protocol>|data-open|href=/);
  const noAddress = updateBody({ ...db, discoveries: [{ ...offer, receiptAddress: null }] });
  assert.doesNotMatch(noAddress.split(group)[1], /<code|Контракт/);
});
