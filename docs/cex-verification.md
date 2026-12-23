# Биржи · Сверка публичных ставок / Exchange rate cross-check

**EREBOR 0.2.0** · [28 продуктов / 28 products](../exchanges.json) · 10 бирж / exchanges

| Проверка / Check | UTC | Киев / Kyiv |
| --- | --- | --- |
| Запросы Эребора / Erebor results | 2026-12-23 22:37:39–22:37:43 | 2026-12-24 00:37:39–00:37:43 |
| Чтение публичных страниц / Public page review | 2026-12-23 22:40:55–22:41:49 | 2026-12-24 00:40:55–00:41:49 |

Сверка охватывает публичный текст официальных страниц из поискового индекса. Указано время проверки. Точное время получения каждой страницы индексом неизвестно. Доступность в украинском аккаунте, персональные лимиты и ставки после входа не проверялись. Прочерк означает отсутствие сопоставимого числа. Архивные данные не заполняют пробелы.

This review used the indexed public text of the linked official pages. The times above describe the review. Exact index capture times are unknown. No account was connected. Availability in a Ukrainian account, personal limits and signed-in rates remain unverified. A dash means no comparable figure was visible. Archived rates are excluded.

## Итог / Results

| Метка / Label | Количество / Count | Как читать / Interpretation |
| --- | ---: | --- |
| A | 11 | Совпало публичное значение или указанный максимум · Public figure or ceiling matched |
| B | 4 | Строка видна на сайте, запрос приложения не дал ставки · Page showed a rate, app request failed |
| C | 5 | Значение из API без отдельной строки на странице · API result without an equivalent visible row |
| D | 8 | Ручная проверка, нет однозначной публичной ставки · Manual check, no isolated public rate |

Совпадение чисел не подтверждает начисление на всю сумму. Часть адаптеров Эребора и эта сверка используют одну и ту же страницу, поэтому это проверка чтения и выбора продукта. Отдельной независимой котировки в таком случае нет.

A match checks product selection and parsing. It does not establish the return on an entire balance. When Erebor itself reads the linked page, the two figures share one source.

## Сверка по продуктам / Product details

Ставки указаны в процентах годовых. Для Kraken используется APY, для остальных APR. Знак ≤ обозначает публичный максимум. Все суммы лимитов выражены в единицах актива в строке.

All rates are annual percentages. Kraken quotes APY, the others APR. The ≤ sign marks a public ceiling. Limits are in units of the listed asset.

| Биржа / Venue | Актив / Asset | Продукт / Product | 0.2.0 | Страница / Page | Метка / Label | Условия / Terms |
| --- | --- | --- | ---: | ---: | :---: | --- |
| [WhiteBIT][wb] | USDT | Flex | 2.90% | 2.90% | A | 100–1,000,000 |
| [WhiteBIT][wb] | USDC | Flex | 2.05% | 2.05% | A | 100–400,000 |
| [Bybit][by] | USDT | Easy Earn Flexible | HTTP 403 | 6.65% | B | Только гибкий · Flexible only |
| [Bybit][by] | USDC | Easy Earn Flexible | HTTP 403 | 4.62% | B | Только гибкий · Flexible only |
| [OKX][ok] | USDT | [Ставка займа / Borrowing][ok-api] | 3.20% | — | C | Ориентир · Reference |
| [OKX][ok] | USDC | [Ставка займа / Borrowing][ok-api] | 4.00% | — | C | Ориентир · Reference |
| [OKX][ok] | USDT | Simple Earn Promo | ≤10.00% | ≤10.00% | A | Новым · New users · 500 · 180 дней / days |
| [OKX][ok] | USDC | Simple Earn Promo | ≤10.00% | ≤10.00% | A | Новым · New users · 500 · 180 дней / days |
| [Kraken][kr] | USDG | Stablecoin Rewards | ≤2.00% | ≤2.00% | A | Без Kraken+ · Non-subscriber |
| [Kraken][kr] | AUSD | Stablecoin Rewards | ≤3.00% | ≤3.00% | A | Без Kraken+ · Non-subscriber |
| [Kraken][kr] | USDe | Stablecoin Rewards | ≤4.25% | ≤4.25% | A | Без Kraken+ · Non-subscriber · ≤25,000 |
| [Gate][gu] | USDT | Simple Earn Flexible | — | — | D | Смешанные сроки и промо · Mixed terms and promotion |
| [Gate][ga] | USDD | Simple Earn Flexible | 5.09% | 5.09% | A | Оценка · Estimate |
| [Gate][ga] | USDe | Simple Earn Flexible | 4.75% | 4.75% | A | Оценка · Estimate |
| [Gate][gu] | USDT | [3 дня / days][ga-api] | 2.89% | — | C | Product ID 1 |
| [Gate][gu] | USDT | [60 дней / days][ga-api] | 5.00% | — | C | Product ID 15 |
| [Gate][gu] | USDT | [90 дней / days][ga-api] | 4.47% | — | C | Product ID 16 |
| [Bitget][bg] | USDC | Simple Earn Flexible | ≤6.00% | 6.00% | A | Без VIP · Non-VIP |
| [Bitget][bg] | USDGO | Simple Earn Flexible | ≤6.50% | 3.60–6.50% | A | Совпал максимум · Ceiling matched |
| [Bitget][bg] | USDT | Simple Earn Flexible | — | — | D | Гибкий и 7 дней вместе · Flexible and 7 days grouped |
| [Binance][bc] | USDC | Simple Earn Flexible | HTTP 202 | ≤4.96% | B | См. [отдельную строку][bc] · See [product row][bc] |
| [Binance][bt] | USDT | Simple Earn Flexible | HTTP 202 | ≤4.53% | B | Максимум · Maximum |
| [MEXC][mx] | USDT | Flexible Savings | — | — | D | Только заголовки таблицы · Table headers only |
| [MEXC][mx] | USDC | Flexible Savings | — | — | D | Только заголовки таблицы · Table headers only |
| [KuCoin Global][kc] | USDT | Simple Earn Flexible | — | — | D | [Обзор][ko] загружается · [Overview][ko] showed loading |
| [KuCoin Global][kc] | USDC | Simple Earn Flexible | — | — | D | [Обзор][ko] загружается · [Overview][ko] showed loading |
| [HTX][hx] | USDT | Simple Earn Flexible | — | — | D | Нет читаемого текста · No readable text |
| [HTX][hx] | USDC | Simple Earn Flexible | — | — | D | Нет читаемого текста · No readable text |

