# Сверка 47 рынков DeFi / Cross-check of 47 DeFi markets

**24 декабря 2026 · 24 December 2026 · Киев / Kyiv (UTC+2)**

Сравниваются результаты Эребора 0.2.0 за 00:37:43 и открытые источники. В 00:42:59–00:47:56 изучен текст официальных страниц через поисковый индекс. Реальное время снимка каждой страницы неизвестно. Данные из открытых API выделены отдельно. Вход в аккаунт и подключение кошелька не требовались. Прочерк означает, что сопоставимое число подтвердить не удалось.

The 00:37:43 run of Erebor 0.2.0 is compared with public sources. The review of indexed text from official pages ran from 00:42:59 to 00:47:56. The exact capture time for each page is unknown. Public API reads are shown separately. No login or wallet connection was used. A dash means no comparable number could be verified.

- [Сверка остальных 29 рынков / Other 29 markets](defi-screen-check.md)
- [Проверка бирж / Exchange review](cex-verification.md)
- [Каталог / Catalogue](../catalog.json)

## Aave V3 · 10

Страницы резервов не отдали читаемых ставок. В 00:45:26 [Aave V3 GraphQL](https://api.v3.aave.com/graphql) вернул базовую APY по всем десяти резервам. Сверены сеть, пул, адрес актива и aToken. Для сопоставления с полем `supplyInfo.apy.value` перевели только базовый APR в APY с посекундным начислением. Разница менее 0.01 процентного пункта в каждой строке. Такая сверка не подтверждает награды.

The reserve pages did not expose readable figures. The [Aave V3 API](https://api.v3.aave.com/graphql) returned base APY at 00:45:26. Chain, pool, underlying token and aToken matched for all ten. The converted column compounds only the base APR each second. The difference from the API was below 0.01 percentage point in every row. This compares base interest only.

| Резерв / Reserve | 0.2.0 APR | База / Base APR | Расчёт / Converted APY | Aave API APY |
| --- | ---: | ---: | ---: | ---: |
| [Ethereum · USDC][p0] | 3.5519% | 3.5519% | 3.6157% | 3.6154% |
| [Ethereum · USDT][p1] | 2.9442% | 2.9442% | 2.9880% | 2.9919% |
| [Ethereum · DAI][p2] | 2.1999% | 2.1999% | 2.2242% | 2.2263% |
| [Ethereum · PYUSD][p3] | 3.0801% | 3.0801% | 3.1280% | 3.1280% |
| [Ethereum · EURC][p4] | 1.7916% | 1.7916% | 1.8077% | 1.8104% |
| [Base · USDC][p5] | 3.4646% | 3.4646% | 3.5253% | 3.5203% |
| [Arbitrum · USDC][p6] | 3.1744% | 3.1744% | 3.2253% | 3.2250% |
| [Plasma · USDT0][p7] | 4.2190% | 3.8266% | 3.9007% | 3.9015% |
| [Arbitrum · USDT0][p8] | 2.6119% | 2.6119% | 2.6463% | 2.6538% |
| [Avalanche · USDT][p9] | 2.4108% | 2.4108% | 2.4401% | 2.4412% |

Для USDT0 на Plasma в 0.2.0 уже было 0.39245 п.п. WXPL. Ниже сетевой бонус проверен отдельно. / Plasma USDT0 already included 0.39245 pp in WXPL in 0.2.0. See the separate rewards check below.

## Compound III · 5

[Страница рынков](https://app.compound.finance/markets) перенаправляла на новый домен. [Новая таблица](https://app.compound.xyz/markets) отдала только заголовок без данных о ставках. Поисковый фрагмент трёхмесячной давности исключён. Ссылки в строках ведут на соответствующие пулы источника 0.2.0.

The [original markets page](https://app.compound.finance/markets) redirected to the new domain. The [new page](https://app.compound.xyz/markets) returned a heading without market figures. A three-month-old search extract was excluded. Row links identify the matching pools used by 0.2.0.

| Рынок / Market | 0.2.0 APR | Compound Net Earn APR |
| --- | ---: | ---: |
| [Ethereum · USDC][p10] | 2.4932% | — |
| [Ethereum · USDT][p11] | 2.4737% | — |
| [Arbitrum · USDC][p12] | 1.9672% | — |
| [Arbitrum · USDT0][p13] | 2.2226% | — |
| [Base · USDC][p14] | 2.7113% | — |

## Morpho V2 · 12

Сравниваются разные временные окна. В 0.2.0 по всем 12 строкам пришла однодневная APY из DefiLlama. Сайт Morpho показывает APY за 7 дней. В 00:46:18–00:46:23 [API Morpho](https://docs.morpho.org/api/vaults-v2/get-v2-vault-realized-average-apy/) дал отдельно доход по изменению цены доли за 7 дней. Разница между сайтом и этой базой может включать награды. Одно расхождение ещё не доказывает источник разницы.

The three columns use different measures. All 12 baseline readings were one-day APYs from DefiLlama. The vault page displayed seven-day APY. The [Morpho read API](https://docs.morpho.org/api/vaults-v2/get-v2-vault-realized-average-apy/) independently returned seven-day share-price yields at 00:46:18–00:46:23. Rewards can contribute to the gap. The gap alone does not identify the reward.

| Хранилище / Vault | 0.2.0 APY 1d | Morpho APY 7d | API · База / Base APY 7d |
| --- | ---: | ---: | ---: |
| [Base · Gauntlet USDC Prime][p15] | 4.29% | 4.71% | 4.71% |
| [Ethereum · Steakhouse Prime USDC][p16] | 3.08% | 3.49% | 3.49% |
| [Ethereum · Steakhouse Prime USDT][p17] | 2.25% | 2.24% | 2.24% |
| [Ethereum · PayPal USD Main][p18] | 2.13% | 5.30% | 2.10% |
| [Ethereum · Sentora RLUSD Main][p19] | 1.79% | 6.17% | 1.77% |
| [Arbitrum · Gauntlet USDG Premium][p20] | 3.27% | 7.71% | 3.21% |
| [Robinhood Chain · Steakhouse USDG][p21] | 3.49% | 3.07% | 3.08% |
| [Ethereum · Steakhouse Prime EURCV][p22] | 3.00% | 3.00% | 3.00% |
| [Base · Steakhouse Prime USDC][p23] | 4.29% | 4.71% | 4.71% |
| [Ethereum · Gauntlet USDC Prime][p24] | 3.05% | 3.49% | 3.49% |
| [Stable Mainnet · StableEarn Prime PYUSD][p25] | 3.20% | 7.71% | 3.59% |
| [Base · Steakhouse High Yield USDC Edition][p26] | 3.04% | 3.08% | 3.08% |

**StableEarn Prime PYUSD.** В 0.2.0 отсутствовала привязка к акции. На странице Morpho 7.71% за 7 дней, у Merkl на момент чтения 7.31% Total APR. Это разные показатели. Сложение готового показателя Morpho и бонуса повторно учитывает награду, если она уже включена.

The 0.2.0 catalogue lacked the StableEarn Prime PYUSD campaign link. Morpho showed 7.71% seven-day APY, while Merkl published 7.31% Total APR. Adding a reward to an inclusive figure would count it twice.

## Euler V2 · 7

Страницы Euler не дали читаемой APY. [Метаданные Euler](https://app.euler.finance/api/public/metadata?chainId=1&addresses=0x01864ae3c7d5f507cc4c24ca67b4cabbdda37ecd) в 00:46:26 подтвердили статус по сети и адресу каждого хранилища. Две позиции TelosC Stream помечены `deprecated` и в 0.2.0, и у Euler. Число из источника не означает, что новые депозиты принимаются.

Euler pages did not expose a readable APY. [Metadata](https://app.euler.finance/api/public/metadata?chainId=1&addresses=0x01864ae3c7d5f507cc4c24ca67b4cabbdda37ecd) retrieved at 00:46:26 matched each vault and network. Both TelosC Stream entries were marked deprecated by Euler and Erebor. A rate alone cannot verify deposit availability.

| Хранилище / Vault | 0.2.0 APY | Сайт / Site APY | API deprecated |
| --- | ---: | ---: | ---: |
| [Ethereum · USDC · eUSDC-132][p40] | 4.5429% | — | false |
| [Monad · USDC · eUSDC-17][p41] | 3.9901% | — | false |
| [Ethereum · USDC · eUSDC-64][p42] | 0.1756% | — | true |
| [Monad · USDC · eUSDC-12][p43] | 5.9828% | — | false |
| [Plasma · USDT0 · eUSDT0-7][p44] | 0.1750% | — | true |
| [Monad · AUSD · eAUSD-17][p45] | 4.8671% | — | false |
| [Ethereum · USD0 · eUSD0-4][p46] | 0.3413% | — | false |

## Merkl · 9 проверок наград / 9 cross-checks of incentives

Эти девять строк относятся к уже учтённым рынкам. Шесть акций Morpho и две Euler не попали в результаты 0.2.0. У Aave Plasma бонус уже был. В 00:40:19 [Merkl API](https://app.merkl.fr/developers) вернул отдельные поля `apr`, `totalApr` и `totalApy`. Они приведены без суммирования. Для этих рынков в детализации базовой ставки указано `rateConvention = APY`. Столбец Total APR воспроизводит подпись поставщика. Право конкретного пользователя на награды не проверялось.

These nine rows revisit the markets above. Six Morpho and two Euler rewards were missing in the 0.2.0 run. Plasma already included an incentive. The [Merkl API](https://app.merkl.fr/developers) supplied separate bonus APR, total APR and total APY fields at 00:40:19. We report each field as published. Merkl labels the native component APY on these records. The Total APR column follows the provider's label. Individual eligibility is unverified.

| Программа / Campaign | 0.2.0 | Merkl API bonus APR | API totalApr | API totalApy | Сайт / Site Total APR |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Aave V3 · aPlaUSDT0][m7] | 4.22% APR | 0.40% | [4.30%][api7] | 4.30% | 4.51% |
| [Morpho V2 · PayPal USD Main][m18] | 2.13% APY | 3.22% | [5.34%][api18] | 5.39% | 5.34% |
| [Morpho V2 · Sentora RLUSD Main][m19] | 1.79% APY | 4.40% | [6.15%][api19] | 6.25% | 6.15% |
| [Morpho V2 · Gauntlet USDG Premium][m20] | 3.27% APY | 4.50% | [8.40%][api20] | 8.50% | 7.79% |
| [Morpho V2 · Steakhouse USDG][m21] | 3.49% APY | 3.49% | [7.00%][api21] | 7.06% | 7.00% |
| [Morpho V2 · StableEarn Prime PYUSD][m25] | 3.20% APY | 4.11% | [7.31%][api25] | 7.40% | 7.31% |
| [Morpho V2 · Steakhouse High Yield USDC Edition][m26] | 3.04% APY | 2.28% | [5.33%][api26] | 5.36% | 5.31% |
| [Euler V2 · eUSDC-17][m41] | 3.99% APY | 1.25% | [5.06%][api41] | 5.06% | 5.06% |
| [Euler V2 · eAUSD-17][m45] | 4.87% APY | 1.50% | [6.37%][api45] | 6.38% | 6.37% |

На страницах Merkl и в API разошлись три значения из девяти. Самое большое расхождение у Gauntlet USDG Premium. Страницы и API могли обновиться в разное время. Программы Steakhouse USDG на Robinhood и Steakhouse High Yield USDC Edition через Coinbase привязаны к специальным условиям. Ставку для таких программ нельзя автоматически переносить на прямой депозит в Morpho.

Three of nine page values differed from the Merkl API. Gauntlet USDG Premium had the largest gap. The page and API observations were asynchronous. The Robinhood USDG and Coinbase USDC offers have separate eligibility requirements. Their rates cannot be assumed for direct Morpho deposits.

## Sky и Spark / Sky and Spark · 13

[Таблица Spark](https://data.spark.finance/savings) от 23 декабря, 16:50:01 UTC показывает APY по продукту сразу для нескольких сетей. В 00:44:58 по Киеву [Spark USDT](https://api.spark.finance/v1/savings/spark/mainnet/usdt) и [Spark USDC](https://api.spark.finance/v1/savings/spark/mainnet/usdc) на Ethereum дополнительно совпали по обоим адресам и APY. По остальным сетям единую ставку из таблицы нельзя считать независимой проверкой каждого контракта.

The [Spark Data Hub](https://data.spark.finance/savings) reported product-level APY across networks as of 23 December, 16:50:01 UTC. At 00:44:58 Kyiv time, the Spark mainnet API separately matched underlying address, vault address and APY for Ethereum USDT and USDC. The common product figure does not independently verify each deployment.

Для сберегательных продуктов пересчёт выполняется по формуле / For savings products, the comparison uses `APY% = 100 × ((1 + APR% / (100 × N)) ^ N − 1)`, `N = 31,536,000`. Для GROVE показана переменная награда без такого пересчёта. / GROVE is a variable reward and is excluded from that conversion.

| Сеть и продукт / Network and product | 0.2.0 APR | Расчёт / Converted APY | Сайт / Site APY |
| --- | ---: | ---: | ---: |
| [Ethereum · sUSDS][p27] | 3.7296% | 3.80% | 3.80% |
| [Arbitrum · sUSDS][p28] | 3.7296% | 3.80% | 3.80% |
| [Base · sUSDS • Spark][p29] | 3.7296% | 3.80% | 3.80% |
| [Ethereum · sDAI][p30] | 1.2423% | 1.25% | 1.25% |
| [Ethereum · USDS • GROVE][p31] | 5.2817% | — | — |
| [Ethereum · stUSDS][p32] | 23.3648% | 26.32% | 26.32% |
| [Ethereum · spUSDT][p33] | 4.1622% | 4.25% | 4.25% |
| [Ethereum · spUSDC][p34] | 3.7296% | 3.80% | 3.80% |
| [X Layer · spUSDC][p35] | 3.7296% | 3.80% | 3.80% |
| [X Layer · spUSDT][p36] | 4.1622% | 4.25% | 4.25% |
| [Arbitrum · spUSDT][p37] | 4.1622% | 4.25% | 4.25% |
| [Ethereum · spPYUSD][p38] | 3.7296% | 3.80% | 3.80% |
| [Robinhood Chain · spUSDG][p39] | 3.7296% | 3.80% | 3.80% |

Примечание. Публичная страница GROVE описывает порядок начислений без текущего числового значения. Для sDAI взята [карточка Spark](https://data.spark.finance/savings/sdai) с отметкой 23 декабря, 21:50:02 UTC. Для spUSDT в Arbitrum и X Layer используется USDT0. Совпадение ставки не делает активы взаимозаменяемыми.

The GROVE page explains the reward mechanism without a current numeric quote. The [sDAI card](https://data.spark.finance/savings/sdai) showed 23 December, 21:50:02 UTC. Arbitrum and X Layer spUSDT use USDT0. Matching rates do not make distinct assets interchangeable.

[p0]: https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48
[p1]: https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0xdAC17F958D2ee523a2206206994597C13D831ec7
[p2]: https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0x6B175474E89094C44Da98b954EedeAC495271d0F
[p3]: https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0x6c3ea9036406852006290770BEdFcAbA0e23A0e8
[p4]: https://app.aave.com/reserve-overview/?marketName=proto_mainnet_v3&underlyingAsset=0x1aBaEA1f7C830bD89Acc67eC4af516284b1bC33c
[p5]: https://app.aave.com/reserve-overview/?marketName=proto_base_v3&underlyingAsset=0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913
[p6]: https://app.aave.com/reserve-overview/?marketName=proto_arbitrum_v3&underlyingAsset=0xaf88d065e77c8cC2239327C5EDb3A432268e5831
[p7]: https://app.aave.com/reserve-overview/?marketName=proto_plasma_v3&underlyingAsset=0xB8CE59FC3717ada4C02eaDF9682A9e934F625ebb
[p8]: https://app.aave.com/reserve-overview/?marketName=proto_arbitrum_v3&underlyingAsset=0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9
[p9]: https://app.aave.com/reserve-overview/?marketName=proto_avalanche_v3&underlyingAsset=0x9702230A8Ea53601f5cD2dc00fDBc13d4dF4A8c7
[p10]: https://defillama.com/yields/pool/7da72d09-56ca-4ec5-a45f-59114353e487
[p11]: https://defillama.com/yields/pool/f4d5b566-e815-4ca2-bb07-7bcd8bc797f1
[p12]: https://defillama.com/yields/pool/d9c395b9-00d0-4426-a6b3-572a6dd68e54
[p13]: https://defillama.com/yields/pool/85247b13-8180-44e7-b38c-4d324cc68a92
[p14]: https://defillama.com/yields/pool/0c8567f8-ba5b-41ad-80de-00a71895eb19
[p15]: https://app.morpho.org/base/vault/0x050cE30b927Da55177A4914EC73480238BAD56f0/gauntlet-usdc-prime
[p16]: https://app.morpho.org/ethereum/vault/0xbeef088055857739C12CD3765F20b7679Def0f51/steakhouse-prime-usdc
[p17]: https://app.morpho.org/ethereum/vault/0xbeef003C68896c7D2c3c60d363e8d71a49Ab2bf9/steakhouse-prime-usdt
[p18]: https://app.morpho.org/ethereum/vault/0xb576765fB15505433aF24FEe2c0325895C559FB2/paypal-usd-main
[p19]: https://app.morpho.org/ethereum/vault/0x6dC58a0FdfC8D694e571DC59B9A52EEEa780E6bf/sentora-rlusd-main
[p20]: https://app.morpho.org/arbitrum/vault/0x390c1bb01F3F627144a40617e287d4cE3D5aBCfa/gauntlet-usdg-premium
[p21]: https://app.morpho.org/robinhood-chain/vault/0xBeEff033F34C046626B8D0A041844C5d1A5409dd/steakhouse-usdg
[p22]: https://app.morpho.org/ethereum/vault/0xbeef0C075Da5D01112AE5cF34d257074fB5DDB2f/steakhouse-prime-eurcv
[p23]: https://app.morpho.org/base/vault/0xbeef0e0834849aCC03f0089F01f4F1Eeb06873C9/steakhouse-prime-usdc
[p24]: https://app.morpho.org/ethereum/vault/0x8c106EEDAd96553e64287A5A6839c3Cc78afA3D0/gauntlet-usdc-prime
[p25]: https://app.morpho.org/stable/vault/0x8c3250F028a2C8D29319eb3Ee3214b90462394ba/stableearn-prime-pyusd
[p26]: https://app.morpho.org/base/vault/0xbeeff2490FEffa212faC2f6553682C219E6a8845/steakhouse-high-yield-usdc-edition
[p40]: https://app.euler.finance/lend/0xF26c68e6D26F725858e7CC353Ee30E43AdF0b732?network=ethereum
[p41]: https://app.euler.finance/lend/0x06047833d9aAC144f7F4e9B8234D2c7DDA1a8BAf?network=monad
[p42]: https://app.euler.finance/lend/0x01864aE3c7d5f507cC4c24cA67B4CABbDdA37EcD?network=ethereum
[p43]: https://app.euler.finance/lend/0x1905EDDF5943ef6C92Ccf1469bd40fC2cB4A77b0?network=monad
[p44]: https://app.euler.finance/lend/0x57c582346B7d49A46Af3745A8278917D1c1311b8?network=plasma
[p45]: https://app.euler.finance/lend/0x4a798Ef3A5846Af8E04de317dD7F3612A47FFa99?network=monad
[p46]: https://app.euler.finance/lend/0xd001f0a15D272542687b2677BA627f48A4333b5d?network=ethereum
[m7]: https://app.merkl.fr/opportunities/11955964678328285026
[api7]: https://api.merkl.xyz/v4/opportunities/11955964678328285026?campaigns=true
[m18]: https://app.merkl.fr/opportunities/18030207387280065324
[api18]: https://api.merkl.xyz/v4/opportunities/18030207387280065324?campaigns=true
[m19]: https://app.merkl.fr/opportunities/2433802672589613459
[api19]: https://api.merkl.xyz/v4/opportunities/2433802672589613459?campaigns=true
[m20]: https://app.merkl.fr/opportunities/14407735052000689432
[api20]: https://api.merkl.xyz/v4/opportunities/14407735052000689432?campaigns=true
[m21]: https://app.merkl.fr/opportunities/5701731715065456649
[api21]: https://api.merkl.xyz/v4/opportunities/5701731715065456649?campaigns=true
[m25]: https://app.merkl.fr/opportunities/7456748287019680476
[api25]: https://api.merkl.xyz/v4/opportunities/7456748287019680476?campaigns=true
[m26]: https://app.merkl.fr/opportunities/17828422272826478848
[api26]: https://api.merkl.xyz/v4/opportunities/17828422272826478848?campaigns=true
[m41]: https://app.merkl.fr/opportunities/4757533498183661078
[api41]: https://api.merkl.xyz/v4/opportunities/4757533498183661078?campaigns=true
[m45]: https://app.merkl.fr/opportunities/18264488242478628059
[api45]: https://api.merkl.xyz/v4/opportunities/18264488242478628059?campaigns=true
[p27]: https://sky.money/susds
[p28]: https://data.spark.finance/savings/susds
[p29]: https://data.spark.finance/savings/susds
[p30]: https://data.spark.finance/savings/sdai
[p31]: https://sky.money/blog/grove-sky-ecosystem-rewards
[p32]: https://sky.money/stusds
[p33]: https://data.spark.finance/savings/spusdt
[p34]: https://data.spark.finance/savings/spusdc
[p35]: https://data.spark.finance/savings/spusdc
[p36]: https://data.spark.finance/savings/spusdt
[p37]: https://data.spark.finance/savings/spusdt
[p38]: https://data.spark.finance/savings/sppyusd
[p39]: https://data.spark.finance/savings/spusdg
