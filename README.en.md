# EREBOR

[Русский](README.md) · **English** · v0.3.0

Compare stablecoin yields on your computer, track withdrawal restrictions and get Telegram alerts. EREBOR also keeps a manual portfolio and estimates whether a higher rate would cover the cost of switching markets. It never connects to a wallet, signs transactions or moves money.

[Get started](#get-started) · [Compare markets](#compare-markets) · [Alerts](#alerts) · [Telegram](#telegram) · [Portfolio](#portfolio) · [Backups and privacy](#backups-and-privacy) · [Tests](#tests)

[Download for Windows x64](https://github.com/DSukhomlynov/erebor/releases/download/v0.3.0/Erebor-0.3.0-Windows-x64.zip) · [Venue-by-venue rate checks](docs/verification-0.3.0.md)

**What's new in 0.3.0**

- Hourly and manual scans check the catalog and look for new Merkl incentives on supported markets. Matches require the right network, asset, market and dates. Borrower incentives do not increase a depositor's return.
- The table shows a comparable advertised total and its components. An asterisk marks eligibility conditions. Portfolio estimates use the base until eligibility is confirmed. Where two venues quote different rates, the card identifies the source, period and unit.
- Click **Updated** to see successful, partial and failed checks. **Retry affected offers** preserves other observations and the next hourly check. Manual exchange links are outside the counter.
- **New offers outside the catalog** lists additional Fluid, Jupiter and exchange offers found in supported feeds. Unrated offers are excluded from projections and alerts.
- Paste a Fluid deposit, Aave reserve or Merkl campaign link into search. Matches outside the current filters appear separately.

![EREBOR rate overview in English](docs/overview-en.png)

## Get started

| Installation | How to launch |
|---|---|
| Windows x64 portable ZIP | Extract the entire archive and double-click **Start.cmd**. The portable build includes Python in `runtime`. |
| Windows from source | Install Python 3.10 or later. Double-click **Start.cmd** or run `py -3 app.py` in the project folder. |
| macOS or Linux from source | In the project folder, run `python3 app.py` with Python 3.10 or later. |

The source ZIP requires a local Python installation. No extra packages or build steps are needed to run EREBOR.

1. Select **EN** in the top bar or open [the English dashboard](http://127.0.0.1:8791/?lang=en). For a custom port, use the address printed in the terminal. **RU** switches back. The browser remembers your choice. Your notes and entries stay unchanged.
2. Wait for the first check. **Archive** marks bundled observations. Use the gear icon to open **Settings** and see the last successful response, recent errors and coverage by venue.
3. Leave the server running for hourly checks. You can close the browser tab. To stop the server, press **Ctrl+C** in the terminal. Checks and Telegram delivery stop while the computer sleeps or the server is off.

Select **Refresh** for an extra check between hourly updates. It leaves the next scheduled check in place. Allow 30 seconds between starts. EREBOR catches up after sleep. For manual checks only, clear **On startup and every hour** in Settings.

To try the app without contacting providers, run `python3 app.py --offline` or `.\Start.cmd --offline`. This also disables Telegram requests. Use `--no-browser` to suppress automatic browser launch or `--port 8792` to choose another port.

## Compare markets

The catalog covers [76 DeFi markets on 12 networks](docs/defi-audit.md) and [28 offers on 10 exchanges](docs/exchange-audit.md). EREBOR checks public sources for 20 exchange offers. The other eight require manual verification. Coverage varies by region and provider availability.

- Press `/` to **search** by asset, network, platform, product, token address, pool ID or public product URL. Matches outside the active filters appear separately. Quick filters distinguish USDC, USDT and USDT0.
- The **DeFi** tab starts at a rating of 6.0 and excludes markets with blocking warnings. Choose **All markets** to review excluded products. Use **Filters** for fresh rates, positive liquidity, rewards or favorites. Star a market to save it. Restore hidden markets from **Hidden**.
- **APR** is a simple annualized rate. **APY** includes compounding. The table sorts them separately. Each recognized reward counts once. Sorting and filters use the advertised total when its components reconcile.
- Open **Bonuses** to compare incentives. Check the potential maximum, reward token, deposit route and remaining time on the market card before confirming eligibility.
- **Exchanges** lists limits and conditions. Public ceilings can depend on balance, region, account status and promotional period. A rate cap alone does not count as a bonus. When sorting by rate, OKX borrowing references follow deposit offers.
- **Flexible + exceptions** can include a fixed offer rated at least 7.0 if its APR beats the best comparable flexible APR for the same asset in that section by at least 3 percentage points. Verify early-exit rules separately.
- **Add market** lets you match a public link locally or enter a rate manually. The server never fetches arbitrary pasted URLs. Select **Include LP** or **Include PT** to see custom liquidity pool or principal token cards.

### Data quality and risk

A dash means missing data. An unsuccessful check marks the prior quote as stale. Automatic quotes also become stale after 90 minutes, manual rates after 24 hours.

The 24-hour change uses percentage points. Local comparisons match sources and units. Local 30-day averages require 720 hourly observations. Charts distinguish local history from daily provider data and break the line across gaps. Published historical rewards can differ from your personal rate.

The initial ratings date from **23 December 2026**. Track record and withdrawals each carry 30% of the score. Transparency and independence each carry 20%. Tier 1 starts at 8.0 and Tier 2 at 6.0. An exchange score applies to the venue. Ratings cannot predict loss probabilities or guarantee safety.

Open a market to review asset and network risks, deposit and withdrawal status and notes. **Rating history** shows recent changes, their causes and sources. You can enter a personal score. For built-in DeFi markets, restrictions or unverified status can still cap it at 5.9. Fresh available liquidity below 2% of reported volume reduces an otherwise unrestricted score by 0.5. Liquidity is an estimate. Check the amount you can actually withdraw on the platform.

## Alerts

Star a market, then open **Settings → Alerts**. The default watchlist is **Favorites**. You can switch to **All visible markets** or **Only individually enabled markets**. Use **Market alerts** on a built-in card to override that selection. Hidden and custom markets are always excluded. Select **Save rules**.

| Event | Default |
|---|---|
| APR crosses a threshold in either direction | 5% APR |
| APR rises or falls between comparable checks | 1 percentage point |
| New qualifying opportunity | Minimum rating 7.0 and APR at least 5% |
| Deposit or withdrawal restriction | On, including zero free liquidity |
| Free liquidity falls | 25% |
| Price leaves or returns to the peg range | ±1% relative to USD, or EUR for EURC and EURCV |
| Bonus approaches expiry or ends | Within 72 hours of a known end date |

The first valid check establishes a baseline, including after a threshold change. Active restrictions, price deviations and upcoming expiries can appear immediately. Both manual and hourly checks generate events. After a failed check or a gap over two hours, EREBOR skips the rate change calculation. Brief changes between checks can go unnoticed.

For example, a qualifying APR rising from 4.8% to 5.1% crosses the default threshold even though the change is only 0.3 percentage points. A threshold crossing takes priority over a simultaneous rate move.

Upward APR alerts and new offers require a current flexible APR, the minimum rating, a fresh price inside the configured range and no blocking warning. DeFi also requires known positive liquidity. Only the base counts if a bonus is unconfirmed or has no known end date. APR alerts exclude APY, period averages, fixed terms, borrower references and conditional exchange ceilings. Risk warnings can appear at any rating.

**Alert history** in Settings and Analytics shows the latest 60 events and delivery status. Local alerts work without Telegram.

The optional **daily summary** requires automatic checks and at least one watched market. It runs after the selected hour and lists up to three eligible APR offers, plus a separate group of up to three APY offers if enabled. Each group is ranked by rating, then rate. The schedule and Telegram timestamps use **Kyiv time**. Dashboard observation times use your browser’s time zone.

## Telegram

Delivery is **off by default**. Setup saves credentials in a separate plaintext `telegram.json` on your computer.

1. Create a dedicated personal bot with [@BotFather](https://t.me/BotFather). Open a private chat with the bot and send `/start`. Keep the token out of links, screenshots and shell history.
2. Run **Telegram.cmd** on Windows or `python3 app.py --setup-telegram` on macOS or Linux in a private interactive terminal. Enter the bot token at the hidden prompt.
3. If you know your positive numeric chat ID, enter it. Otherwise, leave the ID blank and press **Enter**. In your private chat, send the exact `/start` command with the one-time code shown in the terminal. Return to the terminal and press **Enter** again. Complete both steps within 10 minutes. Keep the code private.
4. Start EREBOR or reload its page. Under **Settings → Alerts**, select **English** as the **Telegram language** and save the rules. Routine alerts default to Russian regardless of the dashboard language.
5. Under **Settings → Telegram**, select **Send test** and verify the recipient. This sends one message in the dashboard language even while routine delivery is off. Allow 30 seconds between tests. Select **Turn on** to enable future alerts.

The optional ID lookup makes one [getUpdates](https://core.telegram.org/bots/api#getupdates) request to Telegram. It may receive other pending updates, so use it only with a bot that has no other chats, webhook or polling client. Setup sends no message and leaves webhooks untouched. A failed or ambiguous lookup saves nothing. In `--offline` mode, enter the ID manually.

Alternatively, set both `EREBOR_TELEGRAM_TOKEN` and `EREBOR_TELEGRAM_CHAT_ID` in the server environment before launch. Setting either variable overrides the file. A changed bot or recipient requires a new opt-in.

Quiet hours default to **23:00–08:00 Kyiv time**. The local log continues to record events. Before sending delayed alerts, EREBOR rechecks relevance and drops outdated entries. Turning delivery off cancels the pending queue. A failed or unconfirmed send is not automatically replayed. Check **Alert history** if a message is missing.

## Portfolio

Use **Add to portfolio** in a market card or enter a transaction in **Portfolio**. Record token quantities and the USD price per token, including for euro assets. Portfolio valuations are manual. Use **Transfer** for moves between positions. Enter rewards and fees separately, avoiding any reward already included in a balance adjustment.

Period result equals closing value minus opening value and external deposits, plus withdrawals. A personal APR overrides the market rate. Exchange positions, fixed terms, LP, PT and unavailable rates need a personal APR for forecasts. Conditional rewards require confirmed eligibility and a known end date. Forecasts stop counting them at expiry. Incomplete estimates are flagged.

Open **Analytics** to check costs and shared risks.

- **Compare offers** uses eligible DeFi APRs or manual rates. Enter the amount, days and entry, swap, network and exit costs. Compare the net difference and first break-even day. The calculator flags temporary gains that reverse when a bonus expires.
- **Portfolio concentration** flags exposure by asset, venue and network at a configurable share, initially 40%. **Shared dependencies** highlights selected holdings with common collateral or products. The reference list is partial and dated. Vault allocations can change.
- **Peg monitor** checks CoinGecko prices for 18 assets. These are asset-wide references. Pool prices and redemption terms can differ. This feed never overwrites the ledger.

## Backups and privacy

The local server listens on `127.0.0.1`. Keep the port private and run one server per database. The data directory contains `erebor.sqlite3` and, if configured through the launcher, `telegram.json`.

| System | Default data directory |
|---|---|
| Windows | `%LOCALAPPDATA%\Erebor` |
| macOS and Linux | `$XDG_DATA_HOME/erebor` or `~/.local/share/erebor` |

Set `EREBOR_DATA_DIR` to choose a different directory. Use the same directory for Telegram setup and normal operation. The database, exported JSON and credentials file are unencrypted. Keep them out of public repositories.

Use **Settings → Export** before an upgrade or restore. To upgrade from an earlier version, stop the previous server and extract the new build into a separate folder. Leave the data directory unchanged. The new version can open your existing database and restore 0.1.0 exports. The JSON includes positions, transactions, notes, custom markets, favorites, alert rules, rate history and rating changes. It excludes bot credentials and the alert log. **Restore** replaces your portfolio and preferences, merges historical observations and rating changes, resets alert baselines and turns off Telegram delivery. Check the restored rules before enabling it again.

EREBOR records one observation per market per hour. During refreshes, it prunes observations older than 100 days and limits the alert log to 5,000 events from the past 90 days. Charts show up to 30 days.

Refreshes query public market and price providers. Opening a card can request a public pool’s chart. An optional `DEFILLAMA_API_KEY` enables DefiLlama Pro requests. Telegram messages disclose watched market names, event times and public figures to Telegram and the selected chat. EREBOR excludes portfolio balances, transactions, custom cards and personal notes from those messages.

## Tests

Run the following from the repository root. Use Python 3.10 or later for backend checks and Node.js 22 or later with npm for JavaScript tests. On Windows, use `py -3` in place of `python3`.

```sh
python3 -B -m unittest discover -s tests
npm test
python3 -B scripts/audit_defi.py
python3 -B scripts/audit_exchanges.py --offline
```

These checks use local data and fixtures. To query public providers separately, run `python3 -B scripts/audit_defi.py --live --cards` and `python3 -B scripts/audit_exchanges.py`. Both audits run independently of the portfolio database.

### Optional browser and Windows checks

The browser test uses Python Playwright, a disposable database and synthetic market responses. It checks both languages, narrow and wide layouts, alert rules, backup restoration, manual refresh and the comparison calculator. It never sends Telegram messages.

```sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 -B scripts/check_browser.py
```

If you already have Chromium, set `EREBOR_CHROMIUM` to its executable path and skip the browser installation step. Python Playwright is still required.

On Windows x64, `py -3 -B scripts/check_windows.py` downloads and verifies the pinned Python archive, then tests the launcher offline with a temporary profile.

See [release acceptance checks](docs/acceptance.md) for scenarios and limitations.

## Project layout

| Files | Purpose |
|---|---|
| `app.py`, `storage.py` | Local HTTP server, scheduler, SQLite, revision checks and backups |
| `defi.py`, `defi_sources.py`, `campaigns.py`, `catalog.json` | Market identity, rates, reward terms and liquidity estimates |
| `exchanges.py`, `exchanges.json`, `pegs.py` | Public exchange offers and reference prices |
| `watch.py`, `watch_store.py`, `telegram_delivery.py` | Alert rules, event log, rating history and optional delivery |
| `web/app.js`, `web/core.js`, `web/i18n*.js`, `web/ledger.js` | Bilingual interface, filters, charts and portfolio |
| `web/extras.js`, `web/compare.js`, `web/risks.js`, `web/watch-ui.js` | Comparisons, shared risk, peg monitoring and alerts |
| `tests/`, `scripts/` | Automated tests, browser checks and coverage audits |

The Windows x64 portable build uses [CPython 3.14.11 Embeddable](https://www.python.org/downloads/release/python-31411/) from the Python Software Foundation. The original archive’s SHA-256 is `52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964`. The only runtime change is a `..` line in `python314._pth` to import the application modules. Python’s license is included in `runtime/LICENSE.txt` in the portable build. The interpreter is distributed separately from the source tree.
