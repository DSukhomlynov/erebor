"""Read-only discovery of LEND opportunities across the whole Merkl catalogue.

A campaign is identified by the product it pays for, never by a ticker or a
headline rate. A match does not establish the visitor's eligibility.
"""

from __future__ import annotations

import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import defi_sources as src
from defi_sources import _number, _raw, require, same_token, timestamp

_API = "https://api.merkl.xyz/v4/opportunities"
_ID = re.compile(r"[0-9]{1,20}")
_PAGE = 100
_TYPES = {
    "morpho-blue": ("morpho", "ERC20LOGPROCESSOR"),
    "euler-v2": ("euler", "EULER"),
    "fluid-lending": ("fluid", "ERC20LOGPROCESSOR"),
    "aave-v3": ("aave", "AAVE_NET_LENDING"),
    "aave-v4": ("aave", "AAVE_V4_HUB_NET_LENDING"),
}
SUPPORTED = frozenset(_TYPES)
_SUI = "0x" + "0" * 63 + "2::sui::SUI"


def _is_sui(m):
    return m["project"] == "fluid-lending" and m["chain"] == "Sui"


def _v4_lending_assets(m, params):
    # The hub lists borrowed assets too. Only IDs in lendingAssetIds earn supply grants.
    return {
        str(token["assetId"])
        for hub in params["hubs"]
        if same_token(hub["hubAddress"], m["hubAddress"])
        for token in hub["assets"]
        if str(token["assetId"]) in {str(n) for n in hub["lendingAssetIds"]}
        and same_token(token["underlyingToken"], m["assetAddress"])
    }


def _identity(m, row):
    protocol, kind = _TYPES[m["project"]]
    chain = src._CHAIN[m["chain"]]
    if _is_sui(m):
        kind = "FLUID_SUI_LENDING"
    if (row["chainId"], row["type"], row["action"], row["protocol"]["id"]) != (
        chain,
        kind,
        "LEND",
        protocol,
    ):
        return False
    asset = m["assetAddress"]
    tokens = [t["address"] for t in row["tokens"] if t["chainId"] == chain]
    if not any(same_token(token, asset) for token in tokens):
        return False
    if _is_sui(m):
        package = src._LENDING.split("::")[0]
        target = f"{package}::lending_state::FToken<{asset}>"
        return row["explorerAddress"] == package and target in tokens
    if m["project"] == "aave-v4":
        return any(_v4_lending_assets(m, c["params"]) for c in row["campaigns"] if _active(c))
    receipt = m.get("vaultAddress") or m["receiptAddress"]
    return same_token(row["explorerAddress"], receipt)


def _active(c):
    return timestamp(c["startTimestamp"]) <= time.time() < timestamp(c["endTimestamp"])


def _verify_target(m, c):
    """Every paying grant must target the same supply product as the opportunity."""
    params = c["params"]
    method = params["distributionMethodParameters"]
    settings = method["distributionSettings"]
    require(settings.get("side", "supply") == "supply")
    if _is_sui(m):
        target = src._LENDING.replace("::LendingState", "::FToken")
        require(params["targetToken"] == f"{target}<{m['assetAddress']}>")
        require(params["underlyingToken"] == settings["resolvedToken"] == m["assetAddress"])
        require(c["distributionType"] == method["distributionMethod"] == "NET_APR")
        require(settings["side"] == "supply" and settings["protocol"] == "fluidSui")
        return
    if m["project"] == "aave-v4":
        assets = _v4_lending_assets(m, params)
        require(assets)
        # MAX_APR grants use the hub list. NET_APR additionally names a single asset.
        if "AAVE_V4_NET_APR" in (method["distributionMethod"], c["distributionType"]):
            require(c["distributionType"] == method["distributionMethod"])
            require(settings["side"] == "supply")
            require(same_token(settings["hubAddress"], m["hubAddress"]))
            require(str(settings["assetId"]) in assets)
        return
    receipt = m.get("vaultAddress") or m["receiptAddress"]
    if m["project"] == "aave-v3":
        require(same_token(params["lendingToken"], receipt))
        require(
            any(
                same_token(t["tokenAddress"], receipt)
                and same_token(t["underlyingToken"], m["assetAddress"])
                for t in params["tokens"]
            )
        )
    else:
        require(same_token(params["targetToken"], receipt))
    if m["project"] == "euler-v2":
        require(_raw(params["subCampaignType"]) == 0)
        require(same_token(params["evkAddress"], receipt))
        require(same_token(params["addressAsset"], m["assetAddress"]))
    for key in ("targetToken", "resolvedToken"):
        if key in settings:
            require(same_token(settings[key], receipt))


