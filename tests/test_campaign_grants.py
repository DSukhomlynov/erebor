"""Offline checks of Merkl supply targets and recovery from a failed listing."""

import time
import unittest
from copy import deepcopy
from unittest.mock import Mock

import campaigns
import defi
import defi_sources as src


def market(mid):
    return next(m for m in defi.catalog() if m["id"] == mid)


def opportunity(m, chain, protocol, kind, payout, params, method, settings):
    """Reduced /campaigns response. The two token objects must be independent."""
    now = int(time.time())
    oid = m.get("incentiveId") or m.get("merklId") or "14619458714052180001"
    token = dict(id="100", address=payout, chainId=chain, type="TOKEN")
    grant = dict(campaignId="111", onChainCampaignId="abc", token=token, value=10)
    campaign = dict(
        id="111",
        campaignId="abc",
        opportunityId=oid,
        type=kind,
        computeChainId=chain,
        distributionChainId=chain,
        rewardTokenId="100",
        rewardToken=token.copy(),
        startTimestamp=now - 900,
        endTimestamp=now + 900,
        distributionType=method,
        params=params
        | dict(
            distributionMethodParameters=dict(
                distributionMethod=method,
                distributionSettings=settings,
            )
        ),
    )
    return dict(
        id=oid,
        chainId=chain,
        status="LIVE",
        action="LEND",
        protocol=dict(id=protocol),
        type=kind,
        explorerAddress=m.get("receiptAddress"),
        identifier=m.get("receiptAddress"),
        tokens=[dict(chainId=chain, address=m["assetAddress"])],
        liveCampaigns=1,
        campaigns=[campaign],
        nativeApr=3,
        apr=2,
        totalApr=5,
        apy=2.02,
        totalApy=5.02,
        aprRecord=dict(timestamp=now, cumulated=2),
        nativeAprRecord=dict(
            timestamp=now, breakdowns=[dict(rateConvention="APR" if chain == 5 else "APY", value=3)]
        ),
        rewardsRecord=dict(timestamp=now, breakdowns=[grant]),
    )


def sui():
    m = market("fluid-35410fb0")
    package = src._LENDING.split("::")[0]
    receipt = f"{package}::lending_state::FToken<{m['assetAddress']}>"
    row = opportunity(
        m,
        5,
        "fluid",
        "FLUID_SUI_LENDING",
        "0x" + "0" * 63 + "2::sui::SUI",
        dict(targetToken=receipt, underlyingToken=m["assetAddress"]),
        "NET_APR",
        dict(side="supply", resolvedToken=m["assetAddress"], protocol="fluidSui"),
    )
    row["explorerAddress"] = package
    row["tokens"].append(dict(chainId=5, address=receipt))
    return m, row


