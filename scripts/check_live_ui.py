"""Read public rates and compare them to the two unfiltered tables in Chromium.

Uses a new temporary, offline profile for the rendering step. No user database,
credentials, wallet or Telegram delivery. Requires the same browser as check_browser.py.
"""

from __future__ import annotations

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import defi
import defi_sources as src
import exchanges
from scripts.check_browser import local_app


def check_page(page, tab, markets, quotes):
    page.locator(f'[data-tab="{tab}"]').click()
    page.locator('.filter[data-go="filters"]').click()
    page.locator('#filters select[name="term"]').select_option("all")
    page.locator('#filters select[name="scope"]').select_option("all")
    page.locator("#filters .primary").click()
    rows = page.locator("#results [data-row]")
    expect(rows).to_have_count(len(markets))
    result = {}
    for m in markets:
        mid = m["id"]
        row = page.locator(f'#results [data-row="{mid}"] .rate')
        assert row.count() == 1, mid
        result[mid] = dict(rendered=row.inner_text())
        q = quotes.get(mid)
        if not q:
            # A failed fetch may leave a labelled archive quote or no rate.
            if row.locator(".yield").count():
                assert "архив" in row.inner_text().lower() or "устар" in row.inner_text().lower(), (
                    mid
                )
            result[mid]["fresh"] = False
            continue
        price = q.get("siteApr", q.get("publicRate", q["rate"]))
        unit = q.get("publicUnit", q["unit"])

        def percent(n):
            value = Decimal(str(n)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return str(value).replace(".", ",") + "%"

        expect(row.locator(".yield")).to_contain_text(percent(price))
        expect(row.locator(".unit")).to_have_text(unit)
        for field in ("siteApy", "vaultNet7d"):
            if q.get(field) is not None:
                expect(row).to_contain_text(percent(q[field]))
        if q.get("publicBonus"):
            expect(row).to_contain_text(" + ")
            if q.get("conditional"):
                expect(row.locator(".yield")).to_contain_text("*")
        result[mid].update(fresh=True, unit=unit, rate=percent(price))
    return result


def render(quotes, warnings):
    with TemporaryDirectory() as tmp, sync_playwright() as playwright, local_app(Path(tmp)) as app:
        url, feed, db, _ = app
        db.record(quotes, warnings, feed.prices())
        browser = playwright.chromium.launch(executable_path=os.getenv("EREBOR_CHROMIUM") or None)
        try:
            page = browser.new_page(locale="ru-RU", service_workers="block")
            page.route(
                "**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort()
            )
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            count = page.locator('.numbers [data-go="updates"] strong')
            expect(count).to_be_visible()
            results = check_page(page, "defi", defi.catalog(), quotes)
            results.update(check_page(page, "cex", exchanges.catalog(), quotes))
            assert not errors, errors
            assert sum(r["fresh"] for r in results.values()) == len(quotes)
            return dict(updated=count.inner_text(), rows=results)
        finally:
            browser.close()


def main():
    start = src.iso()
    inventory = {}
    with ThreadPoolExecutor(max_workers=2) as workers:
        a = workers.submit(defi.refresh, inventory=inventory)
        b = workers.submit(exchanges.refresh, scan=True)
        defi_rates, defi_errors = a.result()
        exchange_rates, exchange_errors = b.result()
    report = render(defi_rates | exchange_rates, defi_errors + exchange_errors)
    report.update(
        start=start,
        end=src.iso(),
        defi=len(defi_rates),
        exchanges=len(exchange_rates),
        merkl=inventory,
        warnings=defi_errors + exchange_errors,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
