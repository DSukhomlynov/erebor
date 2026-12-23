"""Offline contract tests for the aggregate feeds and Morpho."""

import io
import json
import os
import time
import unittest
from unittest.mock import patch
from uuid import UUID

import defi


def example(market, **fields):
    # Only fields from the upstream APIs used for these checks.
    row = {
        "pool": market["poolId"],
        "chain": market["chain"],
        "project": market["project"],
        "poolMeta": market.get("feedMeta"),
        "symbol": market["feedSymbol"],
        "underlyingTokens": [market["assetAddress"]],
        "apy": 4.0,
        "apyBase": 4.0,
        "apyReward": None,
        "tvlUsd": 70.5,
        "apyMean30d": 3.9,
        "apyPct1D": -0.5,
    }
    row.update(fields)
    return row


def market(project, asset="USDC", chain="Ethereum", status="watch"):
    return next(
        m
        for m in defi.catalog()
        if (m["project"], m["asset"], m["chain"], m["status"]) == (project, asset, chain, status)
    )


class CatalogTests(unittest.TestCase):
    def test_public_catalogue(self):
        markets = defi.catalog()
        self.assertEqual(76, len(markets))
        self.assertEqual(76, len({m["id"] for m in markets}))
        self.assertEqual(76, len({UUID(m["poolId"]) for m in markets}))
        self.assertEqual(12, len({m["chain"] for m in markets}))
        self.assertEqual(16, len({m["asset"] for m in markets}))
        self.assertEqual(2, sum(m["status"] == "paused" for m in markets))
        self.assertEqual(3, sum(m["status"] == "check" for m in markets))
        for m in markets:
            with self.subTest(market=m["id"]):
                self.assertTrue(m["url"].startswith("https://"))
                self.assertTrue(m["assetAddress"])
                if "vaultAddress" in m:
                    self.assertIn(m["vaultAddress"], m["url"])
                else:
                    self.assertTrue(m["url"].endswith(m["poolId"]))
                self.assertTrue(m["quote"]["snapshot"])
                q = m["quote"]
                self.assertEqual(q["at"][:10], "2026-12-23")
                self.assertLessEqual(defi.direct.timestamp(q["at"]), time.time())
                self.assertIn(q["days"], (0, 1, 7))
                self.assertIn(q["unit"], ("APR", "APY"))
                self.assertAlmostEqual(q["rate"], q["base"] + (q["bonus"] or 0), delta=0.0001)
                self.assertEqual(q.get("conditional", False), bool(q["bonus"]))
                if q.get("available") is not None:
                    self.assertLessEqual(0, q["available"])
                    self.assertLessEqual(q["available"], q["volume"])
                if q.get("bonusEnd"):
                    self.assertTrue(q["campaignId"] and q["bonus"])
                    self.assertLess(q["at"], q["bonusEnd"])
                    if q.get("bonusStart"):
                        self.assertLessEqual(q["bonusStart"], q["at"])
                self.assertEqual(
                    m["score"], sum(int(a) * b for a, b in zip(m["factors"], (3, 3, 2, 2))) / 10
                )
                self.assertFalse(any(k in m for k in ("ref", "ref_risk", "officialRef")))


class LlamaTests(unittest.TestCase):
    def setUp(self):
        self.m = market("aave-v3")

    def quote(self, **kwargs):
        return defi._defillama_quote(self.m, example(self.m, **kwargs))

    def test_provider_unit_totals_and_conditional_incentives(self):
        quote = self.quote(
            apy=4.46319,
            apyBase=4.07976,
            apyReward=0.38344,
            rewardTokens=[self.m["assetAddress"]],
            totalSupplyUsd=119.5,
        )
        self.assertEqual("APR", quote["unit"])
        self.assertEqual(4.46319, quote["rate"])
        self.assertEqual(0.38344, quote["bonus"])
        self.assertTrue(quote["conditional"])
        self.assertEqual("USDC", quote["reward"])
        self.assertEqual(119.5, quote["volume"])
        self.assertEqual(70.5, quote["available"])
        self.assertEqual((-0.5, 3.9), (quote["delta24"], quote["avg30"]))
        self.assertFalse(quote["snapshot"])

    def test_check_identity_and_reject_ambiguous_totals(self):
        for invalid in [
            dict(pool="same-symbol-other-vault"),
            dict(project="aave-v4"),
            dict(underlyingTokens=["not-the-expected-token"]),
            dict(chain="Base"),
            dict(apy=None),
            dict(apy=float("nan")),
            dict(apy=True),
            dict(apy=10**400),
            dict(apyReward=-0.2),
            dict(apyReward=0.5),
            dict(apyBase="N/A"),
            dict(apyBase=2),
            dict(timestamp=time.time() - 14400),
            dict(timestamp="2020-03-03T07:00:00Z"),
            dict(timestamp="invalid"),
        ]:
            with self.subTest(patch=invalid):
                self.assertIsNone(self.quote(**invalid))

    def test_zero_and_absent_are_distinct(self):
        self.assertEqual(0, self.quote(tvlUsd=0)["available"])
        self.assertIsNone(self.quote(tvlUsd=None)["available"])
        self.assertIsNone(self.quote(tvlUsd=20)["volume"])
        self.assertEqual(0, self.quote(apy=0, apyBase=0)["rate"])
        self.assertEqual(0, self.quote(apy=4, apyBase=None, apyReward=4)["base"])
        self.assertTrue(self.quote(frozen=True)["frozen"])

    def test_vault_tvl_not_withdrawable_and_unknown_bonus_token(self):
        m = market("spark-savings")
        q = defi._defillama_quote(m, example(m, apyBase=3, apyReward=1, rewardTokens=["unknown"]))
        self.assertEqual("APY", q["unit"])
        self.assertEqual(70.5, q["volume"])
        self.assertIsNone(q["available"])
        self.assertEqual("", q["reward"])

    def test_paused_does_not_reopen_on_fresh_rate(self):
        m = market("euler-v2", status="paused")
        self.assertTrue(defi._defillama_quote(m, example(m, frozen=False))["frozen"])

    def test_duplicate_id_rejected(self):
        item = example(self.m)
        with patch.object(defi, "_fetch", return_value=[item, item]):
            d = defi._feed("pools", {item["pool"]}, time.monotonic() + 10, "")
            self.assertIsNone(d[item["pool"]])

    def test_response_size_limit(self):
        data = io.BytesIO(json.dumps({"data": ["large"]}).encode())
        data.headers = {}
        with patch.object(defi, "build_opener") as opener:
            opener.return_value.open.return_value = data
            with self.assertRaises(ValueError):
                defi._fetch("https://example.com", max_bytes=7, deadline=time.monotonic() + 5)


