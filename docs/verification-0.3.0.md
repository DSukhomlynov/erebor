# Эребор 0.3.0 · Проверка доходности

[Русская инструкция](../README.md) · [English guide](../README.en.md) · [Методика тестов](acceptance.md)

**24 декабря 2026, Киев.** Контрольный сбор с 01:05:24 до 01:05:42. Открытые страницы проверялись в Chrome с 00:42 до 01:08 без входа и подключения кошелька. Наблюдения сделаны в разное время. Ставки, цены токенов и доступные лимиты меняются.

| Что проверено | Результат |
|---|---|
| Вывод ставок в Эреборе | Временная база, локальный сервер и Chromium. Проверены все 104 строки, включая пометки у архивных значений. Свежие значения пришли для 76 рынков DeFi и 16 биржевых карточек. |
| Счётчик обновлений | **90 из 96**. Два ответа Kamino неполны по ликвидности, четыре ставки Bybit и Binance не получены. Ещё восемь карточек проверяются вручную. |
| Площадки DeFi | Для 61 из 76 есть цифра со страницы. Из них 45 прочитаны прямо на экране, 16 в отрисованном тексте за окном условий Morpho и Jupiter. До сотой совпали **54 из 61**. Оставшиеся разницы указаны ниже. |
| Программы Merkl | Из 294 активных предложений LEND найдены 14 совпадений по нашим рынкам. Для всех 14 открыта карточка Merkl. Все 14 значений APR совпали до сотой. Это повторная проверка тех же рынков. |
| Биржи | Посещены 10 площадок. Для 11 продуктов удалось сопоставить одинаковые условия и единицу. Из них совпали **11**. Две ставки OKX относятся к заёмщикам. |

**English summary.** On 24 December 2026, the renderer was checked against 104 catalog entries. The 01:05 Kyiv scan returned 92 observations, including two Kamino rows with disputed liquidity and two OKX borrowing references. Of 61 comparable DeFi page values, 54 matched to two decimals. Sixteen of the 61 were read from rendered text behind a terms dialog. All 14 overlapping Merkl campaign APRs matched, as did 11 comparable exchange listings. A check mark means equality to two decimal places. Differences are Erebor minus the page in percentage points. No wallet or account eligibility was tested.

## Как сопоставлялись цифры