class GrantTargetTests(unittest.TestCase):
    def check_mutations(self, m, row, mutations):
        self.assertEqual(campaigns.parse(m, row)["opportunityId"], row["id"])
        for path, wrong in mutations.items():
            with self.subTest(field=path):
                edited = deepcopy(row)
                grant = edited["campaigns"][0]
                parts = path.split(".")
                for part in parts[:-1]:
                    grant = grant[part]
                self.assertIn(parts[-1], grant)
                grant[parts[-1]] = wrong
                with self.assertRaises(src.INVALID):
                    campaigns.parse(m, edited)

    def test_sui_requires_supply_and_exact_move_types(self):
        m, row = sui()
        settings = "params.distributionMethodParameters.distributionSettings."
        self.check_mutations(
            m,
            row,
            {
                settings + "side": "borrow",
                settings + "protocol": "other",
                settings + "resolvedToken": m["assetAddress"].lower(),
                "params.distributionMethodParameters.distributionMethod": "FIX_APR",
                "params.underlyingToken": "USDC",
                "params.targetToken": m["assetAddress"],
                "type": "ERC20LOGPROCESSOR",
                "rewardToken.id": "777",
                "rewardToken.chainId": 1,
            },
        )
        params = row["campaigns"][0]["params"]
        del params["distributionMethodParameters"]["distributionSettings"]["side"]
        with self.assertRaises(src.INVALID):
            campaigns.parse(m, row)

    def test_euler_rejects_wrong_vault_asset_or_campaign_type(self):
        for mid in ("euler-v2-17aa6528", "euler-v2-34320b49"):
            m = market(mid)
            vault = m["receiptAddress"]
            row = opportunity(
                m,
                143,
                "euler",
                "EULER",
                "0x3bd359C1119dA7Da1D913D1C4D2B7c461115433A",
                dict(
                    targetToken=vault.lower(),
                    evkAddress=vault,
                    addressAsset=m["assetAddress"],
                    subCampaignType=0,
                ),
                "MAX_APR",
                dict(resolvedToken=vault),
            )
            self.check_mutations(
                m,
                row,
                {
                    "params.targetToken": m["assetAddress"],
                    "params.evkAddress": m["assetAddress"],
                    "params.addressAsset": vault,
                    "params.subCampaignType": 1,
                    "params.distributionMethodParameters.distributionSettings.resolvedToken": "other",
                },
            )

    def test_aave_v3_lending_token_must_match_its_underlying(self):
        m = market("aave-v3-e338c687")
        token = dict(tokenAddress=m["receiptAddress"], underlyingToken=m["assetAddress"])
        row = opportunity(
            m,
            9745,
            "aave",
            "AAVE_NET_LENDING",
            "0x461B1d4ae26B4f4CB627c18aD85F223Ef8a0dd18",
            dict(lendingToken=m["receiptAddress"], tokens=[token]),
            "MAX_APR",
            dict(targetToken=m["receiptAddress"], resolvedToken=m["receiptAddress"]),
        )
        self.check_mutations(
            m,
            row,
            {
                "params.lendingToken": m["assetAddress"],
                "params.tokens": [token | dict(underlyingToken="other")],
                "params.distributionMethodParameters.distributionSettings.targetToken": "other",
            },
        )

    def test_aave_v4_must_match_each_grant_and_its_supply_side(self):
        m = market("aave-v4-e57ec8fc")
        hub = dict(
            hubAddress=m["hubAddress"],
            lendingAssetIds=["3"],
            borrowAssetIds=["2", "3"],
            assets=[dict(assetId="3", underlyingToken=m["assetAddress"])],
        )
        row = opportunity(
            m,
            43114,
            "aave",
            "AAVE_V4_HUB_NET_LENDING",
            "0x2CD993C00326778fE7613c76917cb623FE58533C",
            dict(hubs=[hub]),
            "AAVE_V4_NET_APR",
            dict(side="supply", hubAddress=m["hubAddress"], assetId="3"),
        )
        settings = "params.distributionMethodParameters.distributionSettings."
        self.check_mutations(
            m,
            row,
            {
                settings + "side": "borrow",
                settings + "hubAddress": "other",
                settings + "assetId": "2",
                "params.hubs": [hub | dict(lendingAssetIds=["2"])],
            },
        )
        other = deepcopy(row["campaigns"][0])
        other.update(id="222", campaignId="def")
        other["params"]["hubs"][0]["lendingAssetIds"] = ["2"]
        row["campaigns"].append(other)
        grants = row["rewardsRecord"]["breakdowns"]
        grants.append(grants[0] | dict(campaignId="222", onChainCampaignId="def"))
        row["liveCampaigns"] = 2
        with self.assertRaises(src.INVALID):
            campaigns.parse(m, row)


class RecoveryTests(unittest.TestCase):
    def test_pinned_lookup_uses_only_the_complete_endpoint(self):
        m, row = sui()
        fetch = Mock(side_effect=[OSError(), row])
        offers, rejected, scan = campaigns.resolve([m], fetch, 123)
        self.assertEqual(offers[m["id"]]["publicRate"], 5)
        self.assertFalse(rejected)
        self.assertFalse(scan["complete"])
        self.assertEqual(fetch.call_count, 2)
        fetch.assert_called_with(
            "https://api.merkl.xyz/v4/opportunities/9209895411456244339/campaigns",
            raw=True,
            deadline=123,
        )

    def test_missing_grants_or_wrong_pin_never_use_aggregate_as_proof(self):
        m, row = sui()
        for invalid in (row | {"id": "2"}, row | {"campaigns": []}):
            fetch = Mock(side_effect=[OSError(), invalid])
            offers, rejected, _ = campaigns.resolve([m], fetch, 123)
            self.assertFalse(offers)
            self.assertEqual(rejected, {m["id"]})

    def test_other_markets_do_not_trigger_a_discovery_request(self):
        fetch = Mock()
        self.assertEqual(campaigns.scan([dict(project="kamino-lend")], fetch, 123), ({}, 0, True))
        fetch.assert_not_called()
