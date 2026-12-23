"""Read-only provider contracts. Fixtures are deliberately tiny, synthetic public responses."""

import time
import unittest
from unittest.mock import Mock, patch

import defi
import defi_sources as src


def market(project, **matches):
    return next(
        m
        for m in defi.catalog()
        if m["project"] == project and all(m.get(k) == v for k, v in matches.items())
    )


def aggregate(m):
    return dict(
        pool=m["poolId"],
        underlyingTokens=[m["assetAddress"]],
        project=m["project"],
        poolMeta=m.get("feedMeta"),
        chain=m["chain"],
        symbol=m["feedSymbol"],
        apy=15,
        apyBase=5,
        apyReward=10,
        tvlUsd=30,
        totalSupplyUsd=100,
        rewardTokens=[m["assetAddress"]],
    )


def refresh(markets, response):
    with (
        patch.object(defi, "catalog", return_value=markets),
        patch.object(defi, "_morpho_allowed", return_value=False),
        patch.object(defi, "_fetch", side_effect=response),
    ):
        return defi.refresh()


def opportunity(m, row):
    """Complete a single-grant Merkl fixture with the fields on the discovery page."""
    receipt = m.get("vaultAddress") or m["receiptAddress"]
    grant = row["rewardsRecord"]["breakdowns"][0]
    token = grant["token"] | {"id": "555"}
    params = dict(
        targetToken=receipt,
        distributionMethodParameters=dict(
            distributionMethod="MAX_APR", distributionSettings=dict(resolvedToken=receipt)
        ),
    )
    if m["project"] == "euler-v2":
        params.update(evkAddress=receipt, addressAsset=m["assetAddress"], subCampaignType=0)
    campaign = dict(
        id=grant["campaignId"],
        opportunityId=row["id"],
        campaignId="chain-1",
        computeChainId=row["chainId"],
        distributionChainId=token["chainId"],
        rewardTokenId=token["id"],
        rewardToken=token,
        type=row["type"],
        params=params,
        startTimestamp=row["latestCampaignStart"],
        endTimestamp=row["earliestCampaignEnd"],
    )
    return row | dict(
        apr=0.95,
        totalApr=row["nativeApr"] + 0.95,
        aprRecord=row["aprRecord"] | dict(cumulated=0.95),
        campaigns=[campaign],
        rewardsRecord=row["rewardsRecord"]
        | dict(breakdowns=[grant | dict(token=token, onChainCampaignId=campaign["campaignId"])]),
    )