- В колонке Эребора первой стоит крупная цифра в строке. Для сайтов, где основной показатель APY, вторая цифра указывает APY для сверки. APR сравнивается с APR. Оставшиеся две строки Sky с надписью Current Rate сопоставлены с оценкой для соответствующего продукта. В них единица на экране прямо не названа.
- **✓** означает совпадение до 0,01 процентного пункта. Число со знаком показывает разницу Эребора и сайта в процентных пунктах. Прочерк означает, что для сравнения данных недостаточно. ⚠ означает расхождение данных о доступном выводе.
- На Fluid Sui USDC несколько раз было **0,59 + 8,40 в SUI = 8,99% APR**. В карточке Merkl видно **9,00% APR**. Эребор показывает обе цифры. Для воспроизведения экрана Fluid используется отсечение дробной части базисного пункта отдельно у каждой составляющей. Это правило выведено из наблюдений. Исходный APR резерва сохранён в данных.
- Для Compound III приложение рассчитывает надбавку по [правилам второго сезона](https://www.comp.xyz/t/8337), цене COMP и объёму депозитов Ethereum. Размеры выплат — 55 COMP в сутки для USDC и 30 для USDT до 7 марта 2027 года. Для нового сезона нужна проверка. В таблице ставки обрезаны до сотых по наблюдаемому правилу сайта, в расчёте сохранена точность.
- Для Morpho рядом с APR Merkl показан APY хранилища. Оценка по экрану использует базовый APY за семь дней и текущую почасовую надбавку. Это не средняя доходность с наградами за семь дней. Для двух отдельных программ Robinhood и Coinbase в общей ставке Morpho учитывается только публичная база. Суммы с Merkl и Morpho не складываются.
- Условия, лимиты, адреса и подробные замеры приведены в [первой](defi-screen-check.md) и [второй](defi-other-screens.md) частях обзора DeFi, а также в [обзоре бирж](exchange-screens.md). Повторная проверка с 01:00 до 01:01 уточнила Fluid, Compound, Suilend, Aave V4 Avalanche и Aave V3 Plasma. В 01:07:55 повторно проверены Aave V3 USDC Ethereum и USDT0 Arbitrum, Compound USDC Arbitrum и Base, Sky GROVE и stUSDS, Suilend Ember USDC и Kamino SOL/BTC USDC. В таблицу вошли последние показания этих страниц.
- Suilend Ember USDC в 01:00:22 показывал 10,01% при объёме около $2,88 млн. В 01:07:55 на экране было 8,72% при $2,94 млн. Между этими замерами в Эреборе было 8,70% при том же округлённом объёме. База 6,98% совпала. Разница осталась в оценке токенов наград. Для Sky GROVE основной источник пока агрегированный, а отклонение больше, чем у остальных строк.
- Предыдущие снимки [DeFi](defi-review.md) и [бирж](cex-verification.md) относятся к 0.2.0. При отдельном запросе в 01:04 пропал прямой ответ Compound. Тогда пять строк получили предупреждение о бонусах. Следующий запрос вернул все пять.
- Сервис опрашивает отобранные рынки. Сканирование Merkl находит новые кампании в рамках известных типов и адресов. Новые рынки, непроверенные токены и продукты по другому адресу требуют отдельной проверки. Открытые данные не подтверждают право на вознаграждение для конкретного пользователя.

## Рынки DeFi

Доступ к Euler не удалось подтвердить в браузере. Spark показал ограничение для Украины. В Sky отдельная карточка sDAI не найдена. Наличие внешнего источника в этих строках не подтверждает доступность депозита.

| Площадка и продукт | Страница | Эребор | Δ, п. п. | Источник |
|---|---:|---:|---:|---|
| [Aave V3 · Ethereum · USDC · Core · aEthUSDC](https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48) | 3,61% APY | 3,55% APR · 3,61% APY | ✓ | Aave V3 |
| [Aave V3 · Ethereum · USDT · Core · aEthUSDT](https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0xdAC17F958D2ee523a2206206994597C13D831ec7) | 2,99% APY | 2,95% APR · 2,99% APY | ✓ | Aave V3 |
| [Aave V3 · Ethereum · DAI · Core · aEthDAI](https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0x6B175474E89094C44Da98b954EedeAC495271d0F) | 2,23% APY | 2,20% APR · 2,23% APY | ✓ | Aave V3 |
| [Aave V3 · Ethereum · PYUSD · Core · aEthPYUSD](https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0x6c3ea9036406852006290770BEdFcAbA0e23A0e8) | 3,13% APY | 3,08% APR · 3,13% APY | ✓ | Aave V3 |
| [Aave V3 · Ethereum · EURC · Core · aEthEURC](https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0x1aBaEA1f7C830bD89Acc67eC4af516284b1bC33c) | 1,81% APY | 1,79% APR · 1,81% APY | ✓ | Aave V3 |
| [Aave V3 · Base · USDC · aBasUSDC](https://app.aave.com/reserve-overview/?marketName=proto_base_v3&underlyingAsset=0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913) | 3,52% APY | 3,46% APR · 3,52% APY | ✓ | Aave V3 |
| [Aave V3 · Arbitrum · USDC · aArbUSDCn](https://app.aave.com/reserve-overview/?marketName=proto_arbitrum_v3&underlyingAsset=0xaf88d065e77c8cC2239327C5EDb3A432268e5831) | 3,23% APY | 3,17% APR · 3,23% APY | ✓ | Aave V3 |
| [Aave V3 · Plasma · USDT0 · aPlaUSDT0](https://app.aave.com/reserve-overview/?marketName=proto_plasma_v3&underlyingAsset=0xB8CE59FC3717ada4C02eaDF9682A9e934F625ebb) | 4,30% APY | 4,23% APR · 4,30% APY | ✓ | Aave V3 |
| [Aave V3 · Arbitrum · USDT0 · aArbUSDT](https://app.aave.com/reserve-overview/?marketName=proto_arbitrum_v3&underlyingAsset=0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9) | 2,66% APY | 2,62% APR · 2,66% APY | ✓ | Aave V3 |
| [Aave V3 · Avalanche · USDT · aAvaUSDT](https://app.aave.com/reserve-overview/?marketName=proto_avalanche_v3&underlyingAsset=0x9702230A8Ea53601f5cD2dc00fDBc13d4dF4A8c7) | 2,44% APY | 2,41% APR · 2,44% APY | ✓ | Aave V3 |
| [Aave V4 · Ethereum · USDG · Global Dollar Hub · Maple SyrupUSDG](https://pro.aave.com/explore/reserve/ethereum/global-dollar/maple-syrupusdg/USDG?tab=earn) | 5,00% APY | 5,00% APY | ✓ | Aave V4 |
| [Aave V4 · Base · USDC · Coinbase Stocks · MAG7](https://pro.aave.com/explore/reserve/base/coinbase-stocks/coinbase-stocks/USDC?tab=earn) | 4,33% APY | 4,33% APY | ✓ | Aave V4 |
| [Aave V4 · Avalanche · USDT · Core / Main](https://pro.aave.com/explore/reserve/avalanche/core/main/USDT?tab=earn) | 6,02% APY | 6,02% APY | ✓ | Aave V4 |
| [Aave V4 · Avalanche · USDC · Core / Main](https://pro.aave.com/explore/reserve/avalanche/core/main/USDC?tab=earn) | 3,68% APY | 3,68% APY | ✓ | Aave V4 |
| [Aave V4 · Arc · USDC · Core / Main](https://pro.aave.com/explore/reserve/arc/core/main/USDC?tab=earn) | 1,48% APY | 1,48% APY | ✓ | Aave V4 |
| [Compound III · Ethereum · USDC · cUSDCv3](https://app.compound.xyz/markets) | 2,55% APR | 2,55% APR | ✓ | Compound III |
| [Compound III · Ethereum · USDT · cUSDTv3](https://app.compound.xyz/markets) | 2,54% APR | 2,54% APR | ✓ | Compound III |
| [Compound III · Arbitrum · USDC · cUSDCv3](https://app.compound.xyz/markets) | 1,96% APR | 1,96% APR | ✓ | Compound III |
| [Compound III · Arbitrum · USDT0 · cUSDTv3](https://app.compound.xyz/markets) | 2,22% APR | 2,22% APR | ✓ | Compound III |
| [Compound III · Base · USDC · cUSDCv3](https://app.compound.xyz/markets) | 2,75% APR | 2,75% APR | ✓ | Compound III |
| [Morpho V2 · Base · USDC · Gauntlet USDC Prime](https://app.morpho.org/base/vault/0x050cE30b927Da55177A4914EC73480238BAD56f0/gauntlet-usdc-prime) | 4,71% APY | 4,71% APY | ✓ | Morpho · без бонусов |
| [Morpho V2 · Ethereum · USDC · Steakhouse Prime USDC](https://app.morpho.org/ethereum/vault/0xbeef088055857739C12CD3765F20b7679Def0f51/steakhouse-prime-usdc) | 3,49% APY | 3,49% APY | ✓ | Morpho · без бонусов |
| [Morpho V2 · Ethereum · USDT · Steakhouse Prime USDT](https://app.morpho.org/ethereum/vault/0xbeef003C68896c7D2c3c60d363e8d71a49Ab2bf9/steakhouse-prime-usdt) | 2,24% APY | 2,24% APY | ✓ | Morpho · без бонусов |
| [Morpho V2 · Ethereum · PYUSD · PayPal USD Main](https://app.morpho.org/ethereum/vault/0xb576765fB15505433aF24FEe2c0325895C559FB2/paypal-usd-main) | 5,32% APY | 5,34% APR · 5,32% APY | ✓ | Merkl / Morpho |
| [Morpho V2 · Ethereum · RLUSD · Sentora RLUSD Main](https://app.morpho.org/ethereum/vault/0x6dC58a0FdfC8D694e571DC59B9A52EEEa780E6bf/sentora-rlusd-main) | 6,17% APY | 6,15% APR · 6,18% APY | +0,01 | Merkl / Morpho |
| [Morpho V2 · Arbitrum · USDG · Gauntlet USDG Premium](https://app.morpho.org/arbitrum/vault/0x390c1bb01F3F627144a40617e287d4cE3D5aBCfa/gauntlet-usdg-premium) | 7,71% APY | 8,40% APR · 7,72% APY | +0,01 | Merkl / Morpho |
| [Morpho V2 · Robinhood Chain · USDG · Steakhouse USDG](https://app.morpho.org/robinhood-chain/vault/0xBeEff033F34C046626B8D0A041844C5d1A5409dd/steakhouse-usdg) | 3,08% APY | 7,00% APR · 3,08% APY | ✓ | Merkl / Morpho |
| [Morpho V2 · Ethereum · EURCV · Steakhouse Prime EURCV](https://app.morpho.org/ethereum/vault/0xbeef0C075Da5D01112AE5cF34d257074fB5DDB2f/steakhouse-prime-eurcv) | 3,00% APY | 3,00% APY | ✓ | Morpho · без бонусов |
| [Morpho V2 · Base · USDC · Steakhouse Prime USDC](https://app.morpho.org/base/vault/0xbeef0e0834849aCC03f0089F01f4F1Eeb06873C9/steakhouse-prime-usdc) | 4,71% APY | 4,71% APY | ✓ | Morpho · без бонусов |
| [Morpho V2 · Ethereum · USDC · Gauntlet USDC Prime](https://app.morpho.org/ethereum/vault/0x8c106EEDAd96553e64287A5A6839c3Cc78afA3D0/gauntlet-usdc-prime) | 3,49% APY | 3,49% APY | ✓ | Morpho · без бонусов |
| [Morpho V2 · Stable Mainnet · PYUSD · StableEarn Prime PYUSD](https://app.morpho.org/stable/vault/0x8c3250F028a2C8D29319eb3Ee3214b90462394ba/stableearn-prime-pyusd) | 7,70% APY | 7,31% APR · 7,70% APY | ✓ | Merkl / Morpho |
| [Morpho V2 · Base · USDC · Steakhouse High Yield USDC Edition](https://app.morpho.org/base/vault/0xbeeff2490FEffa212faC2f6553682C219E6a8845/steakhouse-high-yield-usdc-edition) | 3,08% APY | 5,32% APR · 3,08% APY | ✓ | Merkl / Morpho |
| [Fluid · Ethereum · USDC · fUSDC](https://fluid.io/1/lending/usdc?mode=deposit) | 4,67% APR | 4,67% APR | ✓ | Fluid |
| [Fluid · Ethereum · USDT · fUSDT](https://fluid.io/1/lending/usdt?mode=deposit) | 3,68% APR | 3,68% APR | ✓ | Fluid |
| [Fluid · Arbitrum · USDC · fUSDC](https://fluid.io/42161/lending/usdc?mode=deposit) | 4,60% APR | 4,60% APR | ✓ | Fluid |
| [Fluid · Sui · USDC · Sui Lending • hBTC](https://fluid.io/sui/lending/usdc?mode=deposit) | 8,99% APR | 8,99% APR | ✓ | Fluid · Sui + Merkl |
| [Fluid · Arbitrum · USDT0 · fUSDT](https://fluid.io/42161/lending/usdt-4a03f37e7d3fc243e3f99341d36f4b829bee5e03?mode=deposit) | 4,27% APR | 4,27% APR | ✓ | Fluid |
| [Fluid · Ethereum · GHO · fGHO](https://fluid.io/1/lending/gho?mode=deposit) | 6,27% APR | 6,27% APR | ✓ | Fluid |
| [Fluid · Plasma · USDT0 · fUSDT0](https://fluid.io/9745/lending/usdt0?mode=deposit) | 4,55% APR | 4,55% APR | ✓ | Fluid |
| [Fluid · Base · USDC · fUSDC](https://fluid.io/8453/lending/usdc?mode=deposit) | 4,62% APR | 4,62% APR | ✓ | Fluid |
| [Fluid · Base · EURC · fEURC](https://fluid.io/8453/lending/eurc?mode=deposit) | 1,22% APR | 1,22% APR | ✓ | Fluid |
| [Fluid · Ethereum · USDtb · fUSDtb](https://fluid.io/1/lending/usdtb?mode=deposit) | 4,69% APR | 4,69% APR | ✓ | Fluid |
| [Sky · Ethereum · USDS · sUSDS](https://app.sky.money/earn/savings) | 3,80% APY | 3,73% APR · 3,80% APY | ✓ | DefiLlama |
| [Sky · Arbitrum · USDS · sUSDS](https://app.sky.money/earn/savings) | 3,80% APY | 3,73% APR · 3,80% APY | ✓ | DefiLlama |
| [Sky · Base · USDS · sUSDS • Spark](https://app.sky.money/earn/savings) | 3,80% APY | 3,73% APR · 3,80% APY | ✓ | DefiLlama |
| [Sky · Ethereum · DAI · sDAI](https://defillama.com/yields/pool/c8a24fee-ec00-4f38-86c0-9f6daebc4225) | — | 1,24% APR | — | DefiLlama |
| [Sky · Ethereum · USDS · USDS • GROVE](https://app.sky.money/earn/rewards/0x4E41488C19cD35EB4de3083Fc3e204854c75c86a) | 5,34% Current Rate | 5,28% APR | -0,06 | DefiLlama |
| [Sky · Ethereum · USDS · stUSDS](https://app.sky.money/earn/stusds) | 26,34% Current Rate | 23,36% APR · 26,32% APY | -0,02 | DefiLlama |
| [Spark Savings · Ethereum · USDT · spUSDT](https://app.spark.finance/savings) | — | 4,16% APR | — | Spark |
| [Spark Savings · Ethereum · USDC · spUSDC](https://app.spark.finance/savings) | — | 3,73% APR | — | Spark |
| [Spark Savings · X Layer · USDC · spUSDC](https://app.spark.finance/savings) | — | 3,73% APR | — | DefiLlama |
| [Spark Savings · X Layer · USDT0 · spUSDT](https://app.spark.finance/savings) | — | 4,16% APR | — | DefiLlama |
| [Spark Savings · Arbitrum · USDT0 · spUSDT](https://app.spark.finance/savings) | — | 4,16% APR | — | DefiLlama |
| [Spark Savings · Ethereum · PYUSD · spPYUSD](https://app.spark.finance/savings) | — | 3,73% APR | — | DefiLlama |
| [Spark Savings · Robinhood Chain · USDG · spUSDG](https://app.spark.finance/savings) | — | 3,73% APR | — | DefiLlama |
| [Euler V2 · Ethereum · USDC · eUSDC-132](https://app.euler.finance/lend/0xF26c68e6D26F725858e7CC353Ee30E43AdF0b732?network=ethereum) | — | 4,54% APY | — | DefiLlama |
| [Euler V2 · Monad · USDC · eUSDC-17](https://app.euler.finance/lend/0x06047833d9aAC144f7F4e9B8234D2c7DDA1a8BAf?network=monad) | — | 5,06% APR | — | Merkl |
| [Euler V2 · Ethereum · USDC · eUSDC-64](https://app.euler.finance/lend/0x01864aE3c7d5f507cC4c24cA67B4CABbDdA37EcD?network=ethereum) | — | 0,18% APY | — | DefiLlama |
| [Euler V2 · Monad · USDC · eUSDC-12](https://app.euler.finance/lend/0x1905EDDF5943ef6C92Ccf1469bd40fC2cB4A77b0?network=monad) | — | 5,98% APY | — | DefiLlama |
| [Euler V2 · Plasma · USDT0 · eUSDT0-7](https://app.euler.finance/lend/0x57c582346B7d49A46Af3745A8278917D1c1311b8?network=plasma) | — | 0,18% APY | — | DefiLlama |
| [Euler V2 · Monad · AUSD · eAUSD-17](https://app.euler.finance/lend/0x4a798Ef3A5846Af8E04de317dD7F3612A47FFa99?network=monad) | — | 6,37% APR | — | Merkl |
| [Euler V2 · Ethereum · USD0 · eUSD0-4](https://app.euler.finance/lend/0xd001f0a15D272542687b2677BA627f48A4333b5d?network=ethereum) | — | 0,34% APY | — | DefiLlama |
| [Suilend · Sui · USDC · Main Pool](https://suilend.fi/lend/main-pool/USDC) | 2,85% APR | 2,86% APR | +0,01 | Suilend |
| [Suilend · Sui · USDsui · Main Pool](https://suilend.fi/lend/main-pool/USDsui) | 5,61% APR | 5,60% APR | -0,01 | Suilend |
| [Suilend · Sui · USDC · Bitwise Market](https://suilend.fi/lend/bitwise/USDC) | 4,25% APR | 4,25% APR | ✓ | Suilend |
| [Suilend · Sui · USDC · Ember Market](https://suilend.fi/lend/ember-market/USDC) | 8,72% APR | 8,70% APR | -0,02 | Suilend |
| [Kamino Lend · Solana · USDC · SOL/BTC Market](https://kamino.com/earn/lend/7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF/D6q6wuQSrifJKZYpR1M8R4YawnLDtDsMmWM1NbBmgJ59) | 4,46% APY | 4,46% APY | ✓ | Kamino |
| [Kamino Lend · Solana · USDT · SOL/BTC Market](https://kamino.com/earn/lend/7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF/H3t6qZ1JkguCNTi9uzVKqQ7dvt2cum4XiXWom6Gn5e5S) | 3,45% APY | 3,45% APY | ✓ | Kamino |
| [Kamino Lend · Solana · PYUSD · Maple Market](https://kamino.com/borrow/reserve/6WEGfej9B9wjxRs6t4BYpb9iCXd8CpTpJ8fVSNzHCC5y/92qeAka3ZzCGPfJriDXrE7tiNqfATVCAM6ZjjctR3TrS) | 3,37% APY | 3,37% APY | ✓ | Kamino |
| [Kamino Lend · Solana · PYUSD · Sentora PYUSD • kVault](https://kamino.com/earn/lend/sentora-pyusd) | 7,71% APY | 7,71% APY | ✓ | Kamino |
| [Kamino Lend · Solana · USDC · OnRe Market • AYL4…VR2Z](https://kamino.com/borrow/reserve/47tfyEG9SsdEnUm9cw5kY9BXngQGqu3LBoop9j5uTAv8/AYL4LMc4ZCVyq3Z7XPJGWDM4H9PiWjqXAAuuHBEGVR2Z) | 7,16% APY | 7,16% APY ⚠ | ✓ | Kamino |
| [Kamino Lend · Solana · USDG · OnRe Market • JBmL…NwJw](https://kamino.com/borrow/reserve/47tfyEG9SsdEnUm9cw5kY9BXngQGqu3LBoop9j5uTAv8/JBmLCoKqjdKSStK45onRqe6U6sxVgSpdXoeXe4h7NwJw) | 10,29% APY | 10,29% APY ⚠ | ✓ | Kamino |
| [Jupiter Lend · Solana · USDC · Earn • jlUSDC](https://jup.ag/lend/earn/USDC/deposit) | 4,25% APY | 4,16% APR · 4,25% APY | ✓ | Jupiter Lend |
| [Jupiter Lend · Solana · USDT · Earn • jlUSDT](https://jup.ag/lend/earn/USDT/deposit) | 3,28% APY | 3,23% APR · 3,28% APY | ✓ | Jupiter Lend |
| [Jupiter Lend · Solana · USDG · Earn • jlUSDG](https://jup.ag/lend/earn/USDG/deposit) | 6,51% APY | 6,31% APR · 6,51% APY | ✓ | Jupiter Lend |
| [Jupiter Lend · Solana · USDGO · Earn • jlUSDGO](https://jup.ag/lend/earn/USDGO/deposit) | 9,79% APY | 9,34% APR · 9,79% APY | ✓ | Jupiter Lend |

## Программы Merkl

Время проверки в браузере с 01:02:53 до 01:03:29. Для Aave V4 две кампании показывают готовый Merkl APR. Эти значения нельзя прибавлять к полной ставке Earn. На Sui и Ethereum у Fluid в сводной таблице приоритет у Net APR площадки.

| Программа | Награда | На Merkl | В данных карточки | Δ, п. п. |
|---|---|---:|---:|---:|
| [Aave V3 · Plasma · USDT0 · aPlaUSDT0](https://app.merkl.xyz/opportunities/11955964678328285026) | WXPL | 4,30% | 4,30% | ✓ |
| [Aave V4 · Ethereum · USDG · Global Dollar Hub · Maple SyrupUSDG](https://app.merkl.xyz/opportunities/11688754596634568763) | USDG | 4,88% | 4,88% | ✓ |
| [Aave V4 · Base · USDC · Coinbase Stocks · MAG7](https://app.merkl.xyz/opportunities/1829790331693421025) | USDC | 4,32% | 4,32% | ✓ |
| [Aave V4 · Avalanche · USDT · Core / Main](https://app.merkl.xyz/opportunities/14619458714052180001) | USAT | 5,85% | 5,85% | ✓ |
| [Morpho V2 · Ethereum · PYUSD · PayPal USD Main](https://app.merkl.xyz/opportunities/18030207387280065324) | PYUSD | 5,34% | 5,34% | ✓ |
| [Morpho V2 · Ethereum · RLUSD · Sentora RLUSD Main](https://app.merkl.xyz/opportunities/2433802672589613459) | RLUSD | 6,15% | 6,15% | ✓ |
| [Morpho V2 · Arbitrum · USDG · Gauntlet USDG Premium](https://app.merkl.xyz/opportunities/14407735052000689432) | ARB | 8,40% | 8,40% | ✓ |
| [Morpho V2 · Robinhood Chain · USDG · Steakhouse USDG](https://app.merkl.xyz/opportunities/5701731715065456649) | steakUSDG | 7,00% | 7,00% | ✓ |
| [Morpho V2 · Stable Mainnet · PYUSD · StableEarn Prime PYUSD](https://app.merkl.xyz/opportunities/7456748287019680476) | PYUSD | 7,31% | 7,31% | ✓ |
| [Morpho V2 · Base · USDC · Steakhouse High Yield USDC Edition](https://app.merkl.xyz/opportunities/17828422272826478848) | MORPHO + USDC | 5,32% | 5,32% | ✓ |
| [Fluid · Sui · USDC · Sui Lending • hBTC](https://app.merkl.xyz/opportunities/9209895411456244339) | SUI | 9,00% | 9,00% | ✓ |
| [Fluid · Ethereum · GHO · fGHO](https://app.merkl.xyz/opportunities/5543727050810404794) | GHO | 6,28% | 6,28% | ✓ |
| [Euler V2 · Monad · USDC · eUSDC-17](https://app.merkl.xyz/opportunities/4757533498183661078) | WMON | 5,06% | 5,06% | ✓ |
| [Euler V2 · Monad · AUSD · eAUSD-17](https://app.merkl.xyz/opportunities/18264488242478628059) | WMON | 6,37% | 6,37% | ✓ |

## Биржи

Проверка с 00:48 до 00:50. Для Binance и HTX показан предел по открытой странице. При неудачном автоматическом запросе в колонке Эребора стоит прочерк. Архивные значения исключены. Для биржевого максимума имеет значение сумма вклада.

| Продукт | Страница | Эребор | Сверка |
|---|---:|---:|---|
| [WhiteBIT · USDT](https://whitebit.com/earn/crypto-lending/list/flex) | 2,90% APR | 2,90% APR | ✓ |
| [WhiteBIT · USDC](https://whitebit.com/earn/crypto-lending/list/flex) | 2,05% APR | 2,05% APR | ✓ |
| [Bybit · USDT](https://www.bybit.com/en/earn/easy-earn/) | — | — | HTTP 403 |
| [Bybit · USDC](https://www.bybit.com/en/earn/easy-earn/) | — | — | HTTP 403 |
| [OKX · USDT](https://www.okx.com/earn/simple-earn) | — | 3,20% APR | ставка займа |
| [OKX · USDC](https://www.okx.com/earn/simple-earn) | — | 4,00% APR | ставка займа |
| [OKX · USDT · Promo](https://www.okx.com/earn/simple-earn) | 10,00% APR | до 10,00% APR | ✓ до 500 на 180 дней |
| [OKX · USDC · Promo](https://www.okx.com/earn/simple-earn) | 10,00% APR | до 10,00% APR | ✓ до 500 на 180 дней |
| [Kraken · USDG](https://support.kraken.com/articles/stablecoin-rewards) | 2,00% APY | до 2,00% APY | ✓ без Kraken+ |
| [Kraken · AUSD](https://support.kraken.com/articles/stablecoin-rewards) | 3,00% APY | до 3,00% APY | ✓ без Kraken+ |
| [Kraken · USDe](https://support.kraken.com/articles/stablecoin-rewards) | 4,25% APY | до 4,25% APY | ✓ без Kraken+ |
| [Gate · USDT](https://www.gate.com/earn/simple-earn) | — | — | вручную · разные сроки в одной строке |
| [Gate · USDD](https://www.gate.com/earn/simple-earn) | 5,09% APR | 5,09% APR | ✓ |
| [Gate · USDe](https://www.gate.com/earn/simple-earn) | 4,75% APR | 4,75% APR | ✓ |
| [Gate · USDT · 3 дн.](https://www.gate.com/earn/simple-earn) | — | 2,89% APR | срок не подтверждён на экране |
| [Gate · USDT · 60 дн.](https://www.gate.com/earn/simple-earn) | — | 5,00% APR | срок не подтверждён на экране |
| [Gate · USDT · 90 дн.](https://www.gate.com/earn/simple-earn) | — | 4,47% APR | срок не подтверждён на экране |
| [Bitget · USDC](https://www.bitget.com/finance/savings) | 6,00% APR | до 6,00% APR | ✓ |
| [Bitget · USDGO](https://www.bitget.com/finance/savings) | 6,50% APR | до 6,50% APR | ✓ максимум диапазона 3,60–6,50% |
| [Bitget · USDT](https://www.bitget.com/finance/savings) | — | — | вручную · разные сроки в одной строке |
| [Binance · USDC](https://www.binance.com/en/earn/simple-earn) | 4,98% APR | — | HTTP 202 при автоматическом запросе |
| [Binance · USDT](https://www.binance.com/en/earn/usdt) | 4,53% APR | — | HTTP 202 при автоматическом запросе |
| [MEXC · USDT](https://www.mexc.com/earn) | — | — | вручную · HTTP 403 |
| [MEXC · USDC](https://www.mexc.com/earn) | — | — | вручную · HTTP 403 |
| [KuCoin Global · USDT](https://www.kucoin.com/earn/savings) | — | — | вручную · разные сроки в одной строке |
| [KuCoin Global · USDC](https://www.kucoin.com/earn/savings) | — | — | вручную · разные сроки в одной строке |
| [HTX · USDT](https://www.htx.com/en-us/financial/earn/home?activeTab=earnings) | 10,00% APY | — | вручную · Flexible с Boost |
| [HTX · USDC](https://www.htx.com/en-us/financial/earn/home?activeTab=earnings) | 8,00% APY | — | вручную · Flexible с Boost |

## Найдено вне каталога

Сканирование ещё восьми контрактов Fluid и Jupiter и трёх продуктов Kraken не меняет рейтинг и прогноз портфеля. В окне «Обновлено» для них есть отдельный раздел. На Arbitrum дополнительный USDT с 9,00% и отслеживаемый USDT0 с 4,27% используют разные адреса. Участие и состав активов нужно проверить отдельно. Автоматический поиск вне каталога ограничен поддерживаемыми списками, и исчерпывающий охват всех новых продуктов не гарантирован.

## Как повторить проверку

Из корня репозитория в среде с Python 3.10 или новее. Последней команде нужны Playwright и Chromium, как в [браузерном тесте](../scripts/check_browser.py). Сценарий сверяет видимые строки локального приложения с полученными данными. Чтение внешних сайтов в Chrome проводилось отдельно. Наблюдения этого отчёта не загружаются в приложение.

```sh
python -B scripts/audit_defi.py --live --feeds --cards
python -B scripts/audit_exchanges.py --json
python -B scripts/audit_fluid.py
python -B scripts/check_live_ui.py
```
