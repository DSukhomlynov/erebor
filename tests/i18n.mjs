import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// Each test file runs in its own Node process. Use the browser's public URL setting
// for the English run without installing browser libraries or network dependencies.
globalThis.location = { search: '?lang=en' };
const {
  lang,
  locale,
  t,
  translate,
  marketLimit,
  marketName,
  chainName,
  protocolName,
  dayCount,
  countLabel,
  readLanguage,
  changeLanguage,
} = await import('../web/i18n.js');
const { ui } = await import('../web/i18n-ui.js');
const {
  fmt,
  money,
  pct,
  compact,
  date,
  archiveDate,
  selectRows,
  defaults,
  merklUrl,
  marketsForUrl,
} = await import('../web/core.js');
const { computeLedger, parseAmount, renderLedger } = await import('../web/ledger.js');
const load = (file) => readFileSync(new URL('../' + file, import.meta.url), 'utf8');
const markets = [...JSON.parse(load('catalog.json')), ...JSON.parse(load('exchanges.json'))];
const cyrillic = /\p{Script=Cyrillic}/u;

test('English UI covers every referenced label with English-only copy', () => {
  assert.equal(lang, 'en');
  assert.equal(locale, 'en-US');
  assert.equal(t('RU', 'EN'), 'EN');
  for (const [name, text] of Object.entries(ui)) {
    assert.equal(typeof text, 'string', name);
    assert.ok(text.trim(), name);
    assert.doesNotMatch(text, cyrillic, name);
    assert.doesNotMatch(
      text,
      /[<>"]/,
      'UI text must be safe in markup and double-quoted attributes',
    );
  }
  for (const file of ['app.js', 'ledger.js', 'core.js']) {
    for (const [, label] of load('web/' + file).matchAll(/(?<!-)\bui\.(\w+)/g)) {
      assert.ok(Object.hasOwn(ui, label), file + ' · ' + label);
    }
  }
});

test('Every bundled market has an English name, risk note, conditions and source labels', () => {
  assert.ok(markets.length > 0);
  for (const m of markets) {
    const q = m.quote ?? {};
    const fields = [
      marketName(m),
      protocolName(m),
      chainName(m),
      translate(m.risk),
      marketLimit(m),
      translate(q.source),
      translate(q.reward),
      translate(q.liquiditySource),
    ];
    assert.ok(translate(m.risk)?.length, m.id);
    for (const text of fields.filter(Boolean))
      assert.doesNotMatch(text, cyrillic, m.id + ' · ' + text);
  }
});

test('Source diagnostics retain counts, codes and unknown warnings', () => {
  const messages = [
    'Биржи · сбой источника (ValueError)',
    'Не удалось записать обновление (PermissionError)',
    'Котировки · сбой источника (ValueError)',
    'CoinGecko · получено цен: 7/13.',
    'Дневная история источника недоступна',
    'Gate · HTTP 403. Проверьте доступ на сайте биржи.',
    'Kraken · ответ не получен или не распознан.',
    'Bybit · ответ устарел или время источника неверно.',
    'OKX · подтверждено ставок 2 из 3. Часть условий не удалось проверить.',
    'Morpho · Нет данных о свободных средствах у 17 хранилищ.',
    'DefiLlama · HTTP 502. Проверьте доступ к API.',
    'DeFi · Для 2 из 76 рынков нет свежей ставки.',
    'DeFi · Прямые данные недоступны для 7 рынков. Проверьте условия на площадке.',
    'Merkl · Условия кампании не подтверждены. Учтена только базовая ставка.',
    'Ограничение или непроверенный статус · не выше 5.9',
    'Пауза или нулевой остаток · не выше 5.9',
    'Свободно менее 2% от объёма · −0.5',
    'Другая вкладка изменила данные. Обнови страницу перед повтором.',
  ];
  for (const text of messages) {
    const english = translate(text);
    assert.doesNotMatch(english, cyrillic);
    assert.deepEqual(english.match(/\d+/g), text.match(/\d+/g));
  }
  assert.equal(translate('Unknown provider'), 'Unknown provider');
  assert.equal(translate('constructor'), 'constructor');
  assert.equal(translate('Новая ошибка'), 'Новая ошибка');
  assert.equal(translate(null), null);
});

test('Limits retain the source precision and English thousands separator', () => {
  const label = (limit) => marketLimit({ kind: 'cex', quote: { limit } });
  assert.equal(label('1 – 20 000 000 USDT · 3 дн.'), '1 – 20,000,000 USDT · 3 days');
  assert.equal(label('3,60–6,50% · лимит не подтверждён'), '3.60–6.50% · limit unverified');
  assert.equal(label('До 25 000 USDe · без Kraken+'), 'Up to 25,000 USDe · without Kraken+');
  assert.equal(
    label('1,23 – 123 456,789 USDT · без промобонусов'),
    '1.23 – 123,456.789 USDT · excluding promotions',
  );
  assert.equal(label('Новым · до 500 USDC · 1 дн.'), 'New users · up to 500 USDC · 1 day');
});

test('Translated search works without modifying stored values or identifiers', () => {
  const row = {
    id: 'cex-demo',
    kind: 'cex',
    protocol: 'Demo',
    market: 'Ставка займов · ориентир',
    chain: 'Биржа',
    asset: 'USDC',
  };
  const before = JSON.stringify(row);
  const state = { stars: [], hidden: [] };
  for (const word of ['exchange', 'reference', 'займов', 'demo']) {
    assert.deepEqual(selectRows([row], state, { ...defaults('cex'), search: word }), [row]);
  }
  assert.equal(JSON.stringify(row), before);
});

test('Product links resolve to the intended market, network and asset', () => {
  const cases = [
    [
      'https://app.merkl.xyz/opportunities/5701731715065456649',
      'Morpho V2',
      'Robinhood Chain',
      'USDG',
    ],
    ['https://fluid.io/sui/lending', 'Fluid', 'Sui', 'USDC'],
    [
      'https://pro.aave.com/explore/reserve/avalanche/core/main/USDT?tab=earn',
      'Aave V4',
      'Avalanche',
      'USDT',
    ],
    [
      'https://pro.aave.com/explore/reserve/avalanche/core/main/USDC?tab=earn',
      'Aave V4',
      'Avalanche',
      'USDC',
    ],
  ];
  for (const [url, protocol, chain, asset] of cases) {
    const found = marketsForUrl(markets, url);
    assert.equal(found.length, 1, url);
    assert.deepEqual([found[0].protocol, found[0].chain, found[0].asset], [protocol, chain, asset]);
    assert.deepEqual(
      selectRows(
        markets,
        { stars: [], hidden: [] },
        { ...defaults(), scope: 'all', term: 'all', search: url },
      ),
      found,
    );
  }
  for (const m of markets.filter((m) => m.merklId)) {
    assert.deepEqual(marketsForUrl(markets, merklUrl(m) + '/?ref=ignored'), [m]);
  }
  assert.equal(merklUrl({ merklId: 'bad/index.html' }), '');
  assert.deepEqual(marketsForUrl(markets, 'https://example.org/' + markets[0].poolId), []);
  assert.deepEqual(marketsForUrl(markets, 'https://name:pw@fluid.io/sui/lending'), []);
});

test('Custom market and wallet labels stay exactly as entered even on translation matches', () => {
  const custom = {
    id: 'user-1',
    kind: 'cex',
    market: 'Simple Earn · акция',
    protocol: 'Биржа',
    limit: 'До 500 USDT',
  };
  assert.equal(marketName(custom), custom.market);
  assert.equal(protocolName(custom), custom.protocol);
  assert.equal(marketLimit(custom), custom.limit);
  assert.equal(chainName({ kind: 'defi', chain: 'Биржа' }), 'Биржа');
  assert.equal(protocolName({ kind: 'wallet', protocol: 'Кошелёк' }), 'Кошелёк');
  assert.equal(
    protocolName({ kind: 'wallet', protocol: 'Кошелёк', defaultWallet: true }),
    'Wallet',
  );
  assert.equal(marketName({ kind: 'wallet', market: 'Свободные средства' }), 'Unallocated funds');
});

test('Public vault links preserve the network even when two chains use an identical address', () => {
  const address = '0x' + 'ab'.repeat(20);
  const morpho = [
    { url: 'https://app.morpho.org/base/vault/' + address + '/base-vault', vaultAddress: address },
    {
      url: 'https://app.morpho.org/ethereum/vault/' + address + '/ethereum-vault',
      vaultAddress: address,
    },
  ];
  const euler = ['ethereum', 'monad'].map((network) => ({
    url: 'https://app.euler.finance/lend/' + address + '?network=' + network,
  }));
  assert.deepEqual(
    marketsForUrl(morpho, 'https://app.morpho.org/base/vault/' + address + '/?tab=earn'),
    [morpho[0]],
  );
  assert.deepEqual(marketsForUrl(morpho, 'https://app.morpho.org/op/vault/' + address), []);
  assert.deepEqual(marketsForUrl(euler, euler[1].url + '&ref=link'), [euler[1]]);
  assert.deepEqual(
    marketsForUrl(euler, 'https://app.euler.finance/lend/' + address + '?network=plasma'),
    [],
  );
  const pool = { poolId: 'demo-id' };
  assert.deepEqual(marketsForUrl([pool], 'https://defillama.com/yields/pool/demo-id'), [pool]);
});

test('English amounts and dates format independently of OS locale', () => {
  assert.equal(fmt(1200.1), '1,200.10');
  assert.equal(money(-1750), '−$1,750.00');
  assert.equal(pct(4.3), '4.30%');
  assert.equal(compact(1234567), '$1.2M');
  assert.equal(compact(null), '—');
  assert.equal(dayCount(1), '1 day');
  assert.equal(dayCount(30), '30 days');
  assert.equal(countLabel(1, 'check', 'checks', 'checks'), '1 check');
  assert.equal(countLabel(3, 'check', 'checks', 'checks'), '3 checks');
  const value = '2025-09-11T15:30:00';
  assert.equal(date(value, true), '15:30');
  assert.match(archiveDate(value), /Sep .*11/);
  assert.equal(date('invalid'), '—');
  assert.equal(archiveDate(undefined), '—');
});

test('English decimal parsing supports grouped amounts and rejects malformed inputs', () => {
  assert.equal(parseAmount('1,250.75'), 1250.75);
  assert.equal(parseAmount(' -1.50 '), -1.5);
  assert.equal(parseAmount('1 200.5'), 1200.5);
  assert.equal(parseAmount('0.0000000001'), 1e-10);
  for (const bad of ['1,2', '1 2', '1.2.3', 'Infinity', '1e3', '1.00000000001', '', '1,23,456'])
    assert.throws(() => parseAmount(bad), /decimal/);
});

test('Ledger language changes only display fields, including mapped exchange names and dates', () => {
  const pos = {
    id: 'cex-demo',
    kind: 'cex',
    protocol: 'Demo',
    asset: 'USDT',
    chain: 'Биржа',
    market: 'Simple Earn · акция',
  };
  const entries = [
    {
      id: 'item',
      kind: 'deposit',
      date: '2025-03-08',
      pos,
      qty: 1500,
      price: 1,
      note: '<b>Награды</b>',
    },
  ];
  const before = JSON.stringify(entries);
  const root = { innerHTML: '', querySelector: () => ({}) };
  renderLedger(root, { entries, markets: [] });
  assert.match(root.innerHTML, /Mar 08, 2025/);
  assert.match(root.innerHTML, /Simple Earn · promotion/);
  assert.match(root.innerHTML, /Exchange/);
  assert.match(root.innerHTML, /&lt;b&gt;Награды&lt;\/b&gt;/);
  assert.doesNotMatch(root.innerHTML, /<b>Награды<\/b>/);
  assert.equal(computeLedger([], entries).balance, 1500);
  assert.equal(JSON.stringify(entries), before);
});

test('Language preference persists and a blocked storage area has a URL fallback', () => {
  let saved = 'en',
    url,
    reloads = 0;
  globalThis.location = {
    search: '',
    href: 'http://127.0.0.1:8791/?lang=en#settings',
    reload: () => ++reloads,
  };
  globalThis.history = {
    state: null,
    replaceState: (_, __, u) => {
      url = u;
    },
  };
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => (key === 'erebor.lang' ? saved : null),
      setItem: (_, v) => {
        saved = v;
      },
    },
  });
  assert.equal(readLanguage(), 'en');
  changeLanguage('ru');
  assert.equal(saved, 'ru');
  assert.equal(url.hash, '#settings');
  assert.equal(url.search, '');
  assert.equal(reloads, 1);
  changeLanguage('invalid');
  assert.equal(reloads, 1);
  globalThis.location.search = '?lang=en';
  assert.equal(readLanguage(), 'en');
  assert.equal(saved, 'en');
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    get() {
      throw new Error('Access denied');
    },
  });
  globalThis.location.search = '';
  assert.equal(readLanguage(), 'ru');
  changeLanguage('en');
  assert.equal(url.search, '?lang=en');
  globalThis.location.search = url.search;
  assert.equal(readLanguage(), 'en');
});