class AaveTests(unittest.TestCase):
    def setUp(self):
        self.m = market("aave-v4", asset="USDT", chain="Avalanche")
        self.now = int(time.time())
        self.reward = {
            "__typename": "MerklSupplyReward",
            "id": "avalanche-1",
            "payoutToken": {"address": self.m["assetAddress"]},
            "startDate": src.iso(self.now - 5000),
            "endDate": src.iso(self.now + 3600),
            "extraApy": {"value": "0.012"},
        }
        self.row = {
            "id": src._reserve_id(self.m),
            "chain": {"chainId": 43114},
            "spoke": {"address": self.m["spokeAddress"]},
            "asset": {
                "hub": {"address": self.m["hubAddress"]},
                "underlying": {"address": self.m["assetAddress"]},
                "summary": {
                    "supplied": {"exchange": {"value": "1000"}},
                    "availableLiquidity": {"exchange": {"value": "40.8"}},
                },
            },
            "canSupply": True,
            "status": {"frozen": False, "paused": False},
            "summary": {"supplyApy": {"value": "0.04"}, "rewards": [self.reward]},
        }

    def test_both_avalanches_match_exact_core_main_selectors(self):
        for asset, index in (("USDT", 3), ("USDC", 2)):
            m = market("aave-v4", asset=asset, chain="Avalanche")
            self.assertEqual(
                m["infoUrl"],
                "https://pro.aave.com/explore/reserve/avalanche/core/main/" + asset + "?tab=earn",
            )
            self.assertEqual(m["spokeAddress"], "0x435272CefF93a1E657E8ABfdf0A13e95900A3a56")
            self.assertEqual(m["reserveIndex"], index)

    def test_active_supply_rewards_only_and_first_expiry(self):
        extra = self.reward | {
            "id": "b",
            "startDate": src.iso(self.now - 60),
            "endDate": src.iso(self.now + 120),
            "payoutToken": {"address": "0x9a5926fd88f747c357738b1e82afb46ab80f0a6b"},
        }
        self.row["summary"]["rewards"] += [
            extra,
            self.reward | {"endDate": src.iso(self.now - 1)},
            self.reward | {"startDate": src.iso(self.now + 1200)},
            {"__typename": "MerklBorrowReward"},
        ]
        q = src._aave_row(self.m, self.row)
        self.assertEqual(
            ("APY", 4, 2.4, 6.4, "USDT + USAT"),
            (q["unit"], q["base"], q["bonus"], q["rate"], q["reward"]),
        )
        self.assertEqual("avalanche-1,b", q["campaignId"])
        self.assertEqual(extra["startDate"], q["bonusStart"])
        self.assertEqual(extra["endDate"], q["bonusEnd"])
        self.assertEqual((1000, 40.8), (q["volume"], q["available"]))

    def test_unrecognized_payout_uses_abbreviated_address(self):
        self.reward["payoutToken"]["address"] = "0x" + "1" * 40
        q = src._aave_row(self.m, self.row)
        self.assertEqual("0x111111…1111", q["reward"])

    def test_duplicate_rewards_rejected(self):
        self.row["summary"]["rewards"].append(self.reward)
        with self.assertRaises(ValueError):
            src._aave_row(self.m, self.row)

    def test_freeze_and_paused_withdrawals_are_distinct(self):
        for paused, frozen, can_supply, blocked, available in [
            (True, False, True, True, 0),
            (False, True, True, True, 40.8),
            (False, False, False, True, 40.8),
            (False, False, True, False, 40.8),
        ]:
            row = self.row | {
                "status": {"paused": paused, "frozen": frozen},
                "canSupply": can_supply,
            }
            q = src._aave_row(self.m, row)
            self.assertEqual(
                (paused, blocked, available),
                (q["withdrawPaused"], q["supplyUnavailable"], q["available"]),
            )

    def test_spoke_hub_and_reserve_identifiers_are_independent(self):
        for override in [
            dict(id="other"),
            dict(chain={"chainId": 1}),
            dict(canSupply="true"),
            dict(spoke={"address": "other"}),
            dict(asset=self.row["asset"] | {"hub": {"address": "other"}}),
            dict(asset=self.row["asset"] | {"underlying": {"address": "other"}}),
        ]:
            with self.subTest(change=override), self.assertRaises(ValueError):
                src._aave_row(self.m, self.row | override)

    def test_independent_batch_and_base_only_failover(self):
        m2 = market("aave-v4", asset="USDC", chain="Avalanche")

        def response(url, **kwargs):
            if url == "https://api.aave.com/graphql":
                self.assertIn(src._reserve_id(self.m), kwargs["payload"]["query"])
                return {"r0": self.row, "r1": None}
            return [aggregate(self.m), aggregate(m2)]

        q, w = refresh([self.m, m2], response)
        self.assertTrue(w)
        self.assertEqual((5.2, 1.2), (q[self.m["id"]]["rate"], q[self.m["id"]]["bonus"]))
        self.assertEqual(5, q[m2["id"]]["rate"])
        self.assertIsNone(q[m2["id"]]["bonus"])
        self.assertTrue(q[m2["id"]]["statusUnverified"])

    def test_pause_survives_deadline_failure_on_v3(self):
        m = market("aave-v3", chain="Plasma")
        reserve = dict(
            underlyingToken=dict(address=m["assetAddress"]),
            aToken=dict(address=m["receiptAddress"]),
            isPaused=True,
            isFrozen=False,
        )
        pool = dict(address=m["poolAddress"], chain=dict(chainId=9745), reserves=[reserve])
        fetch = Mock(side_effect=[{"markets": [pool]}, TimeoutError()])
        status = src.batch("aave-v3", [m], fetch, 1)[m["id"]]
        q = defi._defillama_quote(m, aggregate(m))
        defi._supplement(m, q, status)
        self.assertTrue(q["withdrawPaused"] and q["frozen"])
        self.assertEqual(q["available"], 0)
        self.assertNotIn("bonusEnd", q)
        reserve["aToken"]["address"] = "incorrect"
        self.assertEqual({}, src.batch("aave-v3", [m], Mock(return_value={"markets": [pool]}), 1))


