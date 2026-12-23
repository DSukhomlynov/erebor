"""Exchange storefront checks. Only local synthetic data and mocked I/O."""

import unittest
from unittest.mock import patch

import exchanges as ex
import watch
from scripts import audit_exchanges as audit


ROWS = {row["id"]: row for row in ex.catalog()}
USDT = ROWS["cex-bybit-usdt"]
PAGE = (
    "Coins Duration APR Action BTC Flexible 1% BTC Flexible 1% Invest Now "
    "USDT Flexible/Fixed 2% ~ 555% USDT Flexible 6.65% Invest Now "
    "USDT Limited Time Only 2 Days 555% Invest Now "
    "USDT VIP Only 7 Days 2.5% Sold Out FAQ"
)
BYBIT = {
    "retCode": 0,
    "result": {
        "list": [
            {
                "category": "FlexibleSaving",
                "coin": "USDT",
                "status": "Available",
                "duration": "Flexible",
                "term": 0,
                "estimateApr": "3.50%",
                "minStakeAmount": "5",
                "maxStakeAmount": "500",
                "bonusEvents": [{"apr": "19%", "coin": "BTC"}],
            }
        ]
    },
}
KRAKEN = (
    "How much can I earn on APXUSD? Kraken+ subscribers: Earn up to 6% APY. "
    "Non-subscribers: Earn up to 3% APY. Earn rewards on any amount of APXUSD. "
    "Availability ... How much can I earn on USDe? Non-subscribers: Earn up to "
    "4.25% APY. There is a 25,000 USDe holdings cap per user. Availability ..."
)


