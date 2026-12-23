# DeFi market verification

The 23 December 2026 archive in [catalog.json](../catalog.json) covers **76 markets, 12 networks and 16 assets**. The rate observations were collected between 01:45:27 and 01:45:32 UTC. Every bundled record has `snapshot: true`. It stays archival even if the app starts moments after collection.

This is a public data and software check. No wallets were connected and no deposits, redemptions or claims were attempted. A rating is a weighted editorial assessment. It cannot give a loss probability. Historical concentration notes and market scores remain separate from the automated checks.

## Coverage

Rows follow the names shown in the app. Aave V3 and V4 are two deployments of the same protocol family. “Cash” counts markets with a public numeric estimate of available liquidity. “Dated” counts conditional bonuses with a verified start and end at collection time.

| Market family | Rates | Unit | Cash | Bonuses | Dated | Source of interest |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| Aave V3 | 10 | APR | 10 | 1 | 1 | DefiLlama, with reserve status from Aave V3 |
| Aave V4 | 5 | APY | 5 | 3 | 3 | Aave V4 reserve and its active supply rewards |
| Compound III | 5 | APR | 5 | 0 | 0 | DefiLlama using Comet supply rates |
| Morpho V2 | 12 | APY | 12 | 5 | 5 | Seven daily base observations from DefiLlama and five Merkl opportunities |
| Fluid | 10 | APR | 10 | 1 | 1 | Nine EVM fTokens and one Sui LendingState |
| Sky | 6 | APR | 0 | 1 | 0 | DefiLlama, including the Base sUSDS market served by Spark |
| Spark Savings | 7 | APR | 0 | 0 | 0 | DefiLlama using per-second savings rates |
| Euler V2 | 7 | APY | 7 | 2 | 2 | Five DefiLlama quotes and two Merkl opportunities |
| Suilend | 4 | APR | 4 | 3 | 3 | DefiLlama with on-chain reward, cap and reserve checks |
| Kamino Lend | 6 | APY | 4 | 1 | 0 | DefiLlama with direct reserve and vault checks |
| Jupiter Lend | 4 | APR | 4 | 0 | 0 | Main-market jlTokens |
| **Total** | **76** | **46 APR, 30 APY** | **61** | **17** | **15** | **26 direct rates and 50 aggregate rates** |

The Sky GROVE farm renews short funding periods. The Kamino Sentora PYUSD vault reports a reward rate without a reliable end date in its stats response. Both rows retain conditional bonuses with unknown duration. A rate extrapolated over a year cannot establish how long a campaign will pay.

## Four priority links