def _verified(m, row):
    """Use the window of the paying grants, excluding scheduled successors."""
    require(_identity(m, row) and row["status"] == "LIVE" and _ID.fullmatch(row["id"]))
    active = [c for c in row["campaigns"] if _active(c)]
    grants = row["rewardsRecord"]["breakdowns"]
    by_id = {c["id"]: c for c in active}
    require(0 < len(active) == len(by_id) == len(grants) == _raw(row["liveCampaigns"]))
    require(set(by_id) == {g["campaignId"] for g in grants})
    for grant in grants:
        c = by_id[grant["campaignId"]]
        require(_ID.fullmatch(c["id"]) and c["opportunityId"] == row["id"])
        require(c["type"] == row["type"] and c["computeChainId"] == row["chainId"])
        require(c["campaignId"] == grant["onChainCampaignId"])
        require(c["rewardTokenId"] == grant["token"]["id"] == c["rewardToken"]["id"])
        require(same_token(c["rewardToken"]["address"], grant["token"]["address"]))
        require(
            c["distributionChainId"] == grant["token"]["chainId"] == c["rewardToken"]["chainId"]
        )
        require(_number(grant["value"]) >= 0)
        _verify_target(m, c)
        if _is_sui(m):
            require(grant["token"]["address"] == _SUI and grant["token"]["chainId"] == 5)
    require(src.merkl_current(row, native=m["project"] != "aave-v4"))
    return row | {
        "latestCampaignStart": max(timestamp(c["startTimestamp"]) for c in active),
        "earliestCampaignEnd": min(timestamp(c["endTimestamp"]) for c in active),
    }


def scan(markets, fetch, deadline):
    """Read page zero as well as subsequent pages. Never treat partial coverage as zero."""
    if not any(m["project"] in _TYPES for m in markets):
        return {}, 0, True
    rows, invalid = {}, set()
    complete = False
    for page in range(12):
        try:
            batch = fetch(
                f"{_API}?status=LIVE&action=LEND&campaigns=true&page={page}&items={_PAGE}",
                deadline=deadline,
                raw=True,
                max_bytes=6 << 20,
                timeout=8,
            )
            require(isinstance(batch, list) and len(batch) <= _PAGE)
            for r in batch:
                oid = r["id"]
                require(_ID.fullmatch(oid) and r["status"] == "LIVE" and r["action"] == "LEND")
                if oid in rows:
                    invalid.add(oid)
                rows[oid] = r
            if len(batch) < _PAGE:
                complete = bool(rows) and not invalid
                break
        except src.UNAVAILABLE:
            break
    found = defaultdict(list)
    for m in markets:
        if m["project"] not in _TYPES:
            continue
        for oid, row in rows.items():
            try:
                if oid not in invalid and _identity(m, row):
                    found[m["id"]].append(row)
            except src.INVALID:
                continue
    return dict(found), len(rows), complete


def _advertised(data):
    """Read the same headline the campaign page publishes. Do not derive APR from APY."""
    base, extra, total = (_number(data[k], 100000) for k in ("nativeApr", "apr", "totalApr"))
    require(extra > 0 and abs(total - base - extra) < 1e-5)
    require(abs(_number(data["aprRecord"]["cumulated"]) - extra) < 1e-5)
    (native,) = data["nativeAprRecord"]["breakdowns"]
    require(abs(_number(native["value"]) - base) < 1e-5)
    return dict(
        publicRate=round(total, 8),
        publicBase=round(base, 8),
        publicBonus=round(extra, 8),
        publicUnit="APR",
        publicSource="Merkl",
    )


