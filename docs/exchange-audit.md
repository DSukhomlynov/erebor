# Exchange coverage and verification

Reviewed on 23 December 2026. The catalogue contains **28 cards across 10 exchanges**. The app attempts public checks for 20 cards. Another eight cards link to products whose flexible terms need manual verification. A successful check means a public figure matched the product. The exchange can still apply region, verification, balance, subscription, duration and capacity rules to each account.

## Reproduce the checks

Run these commands from the repository root with Python 3.10 or newer. Use `py -3` in place of `python` on Windows if needed.

```sh
python -m unittest discover -s tests -p "test_exchanges*.py"
python scripts/audit_exchanges.py --offline
python scripts/audit_exchanges.py
python scripts/audit_exchanges.py --links --json
```

The tests use synthetic responses and a temporary SQLite database. The standalone audit runs without opening the portfolio database. Online mode fetches the same public feeds as the app and reports missing rates without filling gaps from the archive. The optional `--links` check also requests the remaining official product and help URLs once each. Use `--strict` to return exit code 1 if a monitored rate is missing or an additional link did not return HTTP 200. Manual cards do not count as failed feeds. Offline mode never contacts providers.

## Card review

| Venue and product | Assets | Monitored / cards | Acceptance rules and limits |
|---|---|---:|---|
| [WhiteBIT Flex](https://whitebit.com/earn/crypto-lending/list/flex) | USDT, USDC | 2 / 2 | Match the asset, open plan, APR and deposit range on the flexible page. [Interest rules](https://help.whitebit.com/hc/en-gb/articles/26371584487837-Flexible-crypto-lending-plans) specify one full hour to start accrual. Optional reinvestment is excluded. |
| [Bybit Easy Earn](https://www.bybit.com/en/earn/easy-earn/) | USDT, USDC | 2 / 2 | [Public product API](https://bybit-exchange.github.io/docs/v5/finance/earn/easy-onchain/product-info) requires the flexible category, available status, zero term, explicit percent sign, minimum and maximum. The estimate excludes platform reward APR. Archived storefront figures may include promotions. |
| [OKX borrowing reference](https://www.okx.com/docs-v5/en/) | USDT, USDC | 2 / 2 | `preRate` is the last gross annual borrowing rate. Ignore `estRate`. The borrower reference is excluded from APR alerts. [Local terms](https://www.okx.com/ua/help/simple-earn-faq) describe a 15% fee on market earnings. Matching and withdrawals depend on liquidity. |
| [OKX Simple Earn promotion](https://www.okx.com/earn/simple-earn) | USDT, USDC | 2 / 2 | Require an open flexible offer for new users, duration, individual cap and agreement between the displayed APR and bonus table. The [subsidised total](https://www.okx.com/help/simple-earn-faq) already includes market earnings. The personal campaign start and post-cap rate are unknown. |
| [Kraken Stablecoin Rewards](https://support.kraken.com/articles/stablecoin-rewards) | USDG, AUSD, USDe | 3 / 3 | Display the non-subscriber APY ceiling and asset-specific cap. Ignore Kraken+ figures. Activation and [regional availability](https://support.kraken.com/articles/where-is-kraken-licensed-or-regulated) vary. The published USDC offer lists a limited set of countries that excludes Ukraine, so it is outside this catalogue. |
| [Gate Simple Earn](https://www.gate.com/earn/simple-earn) | USDD, USDe, USDT | 2 / 3 | Accept explicitly flexible, open USDD and USDe cards only. USDT is manual because the summary includes fixed terms and promotions. Gate describes the [displayed APR](https://www.gate.com/blog/gate-earn-estimated-apr-actual-returns-calculation) as an estimate based on matching demand. |
| [Gate fixed term](https://www.gate.com/docs/developers/apiv4/en/earn/) | USDT for 3, 60 or 90 days | 3 / 3 | Require IDs 1, 15 and 16 respectively, correct currency and term, regular listing and active sale. Check VIP and access restrictions. Use the per-user limit and exclude coupons. The term describes the lock period. |
| [Bitget Simple Earn](https://www.bitget.com/finance/savings) | USDC, USDGO, USDT | 2 / 3 | Accept flexible-only rows with an open subscription and no VIP label. A range gives the public ceiling. USDT also lists a fixed duration, so it stays manual. Check [product terms](https://www.bitget.com/support/articles/12560603797489). |
| Binance [USDC](https://www.binance.com/en/earn/simple-earn) and [USDT](https://www.binance.com/en/earn/usdt) | USDC, USDT | 2 / 2 | USDC must be marked flexible only. For USDT, use the individual flexible Simple Earn offer under the USDT heading. Ignore the summary and the other earning strategies. [Account-specific tier data](https://www.binance.com/uk-UA/academy/articles/how-to-use-simple-earn-flexible-products-via-api) requires signed access. |
| [MEXC Earn](https://www.mexc.com/earn) | USDT, USDC | 0 / 2 | No unambiguous public flexible rate and cap were available in the static product list. Verify [terms](https://www.mexc.com/support/article/mexc-earn-service-agreement-17827791528848), [location restrictions](https://www.mexc.com/terms) and product availability. |
| [KuCoin Global Simple Earn](https://www.kucoin.com/earn/savings) | USDT, USDC | 0 / 2 | [Savings product data](https://www.kucoin.com/docs-new/rest/earn/get-savings-products) requires account access. Check the [product migration](https://www.kucoin.com/announcement/en-kucoin-earn-flexible-product-integration-upgrade) and [eligibility](https://www.kucoin.com/legal/terms-of-use). |
| [HTX Earn](https://www.htx.com/en-us/financial/earn/home?activeTab=earnings) | USDT, USDC | 0 / 2 | The product page loads dynamically. The [product announcement](https://www.htx.com/support/85020287114222) describes flexible and fixed terms. Verify which are currently open for each asset. |

## How to interpret the output

- Exchange scores describe the venue. Account restrictions, custody exposure and asset-specific risks still apply. For example, [Ethena](https://docs.ethena.fi/resources/faq) describes the hedge used to support USDe.
- A USDT rate never substitutes for USDT0. A deposit network option alone does not establish that a separate earning product exists.
- Percent figures preserve the source convention. Kraken quotes APY. Bybit supplies percentage strings. Gate fixed products and OKX borrowing references supply decimal fractions, converted once to percent.
- `minAmount` and `maxAmount` use token units when available. `promoDays` describes an offer length. The public sources did not establish a complete balance-by-balance rate schedule. The app leaves missing tiers unknown and requires a personal APR for exchange portfolio projections.
- Only ordinary, fresh flexible APR estimates can enter exchange APR alerts. The remaining score, price, selection and warning filters still apply. Fixed terms, conditional ceilings, borrower rates, APY and archived observations are excluded.
- Requests use pinned HTTPS URLs with redirects disabled. The app rejects ambiguous rows, malformed amounts, mixed terms and stale HTTP or API timestamps. It limits each response to 4 MiB. A transport age above 15 minutes or a source clock more than 5 minutes ahead triggers rejection. The displayed check time records retrieval. It cannot establish when an exchange last changed its rate.
- The catalogue stores dated observations with `snapshot: true`. A failed update preserves the prior observation as stale. It cannot add a zero point to the history.

## Observed provider behaviour

| Check time, UTC | Matched / monitored | Missing public responses |
|---|---:|---|
| 01:31 | 16 / 20 | Bybit returned HTTP 403 and Binance returned HTTP 202 |
| 01:36 | 12 / 20 | Same responses, plus WhiteBIT HTTP 403 and unconfirmed OKX promotion terms |
| 01:43 | 16 / 20 | Bybit returned HTTP 403 and Binance returned HTTP 202 |

The first and third checks included four flexible APR estimates, three fixed terms, seven conditional figures and two borrower references. Four archived figures from Bybit and Binance were checked separately against the public product pages and remain labelled as snapshots. Responses can vary by network and region.

A page returning HTTP 200 can still be an empty application shell. The monitor never submits account credentials, signs exchange requests or infers a missing offer from another product.