class MerklTests(unittest.TestCase):
    def setUp(self):
        self.m = market("morpho-blue", merklId="5701731715065456649")
        self.now = int(time.time())
        self.grant = {
            "token": {
                "chainId": 4663,
                "type": "TOKEN",
                "address": "0x4377416ec0ccc830664b78d741e9672b8aa00786",
            },
            "campaignId": "219",
            "value": 100,
        }
        self.data = {
            "id": self.m["merklId"],
            "chainId": 4663,
            "action": "LEND",
            "type": "ERC20LOGPROCESSOR",
            "protocol": {"id": "morpho"},
            "explorerAddress": self.m["vaultAddress"],
            "identifier": self.m["vaultAddress"] + "WHITELIST_CAMPAIGN",
            "tokens": [{"chainId": 4663, "address": self.m["assetAddress"]}],
            "status": "LIVE",
            "liveCampaigns": 1,
            "latestCampaignStart": self.now - 600,
            "earliestCampaignEnd": self.now + 900,
            "aprRecord": {"timestamp": self.now},
            "rewardsRecord": {"timestamp": self.now, "breakdowns": [self.grant]},
            "nativeAprRecord": {
                "timestamp": self.now,
                "breakdowns": [{"rateConvention": "APY", "value": 3}],
            },
            "nativeApr": 3,
            "apy": 4,
            "totalApy": 7,
            "tvl": 1234,
        }

    def test_whitelist_and_campaign_id_survive_selection(self):
        self.assertEqual(
            "https://app.merkl.xyz/opportunities/5701731715065456649", self.m["infoUrl"]
        )

        def response(url, **kwargs):
            if url.startswith("https://api.merkl.xyz/v4/opportunities?"):
                return [opportunity(self.m, self.data)]
            return [aggregate(self.m)]

        quotes, w = refresh([self.m], response)
        self.assertFalse(w)
        q = quotes[self.m["id"]]
        self.assertEqual((3, 4, 7, "APY"), (q["base"], q["bonus"], q["rate"], q["unit"]))
        self.assertEqual(("Merkl", "219", "steakUSDG"), (q["source"], q["campaignId"], q["reward"]))
        self.assertTrue(q["conditional"])
        self.assertIsNone(q["available"])
        self.assertEqual(src.iso(self.now - 600), q["bonusStart"])
        self.assertEqual(src.iso(self.now + 900), q["bonusEnd"])

    def test_duplicate_stale_expired_or_inconsistent_campaign_cannot_be_added(self):
        for patch_data in [
            dict(id="123"),
            dict(explorerAddress="unknown"),
            dict(type="EULER"),
            dict(action="BORROW"),
            dict(tokens=[]),
            dict(status="ENDED"),
            dict(liveCampaigns=2),
            dict(identifier=self.m["vaultAddress"]),
            dict(chainId=1),
            dict(earliestCampaignEnd=self.now),
            dict(latestCampaignStart=self.now + 500),
            dict(aprRecord=dict(timestamp=self.now - 14400)),
            dict(totalApy=6.9),
            dict(
                nativeAprRecord=dict(
                    timestamp=self.now, breakdowns=[dict(rateConvention="APR", value=3)]
                )
            ),
            dict(
                liveCampaigns=2,
                rewardsRecord=dict(timestamp=self.now, breakdowns=[self.grant, self.grant]),
            ),
            dict(
                rewardsRecord=dict(
                    timestamp=self.now, breakdowns=[self.grant | {"campaignId": "bad"}]
                )
            ),
            dict(
                rewardsRecord=dict(
                    timestamp=self.now,
                    breakdowns=[
                        self.grant | {"token": self.grant["token"] | {"address": "unknown"}}
                    ],
                )
            ),
        ]:
            with self.subTest(change=patch_data), self.assertRaises(src.INVALID):
                src._merkl_row(self.m, self.data | patch_data)

    def test_zero_value_grant_does_not_claim_a_second_token(self):
        self.data["liveCampaigns"] = 2
        self.data["rewardsRecord"]["breakdowns"].append(dict(value=0))
        q = src._merkl_row(self.m, self.data)
        self.assertEqual(("219", "steakUSDG"), (q["campaignId"], q["reward"]))

    def test_ended_campaign_discards_aggregate_incentives(self):
        def response(url, **kwargs):
            if url.endswith(f"/{self.m['merklId']}/campaigns"):
                return opportunity(self.m, self.data | {"status": "ENDED"})
            if url.startswith("https://api.merkl.xyz/v4/opportunities?"):
                raise OSError("list unavailable")
            return [aggregate(self.m)]

        quotes, w = refresh([self.m], response)
        self.assertTrue(w)
        q = quotes[self.m["id"]]
        self.assertEqual(
            ("DefiLlama", 5, None, False), (q["source"], q["rate"], q["bonus"], q["conditional"])
        )

    def test_permitted_deadline_enrichment_requires_matching_payout_and_end(self):
        for project, asset, chain, number, protocol, kind in [
            ("fluid-lending", "GHO", "Ethereum", 1, "fluid", "ERC20LOGPROCESSOR"),
            ("aave-v3", "USDT0", "Plasma", 9745, "aave", "AAVE_NET_LENDING"),
        ]:
            m = market(project, asset=asset, chain=chain)
            payout = (
                m["assetAddress"]
                if protocol == "fluid"
                else "0x461b1d4ae26b4f4cb627c18ad85f223ef8a0dd18"
            )
            grant = self.grant | {"token": dict(chainId=number, type="TOKEN", address=payout)}
            data = self.data | dict(
                id=m["incentiveId"],
                chainId=number,
                protocol=dict(id=protocol),
                type=kind,
                explorerAddress=m["receiptAddress"],
                rewardsRecord=dict(timestamp=self.now, breakdowns=[grant]),
            )
            end = src.iso(self.now + 900)
            q = src._with_dates([m], {m["id"]: {"bonusEnd": end}}, Mock(return_value=data), 1)[
                m["id"]
            ]
            self.assertEqual(("219", end), (q["campaignId"], q["bonusEnd"]))
            if protocol == "fluid":
                self.assertFalse(
                    src._with_dates([m], {m["id"]: {}}, Mock(return_value=data), 1)[m["id"]]
                )
            else:
                quote = dict(frozen=False, bonus=1, reward="WXPL", rate=5)
                defi._supplement(m, quote, q | dict(frozen=False, withdrawPaused=False))
                self.assertEqual(
                    (1, 5, "219"), (quote["bonus"], quote["rate"], quote["campaignId"])
                )
            grant["token"]["address"] = "wrong"
            with self.assertRaises(ValueError):
                src._incentive_dates(m, Mock(return_value=data), 1)


