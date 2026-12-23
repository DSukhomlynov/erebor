# DeFi · Сверка с интерфейсом / Visitor rate check

**24 декабря 2026, Киев (UTC+2) · 24 December 2026, Kyiv (UTC+2)**

Проверены 29 позиций из [каталога](../catalog.json). В Chrome без входа и без кошелька удалось прочитать 25 ставок прямо на экране. Для четырёх позиций Jupiter окно условий закрывало таблицу. Их данные из текста страницы выделены отдельно. Условия не принимались. Цифры не подтверждают доступность бонусов конкретному кошельку.

The check covers 29 catalogue entries. A signed-out Chrome session showed 25 rates directly. Jupiter's terms dialog obscured four more. Those four are reported separately as rendered text. No terms were accepted and no wallet was connected. Reward eligibility remains account-specific.

**Как читать / Reading the figures**

- Время в строке относится к чтению страницы. Эребор 0.2.0 опросил источники в 00:37:40–00:37:43. Для сравнения взяты полные публичные ставки до персональных ограничений. Разница рассчитана по округлённым значениям в процентных пунктах.
- Row times record page observations. The 0.2.0 collector ran at 00:37:40–00:37:43. The comparison uses full public rates before personal eligibility checks. Differences use displayed precision and percentage points.
- Повторный запрос к API отмечен отдельной колонкой. Замеры сделаны в разное время, поэтому небольшие расхождения сами по себе не доказывают ошибку. / API rechecks have their own column. Observations are asynchronous, so a small difference alone cannot identify a defect.

## Fluid · Net APR

