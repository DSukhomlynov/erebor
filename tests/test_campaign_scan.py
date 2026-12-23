"""Verify discovery, the visible headline, and expiry independently of provider uptime."""

import time
import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

import campaigns
import defi
import defi_sources as src
import storage
from urllib.error import HTTPError
from scripts import audit_defi
from test_campaign_grants import market, sui


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.m, self.row = sui()
        self.m.pop("incentiveId", None)
        self.row.update(nativeApr=0.599632, apr=8.40036797, totalApr=8.99999997)
        self.row["nativeAprRecord"]["breakdowns"][0]["value"] = 0.599632
        self.row["aprRecord"]["cumulated"] = 8.40036797
        self.q = src._quote(
            "Fluid · Sui",
            "APR",
            0.59885881,
            volume=50000,
            available=0,
            frozen=True,
            withdrawPaused=True,
        )

    def test_new_grant_on_second_page_successor_and_expiry(self):
        future = deepcopy(self.row["campaigns"][0])
        future.update(
            id="567", startTimestamp=int(time.time()) + 901, endTimestamp=int(time.time()) + 9999
        )
        self.row["campaigns"].append(future)
        self.row["latestCampaignStart"] = future["startTimestamp"]
        page0 = [dict(id=str(i), status="LIVE", action="LEND", chainId=1) for i in range(100)]
        fetch = Mock(side_effect=[page0, [self.row]])
        found, failed, inventory = campaigns.resolve([self.m], fetch, 0)
        self.assertTrue(inventory["complete"])
        self.assertEqual(101, inventory["opportunities"])
        self.assertFalse(failed)
        self.assertIn("page=0", fetch.call_args_list[0].args[0])
        self.assertIn("page=1", fetch.call_args_list[1].args[0])
        data = found[self.m["id"]]
        campaigns.apply(self.m, self.q, data)
        q = self.q
        self.assertEqual((8.99, 0.59, 8.4, "SUI"), (q["rate"], q["base"], q["bonus"], q["reward"]))
        self.assertEqual(q["publicRate"], q["rate"])
        self.assertTrue(q["frozen"] and q["withdrawPaused"])
        self.assertEqual(0, q["available"])
        self.assertEqual("111", q["campaignId"])
        self.assertAlmostEqual(9, q["merklApr"])
        self.assertEqual(0.59885881, q["reserveApr"])
        self.assertTrue(audit_defi.check_quote(q, True))
        self.assertFalse(audit_defi.check_quote(q | {"publicRate": 9.25}, True))
        with self.assertRaises(ValueError):
            campaigns.apply(self.m, q, data)
        visitor = storage.decorate(self.m, q, {}, True)["quote"]
        self.assertEqual((0.59, 8.99), (visitor["rate"], visitor["possible"]))
        with patch("time.time", return_value=src.timestamp(q["bonusEnd"])):
            old = storage.decorate(self.m, q, {}, True)["quote"]
            self.assertEqual((0.59, 0, True), (old["rate"], old["bonus"], old["expired"]))
            self.assertNotIn("publicRate", old)
            self.assertNotIn("merklApr", old)

    def test_duplicate_pages_partial_empty_and_broken_listing(self):
        for batch in [[], {}, [None], [self.row, self.row]]:
            with self.subTest(kind=type(batch)):
                matched, _, complete = campaigns.scan([self.m], Mock(return_value=batch), 0)
                self.assertFalse(complete)
                self.assertFalse(matched)
        second = deepcopy(self.row)
        second["id"] = "11111"
        found, failed, _ = campaigns.resolve([self.m], Mock(return_value=[self.row, second]), 0)
        self.assertFalse(found)
        self.assertEqual({self.m["id"]}, failed)

    def test_down_discovery_flags_rate_including_zero_pages(self):
        mid = self.m["id"]
        inventory = {}
        with (
            patch.object(defi, "catalog", return_value=[self.m]),
            patch.object(defi, "_feed", return_value={}),
            patch.object(defi, "_fetch", side_effect=TimeoutError),
            patch.object(src, "batch", return_value={mid: self.q}),
        ):
            rates, warnings = defi.refresh(inventory=inventory)
        self.assertFalse(inventory["complete"])
        self.assertEqual(0, inventory["opportunities"])
        self.assertTrue(rates[mid]["bonusUnverified"])
        self.assertEqual("partial", rates[mid]["campaignScan"])
        self.assertIn("Merkl · Список кампаний получен не полностью.", warnings)
        self.assertNotIn("publicRate", rates[mid])
        self.assertEqual(0.59885881, rates[mid]["rate"])

    def test_reject_wrong_total_wrong_chain_stale_or_unfunded(self):
        for edit in (
            dict(totalApr=8.4),
            dict(chainId=1),
            dict(status="ENDED"),
            dict(action="BORROW"),
        ):
            with self.assertRaises(src.INVALID):
                campaigns.parse(self.m, self.row | edit)
        self.row["rewardsRecord"]["breakdowns"][0]["value"] = 0
        with self.assertRaises(ValueError):
            campaigns.parse(self.m, self.row)
        self.row["rewardsRecord"]["breakdowns"][0]["value"] = 1
        self.row["aprRecord"]["timestamp"] -= 4 * 3600
        with self.assertRaises(ValueError):
            campaigns.parse(self.m, self.row)

    def test_utc_day_bucket_is_not_an_instant_quote(self):
        day = int(time.time() // 86400) * 86400
        for k in ("aprRecord", "rewardsRecord", "nativeAprRecord"):
            self.row[k]["timestamp"] = day
        grant = self.row["rewardsRecord"]["breakdowns"][0]
        grant.update(timestamp=day, grain="DAY")
        with patch("time.time", return_value=day + 86399):
            self.assertTrue(src.merkl_current(self.row))
            grant["grain"] = "HOUR"
            self.assertFalse(src.merkl_current(self.row))
        grant["grain"] = "DAY"
        with patch("time.time", return_value=day + 86400):
            self.assertFalse(src.merkl_current(self.row))

    def test_no_merkl_bonus_without_live_matching_reserve(self):
        data = campaigns.parse(self.m, self.row)
        for diff in (dict(source="DefiLlama"), dict(base=7), dict(bonus=8.4)):
            with self.assertRaises(ValueError):
                campaigns.apply(self.m, self.q | diff, data)

    def test_unmatched_personal_history_hidden(self):
        for changes in [dict(possible=5), dict(publicUnit="APY")]:
            q = dict(publicRate=5, publicUnit="APR", unit="APR", rate=4, delta24=1, avg30=6)
            q.update(changes)
            storage.Database._trends(None, "id", q)
            self.assertIsNone(q["delta24"])
            self.assertIsNone(q["avg30"])


class VenueTests(unittest.TestCase):
    def test_transport_retries_transient_errors_only(self):
        deadline = time.monotonic() + 15
        for error in (TimeoutError(), HTTPError("x", 503, "offline", {}, None)):
            with (
                patch.object(defi, "_fetch", side_effect=[error, 123]) as call,
                patch("time.sleep"),
            ):
                self.assertEqual(123, defi._provider_request("x", deadline=deadline))
                self.assertEqual(2, call.call_count)
        for error in (
            ValueError(),
            HTTPError("x", 403, "denied", {}, None),
            HTTPError("x", 429, "limit", {}, None),
            HTTPError("x", 503, "unavailable", {"Retry-After": "60"}, None),
        ):
            with (
                patch.object(defi, "_fetch", side_effect=error) as call,
                self.assertRaises(type(error)),
            ):
                defi._provider_request("x", deadline=deadline)
            self.assertEqual(1, call.call_count)

    def test_aave_site_apy_converts_base_only(self):
        m = market("aave-v3-e338c687")
        q = src._quote("DefiLlama", "APR", 2.1, 0.4, "WXPL", frozen=False)
        defi._supplement(m, q, dict(frozen=False, withdrawPaused=False, siteBaseApy=3.9))
        self.assertAlmostEqual(4.3, q["siteApy"])
        self.assertAlmostEqual(defi._apr(3.9, 31536000) + 0.4, q["rate"])
        self.assertEqual("Aave V3", q["source"])
        self.assertEqual("DefiLlama", q["liquiditySource"])

    def test_kamino_uses_only_supply_and_net_vault_incentives(self):
        m = market("kamino-lend-36f636df")
        data = dict(
            managedFarmRewardsUnknown=False,
            borrowApyBreakdown=dict(total=0.90, incentives=0.70),
            supplyApyBreakdown=dict(
                total=0.04, lending=0.02, underlying=0.01, incentives=0.01, seasonRewards=0
            ),
            supplyRewardApys=[dict(rewardToken=m["assetAddress"])],
            apy=dict(
                total=0.0771,
                base=dict(net=0.035, gross=0.05),
                autoCompounding=0,
                farmIncentives=0.04,
                reservesIncentives=0.0021,
            ),
            farmRewards=[dict(rewardToken=m["assetAddress"])],
            managedReserveFarmRewards=[],
        )
        self.assertEqual(4, src._kamino_rate(data, m, False)["rate"])
        q = src._kamino_rate(data, m, True)
        self.assertEqual(
            (7.71, 3.5, 4.21, "PYUSD"), (q["rate"], q["base"], q["bonus"], q["reward"])
        )
        data["apy"]["total"] = 0.10
        with self.assertRaises(ValueError):
            src._kamino_rate(data, m, True)
        with self.assertRaises(ValueError):
            src._kamino_rate(data | dict(managedFarmRewardsUnknown=True), m, False)

    def test_suilend_two_depositor_grants_in_same_asset(self):
        row = dict(
            coin_type="deposit",
            mint_decimals=6,
            available_amount=500_000_000,
            borrowed_amount=dict(value=500_000_000 * 10**18),
            ctoken_supply=100,
            deposits_pool_reward_manager=dict(total_shares=100),
            config=dict(
                element=dict(
                    interest_rate_utils="AGQ=", interest_rate_aprs=[0, 1000], spread_fee_bps=1000
                )
            ),
        )
        start = int(time.time())
        grants = [
            dict(
                coin_type="bonus",
                total_rewards=v,
                start_time_ms=start * 1000,
                end_time_ms=(start + 31536000) * 1000,
            )
            for v in [10, 20]
        ]
        prices = {"deposit": (1, 6), "bonus": (1, 0)}
        q = src._suilend_rate(row, 10**27, grants, prices)
        self.assertEqual((2.25, 3, 5.25), (q["base"], q["bonus"], q["rate"]))
        self.assertEqual([1, 2], q["rewardParts"])
        with self.assertRaises(src.INVALID):
            src._suilend_rate(row, 10**27, grants, {"deposit": (1, 6)})

    def test_spark_checks_vault_and_scales_decimal_apy(self):
        m = market("spark-savings-c5c74dd1")
        reply = dict(
            vault=dict(address=m["receiptAddress"]),
            asset=dict(symbol="USDC", address=m["assetAddress"]),
            apy="0.038",
            tvl=200,
        )
        with patch.object(defi, "_fetch", return_value=reply):
            q = defi._spark(m, 0)
            self.assertEqual(3.8, q["siteApy"])
            self.assertAlmostEqual(3.72957848, q["rate"])
            reply["vault"]["address"] = m["assetAddress"]
            with self.assertRaises(ValueError):
                defi._spark(m, 0)

    def test_morpho_uses_newest_trusted_observation_once(self):
        hour = int(time.time() // 3600) * 3600
        offer = dict(
            opportunityId="123", bonusStart=src.iso(hour - 7200), bonusEnd=src.iso(hour + 7200)
        )
        row = dict(timestamp=hour, apr=4.1, hasUntrustedContribution=False, samples=4)
        with patch.object(
            defi, "_fetch", return_value=[row, row | dict(timestamp=hour - 3600, apr=3.8)]
        ):
            self.assertEqual((4.1, src.iso(hour)), defi._hourly_incentive(offer, 0))
        for rows in [
            [row, row],
            [],
            [row | dict(samples=0)],
            [row | dict(hasUntrustedContribution=True)],
            [row | dict(timestamp=hour - 7200)],
        ]:
            with patch.object(defi, "_fetch", return_value=rows), self.assertRaises(src.INVALID):
                defi._hourly_incentive(offer, 0)