class FluidTests(unittest.TestCase):
    def row(self, m):
        return dict(
            address=m["receiptAddress"],
            assetAddress=m["assetAddress"],
            asset=dict(
                address=m["assetAddress"],
                chainId=src._CHAIN[m["chain"]],
                price="0.95",
                decimals=m["decimals"],
                updatedAt=src.iso(),
            ),
            totalAssets=str(1000 * 10 ** m["decimals"]),
            liquiditySupplyData=dict(withdrawable=str(20 * 10 ** m["decimals"])),
            supplyRate="250",
            rewardsRate="100",
            totalRate="350",
        )

    def test_embedded_rewards_are_not_claimable_twice(self):
        m = market("jupiter-lend")
        q = src._fluid_row(m, [self.row(m)])
        self.assertEqual(
            ("APR", 3.5, 3.5, 1, 0),
            (q["unit"], q["rate"], q["base"], q["intrinsicReward"], q["bonus"]),
        )
        self.assertFalse(q["conditional"])
        self.assertEqual((950, 19), (q["volume"], q["available"]))

    def test_optional_rewards_exclude_expired_future_and_borrow_grants(self):
        m = market("fluid-lending", asset="GHO")
        now = int(time.time())
        reward = dict(
            type="supply",
            endTime=(now + 3600) * 1000,
            rate="75",
            token=dict(chainId=1, address=m["assetAddress"]),
        )
        row = self.row(m) | {
            "rewards": [
                reward,
                reward | dict(type="borrow"),
                reward | dict(endTime=now - 1),
                reward | dict(startTime=now + 250),
            ]
        }
        q = src._fluid_row(m, [row])
        self.assertEqual(
            (4.25, 0.75, "GHO", src.iso(now + 3600)),
            (q["rate"], q["bonus"], q["reward"], q["bonusEnd"]),
        )
        self.assertTrue(q["conditional"])
        row["rewards"][0]["token"]["address"] = "unknown"
        with self.assertRaises(ValueError):
            src._fluid_row(m, [row])

    def test_receipt_rate_and_cash_checks(self):
        for m in (market("fluid-lending", chain="Ethereum"), market("jupiter-lend")):
            row = self.row(m)
            for override in [
                dict(address="other"),
                dict(assetAddress="unknown"),
                dict(totalRate=302),
                dict(asset=row["asset"] | dict(updatedAt=time.time() - 20000)),
                dict(asset=row["asset"] | dict(chainId="2")),
                dict(asset=row["asset"] | dict(price=0)),
                dict(asset=row["asset"] | dict(decimals=-1)),
                dict(totalAssets="-1"),
                dict(liquiditySupplyData=dict(withdrawable=str(1200 * 10 ** m["decimals"]))),
            ]:
                with (
                    self.subTest(project=m["project"], change=override),
                    self.assertRaises(ValueError),
                ):
                    src._fluid_row(m, [row | override])
            with self.assertRaises(ValueError):
                src._fluid_row(m, [row, row])

    def test_jupiter_batch_uses_only_verified_mints(self):
        first, other = market("jupiter-lend", asset="USDC"), market("jupiter-lend", asset="USDT")
        fetch = Mock(
            return_value=[
                self.row(first),
                self.row(other) | {"address": other["receiptAddress"].swapcase()},
            ]
        )
        results = src.batch("solana", [first, other], fetch, 1)
        self.assertEqual({first["id"]}, set(results))
        self.assertEqual(
            "https://api.solana.fluid.io/v1/main/lending/tokens", fetch.call_args.args[0]
        )