| Source | Verified identity and interpretation |
| --- | --- |
| [Merkl opportunity 5701731715065456649](https://app.merkl.xyz/opportunities/5701731715065456649) | Steakhouse USDG on Robinhood Chain, chain ID 4663. The opportunity specifies a whitelist and the Robinhood app. The total includes the conditional steakUSDG reward. A direct deposit into the underlying Morpho vault alone cannot establish eligibility. |
| [Fluid on Sui](https://fluid.io/sui/lending) | Native USDC in the hBTC lending market. The Sui Move types, two object IDs and the state-to-reserve link must agree. Market cash is capped by the reserve vault balance. Independent supply and withdrawal flags survive a failed USD price lookup. |
| [Aave Avalanche USDT](https://pro.aave.com/explore/reserve/avalanche/core/main/USDT?tab=earn) | Aave V4, Core hub, Main spoke, reserve 3. The archived USAT bonus expires on 24 December 2026 at 14:00 UTC. Only a subsequent fresh check can establish a renewal. |
| [Aave Avalanche USDC](https://pro.aave.com/explore/reserve/avalanche/core/main/USDC?tab=earn) | Same hub and spoke, reserve 2. The archive has positive hub liquidity after an earlier observation of zero. It has no active supply reward. The historical caution stays visible. |

Both Avalanche reserve pages resolved to spoke `0x435272CefF93a1E657E8ABfdf0A13e95900A3a56` on chain 43114. The other three V4 pages were also matched to the exact reserve IDs returned by the API, on [Ethereum](https://pro.aave.com/explore/reserve/ethereum/global-dollar/maple-syrupusdg/USDG?tab=earn), [Base](https://pro.aave.com/explore/reserve/base/coinbase-stocks/coinbase-stocks/USDC?tab=earn) and [Arc](https://pro.aave.com/explore/reserve/arc/core/main/USDC?tab=earn).

## Rates and history

The [DefiLlama yield adapters](https://github.com/DefiLlama/yield-server/tree/master/src/adaptors) use the field `apy` for several conventions. Erebor checks the adapter for each supported market and keeps the original unit where the compounding period is unknown.

- Aave V3, [Compound III](https://docs.compound.finance/interest-rates/), Fluid lending and Sky GROVE use simple annualized rates. The Sui Fluid rate is the reserve borrow rate times interest-bearing debt divided by interest-bearing supply, net of the reserve fee. The two exchange prices are applied before taking that ratio.
- The [Spark Savings](https://docs.spark.finance/products/spark-savings) and [Sky savings](https://sky.money/susds) adapters compound per second. The Suilend adapter compounds base interest per second and adds a simple incentive APR. Jupiter's aggregate adapter compounds daily. For those known cases only, Erebor recovers percentage APR with `100 × n × expm1(log1p(APY / 100) / n)`. Here `n` is 31,536,000 or 365 as applicable. It converts the Suilend base before adding its incentive.
- [Aave V4](https://aave.com/docs/aave-v4/liquidity/reserves) quotes the selected spoke's supply APY plus active `MerklSupplyReward.extraApy` components. The [Merkl opportunity API](https://api.merkl.xyz/v4/opportunities/5701731715065456649) labels the native component of the selected vaults as APY. Only a reconciling published `totalApy` is used. Erebor never stacks an opportunity on an aggregate total.
- [Jupiter](https://api.solana.fluid.io/v1/main/lending/tokens) includes intrinsic rewards in the jlToken exchange price. These are included once in the base, with their contribution identified separately. The [Fluid EVM API](https://api.fluid.instadapp.io/1/tokens) also reports separate claimable supply rewards. The [Fluid GHO](https://api.merkl.xyz/v4/opportunities/5543727050810404794) and [Plasma WXPL](https://api.merkl.xyz/v4/opportunities/11955964678328285026) schedules add dates only.
- Combined bonuses use the latest applicable start and earliest end. Unknown, expired and borrower-only grants cannot extend a supply bonus. The [Coinbase-linked Base campaign](https://app.merkl.xyz/opportunities/17828422272826478848) also requires a whitelist. Eligibility must be confirmed separately per campaign.
- The 64 comparable remote charts use the same pointwise conversion as current aggregate quotes. Invalid, conflicting, future and out-of-window points are skipped. Converting a 30-day mean would change its meaning, so converted rows omit that field. Suilend also omits the daily change because the previous reward split is unknown. The five Aave V4 and seven Merkl markets use only local history to avoid mixing different spokes, bonus rules and units.

## Safety checks and limits

The two public [DefiLlama feeds](https://api-docs.defillama.com/) matched all 76 pool UUIDs in `pools` and 31 in the smaller `poolsBorrow` feed. Each match also checks project, network, feed symbol, market metadata and a single underlying token. EVM addresses permit case differences. Sui Move types and Solana mints are case-sensitive. Duplicate or mismatched records are rejected.

- [Morpho](https://docs.morpho.org/api/vaults-v2/get-v2-vault-state/) supplies total and withdrawable assets for all 12 V2 vaults. Each asset address and decimal count was checked against vault metadata. USD estimates use a recent token price, including for euro assets. If the aggregate feed fails, the available independent fallback is a seven-day native APY with no promotional yield.
- [Euler's public metadata](https://docs.euler.finance/build/data-querying/perspectives/) marked eUSDC-64 on Ethereum and eUSDT0-7 on Plasma as deprecated due to exposure to insolvent Stream positions. Both remain excluded. Deprecation alone cannot establish whether withdrawals are paused.
- [Aave operational flags](https://aave.com/docs/mcp/safety) distinguish frozen deposits from a reserve pause. V4 supplied and available amounts refer to the shared hub. A spoke's ability to accept supply is checked separately.
- [Sui GraphQL](https://graphql.mainnet.sui.io/graphql) provides Suilend reserve, deposit reward manager and active grant IDs. A cap or an exhausted reward affects only its own reserve. The [Suilend yield guide](https://docs.suilend.fi/faq/how-does-yield-on-suilend-work) describes the distinction between interest and incentives.
- [Kamino reserves](https://api.kamino.finance/reserves/batch/stats?market=47tfyEG9SsdEnUm9cw5kY9BXngQGqu3LBoop9j5uTAv8) reported conflicting liquidity fields for both variable OnRe markets. They show unknown available cash and require review. The fixed 30-day market is excluded. The [kVault feed](https://api.kamino.finance/kvaults/vaults/batch/stats) reports instant liquidity separately from idle assets.
- An unknown balance is distinct from zero. No public figure accounts for wallet restrictions, outstanding obligations, all queues or simultaneous withdrawals. Risk and liquidity flags take priority over the yield ranking.

If a direct campaign or spoke quote fails verification, the corresponding aggregate fallback uses only a known base. Public API failures never turn the packaged archive into a fresh observation. HTTP dates, cache ages and provider timestamps are checked when available. The app's observation time can be later than the provider's calculation.

## Reproduce the checks

Run from the repository root with the standard Python library. The first two commands work offline. The live commands use public endpoints, do not use portfolio data and do not open the application database.

```sh
python3 -m unittest discover -s tests -p 'test_defi*.py'
python3 scripts/audit_defi.py
python3 scripts/audit_defi.py --live --feeds
python3 scripts/audit_defi.py --history
```

The audit prints JSON. `--feeds` separately re-downloads both feeds to check identities even for markets with a direct rate. `--history` checks comparable charts sequentially and can take several minutes. It stops on authorization or quota errors. A nonzero exit code means that an expected observation, source check or validation failed. The optional `DEFILLAMA_API_KEY` is sent only to the Pro yields endpoint and never printed. Live counts and campaign terms can change after publication.
