# DeFi · Дополнительная сверка витрин / Additional visitor checks

**24 декабря 2026, Киев (UTC+2) · 24 December 2026, Kyiv (UTC+2)**

В этой части 47 позиций из [каталога](../catalog.json). [Остальные 29 позиций](defi-screen-check.md) проверены отдельно. Цифры зафиксированы в Chrome без авторизации, подключения кошелька, подтверждения соглашений или транзакций. Замер коллектора в 00:50:12 относится к промежуточной сборке. Время чтения витрин указано отдельно. Ставки могут меняться между запросами.

This check covers 47 catalogue entries. [The other 29](defi-screen-check.md) are separate. Chrome was used without signing in, connecting a wallet, accepting agreements or submitting transactions. Collector figures are from a development snapshot at 00:50:12. Browser observations have their own times. Rates may move between observations.

| Публичная проверка / Visitor check | Позиций / Rows | Что удалось прочитать / Evidence |
| --- | ---: | --- |
| Aave V3, Compound, Sky | 20 | Значение на экране для конкретной сети и продукта / Product and network shown |
| Morpho | 12 | Текст отрисованной страницы за окном условий / Rendered text behind the terms dialog |
| Spark | 7 | Ограничение региона, отдельные сети не подтверждены / Regional restriction, networks unverified |
| Euler | 7 | Браузер отклонил доступ при первой попытке / Browser denied access on the first attempt |
| Sky sDAI | 1 | Отдельная карточка в Sky Earn не найдена / No separate listing found on Sky Earn |

## Aave V3 · Supply APY

Витрина показывает APY. Для ориентировочного сравнения капитализируется только базовый APR, а простая дополнительная ставка прибавляется один раз. Это пересчёт для сверки, а не обещание будущей доходности.

The screen shows APY. The estimate below compounds base APR once a second and adds the simple incentive once. It is a comparison convention. The provider can use a different accrual period.