class SuiTests(unittest.TestCase):
    def setUp(self):
        self.m = market("fluid-lending", chain="Sui")
        self.lending = dict(
            id=self.m["receiptAddress"],
            reserve_id=self.m["reserveAddress"],
            rewards_writer=None,
            supply=dict(value="100000000"),
            liquidity_exchange_price=str(10**12),
        )
        self.reserve = dict(
            id=self.m["reserveAddress"],
            last_update_timestamp={"pos0": int(time.time())},
            pause=dict(supply=False, withdraw=False),
            total_supply_with_interest="100000000",
            supply_exchange_price=10**12,
            total_borrow_with_interest="50000000",
            borrow_exchange_price=10**12,
            fee="1000",
            borrow_rate="800",
            vault="20000000",
        )

        def sui_object(kind, data):
            return {
                "asMoveObject": {
                    "contents": {
                        "type": {"repr": kind + "<" + self.m["assetAddress"] + ">"},
                        "json": data,
                    }
                }
            }

        self.objects = dict(
            multiGetObjects=[
                sui_object(src._LENDING, self.lending),
                sui_object(src._RESERVE, self.reserve),
            ]
        )

    def test_usdc_interest_and_price(self):
        self.assertEqual("https://fluid.io/sui/lending", self.m["infoUrl"])
        price = {
            "coins": {
                "sui:" + self.m["assetAddress"]: dict(
                    timestamp=time.time(), symbol="USDC", decimals=6, price="0.99"
                )
            }
        }
        fetch = Mock(side_effect=[self.objects, price])
        q = src.batch("sui", [self.m], fetch, 1)[self.m["id"]]
        self.assertEqual(
            ("APR", 3.6, 99, 19.8), (q["unit"], q["base"], q["volume"], q["available"])
        )
        self.assertEqual("https://graphql.mainnet.sui.io/graphql", fetch.call_args_list[0].args[0])

    def test_pause_survives_missing_usd_price(self):
        self.reserve["pause"]["withdraw"] = True
        q = src.batch("sui", [self.m], Mock(side_effect=[self.objects, TimeoutError()]), 1)[
            self.m["id"]
        ]
        self.assertTrue(q["withdrawPaused"])
        self.assertIsNone(q["volume"])
        self.assertFalse(q["frozen"])
        self.assertEqual(0, src._sui_row(self.m, self.objects, 1)["available"])
        self.reserve["pause"].update(withdraw=False, supply=True)
        q = src._sui_row(self.m, self.objects, 1)
        self.assertTrue(q["frozen"])
        self.assertFalse(q["withdrawPaused"])

    def test_sui_move_type_linkage_and_freshness(self):
        for owner, changes in [
            (self.lending, dict(reserve_id="unrelated")),
            (self.lending, dict(rewards_writer="external")),
            (self.reserve, dict(last_update_timestamp={"pos0": time.time() - 14400})),
            (self.reserve, dict(pause={"supply": "false", "withdraw": False})),
            (self.reserve, dict(fee=15000)),
            (self.reserve, dict(total_supply_with_interest="0")),
        ]:
            with (
                self.subTest(change=changes),
                patch.dict(owner, changes),
                self.assertRaises(ValueError),
            ):
                src._sui_row(self.m, self.objects)
        m = self.m | {"assetAddress": self.m["assetAddress"].swapcase()}
        with self.assertRaises(ValueError):
            src._sui_row(m, self.objects)


