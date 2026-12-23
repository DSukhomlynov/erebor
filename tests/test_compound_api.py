"""Deterministic Compound III API tests. All season dates are UTC."""

import unittest
from unittest.mock import Mock, patch

import defi
import defi_sources as src


def fixtures(market):
    name = "USD₮0" if market["asset"] == "USDT0" else market["asset"]
    meta = dict(
        chain_id=src._CHAIN[market["chain"]],
        comet={"address": market["receiptAddress"], "rewards": "0x" + "a" * 40},
        status="success",
    )
    return (
        dict(
            **meta,
            deployment_key=market["feedSymbol"].lower(),
            display_name=name,
            is_institutional=False,
            supply_apr="0.025",
            borrow_apr="0.99",
            total_supply_value="100000000",
            total_borrow_value="25000000",
        ),
        dict(
            **meta,
            base_asset={"address": market["assetAddress"], "symbol": name},
            comet_rewards={"address": meta["comet"]["rewards"]},
            reward_asset=dict(
                symbol="COMP",
                price="10",
                decimals=18,
                address="0xc00e94Cb662C3520282E6f5717214004A7f26888",
            ),
            earn_rewards_apr="0.0",
            borrow_rewards_apr="0.9",
        ),
    )


class CompoundTests(unittest.TestCase):
    def setUp(self):
        self.ms = [m for m in defi.catalog() if m["project"] == "compound-v3"]
        self.m = next(m for m in self.ms if (m["chain"], m["asset"]) == ("Ethereum", "USDC"))
        self.summary, self.rewards = fixtures(self.m)
        clock = patch.object(src.time, "time", return_value=src.timestamp("2026-12-24T00:00:00Z"))
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def test_single_batch_all_networks_only_two_ethereum_lending_grants(self):
        summaries, rewards = zip(*(fixtures(m) for m in self.ms))
        # Another chain uses exactly the same Comet address for bridged USDC.
        arb = next(s for s in summaries if s["chain_id"] == 42161 and s["display_name"] == "USDC")
        fetch = Mock(
            side_effect=[
                [None, *summaries, arb | {"chain_id": 8453, "deployment_key": "usdbc"}],
                list(reversed(rewards)),
            ]
        )
        self.assertEqual({"compound-v3": self.ms}, src.groups(self.ms))
        quotes = src.batch("compound-v3", self.ms, fetch, 42)
        self.assertEqual(2, fetch.call_count)
        self.assertEqual(len(self.ms), len(quotes))
        for m in self.ms:
            quote = quotes[m["id"]]
            self.assertEqual(
                ("Compound III", "APR", 2.5), (quote["source"], quote["unit"], quote["base"])
            )
            self.assertEqual((100_000_000, 75_000_000), (quote["volume"], quote["available"]))
            if m["chain"] == "Ethereum":
                expected = {"USDC": 0.20075, "USDT": 0.1095}[m["asset"]]
                self.assertAlmostEqual(quote["bonus"], expected)
                self.assertAlmostEqual(quote["rate"], 2.5 + expected)
                self.assertTrue(quote["conditional"])
                self.assertEqual("COMP", quote["reward"])
                self.assertEqual("2027-03-07T22:36:23Z", quote["bonusEnd"])
            else:
                self.assertFalse(quote["conditional"])
                self.assertEqual(0, quote["bonus"])
                self.assertNotIn("campaignId", quote)

    def test_season_bounds_are_exclusive_at_end(self):
        for stamp, active in (
            ("2026-12-07T22:36:34Z", False),
            ("2026-12-07T22:36:35Z", True),
            ("2027-03-07T22:36:22Z", True),
            ("2027-03-07T22:36:23Z", False),
        ):
            with self.subTest(stamp=stamp):
                self.now.return_value = src.timestamp(stamp)
                q = src._compound_row(self.m, [self.summary], [self.rewards])
                self.assertEqual(active, q["conditional"])
                self.assertEqual(active, "campaignId" in q)
                if not active:
                    self.assertEqual(q["rate"], q["base"])
                    self.assertTrue(q["bonusUnverified"])
                    self.assertIsNone(q["bonus"])

    def test_bad_or_duplicate_summary_fails_only_that_market(self):
        other = next(m for m in self.ms if m["chain"] == "Base")
        good, bonus = fixtures(other)
        for bad in (
            [self.summary, self.summary],
            [self.summary | {"chain_id": True}],
            [self.summary | {"comet": good["comet"]}],
            [self.summary | {"is_institutional": True}],
            [self.summary | {"supply_apr": "NaN"}],
            [self.summary | {"supply_apr": False}],
            [self.summary | {"total_borrow_value": "100000001"}],
            [self.summary | {"display_name": "USDC.e"}],
            [self.summary | {"deployment_key": "usdbc"}],
            [self.summary | {"status": "failed"}],
        ):
            fetch = Mock(side_effect=[bad + [good], [self.rewards, bonus]])
            self.assertEqual(
                {other["id"]}, set(src.batch("compound-v3", [self.m, other], fetch, 42))
            )

    def test_unverified_or_conflicting_incentive_never_added(self):
        r = self.rewards
        coin = r["reward_asset"]
        for reply in (
            TimeoutError(),
            {},
            [],
            [r, r],
            [r | {"base_asset": {"address": "0x" + "0" * 40, "symbol": "USDC"}}],
            [r | {"earn_rewards_apr": "0.001"}],
            [r | {"reward_asset": coin | {"address": self.m["assetAddress"]}}],
            [r | {"reward_asset": coin | {"price": None}}],
            [r | {"reward_asset": coin | {"price": "0"}}],
        ):
            fetch = Mock(side_effect=[[self.summary], reply])
            q = src.batch("compound-v3", [self.m], fetch, 42)[self.m["id"]]
            self.assertTrue(q["bonusUnverified"])
            self.assertIsNone(q["bonus"])
            self.assertEqual(2.5, q["rate"])
            self.assertFalse(q["conditional"])
            self.assertNotIn("bonusEnd", q)

    def test_refresh_uses_primary_only(self):
        self.summary["supply_apr"] = "0.02507"

        def fetch(url, **kwargs):
            if url.startswith(src._COMPOUND):
                return [self.summary] if url.endswith("/summary") else [self.rewards]
            return [self.aggregate()]

        with patch.object(defi, "_fetch", side_effect=fetch):
            quotes, _ = defi.refresh(only={self.m["id"]})
        q = quotes[self.m["id"]]
        self.assertEqual(2.70775, q["publicRate"])
        self.assertEqual(2.70, q["siteApr"])
        self.assertEqual(q["rate"], q["publicRate"])
        self.assertEqual(q["bonus"], q["publicBonus"])

    def aggregate(self):
        return dict(
            pool=self.m["poolId"],
            project="compound-v3",
            chain="Ethereum",
            symbol="USDC",
            underlyingTokens=[self.m["assetAddress"]],
            apy=3,
            apyBase=3,
            apyReward=0,
            totalSupplyUsd=100_000_000,
            tvlUsd=50_000_000,
        )

    def test_timeout_fallback_is_not_an_incentive_check(self):
        def fetch(url, **kwargs):
            if url.startswith(src._COMPOUND):
                raise TimeoutError()
            return [self.aggregate()]

        with patch.object(defi, "_fetch", side_effect=fetch):
            quotes, warnings = defi.refresh(only={self.m["id"]})
        q = quotes[self.m["id"]]
        self.assertTrue(warnings)
        self.assertEqual("DefiLlama", q["source"])
        self.assertTrue(q["bonusUnverified"])
        self.assertNotIn("publicRate", q)
