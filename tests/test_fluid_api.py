"""Public Fluid v2 and Jupiter responses. Synthetic data, no network or wallet."""

import time
import unittest
from unittest.mock import Mock

import defi
import defi_sources as src
from scripts import audit_fluid


def market(chain, asset):
    return next(
        m
        for m in defi.catalog()
        if m["project"] in {"fluid-lending", "jupiter-lend"}
        and (m["chain"], m["asset"]) == (chain, asset)
    )


def token_row(m):
    return dict(
        address=m["receiptAddress"],
        assetAddress=m["assetAddress"],
        asset=dict(
            chainId=src._CHAIN[m["chain"]],
            address=m["assetAddress"],
            decimals=m["decimals"],
            symbol=m["asset"],
            price="1",
            updatedAt=src.iso(),
        ),
        supplyRate="134",
        rewardsRate="800",
        totalRate="934",
        totalAssets="1000000000",
        liquiditySupplyData={"withdrawable": "300000000"},
    )


class FluidV2Tests(unittest.TestCase):
    def setUp(self):
        self.m = market("Ethereum", "USDC")
        self.end = int(time.time()) + 3600
        self.grant = dict(
            rewardType="merkle",
            rate="132",
            endTime=self.end * 1000,
            metadata={"merkle": {"programId": "inst-rewards-dec-2024"}},
            token=dict(chainId="1", address="0x6f40d4A6237C257fff2dB00FA0510DeEECd303eb"),
        )

    def batch(self, rewards):
        row = token_row(self.m) | {"rewards": rewards}
        fetch = Mock(return_value=[row])
        result = src.batch(1, [self.m], fetch, 99)
        fetch.assert_called_once_with(
            "https://api.fluid.instadapp.io/v2/lending/1/tokens", deadline=99
        )
        return result[self.m["id"]]

    def test_native_rewards_and_distinct_merkle_programs_count_once(self):
        grant = self.grant | dict(
            metadata={"merkle": {"programId": "other-program"}}, rate=33, endTime=self.end + 60
        )
        quote = self.batch([self.grant, self.grant, grant])
        self.assertEqual(
            (9.34, 8, 1.65, 10.99),
            tuple(quote[k] for k in ["base", "intrinsicReward", "bonus", "rate"]),
        )
        self.assertEqual(quote["reward"], "FLUID")
        self.assertTrue(quote["conditional"])
        self.assertEqual(quote["bonusEnd"], src.iso(self.end))
        self.assertEqual(len(quote["campaignId"].split(",")), 2)

    def test_external_rewards_do_not_interfere_with_intrinsic_rate(self):
        inactive = [
            self.grant | {"type": "borrow"},
            self.grant | {"endTime": self.end - 7200},
            self.grant | {"startTime": self.end - 600},
        ]
        quote = self.batch(inactive)
        self.assertEqual((quote["rate"], quote["bonus"]), (9.34, 0))
        self.assertNotIn("bonusUnverified", quote)

    def test_ambiguous_or_restricted_rewards_retain_only_the_independent_native_rate(self):
        for rewards in (
            [self.grant, self.grant | {"rate": 39}],
            [self.grant | {"metadata": dict(restricted=True)}],
            [self.grant | {"metadata": {}}],
            [self.grant | {"token": self.grant["token"] | {"chainId": 8453}}],
            [self.grant | {"token": dict(chainId=1, address="0x" + "a" * 40, symbol="FLUID")}],
            [self.grant, {"rate": None}],
            None,
        ):
            with self.subTest(rewards=rewards):
                quote = self.batch(rewards)
                self.assertEqual(quote["rate"], 9.34)
                self.assertTrue(quote["bonusUnverified"])
                self.assertFalse(quote["conditional"])
                self.assertIsNone(quote["bonus"])
                self.assertNotIn("campaignId", quote)

    def test_same_token_merkl_metadata_is_separate_from_native_rewards(self):
        grant = dict(
            type="supply",
            rate="140",
            endTime=self.end,
            token=dict(chainId=1, address=self.m["assetAddress"]),
            metadata=dict(source="merkl", restricted=False),
        )
        quote = self.batch([grant, grant])
        self.assertEqual(("USDC", 1.4, 10.74), (quote["reward"], quote["bonus"], quote["rate"]))
        restricted = grant | {"metadata": dict(source="merkl", restricted=True)}
        self.assertTrue(self.batch([restricted])["bonusUnverified"])

    def test_solana_reward_uses_exact_mint(self):
        m = market("Solana", "USDGO")
        mint = "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"
        for value in (mint, mint.swapcase()):
            payout = dict(chainId="solana", address=value)
            reward = dict(type="supply", token=payout, rate="25", endTime=self.end)
            fetch = Mock(return_value=[token_row(m) | {"rewards": [reward]}])
            quote = src.batch("solana", [m], fetch, 99)[m["id"]]
            if value == mint:
                self.assertEqual((quote["reward"], quote["rate"]), ("JUP", 9.59))
            else:
                self.assertTrue(quote["bonusUnverified"])

    def test_new_receipt_for_same_asset_cannot_supplant_catalogue(self):
        tracked = token_row(self.m)
        new = tracked | dict(address="0x" + "a" * 40, supplyRate=500, totalRate=1300)
        audit = audit_fluid.inspect("Ethereum", [self.m], [tracked, new])
        self.assertEqual(audit["issues"], [])
        self.assertEqual(audit["tracked"][self.m["id"]]["rate"], 9.34)
        (candidate,) = audit["candidates"]
        self.assertEqual(candidate["quote"]["rate"], 13)
        self.assertNotIn("score", candidate)
        self.assertEqual(candidate["receiptAddress"], new["address"])

    def test_live_discovery_reuses_one_response_and_keeps_unknown_receipts_separate(self):
        tracked = token_row(self.m)
        other = tracked | dict(address="0x" + "b" * 40, supplyRate=500, totalRate=1300)
        fetch = Mock(return_value=[tracked, other])
        found = []
        batch = src.batch(1, [self.m], fetch, 0, candidates=found)
        self.assertEqual(1, fetch.call_count)
        self.assertEqual(1, len(found))
        self.assertEqual(13, found[0]["rate"])
        self.assertEqual(other["address"], found[0]["receiptAddress"])
        self.assertEqual({self.m["id"]}, set(batch))
        self.assertNotIn("score", found[0])
        self.assertNotIn("url", found[0])

    def test_bad_or_missing_receipts_are_reported(self):
        for rows in ([token_row(self.m)] * 2, [None], []):
            audit = audit_fluid.inspect("Ethereum", [self.m], rows)
            self.assertTrue(audit["issues"])
            self.assertFalse(audit["tracked"])
            self.assertFalse(audit["candidates"])

    def test_only_configured_chain_keys_can_trigger_fetch(self):
        fetch = Mock()
        for key in (True, "1", 42, "sui"):
            with self.assertRaises(ValueError):
                src._fluid_tokens(key, fetch, 99)
        fetch.assert_not_called()