class SuilendTests(unittest.TestCase):
    def setUp(self):
        self.m = market("suilend", market="Main Pool")
        self.now = int(time.time())
        self.token = next(token for (chain, token), name in defi._REWARDS.items() if name == "sSUI")
        self.grant = dict(
            pool_reward_manager_id="deposits",
            total_rewards="100",
            id="0x" + "1" * 64,
            start_time_ms=(self.now - 10) * 1000,
            end_time_ms=(self.now + 300) * 1000,
            coin_type=self.token[2:],
        )
        self.row = dict(
            id=self.m["reserveAddress"],
            coin_type=self.m["assetAddress"][2:],
            lending_market_id=self.m["poolAddress"],
            config=dict(element=dict(deposit_limit="5000000", deposit_limit_usd="5000")),
            available_amount="1000000",
            borrowed_amount=dict(value=str(10**24)),
            unclaimed_spread_fees=dict(value="0"),
            mint_decimals=6,
            price_last_update_timestamp_s=self.now,
            price=dict(value=str(10**18)),
            deposits_pool_reward_manager=dict(id="deposits", pool_rewards=[None, self.grant]),
        )
        pool = dict(id=self.m["poolAddress"], reserves=[self.row])
        self.raw = dict(multiGetObjects=[dict(asMoveObject=dict(contents={"json": pool}))])

    def read(self):
        return src.batch("suilend", [self.m], Mock(return_value=self.raw), 1)

    def test_asset_qualified_grant_and_supply_gate(self):
        self.row["config"]["element"]["deposit_limit"] = "0"
        data = self.read()[self.m["id"]]
        self.assertTrue(data["supplyUnavailable"])
        quote = dict(rate=5.5, base=4, bonus=1.5, reward="sSUI")
        defi._supplement(self.m, quote, data)
        self.assertEqual(
            (src.iso(self.now - 10), src.iso(self.now + 300)),
            (quote["bonusStart"], quote["bonusEnd"]),
        )
        self.assertEqual(quote["campaignId"], self.grant["id"])

    def test_expired_grant_removed_and_mismatched_tokens_unnamed(self):
        quote = dict(rate=6, base=4, bonus=2, reward="BLUE", conditional=True)
        defi._supplement(self.m, quote, self.read()[self.m["id"]])
        self.assertEqual("", quote["reward"])
        self.assertNotIn("bonusEnd", quote)
        self.grant["end_time_ms"] = (self.now - 1) * 1000
        defi._supplement(self.m, quote, self.read()[self.m["id"]])
        self.assertEqual(
            (4, 0, False, True),
            (quote["rate"], quote["bonus"], quote["conditional"], quote["expired"]),
        )

    def test_limits_apply_to_total_deposits_not_just_available_cash(self):
        config = self.row["config"]["element"]
        self.assertFalse(self.read()[self.m["id"]]["supplyUnavailable"])
        config["deposit_limit_usd"] = "2"
        self.assertTrue(self.read()[self.m["id"]]["supplyUnavailable"])
        self.row["price_last_update_timestamp_s"] = self.now - 18000
        self.assertFalse(self.read()[self.m["id"]]["supplyUnavailable"])
        config["deposit_limit"] = "2000000"
        self.assertTrue(self.read()[self.m["id"]]["supplyUnavailable"])

    def test_grant_belongs_to_deposit_manager_and_has_nonzero_funding(self):
        self.grant["total_rewards"] = "0"
        status = self.read()[self.m["id"]]
        self.assertFalse(status["supplyTokens"])
        quote = dict(bonus=None)
        defi._supplement(self.m, quote, status)
        self.assertNotIn("bonusEnd", quote)
        self.grant["pool_reward_manager_id"] = "other"
        self.assertEqual({}, self.read())

    def test_wrong_reserve_or_case_is_not_a_match(self):
        self.row["coin_type"] = self.row["coin_type"].swapcase()
        self.assertEqual({}, self.read())