class MorphoTests(unittest.TestCase):
    def setUp(self):
        self.m = market("morpho-blue", "RLUSD")
        self.state = {
            "chain_id": 1,
            "address": self.m["vaultAddress"],
            "total_assets": str(10**21),
            "withdrawable_assets": str(2 * 10**20),
        }
        self.price = {
            "chain_id": 1,
            "address": self.m["assetAddress"],
            "price": 0.97,
            "timestamp": str(int(time.time())),
        }

    def test_decimals_and_depeg(self):
        with patch.object(defi, "_fetch", side_effect=[self.state, self.price]):
            self.assertEqual((970, 194), defi._morpho_balances(self.m, 1))

    def test_stale_or_missing_price_and_chain_mismatch(self):
        for change in [dict(timestamp=time.time() - 14400), dict(price=None)]:
            with patch.object(defi, "_fetch", side_effect=[self.state, self.price | change]):
                self.assertIsNone(defi._morpho_balances(self.m, 1))
        with patch.object(defi, "_fetch", return_value=self.state | dict(chain_id=988)):
            with self.assertRaises(ValueError):
                defi._morpho_balances(self.m, 1)

    def test_independent_fallback(self):
        def fixture(url, **kwargs):
            if url.startswith("https://api.morpho.org/v1/") and "apy-averages" in url:
                return dict(
                    vault_address=self.m["vaultAddress"],
                    chain_id=1,
                    lookback="seven_days",
                    apy=0.0412,
                )
            raise TimeoutError("hidden detail")

        with (
            patch.object(defi, "_fetch", side_effect=fixture),
            patch.object(defi, "_morpho_allowed", return_value=True),
            patch.object(defi, "catalog", return_value=[self.m]),
        ):
            quotes, warnings = defi.refresh()
        native = quotes[self.m["id"]]
        self.assertEqual(4.12, native["rate"])
        self.assertEqual(7, native["days"])
        self.assertIsNone(native["bonus"])
        self.assertIsNone(native["available"])
        self.assertNotIn("hidden detail", str(warnings))


class RefreshTests(unittest.TestCase):
    def test_partial_failure_preserves_good_rows(self):
        m1, m2 = market("aave-v3"), market("compound-v3")

        def fixture(url, **kwargs):
            if url.endswith("poolsBorrow"):
                raise TimeoutError()
            return [example(m1)]

        with (
            patch.object(defi, "catalog", return_value=[m1, m2]),
            patch.object(defi, "_fetch", side_effect=fixture),
            patch.object(defi, "_morpho_allowed", return_value=False),
        ):
            quotes, warnings = defi.refresh()
        self.assertEqual({m1["id"]}, set(quotes))
        self.assertTrue(warnings)

    def test_pro_key_stays_on_pro_endpoint_and_out_of_diagnostics(self):
        def fixture(url, **kwargs):
            if url.startswith("https://pro-api.llama.fi/yields/v1/"):
                self.assertEqual("sentinel-value", kwargs.get("key"))
            else:
                self.assertIsNone(kwargs.get("key"))
                self.assertNotIn("sentinel-value", str(kwargs))
            self.assertNotIn("sentinel-value", url)
            raise OSError("sentinel-value")

        with (
            patch.dict(os.environ, {"DEFILLAMA_API_KEY": "sentinel-value"}),
            patch.object(defi, "_fetch", side_effect=fixture),
            patch.object(defi, "_morpho_allowed", return_value=False),
        ):
            quotes, warnings = defi.refresh()
        self.assertEqual({}, quotes)
        self.assertTrue(warnings)
        self.assertNotIn("sentinel-value", str(warnings))


if __name__ == "__main__":
    unittest.main()
