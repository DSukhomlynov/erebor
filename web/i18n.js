// Local-only display preference. Never translate stored values, addresses or identifiers.
import { risksEN } from './i18n-risks.js';

const STORAGE_KEY = 'erebor.lang';
const supported = (code) => code === 'ru' || code === 'en';

export function readLanguage() {
  const query = new URLSearchParams(globalThis.location?.search).get('lang');
  try {
    if (supported(query)) {
      localStorage.setItem(STORAGE_KEY, query);
      return query;
    }
    const saved = localStorage.getItem(STORAGE_KEY);
    if (supported(saved)) return saved;
  } catch {
    // Some private browsing modes reject all storage access.
    if (supported(query)) return query;
  }
  return 'ru';
}

export function changeLanguage(next) {
  if (!supported(next)) return;
  const url = new URL(location.href);
  try {
    localStorage.setItem(STORAGE_KEY, next);
    url.searchParams.delete('lang');
  } catch {
    url.searchParams.set('lang', next);
  }
  // Explicit reload also works on hash routes where changing the URL alone may
  // just move to an anchor without loading the other language's copy.
  history.replaceState(history.state, '', url);
  location.reload();
}

export const lang = readLanguage();
export const locale = lang === 'en' ? 'en-US' : 'ru-RU';
export const t = (ru, en) => (lang === 'en' ? en : ru);
export const dayCount = (n) => n + t(' дн.', n === 1 ? ' day' : ' days');

const plurals = new Intl.PluralRules(locale);
export function countLabel(n, one, few, many) {
  return n + ' ' + ({ one, few }[plurals.select(n)] ?? many);
}

// Exact translations of first-party messages. Preserve unknown messages so
// that a change on the server cannot silently hide a warning.
const labelsEN = new Map([
  ['Биржа', 'Exchange'],
  ['sSUI и другие', 'sSUI and others'],
  ['Bybit · витрина', 'Bybit · product page'],
  ['Morpho · без бонусов', 'Morpho · excluding bonuses'],
  ['Вручную', 'Manual'],
  ['Ставка займов · ориентир', 'Borrowing rate · reference'],
  ['Simple Earn · акция', 'Simple Earn · promotion'],
  ['До комиссии. Лимит индивидуальный', 'Before fees. Account-specific limit'],
  ['Лимит не подтверждён', 'Limit unverified'],
  ['Без лимита суммы', 'No amount cap'],
  ['Доступ только с локального адреса', 'Local access only.'],
  ['Обнови страницу, чтобы восстановить сессию', 'Reload the page to restore your session.'],
  ['Неверный размер или формат запроса', 'Invalid request size or format.'],
  ['Страница не найдена', 'Page not found.'],
  ['Неверные данные', 'Invalid data.'],
  ['Повторяющийся рынок', 'Duplicate market.'],
  [
    'Другая вкладка изменила данные. Обнови страницу перед повтором.',
    'Another tab changed the data. Reload before trying again.',
  ],
  ['Проверь заполненные поля и формат данных', 'Check the fields and data format.'],
  [
    'Ошибка локального хранилища. Проверь доступ к папке данных.',
    'Local storage error. Check access to the data folder.',
  ],
  ['Дневная история источника недоступна', 'Daily data from the provider is unavailable.'],
  ['Пауза или нулевой остаток · не выше 5.9', 'Paused or no liquidity · capped at 5.9'],
  [
    'Ограничение или непроверенный статус · не выше 5.9',
    'Restricted or unverified status · capped at 5.9',
  ],
  ['Свободно менее 2% от объёма · −0.5', 'Less than 2% of volume available · −0.5'],
  [
    'Личная запись. Ставка, лимиты и оценка заданы вручную.',
    'Personal entry. The rate, limits and rating were entered manually.',
  ],
  [
    'DefiLlama · Не удалось получить список рынков.',
    'DefiLlama · Could not retrieve the market list.',
  ],
  [
    'DefiLlama · Часть данных об объёме вкладов недоступна.',
    'DefiLlama · Some deposit volume data is unavailable.',
  ],
  [
    'Merkl · Условия кампании не подтверждены. Учтена только базовая ставка.',
    'Merkl · Could not verify campaign terms. Only the base rate is included.',
  ],
]);