class KaminoTests(unittest.TestCase):
    def setUp(self):
        self.m = market("kamino-lend", feedMeta="OnRe Market", asset="USDC")
        self.row = dict(
            token=self.m["assetAddress"],
            oracleStatus="live",
            rateType="variable",
            fixedTerm=None,
            debtMaturityTimestamp=None,
            status="Active",
            depositLimit="1000",
            totalSupply="250",
            totalSupplyUsd="245",
            liquidityAvailableUsd="70",
            actualAvailableLiquidityUsd="50",
        )

    def read(self, **changes):
        values = {self.m["reserveAddress"]: self.row | changes}
        return src.batch("kamino-reserves", [self.m], Mock(return_value=values), 1)

    def test_fixed_term_stale_oracle_and_incorrect_mint_rejected(self):
        for change in [
            dict(rateType="fixed"),
            dict(fixedTerm=30),
            dict(debtMaturityTimestamp=1),
            dict(oracleStatus="stale"),
            dict(token=self.m["assetAddress"].swapcase()),
        ]:
            self.assertEqual({}, self.read(**change))

    def test_supply_cap_and_contradictory_liquidity(self):
        q = self.read(depositLimit="250")[self.m["id"]]
        self.assertEqual((245, 50, True), (q["volume"], q["available"], q["supplyUnavailable"]))
        q = self.read(actualAvailableLiquidityUsd=0)[self.m["id"]]
        self.assertTrue(q["statusUnverified"])
        self.assertIsNone(q["available"])
        q = self.read(
            actualAvailableLiquidityUsd=0,
            managedFarmRewardsUnknown=False,
            supplyRewardApys=[],
            supplyApyBreakdown=dict(
                lending=0.1029, underlying=0, incentives=0, seasonRewards=0, total=0.1029
            ),
        )[self.m["id"]]
        self.assertTrue(q["statusUnverified"])
        self.assertIsNone(q["available"])
        self.assertEqual(10.29, q["directRate"]["rate"])
        q = self.read(actualAvailableLiquidityUsd=0, liquidityAvailableUsd=0)[self.m["id"]]
        self.assertEqual(0, q["available"])

    def test_kvault_balance_is_not_its_idle_amount(self):
        m = market("kamino-lend", market="Sentora PYUSD • kVault")
        row = dict(
            token=m["assetAddress"],
            oracleStatus="live",
            holdings=dict(availableUsd="1", investedUsd="99"),
            instantLiquidityUsd="20",
            remainingDepositCapacityUsd=None,
        )

        def response(url, **kwargs):
            if url == "https://api.kamino.finance/kvaults/vaults/batch/stats":
                return {m["receiptAddress"]: row}
            return [aggregate(m)]

        q, w = refresh([m], response)
        self.assertFalse(w)
        quote = q[m["id"]]
        self.assertEqual(
            ("Kamino", 100, 20, 15),
            (quote["liquiditySource"], quote["volume"], quote["available"], quote["rate"]),
        )


