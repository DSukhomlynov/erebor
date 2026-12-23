# EREBOR 0.3.0 acceptance checks

[Русская инструкция](../README.md) · [English guide](../README.en.md) · [GitHub Actions](https://github.com/DSukhomlynov/erebor/actions)

The examples below use artificial balances. They specify what the software must display or reject. The public provider checks are separate from deterministic tests so changes in market conditions do not change the expected arithmetic.

## Core scenarios

| Scenario | Passing behavior | Reproducible checks |
|---|---|---|
| Supply and borrow rewards appear together | Only verified depositor rewards enter the public total. Validate token, chain, vault and grant. [Discovery](../tests/test_campaign_scan.py) and [grant tests](../tests/test_campaign_grants.py) cover partial feeds and invalid conditions. | [Check rendered rates](../scripts/check_live_ui.py) |
| A retry follows a partial response | Successful markets keep their observations. Only affected feeds retry. The next hourly run remains scheduled. | [Targeted retries](../tests/test_targeted_retry.py) |
| A reward provider and an aggregate feed cover the same incentive | Count it once. Discard incompatible totals and distinguish embedded interest from claimable rewards. | [Pool matching](../tests/test_defi.py), [direct sources](../tests/test_defi_sources.py) |
| A promotion has an account or balance cap | Show the limit or flag it as unverified. Never multiply a public maximum by the entire exchange position. | [Product limits](../tests/test_exchanges_safety.py), [portfolio](../tests/ledger.mjs) |
| A portfolio opens at $10,000, adds $2,000 and withdraws $500 | With $11,550 at the end, report $50 of performance. Transfers between positions do not create an external deposit. | [Ledger examples](../tests/ledger.mjs) |
| A qualifying rate reaches the threshold, then the user refreshes three times | One crossing. A drop below the threshold arms the next upward crossing. APY needs a separate opt-in, uses its own threshold and cannot create an APR crossing. | [Decision rules](../tests/test_watch.py), [local display](../tests/extras.mjs) |
| A provider goes offline | Preserve the last observation and mark it stale. Do not add a zero, a new opportunity or an invented history point. Keep independent sources working. | [Database](../tests/test_storage.py), [scheduler](../tests/test_scheduler.py) |
| A bonus lasts 12 days in a 30-day forecast | Use the bonus for 12 days. Count the base for all 30. Show when fees or bonus expiry reverse a projected advantage. | [Forecasts](../tests/ledger.mjs), [comparison](../tests/extras.mjs) |

## Other release checks

| Area | Checks |
|---|---|
| Catalog and links | [DeFi checks](defi-audit.md) cover 76 markets, 12 chains, four example routes, 62 compatible remote histories and 14 local-only histories. [Exchange checks](exchange-audit.md) document 28 offers on 10 venues, including eight link-only offers. |
| Ratings and eligibility | [Rating tests](../tests/test_history.py) recompute the four-factor scores. A personal override cannot bypass the operational cap. A new campaign ID invalidates a previous confirmation. |
| Observations | The archive stays historical. The [history tests](../tests/test_defi_history.py) reject mismatched networks, invalid points, conflicting duplicates and incompatible rates. A full local 30-day average requires 720 hourly observations. |
| Privacy | [HTTP tests](../tests/test_app.py) check loopback, origin and session requirements, source file isolation, malformed requests, conflicting revisions and exclusions from exports. [Setup tests](../tests/test_scheduler.py) cover a temporary bot configuration, matching a single private sender, offline behavior and test-message cooldown. |
| Delivery | [Queue tests](../tests/test_regressions.py) check quiet hours, current prices, bonus expiry, delayed delivery, stale conditions, a changed recipient, preference edits, sleep and restart. The test transport is mocked. No live Telegram account is needed. |
| Browser | [Playwright](../scripts/check_browser.py) opens an isolated local application, blocks external page requests and supplies synthetic rate and price feeds. It checks both languages, saved settings, links, notes, a funded portfolio, JSON import and export, invalidated estimates and 12 viewport widths from 320 to 1440 px. |
| Windows | The [launcher test](../scripts/check_windows.py) verifies the embedded Python archive by SHA-256, runs Start.cmd from a directory with spaces and Cyrillic text and checks a temporary offline SQLite profile over loopback. |
| Upgrade | The application reads the 0.1 database and JSON format. A restore merges history, replaces preferences, resets observations and disables delivery. [Import checks](../tests/test_storage.py) replay dated ledger entries before writing any data. |
| Hourly checks | A simulated clock checks manual updates, startup, sleep, a backward clock correction and a temporary database lock. For a real-time run use the procedure below. |

## Repeat a real-time check

1. Start the service with a new, empty `EREBOR_DATA_DIR`. Do not configure Telegram. Leave automatic checks enabled and keep the computer awake.
2. In Settings, record the first check, the last successful response and the next automatic check time. Count the returned quotes separately from the number of built-in cards.
3. Click Refresh approximately 25 minutes after startup. Verify that the next automatic time stays unchanged.
4. Leave the service running through the hour and allow the final provider requests to finish. Check for three runs in Settings. A retry within a calendar hour replaces that hour’s sample for each market.
5. If testing the daily summary, select a watched market and choose an hour that has already passed in Kyiv, outside quiet hours. Confirm that repeated checks on that Kyiv date produce only one summary in the local log.

## Limits of the verification

A successful public response establishes that a matching observation was available at check time. It cannot establish future yield, full redemption capacity, account-specific exchange tiers or personal access to a campaign. No wallet operations, account logins, deposits, withdrawals or live bot sends form part of these automated checks. LP and PT are opt-in manual cards. The shared collateral reference is partial. Asset-wide prices do not establish the price of an individual bridge representation or the liquidity of a specific pool.