| Сеть и актив / Network and asset | Киев / Kyiv | 0.2.0 | Экран / Screen | Δ, п.п. / pp | API 00:44 |
| --- | --- | ---: | ---: | ---: | ---: |
| [Sui · USDC](https://fluid.io/sui/lending/usdc?mode=deposit) | 00:42:34 | 0.60% | 8.99% | +8.39 | 9.00% |
| [Ethereum · USDC](https://fluid.io/1/lending/usdc?mode=deposit) | 00:42:54 | 4.68% | 4.67% | -0.01 | 4.67% |
| [Ethereum · USDT](https://fluid.io/1/lending/usdt?mode=deposit) | 00:42:54 | 3.68% | 3.68% | 0.00 | 3.68% |
| [Ethereum · GHO](https://fluid.io/1/lending/gho?mode=deposit) | 00:43:31 | 6.18% | 6.22% | +0.04 | 6.22% |
| [Ethereum · USDtb](https://fluid.io/1/lending/usdtb?mode=deposit) | 00:42:54 | 4.69% | 4.69% | 0.00 | 4.69% |
| [Arbitrum · USDC](https://fluid.io/42161/lending/usdc?mode=deposit) | 00:43:45 | 4.60% | 4.60% | 0.00 | 4.60% |
| [Arbitrum · USDT0](https://fluid.io/42161/lending/usdt-4a03f37e7d3fc243e3f99341d36f4b829bee5e03?mode=deposit) | 00:43:45 | 4.27% | 4.27% | 0.00 | 4.27% |
| [Base · USDC](https://fluid.io/8453/lending/usdc?mode=deposit) | 00:44:02 | 4.62% | 4.62% | 0.00 | 4.62% |
| [Base · EURC](https://fluid.io/8453/lending/eurc?mode=deposit) | 00:44:02 | 1.22% | 1.22% | 0.00 | 1.22% |
| [Plasma · USDT0](https://fluid.io/9745/lending/usdt0?mode=deposit) | 00:44:20 | 4.55% | 4.55% | 0.00 | 4.55% |

**Sui USDC.** Разбивка Fluid в 00:42:34, 00:43:31 и 00:44:31 показала 0.59% от займов и 8.40% в [наградах SUI](https://app.merkl.xyz/opportunities/sui/FLUID_SUI_LENDING/8fe9e6e80431c694). Версия 0.2.0 пропустила всю награду. У повторного сбора результат 0.599632 + 8.40036797 = 8.99999997%. Округлённый итог на 0.01 п.п. отличается от Fluid. В интерфейсе доступны только две цифры после запятой.

Fluid showed 0.59% lending plus 8.40% SUI incentives at all three observations. The original collector missed the incentive. The combined recheck rounds to 9.00%, 0.01 pp above the screen. The page did not expose more decimal places.

**EVM.** В 00:40:27 обход через Fluid v2 повторил исходные девять ставок. К 00:44:05 обновились USDC и GHO на Ethereum. Все девять ставок совпали с экраном. GHO на экране состоял из 4.82% и 1.40% награды. У [второго рынка USDT на Arbitrum](https://fluid.io/42161/lending/usdt-9b27d2bedc67237a038434a88e912c02a4afec80?mode=deposit) был другой адрес и 9.00% APR. У [GHO на Plasma](https://fluid.io/9745/lending/gho?mode=deposit) в 00:44:36 было 5.53% + 2.08% = 7.61%. Эти две дополнительные позиции не входят в 29.

The 00:40:27 Fluid v2 audit reproduced all nine EVM baselines. Ethereum USDC and GHO moved by 00:44:05, when all nine matched the screen. The Ethereum GHO tooltip showed 4.82% + 1.40%. Arbitrum had two separate USDT receipts. The second receipt at 9.00% and Plasma GHO at 7.61% are outside the 29 entries.

## Aave V4 · Earn APY

| Рынок / Market | Киев / Kyiv | 0.2.0 | Экран / Screen | Δ, п.п. / pp |
| --- | --- | ---: | ---: | ---: |
| [Avalanche · Core / Main · USDT](https://pro.aave.com/explore/reserve/avalanche/core/main/USDT?tab=earn) | 00:42:54 | 6.02% | 6.02% | 0.00 |
| [Avalanche · Core / Main · USDC](https://pro.aave.com/explore/reserve/avalanche/core/main/USDC?tab=earn) | 00:43:31 | 3.68% | 3.68% | 0.00 |
| [Ethereum · Maple SyrupUSDG · USDG](https://pro.aave.com/explore/reserve/ethereum/global-dollar/maple-syrupusdg/USDG?tab=earn) | 00:43:45 | 5.00% | 5.00% | 0.00 |
| [Base · Coinbase Stocks · USDC](https://pro.aave.com/explore/reserve/base/coinbase-stocks/coinbase-stocks/USDC?tab=earn) | 00:44:02 | 4.33% | 4.33% | 0.00 |
| [Arc · Core / Main · USDC](https://pro.aave.com/explore/reserve/arc/core/main/USDC?tab=earn) | 00:44:20 | 1.48% | 1.48% | 0.00 |

В 00:46 панель наград за депозиты Avalanche USDT указывала активную кампанию USAT с 1.15% APY. В 6.02% эта надбавка уже учтена. / At 00:46 the Avalanche USDT deposit campaign showed an active 1.15% USAT reward. It was already included in 6.02%.

## Suilend · Supply APR

| Рынок / Market | Киев / Kyiv | 0.2.0 | Экран / Screen | Δ, п.п. / pp |
| --- | --- | ---: | ---: | ---: |
| [Main · USDC](https://suilend.fi/lend/main-pool/USDC) | 00:42:54 | 2.86% | 2.85% | -0.01 |
| [Main · USDsui](https://suilend.fi/lend/main-pool/USDsui) | 00:43:20 | 5.77% | 5.61% | -0.16 |
| [Bitwise · USDC](https://suilend.fi/lend/bitwise/USDC) | 00:43:38 | 4.25% | 4.25% | 0.00 |
| [Ember · USDC](https://suilend.fi/lend/ember-market/USDC) | 00:43:56 | 10.06% | 10.02% | -0.04 |

В подсказках Suilend видны отдельные награды. Суммы приводятся в процентных пунктах APR. Верхняя ставка USDsui включает повышенное вознаграждение. / Suilend tooltips exposed these components in APR percentage points. The displayed USDsui rate includes a boosted component.

| Подсказка / Tooltip | Киев / Kyiv | Проценты / Interest | Награды / Rewards |
| --- | --- | ---: | --- |
| Main · USDC | 00:45:39 | 2.62 | 0.23 sSUI |
| Main · USDsui | 00:44:29 | 1.78 | 1.60 sSUI + 2.23 boosted sSUI |
| Ember · USDC | 00:44:02 | 8.23 | 0.70 sSUI + 1.09 BLUE |

## Kamino · Supply APY / Vault APY

| Рынок / Market | Киев / Kyiv | 0.2.0 | Экран / Screen | Δ, п.п. / pp | API 00:44 |
| --- | --- | ---: | ---: | ---: | ---: |
| [SOL/BTC · USDC](https://kamino.com/earn/lend/7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF/D6q6wuQSrifJKZYpR1M8R4YawnLDtDsMmWM1NbBmgJ59) | 00:43:20 | 4.41% | 4.45% | +0.04 | 4.45% |
| [SOL/BTC · USDT](https://kamino.com/earn/lend/7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF/H3t6qZ1JkguCNTi9uzVKqQ7dvt2cum4XiXWom6Gn5e5S) | 00:43:38 | 3.48% | 3.45% | -0.03 | 3.45% |
| [Maple · PYUSD](https://kamino.com/borrow/reserve/6WEGfej9B9wjxRs6t4BYpb9iCXd8CpTpJ8fVSNzHCC5y/92qeAka3ZzCGPfJriDXrE7tiNqfATVCAM6ZjjctR3TrS) | 00:43:56 | 3.37% | 3.37% | 0.00 | 3.37% |
| [Sentora kVault · PYUSD](https://kamino.com/earn/lend/sentora-pyusd) | 00:42:54 | 7.69% | 7.71% | +0.02 | 7.71% |
| [OnRe · USDC (AYL4…VR2Z)](https://kamino.com/borrow/reserve/47tfyEG9SsdEnUm9cw5kY9BXngQGqu3LBoop9j5uTAv8/AYL4LMc4ZCVyq3Z7XPJGWDM4H9PiWjqXAAuuHBEGVR2Z) | 00:44:13 | 7.18% | 7.16% | -0.02 | 7.16% |
| [OnRe · USDG (JBmL…NwJw)](https://kamino.com/borrow/reserve/47tfyEG9SsdEnUm9cw5kY9BXngQGqu3LBoop9j5uTAv8/JBmLCoKqjdKSStK45onRqe6U6sxVgSpdXoeXe4h7NwJw) | 00:44:29 | 10.42% | 10.29% | -0.13 | 10.29% |

У пяти резервов итог совпал с `supplyApyBreakdown.total × 100`, у Sentora с `apy.total × 100`. Ставка Sentora включает 4.21% поощрений в PYUSD. В OnRe USDG интерфейс показывал 10.40% для заёмщика и 10.29% для вкладчика. Ставка и доступность вывода оцениваются отдельно.

Five reserves matched the provider's total supply APY and Sentora matched its vault APY, including 4.21% PYUSD incentives. OnRe USDG displayed a 10.40% borrowing APY alongside 10.29% for suppliers. Yield and withdrawal availability require separate checks.

## Jupiter Lend · APR → APY

В 00:42:54 в тексте публичной [таблицы Earn](https://jup.ag/lend/earn/USDC/deposit) присутствовали все четыре ставки APY. Поверх таблицы было окно принятия условий. Цифры ниже получены из текста этой страницы. Визуальная проверка четырёх отдельных форм не завершена.

At 00:42:54 all four APYs were present in the rendered Earn table text behind a terms dialog. The figures below came from this single page. No separate deposit form was visually confirmed.

| Актив / Asset | 0.2.0 APR | Пересчёт / Calculated APY | Текст страницы / Page APY |
| --- | ---: | ---: | ---: |
| [USDC](https://jup.ag/lend/earn/USDC/deposit) | 4.16% | 4.25% | 4.25% |
| [USDT](https://jup.ag/lend/earn/USDT/deposit) | 3.23% | 3.28% | 3.28% |
| [USDG](https://jup.ag/lend/earn/USDG/deposit) | 6.31% | 6.51% | 6.51% |
| [USDGO](https://jup.ag/lend/earn/USDGO/deposit) | 9.34% | 9.79% | 9.79% |

Для сравнения использована формула `100 × ((1 + APR / 36500)^365 − 1)`. Результат с ежедневной капитализацией совпал с четырьмя значениями до 0.01 п.п. В 9.34% APR для USDGO уже входят 8.00 п.п. встроенного вознаграждения.

Daily compounding reproduced all four page values to two decimals. The 9.34% USDGO APR already included 8.00 pp of native rewards.
