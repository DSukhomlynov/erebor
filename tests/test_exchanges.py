"""All external calls use small, synthetic fixtures. No network or credentials."""

import json
import math
import unittest
from datetime import datetime
from io import BytesIO
from unittest.mock import patch
from urllib.error import HTTPError

import exchanges as ex

ROWS = {r["id"].removeprefix("cex-"): r for r in ex.catalog()}


def parse(key, feed):
    row = ROWS[key]
    return ex._PARSE[row["liveSource"]](feed, row)


class PublicRates(unittest.TestCase):
    def test_public_catalogue(self):
        self.assertEqual(len(ROWS), len(ex.catalog()))
        self.assertEqual(len({r["protocol"] for r in ROWS.values()}), 10)
        for row in ROWS.values():
            self.assertTrue(row["url"].startswith("https://"))
            self.assertTrue(row["infoUrl"].startswith("https://"))
            self.assertEqual(row["kind"], "cex")
            self.assertEqual(row["chain"], "Биржа")
            self.assertTrue(row["limit"])
            if "liveSource" in row:
                self.assertIn(row["liveSource"], ex._PARSE)
            q = row["quote"]
            if q is None:
                self.assertEqual(row["status"], "check")
            else:
                self.assertIs(q["snapshot"], True)
                self.assertIsNotNone(datetime.fromisoformat(q["at"].replace("Z", "+00:00")).tzinfo)
                self.assertIn(q["unit"], ["APR", "APY"])
                self.assertTrue(math.isfinite(q["rate"]))

    def test_whitebit_matches_asset_limit_and_visible_text(self):
        parser = ex._Text()
        parser.feed(
            "<script>Assets Rate Deposit range USDT 50% 1 - 10 USDT Choose plan</script>"
            "<table>Assets <span>Rate</span> Deposit range "
            "USDT 2.25% 100 - 1,000,000 USDT Choose plan</table>"
        )
        text = parser.text()
        q = parse("whitebit-usdt", text)
        self.assertEqual(q["rate"], 2.25)
        self.assertEqual(q["limit"], "100 – 1 000 000 USDT")
        self.assertIsNone(parse("whitebit-usdc", text))
        self.assertIsNone(parse("whitebit-usdt", text.replace("USDT Choose", "USDC Choose")))

    def test_bybit_excludes_bonus_and_other_products(self):
        p = dict(
            category="FlexibleSaving",
            estimateApr="4.20%",
            coin="USDT",
            minStakeAmount="5",
            maxStakeAmount="700",
            status="Available",
            term=0,
            bonusEvents=[{"apr": "50%"}],
        )
        feed = {
            "retCode": 0,
            "result": {
                "list": [p, dict(p, category="OnChain"), dict(p, term=30), dict(p, status="Paused")]
            },
        }
        q = parse("bybit-usdt", feed)
        self.assertEqual(q["rate"], 4.2)
        self.assertIsNone(q["bonus"])
        self.assertIn("700 USDT", q["limit"])
        p["estimateApr"] = "0.042"
        self.assertIsNone(parse("bybit-usdt", feed))
        feed["result"]["list"].append(dict(p))
        with self.assertRaises(ValueError):
            parse("bybit-usdt", feed)

    def test_gate_requires_matching_active_regular_product(self):
        p = {
            "id": 1,
            "asset": "USDT",
            "lock_up_period": 3,
            "type": 1,
            "status": 2,
            "sale_status": 1,
            "year_rate": "0.0401",
            "min_lend_amount": "1.5",
            "user_max_lend_amount": "12000",
            "total_lend_amount": "90000000",
        }

        def rate(**change):
            return parse("gate-3-usdt", {"code": 0, "data": {"list": [dict(p, **change)]}})

        self.assertEqual(rate()["rate"], 4.01)
        self.assertEqual(rate()["limit"], "1,5 – 12 000 USDT · 3 дн.")
        for key, value in {
            "asset": "USD1",
            "lock_up_period": 90,
            "min_vip": 2,
            "type": 2,
            "status": 3,
            "sale_status": 2,
            "show_status": 2,
            "user_white_list_turn_on": 1,
            "for_user_crowd": "new",
        }.items():
            with self.subTest(key=key):
                self.assertIsNone(rate(**{key: value}))
        with self.assertRaises(ValueError):
            rate(user_max_lend_amount="0")

    def test_gate_no_mixed_rates(self):
        text = (
            "Recommended USDE Flexible 3.29% Est. APR Subscribe "
            "USDD 30 Days 9% Est. APR Subscribe Market All Products "
            "USDD Flexible 5% Est. APR Subscribe"
        )
        self.assertEqual(parse("gate-usde", text)["rate"], 3.29)
        self.assertIsNone(parse("gate-usdd", text))

    def test_okx_borrow_gross_and_conditional_promo_are_distinct(self):
        info = {"code": "0", "data": [{"ccy": "USDC", "preRate": "0.027", "estRate": "0.11"}]}
        q = parse("okx-usdc", info)
        self.assertTrue(q["indicative"])
        self.assertEqual(q["rate"], 2.7)
        text = (
            "USDT 10.00% Flexible/Fixed 10.00% Bonus 10% bonus for 180 days | "
            "New users only Flexible Subscribe Crypto Individual limit Bonus APR "
            "USDT 500 10.00% USDC 1000 8.50%"
        )
        promo = parse("okx-bonus-usdt", text)
        self.assertEqual(promo["rate"], 10)
        self.assertTrue(promo["conditional"])
        self.assertIn("500 USDT", promo["limit"])
        self.assertIsNone(parse("okx-bonus-usdc", text))
        self.assertIsNone(parse("okx-bonus-usdt", text.replace("500 10.00%", "500 4.00%")))

    def test_kraken_subscription_and_cap(self):
        text = (
            "How much can I earn on USDe? Kraken+ subscribers: Earn up to 7% APY. "
            "Non-subscribers : Earn up to 3.2% APY. "
            "There is a 1,500 USDe holdings cap. Availability ..."
        )
        q = parse("kraken-usde", text)
        self.assertEqual((q["rate"], q["unit"]), (3.2, "APY"))
        self.assertIn("1 500 USDe", q["limit"])
        self.assertIsNone(parse("kraken-usdg", text))

    def test_mixed_duration_vip_and_ranges(self):
        text = (
            "Coin APR Period Action USDC VIP 8.22% Flexible Subscribe now "
            "USDC 2%~6% Flexible 7 Subscribe now "
            "USDGO 3.20%~5.20% Flexible Flexible Subscribe now"
        )
        self.assertIsNone(parse("bitget-usdc", text))
        quote = parse("bitget-usdgo", text)
        self.assertAlmostEqual(quote["rate"], 5.2)
        self.assertTrue(quote["conditional"])
        self.assertIn("3,20–5,20%", quote["limit"])
        mixed = "Coin APR Duration(Days) USDC 3.1% ~ 6% Flexible/Locked"
        self.assertIsNone(parse("binance-usdc", mixed))
        self.assertIsNone(parse("binance-usdc", mixed.replace("/", " / ")))
        self.assertEqual(parse("binance-usdc", mixed.split("/")[0])["rate"], 6)

    def test_bad_rates(self):
        for value in ("inf", "NaN", "-1", "", "1E65", "1,12", True, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ex._quote(ROWS["bybit-usdt"], value)

    @patch.object(ex, "build_opener")
    def test_response_checks_and_public_request(self, opener):
        raw = json.dumps({"code": "0", "data": []}).encode()
        response = BytesIO(raw)
        response.status = 200
        opener.return_value.open.return_value = response
        parsed = ex._download("OKX", [ROWS["okx-usdt"]])
        self.assertEqual(parsed["code"], "0")
        req = opener.return_value.open.call_args.args[0]
        self.assertEqual(req.get_method(), "GET")
        self.assertNotIn("Authorization", req.headers)
        for raw, code in [(b"{}", 202), (b"", 200), (b" " * (ex._LIMIT + 1), 200)]:
            response = BytesIO(raw)
            response.status = code
            opener.return_value.open.return_value = response
            with self.assertRaises(ValueError):
                ex._download("OKX", [ROWS["okx-usdt"]])

    @patch.object(ex, "_download")
    def test_one_failure_does_not_clobber_success(self, download):
        def fixture(source, rows):
            if source == "WhiteBIT":
                return "Assets Rate Deposit range USDC 1.9% 30 - 100 USDC Choose plan"
            if source == "Bybit":
                raise HTTPError("example", 403, "PRIVATE", {}, None)
            if source == "OKX":
                return {"code": "0", "data": [{"ccy": "USDT", "preRate": "nan"}]}
            raise TimeoutError("PRIVATE")

        download.side_effect = fixture
        quotes, errors = ex.refresh()
        self.assertEqual(set(quotes), {"cex-whitebit-usdc"})
        self.assertFalse(quotes["cex-whitebit-usdc"]["snapshot"])
        self.assertNotIn("PRIVATE", str(errors))
        self.assertIn("403", str(errors))
        self.assertEqual(download.call_count, len(ex._PARSE))


if __name__ == "__main__":
    unittest.main()