## Где легко ошибиться / Product selection checks

- **Bybit.** В строке USDT было также отдельное двухдневное предложение 555%. Для гибкого размещения берётся только строка Flexible. · The separate 555% two-day promotion must stay out of Flexible.
- **Binance.** [Общий список][bn] объединяет продукты. Нижняя граница 3.80% в группе USDC относится к RWUSD. Для сравнения выбрана строка Simple Earn Flexible. · In the USDC group, the 3.80% lower figure belongs to RWUSD. Use the Simple Earn Flexible row.
- **OKX.** Ставка заёмщика не определяет доход вкладчика. [Условия][ok-help] описывают комиссию. Бонусный максимум нельзя суммировать с ориентиром. · The borrowing reference does not establish lender earnings. Check the [fee rules][ok-help]. Never add that reference to the promotional ceiling.
- **Gate и Bitget.** Для USDT на Gate показано 6.61% с акцией для группы продуктов, на Bitget 2.60–3.00% для группы со смешанными сроками. У гибких вкладов нет отдельного подтверждённого числа в этом представлении. · Gate displayed 6.61% including an event bonus and Bitget 2.60–3.00% across terms. Neither group identifies a standalone flexible USDT rate.
- **KuCoin.** Прямая страница Savings была недоступна для чтения. На общей странице не загрузилась таблица. [Уведомление о переходе][ku] объясняет название продукта. · The Savings page was inaccessible and the overview showed no rows. The [migration notice][ku] explains the product name.

Для повторной проверки запустите `python scripts/audit_exchanges.py` и сверяйте строки заново. · To repeat, run `python scripts/audit_exchanges.py` and compare the same product rows again. [Методика / Method](exchange-audit.md)

[wb]: https://whitebit.com/earn/crypto-lending/list/flex
[by]: https://www.bybit.com/en/earn/easy-earn/
[ok]: https://www.okx.com/earn/simple-earn
[ok-api]: https://www.okx.com/api/v5/finance/savings/lending-rate-summary
[ok-help]: https://www.okx.com/ua/help/simple-earn-faq
[kr]: https://support.kraken.com/articles/stablecoin-rewards
[ga]: https://www.gate.com/earn/simple-earn
[gu]: https://www.gate.com/earn/simple-earn?asset=USDT
[ga-api]: https://api.gateio.ws/api/v4/earn/fixed-term/product?type=1&page=1&limit=100
[bg]: https://www.bitget.com/finance/savings
[bn]: https://www.binance.com/en/earn/simple-earn
[bc]: https://www.binance.com/en/earn/usdc
[bt]: https://www.binance.com/en/earn/usdt
[mx]: https://www.mexc.com/earn
[kc]: https://www.kucoin.com/earn/savings
[ko]: https://www.kucoin.com/earn
[ku]: https://www.kucoin.com/announcement/en-kucoin-earn-flexible-product-integration-upgrade
[hx]: https://www.htx.com/en-us/financial/earn/home?activeTab=earnings