const patternsEN = [
  [/^Merkl · (\d+) программ требуют проверки\.$/, 'Merkl · Check $1 reward programs.'],
  [/^Merkl · Список кампаний получен не полностью\.$/, 'Merkl · Incomplete campaign list.'],
  [/^DeFi · (.+) · нет свежей ставки\.$/, 'DeFi · $1 · no fresh rate.'],
  [/^Simple Earn · (\d+) дн\.$/, 'Simple Earn · $1 days'],
  [/^DefiLlama · HTTP (\d+)\. Проверьте доступ к API\.$/, 'DefiLlama · HTTP $1. Check API access.'],
  [
    /^Morpho · Нет данных о свободных средствах у (\d+) хранилищ\.$/,
    'Morpho · Vaults with no liquidity data · $1.',
  ],
  [
    /^DeFi · Для (\d+) из (\d+) рынков нет свежей ставки\.$/,
    'DeFi · $1 of $2 markets have no fresh rate.',
  ],
  [
    /^DeFi · Прямые данные недоступны для (\d+) рынков\. Проверьте условия на площадке\.$/,
    'DeFi · Direct data unavailable for $1 markets. Verify terms on the platform.',
  ],
  [
    /^(.+) · HTTP (\d+)\. Проверьте доступ на сайте биржи\.$/,
    '$1 · HTTP $2. Check access on the exchange website.',
  ],
  [/^(.+) · ответ не получен или не распознан\.$/, '$1 · Missing or unrecognized response.'],
  [
    /^(.+) · ответ устарел или время источника неверно\.$/,
    '$1 · Stale response or invalid source time.',
  ],
  [
    /^(.+) · подтверждено ставок (\d+) из (\d+)\. Часть условий не удалось проверить\.$/,
    '$1 · $2 of $3 rates confirmed. Some terms could not be verified.',
  ],
  [/^(.+) · обновление недоступно\.$/, '$1 · Update unavailable.'],
  [/^Биржи · сбой источника (.+)$/, 'Exchanges · Provider error $1'],
  [/^DeFi · сбой источника (.+)$/, 'DeFi · Provider error $1'],
  [/^Котировки · сбой источника (.+)$/, 'Prices · Provider error $1'],
  [/^CoinGecko · получено цен: (\d+)\/(\d+)\.$/, 'CoinGecko · $1/$2 prices received.'],
  [/^Не удалось записать обновление (.+)$/, 'Could not save update $1'],
];

function english(value) {
  if (typeof value !== 'string') return value;
  const direct = labelsEN.get(value) ?? risksEN.get(value);
  if (direct !== undefined) return direct;
  for (const [pattern, replacement] of patternsEN) {
    if (pattern.test(value)) return value.replace(pattern, replacement);
  }
  return value;
}
export const translate = (value) => (lang === 'en' ? english(value) : value);

// Account for older entries which only kept the market's ID and display fields.
const personal = (m) => m.manual || m.id?.startsWith('user-') || m.kind === 'custom';
export function marketName(m) {
  if (m.kind === 'wallet' && ['Свободные средства', 'Unallocated funds'].includes(m.market))
    return t('Свободные средства', 'Unallocated funds');
  if (personal(m)) return m.market;
  return translate(m.market);
}
export function marketTerms(m) {
  return [
    m.market,
    m.chain,
    personal(m) ? '' : english(m.market),
    m.kind === 'cex' ? 'Биржа Exchange' : '',
  ];
}
export const chainName = (m) =>
  m.kind === 'cex' && ['Биржа', 'Exchange'].includes(m.chain) ? t('Биржа', 'Exchange') : m.chain;
export const protocolName = (m) =>
  m.kind === 'wallet' && m.defaultWallet ? t('Кошелёк', 'Wallet') : m.protocol;

export function marketLimit(m) {
  const value = m.quote?.limit || m.limit;
  if (!value || personal(m) || m.kind !== 'cex' || lang !== 'en') return value;
  const limit = translate(value);
  if (limit !== value) return limit;
  return value
    .replace(/^Новым · до /, 'New users · up to ')
    .replace(/^До /, 'Up to ')
    .replace(/^Без лимита суммы/, 'No amount cap')
    .replace(' · без Kraken+', ' · without Kraken+')
    .replace(' · без промобонусов', ' · excluding promotions')
    .replace(' · лимит не подтверждён', ' · limit unverified')
    .replace(/(\d+) дн\./g, (_, n) => dayCount(Number(n)))
    .replace(/\d+(?:[ \u00a0]\d{3})*(?:,\d+)?/g, (n) =>
      n.replace(',', '.').replace(/[ \u00a0]/g, ','),
    );
}