class EulerTests(unittest.TestCase):
    def setUp(self):
        self.m = market("euler-v2", asset="AUSD")
        self.address = self.m["receiptAddress"]
        self.record = dict(
            chainId=143,
            type="evk",
            address=self.address,
            asset=dict(address=self.m["assetAddress"]),
            deprecated=True,
        )

    def test_metadata_and_merkl_are_independent(self):
        self.assertEqual({"euler-143", "merkl-" + self.m["merklId"]}, set(src.groups([self.m])))

        def response(url, **kwargs):
            if url.startswith(
                "https://app.euler.finance/api/public/metadata?chainId=143&addresses="
            ):
                self.assertTrue(url.endswith(self.address.lower()))
                return {self.address: self.record, "countryCode": "ignored"}
            if url.startswith("https://api.merkl.xyz/v4/opportunities?"):
                now = int(time.time())
                row = dict(
                    id=self.m["merklId"],
                    chainId=143,
                    protocol={"id": "euler"},
                    action="LEND",
                    type="EULER",
                    explorerAddress=self.address,
                    identifier=self.address,
                    tokens=[dict(chainId=143, address=self.m["assetAddress"])],
                    status="LIVE",
                    liveCampaigns=1,
                    latestCampaignStart=now - 1000,
                    earliestCampaignEnd=now + 2000,
                    aprRecord=dict(timestamp=now),
                    nativeAprRecord=dict(
                        timestamp=now, breakdowns=[dict(rateConvention="APY", value=4)]
                    ),
                    nativeApr=4,
                    apy=1,
                    totalApy=5,
                    rewardsRecord=dict(
                        timestamp=now,
                        breakdowns=[
                            dict(
                                value=1,
                                token=dict(
                                    type="TOKEN", chainId=143, address=self.m["assetAddress"]
                                ),
                                campaignId="7",
                            )
                        ],
                    ),
                )
                return [opportunity(self.m, row)]
            return [aggregate(self.m) | {"frozen": True}]

        quotes, w = refresh([self.m], response)
        self.assertFalse(w)
        q = quotes[self.m["id"]]
        self.assertTrue(q["deprecated"] and q["frozen"])
        self.assertEqual(
            ("Merkl", 5, "DefiLlama", 30),
            (q["source"], q["rate"], q["liquiditySource"], q["available"]),
        )
        self.assertFalse(q.get("withdrawPaused"))

    def test_chain_asset_and_deprecation_are_validated(self):
        for changes in [
            dict(deprecated="false"),
            dict(chainId=1),
            dict(asset={"address": "other"}),
            dict(type="earn"),
        ]:
            fetch = Mock(return_value={self.address: self.record | changes})
            self.assertEqual({}, src.batch("euler-143", [self.m], fetch, 1))

    def test_missing_metadata_marks_status_unverified(self):
        m = market("euler-v2", asset="USD0")

        def response(url, **kwargs):
            if url.startswith("https://app.euler.finance"):
                raise TimeoutError()
            return [aggregate(m)]

        quotes, w = refresh([m], response)
        self.assertTrue(w)
        self.assertTrue(quotes[m["id"]]["statusUnverified"])


if __name__ == "__main__":
    unittest.main()