def parse(m, row):
    d = _verified(m, row)
    meta = dict(opportunityId=d["id"], rewardAsOf=src.iso(timestamp(d["aprRecord"]["timestamp"])))
    if m["project"] in ("morpho-blue", "euler-v2"):
        # Preserve the published APY series for accounting. The Merkl list presents APR.
        q = src._merkl_row(m | {"merklId": d["id"]}, d)
        return q | meta | _advertised(d)
    if m["project"] == "aave-v4":
        total, apr = _number(d["totalApr"]), _number(d["apr"])
        require(abs(_number(d["aprRecord"]["cumulated"]) - apr) < 1e-5)
        require(abs(total - apr) < 1e-5 or abs(total - apr - _number(d["nativeApr"])) < 1e-5)
        meta["merklApr"] = round(total, 8)
        # A hub NET_APR can include the native rate. Aave's spoke is authoritative.
        return meta
    grants = d["rewardsRecord"]["breakdowns"]
    dates = src._campaign(
        [(g["campaignId"], d["latestCampaignStart"], d["earliestCampaignEnd"]) for g in grants]
    )
    if _is_sui(m):
        require(d["nativeAprRecord"]["breakdowns"][0]["rateConvention"] == "APR")
        require(len(grants) == 1 and _number(grants[0]["value"]) > 0)
        return meta | dates | _advertised(d)
    # Existing incentives in Aave V3 / Fluid EVM must not be added twice.
    payout = (
        m["assetAddress"]
        if m["project"] == "fluid-lending"
        else ("0x461b1d4ae26b4f4cb627c18ad85f223ef8a0dd18" if m["chain"] == "Plasma" else None)
    )
    require(payout and len(grants) == 1 and same_token(grants[0]["token"]["address"], payout))
    values = _advertised(d)
    return meta | dates | dict(checkBonus=values["publicBonus"], merklApr=values["publicRate"])


def apply(m, quote, data):
    """Join metadata to the correct rate without replacing pauses, liquidity or limits."""
    if not data:
        return
    if _is_sui(m):
        require(quote["source"] == "Fluid · Sui" and not quote.get("bonus"))
        require(abs(quote["base"] - data["publicBase"]) <= 0.10)
        # Fluid displays the lending component in whole basis points. Merkl
        # reports its own net target using a separate native observation.
        base_bps = int(quote["base"] * 100 + 1e-7)
        reward_bps = int(data["publicBonus"] * 100 + 1e-7)
        require(reward_bps > 0)
        total = (base_bps + reward_bps) / 100
        quote.update(data)
        quote.update(
            source="Fluid · Sui + Merkl",
            reserveApr=quote["base"],
            merklApr=data["publicRate"],
            publicSource="Fluid",
            publicRate=total,
            publicBase=base_bps / 100,
            publicBonus=reward_bps / 100,
            rate=total,
            base=base_bps / 100,
            bonus=reward_bps / 100,
            conditional=True,
            reward="SUI",
        )
    elif m["project"] == "aave-v4":
        require(quote["source"] == "Aave V4" and quote.get("bonus"))
        quote.update(data)
    elif "checkBonus" in data:
        require(quote.get("bonus") and abs(quote["bonus"] - data["checkBonus"]) < 0.10)
        require(quote.get("reward") == ("WXPL" if m["project"] == "aave-v3" else m["asset"]))
        require(not quote.get("bonusEnd") or quote["bonusEnd"] == data["bonusEnd"])
        quote.update({k: v for k, v in data.items() if k != "checkBonus"})


def resolve(markets, fetch, deadline):
    """Run a full market scan first. If it fails, retain the pinned direct checks."""
    found, count, complete = scan(markets, fetch, deadline)
    verified, failed, missing = {}, set(), []
    for m in markets:
        mid = m["id"]
        rows = found.get(mid, [])
        pin = m.get("merklId") or m.get("incentiveId")
        if not rows and not pin:
            continue
        if not rows and not complete:
            missing.append((m, pin))
            continue
        try:
            (row,) = rows
            verified[mid] = parse(m, row)
        except src.UNAVAILABLE:
            failed.add(mid)

    def recover(item):
        # /campaigns returns the full opportunity and its grants in a single response.
        market, oid = item
        try:
            require(_ID.fullmatch(oid))
            row = fetch(f"{_API}/{oid}/campaigns", raw=True, deadline=deadline)
            require(row["id"] == oid)
            return market["id"], parse(market, row)
        except src.UNAVAILABLE:
            return market["id"], None

    if missing:
        # Share the original deadline. A slow pin must not starve all later markets.
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix="merkl") as workers:
            for mid, offer in workers.map(recover, missing):
                if offer is None:
                    failed.add(mid)
                else:
                    verified[mid] = offer
    return (
        verified,
        failed,
        dict(
            complete=complete,
            opportunities=count,
            matched=len(found),
            matchedIds=sorted(found),
            verified=len(verified),
        ),
    )