| Рынок / Market | Киев / Kyiv | Сбор / APR | Расчёт / Est. APY | Экран / Supply APY |
| --- | --- | ---: | ---: | ---: |
| [Ethereum · USDC](https://app.aave.com/markets/?marketName=proto_mainnet_v3) | 00:49:10 | 3.5519% | 3.62% | 3.62% |
| [Ethereum · USDT](https://app.aave.com/markets/?marketName=proto_mainnet_v3) | 00:49:10 | 2.9442% | 2.99% | 2.99% |
| [Ethereum · DAI](https://app.aave.com/markets/?marketName=proto_mainnet_v3) | 00:49:18 | 2.1999% | 2.22% | 2.23% |
| [Ethereum · PYUSD](https://app.aave.com/markets/?marketName=proto_mainnet_v3) | 00:49:18 | 3.0801% | 3.13% | 3.13% |
| [Ethereum · EURC](https://app.aave.com/markets/?marketName=proto_mainnet_v3) | 00:49:18 | 1.7916% | 1.81% | 1.81% |
| [Base · USDC](https://app.aave.com/markets/?marketName=proto_base_v3) | 00:50:52 | 3.4646% | 3.53% | 3.52% |
| [Arbitrum · USDC](https://app.aave.com/markets/?marketName=proto_arbitrum_v3) | 00:50:23 | 3.1744% | 3.23% | 3.23% |
| [Plasma · USDT0](https://app.aave.com/markets/?marketName=proto_plasma_v3) | 00:49:52 | 4.2190% | 4.29% | 4.30% |
| [Arbitrum · USDT0](https://app.aave.com/markets/?marketName=proto_arbitrum_v3) | 00:50:23 | 2.6119% | 2.65% | 2.65% |
| [Avalanche · USDT](https://app.aave.com/markets/?marketName=proto_avalanche_v3) | 00:51:14 | 2.4108% | 2.44% | 2.44% |

## Compound III · Net Supply APR

[Публичная таблица Markets](https://app.compound.xyz/markets) показывает итог с учётом наград. В строках Ethereum USDC и USDT промежуточная сборка показала только проценты. Вспомогательный текст страницы разделяет проценты и вознаграждение COMP. Отдельный продукт Institutional USDC с предварительным одобрением исключён.

The public market list includes rewards. The development snapshot missed both Ethereum incentives below. The page's breakdown identifies COMP separately. The approval-only Institutional USDC market is a different product.

| Рынок / Market | Киев / Kyiv | Сбор / APR | Экран / Net APR | Разбивка на сайте / Site details |
| --- | --- | ---: | ---: | --- |
| Ethereum · USDC | 00:49 | 2.4932% | 2.55% | 2.49% + 0.06% COMP |
| Ethereum · USDT | 00:49 | 2.4737% | 2.54% | 2.47% + 0.07% COMP |
| Arbitrum · USDC | 00:50 | 1.9672% | 1.97% | USDC, без USDC.e / native |
| Arbitrum · USDT0 | 00:50 | 2.2226% | 2.22% | USD₮0 |
| Base · USDC | 00:49 | 2.7113% | 2.74% | USDC, без USDbC / native |

### Compound III · Повторный замер / Retest

В 00:58:24 по Киеву новый сборщик получил все пять ставок из [Compound Markets](https://v3-api.compound.xyz/market/all-networks/all-contracts/summary). Для Ethereum использованы цена COMP из [Rewards](https://v3-api.compound.xyz/market/all-networks/all-contracts/rewards/dapp-data) и [условия второго сезона](https://www.comp.xyz/t/8337). Старое поле `earn_rewards_apr` равно нулю. Сезонное начисление для вкладчиков оценивается по текущей цене COMP и объёму депозитов. В USDC распределяется 55 COMP в сутки, в USDT 30. Сезон заканчивается 7 марта 2027 года в 22:36:23 UTC. После сезона у участников будет 30 дней с открытия кампании для получения наград через Merkl. Индивидуальное право на выплату не проверялось.

At 00:58:24 Kyiv time the updated collector retrieved all five markets from Compound. With legacy `earn_rewards_apr` at zero, the Ethereum incentive uses Season 2 lending allocations of 55 COMP/day for USDC and 30 COMP/day for USDT, the current COMP price and gross supplied USD. Earning ends on 7 March 2027 at 22:36:23 UTC. After the season a separate 30-day Merkl claim window opens. No wallet eligibility was checked.

| Рынок / Market | База / Base APR | COMP APR | Итого / Net APR | Ранее на экране / Earlier screen |
| --- | ---: | ---: | ---: | ---: |
| Ethereum · USDC | 2.49380375% | 0.06404133% | 2.55784508% | 2.55% |
| Ethereum · USDT | 2.47350757% | 0.07246992% | 2.54597750% | 2.54% |
| Arbitrum · USDC | 1.97394552% | 0% | 1.97394552% | 1.97% |
| Arbitrum · USDT0 | 2.22286217% | 0% | 2.22286217% | 2.22% |
| Base · USDC | 2.74746056% | 0% | 2.74746056% | 2.74% |

При отсечении младших разрядов все пять результатов совпадают с показаниями страницы. При округлении до ближайшей сотой в трёх строках получается разница в 0.01 п.п. Время двух проверок различается, поэтому по этим замерам нельзя установить точное правило округления сайта.

Truncation to two decimals matches all five earlier readings. Rounding to the nearest hundredth gives a 0.01 percentage point difference for three rows. The observations were taken at different times, so the site's actual rounding rule is uncertain.

## Sky · Current Rate

В карточке sUSDS по очереди выбраны Ethereum, Arbitrum One и Base. У двух других продуктов видна надпись Current Rate без явного указания APR или APY. Для stUSDS простому APR 23.3648% соответствует примерно 26.32% при ежесекундной капитализации. Для GROVE в расчёте используются награды в токене, автоматическая капитализация не предполагается.

The network selector was checked separately for all three sUSDS rows. GROVE and stUSDS show Current Rate without an explicit APR or APY label. At per-second compounding, the stUSDS feed implies about 26.32% APY. GROVE rewards are paid in tokens and no automatic compounding is assumed.

| Продукт / Product | Киев / Kyiv | Сбор / APR | Витрина / Screen |
| --- | --- | ---: | ---: |
| [Ethereum · sUSDS](https://app.sky.money/earn/savings) | 00:51:34 | 3.7296% | 3.80% APY |
| [Arbitrum · sUSDS](https://app.sky.money/earn/savings) | 00:51:56 | 3.7296% | 3.80% APY |
| [Base · sUSDS • Spark](https://app.sky.money/earn/savings) | 00:51:44 | 3.7296% | 3.80% APY |
| [Ethereum · sDAI](https://app.sky.money/earn/) | 00:49:18 | 1.2423% | — |
| [Ethereum · USDS • GROVE](https://app.sky.money/earn/rewards/0x4E41488C19cD35EB4de3083Fc3e204854c75c86a) | 00:51:29 | 5.2817% | 5.33% Current Rate |
| [Ethereum · stUSDS](https://app.sky.money/earn/stusds) | 00:51:07 | 23.3648% | 26.34% Current Rate |

## Morpho V2 · APY (7d)

Публичная страница каждого хранилища отрисовала разбивку APY. Окно соглашения не позволяло напрямую пользоваться интерфейсом. Значения считаны из текста страницы. Период базовой ставки в витрине — семь дней. В сборщике использованы суточное наблюдение DefiLlama либо предложение Merkl. Разница между этими величинами сама по себе не доказывает ошибку расчёта.

The terms dialog prevented direct interaction. These rates came from the rendered page text of each vault. The page uses a seven-day base. Collector inputs were single-day DefiLlama data or a separate Merkl opportunity. Different time windows and eligibility can produce different totals.

| Хранилище / Vault | Киев / Kyiv | Сбор / APY | База / 7d APY | Добавка в тексте / Incentive | Net APY |
| --- | --- | ---: | ---: | --- | ---: |
| [Base · Gauntlet USDC Prime](https://app.morpho.org/base/vault/0x050cE30b927Da55177A4914EC73480238BAD56f0/gauntlet-usdc-prime) | 00:49:10 | 4.29% DefiLlama | 4.71% | — | 4.71% |
| [Ethereum · Steakhouse Prime USDC](https://app.morpho.org/ethereum/vault/0xbeef088055857739C12CD3765F20b7679Def0f51/steakhouse-prime-usdc) | 00:49:52 | 3.08% DefiLlama | 3.49% | — | 3.49% |
| [Ethereum · Steakhouse Prime USDT](https://app.morpho.org/ethereum/vault/0xbeef003C68896c7D2c3c60d363e8d71a49Ab2bf9/steakhouse-prime-usdt) | 00:50:23 | 2.25% DefiLlama | 2.24% | — | 2.24% |
| [Ethereum · PayPal USD Main](https://app.morpho.org/ethereum/vault/0xb576765fB15505433aF24FEe2c0325895C559FB2/paypal-usd-main) | 00:50:23 | 5.39% Merkl | 2.10% | 3.22% PYUSD | 5.32% |
| [Ethereum · Sentora RLUSD Main](https://app.morpho.org/ethereum/vault/0x6dC58a0FdfC8D694e571DC59B9A52EEEa780E6bf/sentora-rlusd-main) | 00:50:52 | 6.25% Merkl | 1.77% | 4.40% RLUSD | 6.17% |
| [Arbitrum · Gauntlet USDG Premium](https://app.morpho.org/arbitrum/vault/0x390c1bb01F3F627144a40617e287d4cE3D5aBCfa/gauntlet-usdg-premium) | 00:50:52 | 8.50% Merkl | 3.21% | 4.50% ARB | 7.71% |
| [Robinhood Chain · Steakhouse USDG](https://app.morpho.org/robinhood-chain/vault/0xBeEff033F34C046626B8D0A041844C5d1A5409dd/steakhouse-usdg) | 00:50:52 | 7.06% Merkl | 3.08% | — | 3.08% |
| [Ethereum · Steakhouse Prime EURCV](https://app.morpho.org/ethereum/vault/0xbeef0C075Da5D01112AE5cF34d257074fB5DDB2f/steakhouse-prime-eurcv) | 00:51:07 | 3.00% DefiLlama | 3.00% | — | 3.00% |
| [Base · Steakhouse Prime USDC](https://app.morpho.org/base/vault/0xbeef0e0834849aCC03f0089F01f4F1Eeb06873C9/steakhouse-prime-usdc) | 00:51:07 | 4.29% DefiLlama | 4.71% | — | 4.71% |
| [Ethereum · Gauntlet USDC Prime](https://app.morpho.org/ethereum/vault/0x8c106EEDAd96553e64287A5A6839c3Cc78afA3D0/gauntlet-usdc-prime) | 00:51:07 | 3.05% DefiLlama | 3.49% | — | 3.49% |
| [Stable Mainnet · StableEarn Prime PYUSD](https://app.morpho.org/stable/vault/0x8c3250F028a2C8D29319eb3Ee3214b90462394ba/stableearn-prime-pyusd) | 00:51:24 | 7.40% Merkl | 3.59% | 4.11% PYUSD | 7.70% |
| [Base · Steakhouse High Yield USDC Edition](https://app.morpho.org/base/vault/0xbeeff2490FEffa212faC2f6553682C219E6a8845/steakhouse-high-yield-usdc-edition) | 00:51:24 | 5.36% Merkl | 3.08% | — | 3.08% |

Прочерк означает отсутствие отдельной надбавки в тексте Morpho. Для [Steakhouse USDG на Robinhood Chain](https://app.merkl.xyz/opportunities/5701731715065456649) и Steakhouse High Yield на Base выплаты Merkl нельзя считать общедоступными по одной лишь ставке витрины.

A dash means the breakdown showed no separate incentive. The Robinhood Chain Steakhouse USDG opportunity and Base Steakhouse High Yield require independent eligibility checks.

## Spark Savings и Euler / Restricted checks

[Приложение Spark](https://app.spark.finance/savings) в 00:49:10 показало «Region blocked» с кодом UA. В тексте за ограничением указаны общие показатели USDC 3.80%, USDT 4.25%, PYUSD 3.80%. Ставки для каждой сети и доступность продуктов не подтверждены. Сведения относятся к конкретной сессии.

At 00:49:10 the Spark app reported a regional restriction with the UA country code. Generic product figures in the page text did not establish network-specific rates or availability.

При открытии первой карточки Euler в 00:49 браузер отказал в доступе к содержимому. Оставшиеся шесть карточек в этой сессии не открывались. Ставки в последней колонке получены только программно.

At 00:49 the browser denied access to the first Euler entry. The remaining six were not opened in this session. The figures below are collector observations only.

| Продукт / Product | Источник / Feed | Сбор / Collector |
| --- | --- | ---: |
| [Spark Savings · Ethereum · spUSDT](https://app.spark.finance/savings) | DefiLlama | 4.1622% APR |
| [Spark Savings · Ethereum · spUSDC](https://app.spark.finance/savings) | DefiLlama | 3.7296% APR |
| [Spark Savings · X Layer · spUSDC](https://app.spark.finance/savings) | DefiLlama | 3.7296% APR |
| [Spark Savings · X Layer · spUSDT](https://app.spark.finance/savings) | DefiLlama | 4.1622% APR |
| [Spark Savings · Arbitrum · spUSDT](https://app.spark.finance/savings) | DefiLlama | 4.1622% APR |
| [Spark Savings · Ethereum · spPYUSD](https://app.spark.finance/savings) | DefiLlama | 3.7296% APR |
| [Spark Savings · Robinhood Chain · spUSDG](https://app.spark.finance/savings) | DefiLlama | 3.7296% APR |
| [Euler V2 · Ethereum · eUSDC-132](https://app.euler.finance/lend/0xF26c68e6D26F725858e7CC353Ee30E43AdF0b732?network=ethereum) | DefiLlama | 4.5429% APY |
| [Euler V2 · Monad · eUSDC-17](https://app.euler.finance/lend/0x06047833d9aAC144f7F4e9B8234D2c7DDA1a8BAf?network=monad) | Merkl | 5.0629% APY |
| [Euler V2 · Ethereum · eUSDC-64](https://app.euler.finance/lend/0x01864aE3c7d5f507cC4c24cA67B4CABbDdA37EcD?network=ethereum) | DefiLlama | 0.1756% APY |
| [Euler V2 · Monad · eUSDC-12](https://app.euler.finance/lend/0x1905EDDF5943ef6C92Ccf1469bd40fC2cB4A77b0?network=monad) | DefiLlama | 5.9828% APY |
| [Euler V2 · Plasma · eUSDT0-7](https://app.euler.finance/lend/0x57c582346B7d49A46Af3745A8278917D1c1311b8?network=plasma) | DefiLlama | 0.1750% APY |
| [Euler V2 · Monad · eAUSD-17](https://app.euler.finance/lend/0x4a798Ef3A5846Af8E04de317dD7F3612A47FFa99?network=monad) | Merkl | 6.3784% APY |
| [Euler V2 · Ethereum · eUSD0-4](https://app.euler.finance/lend/0xd001f0a15D272542687b2677BA627f48A4333b5d?network=ethereum) | DefiLlama | 0.3413% APY |
