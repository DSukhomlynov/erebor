"""End-to-end smoke test with a disposable profile, synthetic rates and local HTTP.

Test-only dependencies:
    python -m pip install playwright
    python -m playwright install chromium
    python -B scripts/check_browser.py

Set EREBOR_CHROMIUM to an existing Chromium executable to skip the browser install.
The test starts neither the hourly scheduler nor a Telegram client.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app

WIDTHS = (320, 360, 390, 430, 620, 720, 768, 900, 980, 1040, 1280, 1440)
NOTE = "Проверка & review <USDC>"


class Feed:
    """Control the public inputs without replacing the HTTP or SQLite code."""

    def __init__(self, market_id):
        self.market_id = market_id
        self.rate = 6
        self.spot = 1
        self.release = threading.Event()
        self.additional = {}

    def quotes(self, age=0):
        return {
            self.market_id: {
                "unit": "APR",
                "rate": self.rate,
                "base": self.rate,
                "bonus": 0,
                "source": "Fixture",
                "at": app.iso(time.time() - age),
                "volume": 2_000_000,
                "available": 900_000,
            }
        }

    def prices(self):
        now = int(time.time())
        raw = {
            identifier: {
                "usd": self.spot if asset == "USDC" else 1,
                "eur": 1,
                "last_updated_at": now,
            }
            for asset, identifier in app.pegs.IDS.items()
        }
        return app.pegs.parse(raw, now)

    def refresh(self, *args, **kwargs):
        if not self.release.wait(15):
            raise TimeoutError("The UI never received the refresh acknowledgement")
        if "inventory" in kwargs:
            kwargs["inventory"]["candidates"] = [
                dict(
                    protocol="Fluid",
                    asset="GHO",
                    chain="Base",
                    rate=2.14,
                    unit="APR",
                    conditional=False,
                    receiptAddress="0x" + "b" * 40,
                    at=app.iso(),
                )
            ]
        return {**self.quotes(), **self.additional}, []


@contextmanager
def local_app(folder):
    catalog = app.defi.catalog() + app.exchanges.catalog()
    for market in catalog:
        market["localHistoryOnly"] = True
    market = next(
        m
        for m in catalog
        if m["asset"] == "USDC" and m["protocol"] == "Aave V3" and m["chain"] == "Ethereum"
    )
    feed = Feed(market["id"])
    db = app.Database(folder / "test.sqlite3", catalog)
    db.record(feed.quotes(age=3600), [], feed.prices())
    db.record(feed.quotes(), [], feed.prices())
    monitor = app.Monitor(db)
    # Keep refresh and settings enabled, but never read credentials or call providers.
    with (
        patch.object(app.tg, "credentials", return_value=None),
        patch.object(app.tg, "send", side_effect=AssertionError("No Telegram in tests")) as send,
        patch.object(app.defi, "refresh", feed.refresh),
        patch.object(app.exchanges, "refresh", return_value=({}, [])),
        patch.object(app.pegs, "refresh", feed.prices),
        patch.object(app, "time", wraps=time) as clock,
        app.server_for(monitor, 0) as server,
    ):
        clock.time.return_value = time.time()
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield "http://" + server.host + "/", feed, db, clock
            send.assert_not_called()
        finally:
            feed.release.set()
            server.shutdown()
            thread.join()


def check_widths(page, screen):
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        overflow = page.evaluate("""() => {
            const nodes = [document.documentElement, ...document.querySelectorAll('dialog[open]')];
            return nodes.filter(x => x.scrollWidth > x.clientWidth)
              .map(x => [x.tagName, x.scrollWidth, x.clientWidth]);
        }""")
        if overflow:
            raise AssertionError(f"{screen} @ {width}px overflows: {overflow}")


def market_and_portfolio(page, feed, db):
    locate = page.locator
    row = locate(f'[data-row="{feed.market_id}"]')
    expect(locate("html")).to_have_attribute("lang", "ru")
    expect(locate("h1")).to_have_text("Обзор ставок")
    expect(row.locator(".rate")).to_contain_text("6,00%")
    check_widths(page, "RU markets")
    locate('[data-tab="cex"]').click()
    expect(locate(".is-cex .row .limits").first).to_be_visible()
    check_widths(page, "RU exchanges")
    locate('[data-tab="defi"]').click()
    # Link matching is local. A match outside the current safety filter should
    # remain discoverable without appearing among unrestricted offers.
    reserve = "https://pro.aave.com/explore/reserve/avalanche/core/main/"
    for url, ident in (
        ("https://app.merkl.xyz/opportunities/5701731715065456649", "morpho-v2-beeff033"),
        ("https://fluid.io/sui/lending", "fluid-35410fb0"),
        ("https://fluid.io/sui/lending/usdc?mode=deposit", "fluid-35410fb0"),
        (reserve + "USDT?tab=earn", "aave-v4-e57ec8fc"),
        (reserve + "USDC?tab=earn", "aave-v4-22323e90"),
    ):
        locate("#query").fill(url)
        expect(locate(f'#results [data-open="{ident}"]')).to_be_visible()
        expect(locate("#results [data-open]")).to_have_count(1)
    locate("#query").fill("")
    row.locator(".star").click()
    expect(locate('[data-tab="stars"] small')).to_have_text("1")
    locate('[data-tab="stars"]').click()
    expect(locate(".row")).to_have_count(1)
    row.locator("[data-open]").click()
    expect(locate("#chart svg")).to_be_visible()
    locate("#notes [name=note]").fill(NOTE)
    locate("#notes [name=score]").fill("8.6")
    locate("#notes [name=watch]").select_option("yes")
    check_widths(page, "RU details")
    locate("#notes .primary").click()
    expect(locate("#sheet")).to_be_hidden()

    locate("#language").click()
    expect(locate("html")).to_have_attribute("lang", "en")
    expect(locate("h1")).to_have_text("Rate overview")
    expect(locate('[data-tab="stars"]')).to_have_attribute("aria-pressed", "true")
    expect(row.locator(".rate")).to_contain_text("6.00%")
    check_widths(page, "EN favorites")
    row.locator("[data-open]").click()
    expect(locate("#notes [name=note]")).to_have_value(NOTE)
    expect(locate("#notes [name=score]")).to_have_value("8.6")
    expect(locate("#notes [name=watch]")).to_have_value("yes")
    locate("#rating-audit summary").click()
    expect(locate("#rating-audit")).to_contain_text("8.6")
    check_widths(page, "EN rating history")
    locate('[data-go="position"]').click()
    dialog = locate(".ld-dialog")
    expect(dialog.locator("[name=pos]")).to_have_value(feed.market_id)
    dialog.locator("[name=qty]").fill("1234")
    dialog.locator("[name=price]").fill("1")
    check_widths(page, "EN deposit")
    dialog.locator("[type=submit]").click()
    expect(dialog).to_be_hidden()
    expect(locate(".ld-balance")).to_contain_text("$1,234.00")
    page.reload()
    expect(locate(".ld-balance")).to_contain_text("$1,234.00")
    check_widths(page, "EN portfolio")
    assert db.preferences()[1]["entries"][0]["qty"] == 1234
    print("PASS  RU/EN, exchanges, market URLs, favorites, notes, rating history, portfolio")


def settings_and_backup(page, db, folder):
    locate = page.locator
    locate("#settings").click()
    expect(locate("#bot-switch")).to_be_disabled()
    locate("#watch-form [name=apr]").fill("7.2")
    expect(locate("#watch-form [name=apyEnabled]")).not_to_be_checked()
    locate("#watch-form [name=apyEnabled]").check()
    locate("#watch-form [name=apy]").fill("8.4")
    locate("#watch-form [name=language]").select_option("en")
    # Saving a different form must preserve the unsaved alert rules.
    locate("#threshold [name=threshold]").fill("37")
    locate("#threshold button").click()
    expect(locate("#threshold[data-dirty]")).to_have_count(0)
    expect(locate("#watch-form [name=apr]")).to_have_value("7.2")
    assert db.preferences()[1]["alerts"]["apr"] != 7.2
    locate("#watch-form .primary").click()
    expect(locate("#watch-form[data-dirty]")).to_have_count(0)
    page.reload()
    expect(locate("#threshold [name=threshold]")).to_have_value("37")
    expect(locate("#watch-form [name=apr]")).to_have_value("7.2")
    expect(locate("#watch-form [name=language]")).to_have_value("en")
    expect(locate("#watch-form [name=apyEnabled]")).to_be_checked()
    expect(locate("#watch-form [name=apy]")).to_have_value("8.4")
    check_widths(page, "EN settings")

    with page.expect_download() as download:
        locate('[data-go="export"]').click()
    path = folder / "backup.json"
    download.value.save_as(path)
    backup = json.loads(path.read_text(encoding="utf-8"))
    assert backup["state"] == db.preferences()[1]
    assert backup["history"] and backup["ratings"]
    assert "notifications" not in backup
    with page.expect_response("**/api/state"):
        locate("#auto").uncheck()
    assert not db.preferences()[1]["auto"]

    page.once(
        "dialog", lambda dialog: dialog.accept() if dialog.type == "confirm" else dialog.dismiss()
    )
    with page.expect_response("**/api/restore") as restored:
        locate("#file").set_input_files(path)
    assert restored.value.ok
    expect(locate("#auto")).to_be_checked()
    assert db.preferences()[1] == backup["state"]
    assert not db.read()["notifications"]["enabled"]
    print("PASS  alert preferences, JSON export and restore, Telegram disabled")


def refresh(page, feed, clock):
    # Advance only the monitor's cooldown clock. Keep quotes on real wall time.
    clock.time.return_value += 60
    feed.release.clear()
    try:
        with page.expect_response("**/api/refresh") as response:
            page.locator("#refresh").click()
        assert response.value.json()["started"]
        expect(page.locator("#refresh")).to_be_disabled()
    finally:
        feed.release.set()
    expect(page.locator("#refresh")).to_be_enabled(timeout=12_000)


def comparison(page, feed, db, clock):
    page.locator('#nav [href="#analytics"]').click()
    calc = page.locator("#calc")
    result = page.locator("#comparison")
    fields = {
        "amount": "36500",
        "days": "25",
        "before": "3.75",
        "entry": "1",
        "swap": "2",
        "cost": "3",
        "exit": "4",
    }
    for name, value in fields.items():
        calc.locator(f"[name={name}]").fill(value)
    target = calc.locator("[name=target]")
    target.select_option(feed.market_id)
    calc.locator(".compare-fees summary").click()
    expect(result).to_contain_text("$46.25")

    feed.rate = 7.5
    refresh(page, feed, clock)
    expect(calc.locator("[name=after]")).to_have_value("7.5")
    expect(target).to_have_value(feed.market_id)
    expect(result).to_contain_text("$83.75")
    expect(calc.locator(".compare-fees[open]")).to_have_count(0)
    for name, value in fields.items():
        expect(calc.locator(f"[name={name}]")).to_have_value(value)
    check_widths(page, "EN analytics")

    feed.spot = 0.95
    refresh(page, feed, clock)
    expect(page.locator("#peg-data")).to_contain_text("0.95000 USD")
    expect(target).to_have_value("")
    expect(calc.locator("[name=after]")).to_have_value("")
    expect(result).to_contain_text("no longer qualifies")
    expect(result).not_to_contain_text("$83.75")
    for name, value in fields.items():
        expect(calc.locator(f"[name={name}]")).to_have_value(value)
    events = db.read()["notifications"]["events"]
    assert any(r["event"]["code"] == "depeg" and r["status"] == "local" for r in events)
    check_widths(page, "EN peg warning")
    print("PASS  manual refresh, preserved calculator inputs, depeg and revoked estimate")


def localized_views(page):
    locate = page.locator
    locate('#nav [href="#markets"]').click()
    locate('[data-tab="defi"]').click()
    check_widths(page, "EN markets")
    locate('[data-tab="cex"]').click()
    check_widths(page, "EN exchanges")
    locate("#language").click()
    expect(locate("html")).to_have_attribute("lang", "ru")
    expect(locate('[data-tab="cex"]')).to_have_attribute("aria-pressed", "true")
    locate('#nav [href="#analytics"]').click()
    expect(locate("#alert-feed")).to_contain_text("Отклонение цены")
    expect(locate("#peg-data")).to_contain_text("0,95000 USD")
    check_widths(page, "RU analytics")
    locate('#nav [href="#wallet"]').click()
    expect(locate(".ld-balance")).to_contain_text("234,00")
    check_widths(page, "RU portfolio")
    locate("#settings").click()
    expect(locate("#watch-form [name=language]")).to_have_value("en")
    expect(locate("#watch-form [name=apyEnabled]")).to_be_checked()
    expect(locate("#watch-form [name=apy]")).to_have_value("8.4")
    check_widths(page, "RU settings")
    print("PASS  language switching, local alert history, independent Telegram language")


def update_status(page, feed, db, clock):
    locate = page.locator
    page.locator('#nav [href="#markets"]').click()
    expect(locate("h1")).to_have_text("Обзор ставок")
    extra_id = "fluid-35410fb0"
    extra = {**feed.quotes()[feed.market_id], "bonusUnverified": True}
    db.record(
        {**feed.quotes(), extra_id: extra},
        ["Bybit · HTTP 403. Проверьте доступ на сайте биржи."],
        feed.prices(),
    )
    feed.additional = {
        extra_id: dict(
            extra,
            bonusUnverified=False,
            rate=8.99,
            base=0.59,
            bonus=8.40,
            publicRate=8.99,
            publicBase=0.59,
            publicBonus=8.4,
            publicUnit="APR",
            publicSource="Fluid",
            reward="SUI",
            conditional=True,
            merklApr=9.0,
            opportunityId="9209895411456244339",
        )
    }
    page.reload()
    total = sum(m["kind"] == "defi" or bool(m.get("liveSource")) for m in db.catalogue)
    counter = locate('.numbers [data-go="updates"]')
    expect(counter.locator("strong")).to_have_text(f"1 / {total}")
    counter.click()
    dialog = locate("#sheet")
    expect(dialog.locator("h2")).to_have_text("Состояние обновления")
    expect(dialog.locator(".update-row")).to_have_count(total)
    expect(dialog.locator('[data-update-group="missing"] .update-row')).to_have_count(total - 2)
    expect(dialog.locator('[data-open="cex-bybit-usdt"]')).to_contain_text("HTTP 403")
    expect(dialog.locator('[data-open="cex-bybit-usdt"]')).to_contain_text("Последняя ставка · —")
    partial = dialog.locator('[data-update-group="partial"] .update-row')
    expect(partial).to_have_count(1)
    expect(partial).to_contain_text("База обновлена")
    expect(partial).to_contain_text("Fluid · USDC · Sui")
    expect(partial).not_to_contain_text("Последняя ставка · —")
    discover = dialog.locator('[data-update-group="discoveries"]')
    expect(discover.locator("summary")).to_contain_text("вне каталога")
    discover.locator("summary").click()
    expect(discover.locator("li")).to_contain_text("Fluid · GHO")
    expect(discover.locator("li")).to_contain_text("2,14% APR")
    check_widths(page, "RU update status")
    page.keyboard.press("Escape")
    for selector in ("#syncInfo", '.foot [data-go="updates"]'):
        locate(selector).click()
        expect(dialog.locator("#updateStatus")).to_be_visible()
        dialog.locator('[data-go="close"]').click()
        expect(locate("h1")).to_have_text("Обзор ставок")

    locate("#language").click()
    expect(locate("html")).to_have_attribute("lang", "en")
    counter.click()
    expect(dialog.locator("h2")).to_have_text("Update status")
    expect(partial).to_contain_text("Base updated, rewards unverified")
    check_widths(page, "EN update status")
    clock.time.return_value += 60
    retry = dialog.locator('[data-go="retry"]')
    feed.release.clear()
    try:
        with page.expect_response("**/api/refresh") as response:
            retry.click()
        assert response.value.request.post_data_json == {"retry": True}
        assert response.value.json()["started"]
        expect(retry).to_be_disabled()
        expect(locate("#updateNotice")).to_contain_text("Refreshing")
    finally:
        feed.release.set()
    expect(partial).to_have_count(0, timeout=12_000)
    expect(dialog.locator('[data-update-group="updated"] .update-row')).to_have_count(2)
    expect(dialog).to_be_visible()
    expect(retry).to_be_enabled()
    page.keyboard.press("Escape")
    expect(counter.locator("strong")).to_have_text(f"2 / {total}")
    locate('[data-tab="defi"]').click()
    url = "https://fluid.io/sui/lending/usdc?mode=deposit"
    locate("#query").fill(url)
    match = locate('#results [data-open="fluid-35410fb0"]')
    expect(match).to_be_visible()
    match.click()
    expect(dialog.locator(".quoteCard .yield")).to_have_text("8.99%*")
    expect(dialog.locator(".quoteCard")).to_contain_text("0.59 + 8.40")
    expect(dialog.locator(".quoteCard .unit")).to_have_text("APR")
    expect(dialog.locator(".compact-actions a.primary")).to_have_attribute("href", url)
    expect(dialog.locator(".rewardSource")).to_have_attribute(
        "href", "https://app.merkl.xyz/opportunities/9209895411456244339"
    )
    payload = db.read()
    personal = next(m["quote"] for m in payload["markets"] if m["id"] == extra_id)
    assert personal["rate"] == 0.59 and personal["possible"] == 8.99
    page.keyboard.press("Escape")
    print("PASS  Fluid Sui public total, components, deposit link and personal base")
    print("PASS  update history, three entry points, partial data, retry and open-dialog polling")


def run(browser, folder):
    errors = []
    with local_app(folder) as (url, feed, db, clock):
        page = browser.new_page(locale="ru-RU", service_workers="block")
        page.set_default_timeout(8_000)

        def route_request(route):
            if route.request.url.startswith(url):
                return route.continue_()
            errors.append("Unexpected external request")
            route.abort()

        def log_error(message):
            if message.type == "error":
                errors.append(message.text)

        def check_status(response):
            if response.status >= 400:
                errors.append(f"{response.status} {response.url}")

        page.context.route("**/*", route_request)
        page.on("response", check_status)
        page.on("console", log_error)
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(url)
            market_and_portfolio(page, feed, db)
            settings_and_backup(page, db, folder)
            comparison(page, feed, db, clock)
            localized_views(page)
            update_status(page, feed, db, clock)
        finally:
            page.close()
        if errors:
            raise AssertionError(errors)
    print(
        f"PASS  {len(WIDTHS)} viewport widths ({min(WIDTHS)}-{max(WIDTHS)} px), no browser errors"
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp, sync_playwright() as playwright:
        chromium = playwright.chromium.launch(executable_path=os.getenv("EREBOR_CHROMIUM") or None)
        try:
            run(chromium, Path(tmp))
        finally:
            chromium.close()