class Storefront(unittest.TestCase):
    def test_only_child_flexible_amount_is_accepted(self):
        quote = ex._bybit_page(PAGE, USDT)
        self.assertEqual(quote["rate"], 6.65)
        self.assertEqual(quote["coverage"], "conditional")
        self.assertIsNone(quote["base"])
        self.assertIsNone(quote["bonus"])
        self.assertIsNone(watch.effective_apr({**USDT, "quote": quote}))
        for bad in (
            PAGE.replace("6.65% Invest Now", "6.65% Sold Out"),
            PAGE.replace("6.65% Invest Now", "6.65% [disabled] Invest Now"),
            PAGE.replace("6.65%", "555.01%"),
            PAGE.replace("6.65%", "1.99%"),
            PAGE.replace("USDT Flexible 6.65%", "USDT VIP Only Flexible 6.65%"),
            PAGE.replace("USDT Flexible 6.65%", "USDC Flexible 6.65%"),
            PAGE.replace("USDT Flexible/Fixed", "VIP USDT Flexible/Fixed"),
            PAGE.replace("FAQ", "USDT Flexible 6.20% Invest Now FAQ"),
            PAGE + PAGE,
        ):
            with self.subTest(bad=bad):
                self.assertIsNone(ex._bybit_page(bad, USDT))

    def test_previous_rewards_never_become_current_bonus(self):
        original = ex._bybit(BYBIT, USDT)
        self.assertEqual(original["coverage"], "base_only")
        quotes = {"id": original}
        ex._reconcile(quotes, {"id": ex._bybit_page(PAGE, USDT)}, True)
        result = quotes["id"]
        self.assertTrue(result["previousBonusReported"])
        self.assertEqual(result["apiBase"], 3.5)
        self.assertEqual(result["rate"], 6.65)
        self.assertTrue(result["conditional"])
        self.assertIsNone(result["bonus"])
        self.assertIsNone(result["base"])
        self.assertNotIn("maxAmount", result)

    def test_conflicting_rates_are_not_added(self):
        quotes = {"id": ex._bybit(BYBIT, USDT)}
        lower = ex._bybit_page(PAGE.replace("6.65%", "3%"), USDT)
        ex._reconcile(quotes, {"id": lower}, True)
        self.assertEqual(quotes["id"]["rate"], 3.5)
        self.assertEqual(quotes["id"]["crossCheck"], "conflict")
        self.assertEqual(quotes["id"]["storefrontRate"], 3)
        self.assertIsNone(quotes["id"]["bonus"])

    def test_cannot_override_rejected_product_or_add_user_urls(self):
        quotes = {}
        detail = {"id": ex._bybit_page(PAGE, USDT)}
        ex._reconcile(quotes, detail, True)
        self.assertEqual(quotes, {})
        ex._reconcile(quotes, detail, False)
        self.assertEqual(quotes["id"]["coverage"], "conditional")
        with patch.object(ex, "build_opener") as request:
            with self.assertRaises(ValueError):
                ex._download("Bybit Easy Earn", [dict(USDT, url="https://example.org")])
            request.assert_not_called()

    def test_binance_detail_requires_simple_earn(self):
        row = ROWS["cex-binance-usdc"]
        detail = (
            "Popular USDC Products Coins Est. APR Duration USDC 3.8%~4.96% Flexible/Locked "
            "Simple Earn 4.96% Max Flexible Subscribe RWUSD RWA 3.8% Flexible Subscribe"
        )
        q = ex._binance_coin(detail, row)
        self.assertEqual(q["rate"], 4.96)
        self.assertEqual(q["source"], "Binance USDC")
        extra_tab = detail.replace("Products Coins", "Products Yield Arena Coins")
        self.assertEqual(ex._binance_coin(extra_tab, row)["rate"], 4.96)
        self.assertIsNone(ex._binance_coin(detail.replace("Simple Earn", "Dual Investment"), row))
        listing = {"id": ex._quote(row, 5, conditional=True)}
        ex._reconcile(listing, {"id": q}, True)
        self.assertEqual(listing["id"]["crossCheck"], "conflict")
        self.assertEqual(listing["id"]["listingRate"], 5)
        self.assertEqual(listing["id"]["rate"], 4.96)

    @patch.object(ex, "_download")
    def test_inventory_discovers_products_without_including_in_verified_feed(self, request):
        def load(source, rows):
            if source == "Kraken":
                return KRAKEN
            if source == "Bybit Easy Earn":
                return PAGE
            if source == "Bybit":
                return BYBIT
            raise OSError("private")

        request.side_effect = load
        report = audit.audit()
        self.assertEqual(len(report["venues"]), 10)
        self.assertEqual(len(report["feeds"]), len(ex._PARSE) + len(ex._DETAILS))
        self.assertEqual(request.call_count, len(report["feeds"]))
        self.assertEqual(report["coverage"], {"conditional": 2})
        self.assertEqual(report["totals"], {"manual": 8, "missing": 18, "fetched": 2})
        self.assertNotIn("private", str(report))
        self.assertEqual(len(report["candidates"]), 1)
        candidate = report["candidates"][0]
        self.assertEqual((candidate["asset"], candidate["status"]), ("APXUSD", "review"))
        self.assertEqual(candidate["rate"], 3.0)
        self.assertNotIn("APXUSD", [c["asset"] for c in report["cards"]])
        self.assertEqual(report["venues"]["MEXC"], {"manual": 2})

    def test_no_archive_in_live_coverage(self):
        report = audit.audit(offline=True)
        self.assertFalse(report["coverage"])
        self.assertFalse(report["feeds"])
        self.assertFalse(report["candidates"])
        self.assertEqual(report["totals"]["archive"], 20)

    @patch.object(ex, "_download")
    def test_retry_only_selected_feeds(self, download):
        download.side_effect = lambda source, rows: BYBIT if source == "Bybit" else PAGE
        self.assertEqual(ex.refresh(scan=True, only=set()), ({}, []))
        self.assertEqual(ex.refresh(scan=True, only={"cex-htx-usdt", "wrong-id"}), ({}, []))
        download.assert_not_called()
        quotes, errors = ex.refresh(scan=True, only={"cex-bybit-usdt"})
        self.assertEqual(errors, [])
        self.assertEqual(set(quotes), {"cex-bybit-usdt"})
        self.assertEqual(
            {call.args[0] for call in download.call_args_list}, {"Bybit", "Bybit Easy Earn"}
        )
        self.assertTrue(all(len(call.args[1]) == 1 for call in download.call_args_list))


if __name__ == "__main__":
    unittest.main()
