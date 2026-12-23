"""Direct, read-only sources with a fixed set of URLs and identity checks.

Each batch receives only records from the shipped catalogue. A public campaign
says nothing about a particular account's eligibility. A malformed record
cannot invalidate the other independently identified markets in the batch.
"""

from __future__ import annotations

import base64
import json
import math
import re
import time
import zlib
from datetime import datetime, timezone
from http.client import HTTPException

_CHAIN = {
    "Ethereum": 1,
    "Avalanche": 43114,
    "Base": 8453,
    "Arc": 5042,
    "Arbitrum": 42161,
    "Plasma": 9745,
    "Solana": "solana",
    "Monad": 143,
    "Robinhood Chain": 4663,
    "Stable Mainnet": 988,
    "Sui": 5,
}
_MERKL_REWARDS = {
    (4663, "0x4377416ec0ccc830664b78d741e9672b8aa00786"): "steakUSDG",
    (42161, "0x418716f477ac68e23a8ad74ca8e318a6d0dd7d25"): "ARB",
    (8453, "0xa0d7a0d7f0a3ce1336b90def568fa83b2db157a8"): "USDC",
    (8453, "0xbaa5cc21fd487b8fcc2f632f3f4e8d37262a0842"): "MORPHO",
    (143, "0x3bd359c1119da7da1d913d1c4d2b7c461115433a"): "WMON",
}
_ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
INVALID = (KeyError, TypeError, ValueError, AttributeError, OverflowError, IndexError)
UNAVAILABLE = INVALID + (OSError, HTTPException, EOFError, RecursionError, zlib.error)


def require(ok):
    if not ok:
        raise ValueError("unverified provider data")


def same_token(left, right):
    """Only case-fold exact EVM addresses. Sui types and Solana mints are case sensitive."""
    if not isinstance(left, str) or not isinstance(right, str):
        return False
    return left.lower() == right.lower() if _ADDRESS.fullmatch(right) else left == right


def _number(value, maximum=1e16):
    # The primary sources return decimal strings, including 18-decimal raw amounts.
    if isinstance(value, str):
        require(0 < len(value) <= 80 and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value))
        value = float(value)
    require(type(value) in (float, int) and 0 <= value <= maximum and math.isfinite(value))
    return value


def _raw(value):
    require(type(value) is int or (isinstance(value, str) and re.fullmatch(r"[0-9]{1,78}", value)))
    n = int(value)
    require(0 <= n < 2**256)
    return n


def timestamp(value):
    """Accept ISO timestamps with an explicit zone, Unix seconds or milliseconds."""
    if isinstance(value, str) and not value.isdecimal():
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        require(stamp.tzinfo is not None)
        return stamp.timestamp()
    numeric = _number(value, 10**13)
    return numeric / 1000 if numeric > 10**12 else numeric


def iso(stamp=None):
    return (
        datetime.fromtimestamp(time.time() if stamp is None else stamp, timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def fresh(value):
    try:
        return -300 <= time.time() - timestamp(value) <= 3 * 3600
    except INVALID + (OSError,):
        return False


def _quote(source, unit, base, bonus=0, reward="", **details):
    rate = _number(base + bonus, 100000)
    return dict(
        source=source,
        at=iso(),
        unit=unit,
        rate=round(rate, 8),
        base=round(base, 8),
        bonus=round(bonus, 8),
        conditional=bool(bonus),
        reward=reward if bonus else "",
        snapshot=False,
        days=0,
        **details,
    )


def _balances(volume, available, source):
    require(_number(available) <= _number(volume))
    return dict(volume=round(volume, 2), available=round(available, 2), liquiditySource=source)


def _campaign(items):
    """Never extend a combined bonus past the first component's end time."""
    if not items:
        return {}
    identifiers = sorted(ident for ident, start, end in items)
    require(len(set(identifiers)) == len(items))
    campaign = ",".join(identifiers)
    require(len(campaign) <= 200)
    result = dict(campaignId=campaign, bonusEnd=iso(min(end for ident, start, end in items)))
    if all(start is not None for ident, start, end in items):
        result["bonusStart"] = iso(max(start for ident, start, end in items))
    return result


# Batch all supported V4 reserves in one read. A hub can have several spokes
# with the same underlying and different rewards or deposit restrictions.
_AAVE_FIELDS = """
fragment Earn on Reserve {
  id chain { chainId } spoke { address }
  asset {
    hub { address } underlying { address }
    summary {
      supplied { exchange(currency: USD) { value } }
      availableLiquidity { exchange(currency: USD) { value } }
    }
  }
  status { frozen paused } canSupply
  summary {
    supplyApy { value }
    rewards {
      __typename
      ... on MerklSupplyReward {
        id extraApy { value } payoutToken { address } startDate endDate
      }
    }
  }
}
"""


def _reserve_id(m):
    key = f"{_CHAIN[m['chain']]}::{m['spokeAddress']}::{m['reserveIndex']}"
    return base64.b64encode(key.encode()).decode()


def _aave_row(m, row):
    asset, status = row["asset"], row["status"]
    require(row["id"] == _reserve_id(m) and row["chain"]["chainId"] == _CHAIN[m["chain"]])
    require(same_token(row["spoke"]["address"], m["spokeAddress"]))
    require(same_token(asset["hub"]["address"], m["hubAddress"]))
    require(same_token(asset["underlying"]["address"], m["assetAddress"]))
    require(all(type(v) is bool for v in (status["paused"], status["frozen"], row["canSupply"])))
    hub = asset["summary"]
    volume = _number(hub["supplied"]["exchange"]["value"])
    available = _number(hub["availableLiquidity"]["exchange"]["value"])
    base = _number(row["summary"]["supplyApy"]["value"], 1000) * 100
    campaigns, rewards, bonus = [], [], 0
    for incentive in row["summary"]["rewards"]:
        if incentive["__typename"] != "MerklSupplyReward":
            continue
        start, end = timestamp(incentive["startDate"]), timestamp(incentive["endDate"])
        value = _number(incentive["extraApy"]["value"], 1000) * 100
        if not value or not start <= time.time() < end:
            continue
        key = incentive["id"]
        require(isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9._:-]+", key))
        payout = incentive["payoutToken"]["address"]
        require(_ADDRESS.fullmatch(payout))
        if same_token(payout, m["assetAddress"]):
            name = m["asset"]
        elif (
            m["chain"] == "Avalanche"
            and payout.lower() == "0x9a5926fd88f747c357738b1e82afb46ab80f0a6b"
        ):
            name = "USAT"
        else:
            name = payout[:8] + "…" + payout[-4:]
        if name not in rewards:
            rewards.append(name)
        campaigns.append((key, start, end))
        bonus += value
    return _quote(
        "Aave V4",
        "APY",
        base,
        bonus,
        " + ".join(rewards),
        frozen=status["paused"] or status["frozen"],
        supplyUnavailable=not row["canSupply"] or status["frozen"] or status["paused"],
        withdrawPaused=status["paused"],
        **_balances(volume, 0 if status["paused"] else available, "Aave V4 Hub"),
        **_campaign(campaigns),
    )


def _aave(markets, fetch, deadline):
    selections = [
        f"r{i}: reserve(request: {{query: {{reserveId:{json.dumps(_reserve_id(m))}}}}}) {{ ...Earn }}"
        for i, m in enumerate(markets)
    ]
    query = "query Erebor { " + " ".join(selections) + " } " + _AAVE_FIELDS
    rows = fetch(
        "https://api.aave.com/graphql",
        payload={"query": query},
        deadline=deadline,
        timeout=12,
    )
    return _collect(markets, lambda i, m: _aave_row(m, rows[f"r{i}"]))


def merkl_current(data, *, native=True):
    """DAY timestamps identify a UTC bucket. A momentary quote still has a 3 h TTL."""
    keys = ["aprRecord", "rewardsRecord"] + (["nativeAprRecord"] if native else [])
    stamps = [timestamp(data[k]["timestamp"]) for k in keys]
    grants = data["rewardsRecord"]["breakdowns"]
    if not any(g.get("grain") == "DAY" for g in grants):
        return all(fresh(t) for t in stamps)
    day = int(time.time() // 86400) * 86400
    return all(t == day for t in stamps) and all(
        g.get("grain") == "DAY" and timestamp(g["timestamp"]) == day for g in grants
    )


def _merkl_row(m, data):
    """These identified campaigns have APY-denominated native interest.

    The API's field named 'nativeApr' contains APY for this vault. Select the
    *published* APY total only if its convention and components reconcile.
    """
    chain = _CHAIN[m["chain"]]
    require(data["id"] == m["merklId"] and data["chainId"] == chain)
    protocol = {"morpho-blue": "morpho", "euler-v2": "euler"}[m["project"]]
    require(data["protocol"]["id"] == protocol and data["action"] == "LEND")
    require(data["type"] == ("EULER" if protocol == "euler" else "ERC20LOGPROCESSOR"))
    receipt = m.get("vaultAddress") or m["receiptAddress"]
    require(same_token(data["explorerAddress"], receipt))
    suffix = "whitelist_campaign" if m.get("merklWhitelist") else ""
    require(data["identifier"].lower() == receipt.lower() + suffix)
    require(
        any(
            t["chainId"] == chain and same_token(t["address"], m["assetAddress"])
            for t in data["tokens"]
        )
    )
    require(data["status"] == "LIVE" and _raw(data["liveCampaigns"]) > 0)
    require(
        timestamp(data["latestCampaignStart"])
        <= time.time()
        < timestamp(data["earliestCampaignEnd"])
    )
    require(merkl_current(data))
    (native,) = data["nativeAprRecord"]["breakdowns"]
    require(native["rateConvention"] == "APY")
    base = _number(data["nativeApr"], 100000)
    bonus = _number(data["apy"], 100000)
    total = _number(data["totalApy"], 100000)
    require(abs(_number(native["value"]) - base) < 1e-5)
    require(bonus > 0 and abs(total - base - bonus) < 1e-5)
    campaigns, payouts = [], []
    for item in data["rewardsRecord"]["breakdowns"]:
        if not _number(item["value"]):
            continue
        token = item["token"]
        require(token["chainId"] == chain and token["type"] == "TOKEN")
        if same_token(token["address"], m["assetAddress"]):
            name = m["asset"]
        else:
            name = _MERKL_REWARDS[chain, token["address"].lower()]
        if name not in payouts:
            payouts.append(name)
        require(re.fullmatch(r"[0-9]+", item["campaignId"]))
        campaigns.append(
            (
                item["campaignId"],
                timestamp(data["latestCampaignStart"]),
                timestamp(data["earliestCampaignEnd"]),
            )
        )
    require(campaigns)
    require(len(data["rewardsRecord"]["breakdowns"]) == _raw(data["liveCampaigns"]))
    return _quote(
        "Merkl",
        "APY",
        base,
        bonus,
        " + ".join(sorted(payouts)),
        volume=_number(data["tvl"]) if protocol == "morpho" else None,
        available=None,
        **_campaign(campaigns),
    )


def _fluid_tokens(key, fetch, deadline):
    """Fetch the complete lending list, including rewards outside totalRate."""
    if key == "solana":
        rows = fetch(
            "https://api.solana.fluid.io/v1/main/lending/tokens", raw=True, deadline=deadline
        )
    else:
        require(type(key) is int and key in {1, 42161, 8453, 9745})
        rows = fetch(f"https://api.fluid.instadapp.io/v2/lending/{key}/tokens", deadline=deadline)
    require(isinstance(rows, list) and rows)
    return rows


# Reward display names come from a local mint / chain match, never a ticker alone.
_FLUID_PAYOUTS = {
    (1, "0x6f40d4a6237c257fff2db00fa0510deeecd303eb"): "FLUID",
    ("solana", "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"): "JUP",
}


def _fluid_grants(m, row):
    """Distinguish Fluid's own Merkle programs from external supply campaigns."""
    chain = _CHAIN[m["chain"]]
    grants = {}
    now = time.time()
    for reward in row.get("rewards", []):
        if reward.get("type") == "borrow":
            continue
        end = timestamp(reward["endTime"])
        start = timestamp(reward["startTime"]) if reward.get("startTime") is not None else None
        if end <= now or (start is not None and start > now):
            continue
        rate = _raw(reward["rate"])
        if not rate:
            continue
        token, meta = reward["token"], reward.get("metadata", {})
        require(str(token["chainId"]) == str(chain))
        require(meta.get("restricted", False) is False)
        address = token["address"]
        if same_token(address, m["assetAddress"]):
            name = m["asset"]
        else:
            mint = address if chain == "solana" else address.lower()
            name = _FLUID_PAYOUTS.get((chain, mint))
            require(name is not None)
        # Fluid's documented Merkle examples omit "type" on the lend endpoint.
        # A separate program may pay the same token for the same end date.
        if reward.get("rewardType") == "merkle":
            require(reward.get("type", "supply") == "supply")
            program = meta["merkle"]["programId"]
            require(re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", program))
            ident = "merkle-" + program
        else:
            require(reward["type"] == "supply")
            # No program ID. Two contradictory offers in one token are ambiguous.
            ident = "supply-" + name
        grant = (rate, name, start, end)
        require(grants.setdefault(ident, grant) == grant)
    bonus = sum(g[0] for g in grants.values()) / 100
    payouts = " + ".join(sorted({g[1] for g in grants.values()}))
    dates = _campaign([(key, g[2], g[3]) for key, g in grants.items()])
    return bonus, payouts, dates


def _fluid_row(m, rows, *, strict=True):
    """ERC-4626 fTokens and Solana jlTokens report their native rates in bps."""
    chain = _CHAIN[m["chain"]]
    source = "Jupiter Lend" if chain == "solana" else "Fluid"
    (row,) = [
        item
        for item in rows
        if isinstance(item, dict) and same_token(item.get("address"), m["receiptAddress"])
    ]
    asset = row["asset"]
    require(str(asset["chainId"]) == str(chain))
    require(same_token(row["assetAddress"], m["assetAddress"]))
    require(same_token(asset["address"], m["assetAddress"]))
    require(asset["decimals"] == m["decimals"] and fresh(asset["updatedAt"]))
    price = _number(asset["price"])
    require(price > 0)
    usd = price / 10 ** m["decimals"]
    gross = _raw(row["totalAssets"]) * usd
    free = _raw(row["liquiditySupplyData"]["withdrawable"]) * usd
    # rewardsRate is intrinsic and already included in totalRate.
    base, embedded = _raw(row["supplyRate"]), _raw(row["rewardsRate"])
    require(base + embedded == _raw(row["totalRate"]))
    native = _quote(
        source,
        "APR",
        (base + embedded) / 100,
        intrinsicReward=embedded / 100,
        **_balances(gross, free, source),
    )
    try:
        bonus, reward, dates = _fluid_grants(m, row)
        require(native["base"] + bonus <= 100000)
    except INVALID:
        if strict:
            raise
        # Preserve the separately verified APR while marking incomplete rewards.
        return native | dict(bonus=None, bonusUnverified=True)
    return (
        native
        | dates
        | dict(
            rate=round(native["base"] + bonus, 8),
            bonus=bonus,
            conditional=bool(bonus),
            reward=reward,
        )
    )


def fluid_candidates(chain, markets, rows, issues):
    """Review unlisted stablecoin-like receipts from the same provider response."""
    candidates = []
    key = _CHAIN[chain]
    for index, row in enumerate(rows):
        if len(candidates) >= 64:
            break
        try:
            receipt = row["address"]
            if any(same_token(receipt, m["receiptAddress"]) for m in markets):
                continue
            asset = row["asset"]
            symbol = asset["symbol"]
            # Capture any new stablecoin-like symbol regardless of catalogue membership.
            require(isinstance(symbol, str) and 0 < len(symbol) <= 32)
            name = symbol.upper()
            if not ("USD" in name or "EUR" in name or name in {"GHO", "DAI"}):
                continue
            require(str(asset["chainId"]) == str(key))
            require(type(asset["decimals"]) is int and 0 <= asset["decimals"] <= 36)
            for address in (asset["address"], receipt):
                if key == "solana":
                    require(re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}", address))
                else:
                    require(_ADDRESS.fullmatch(address))
            candidate = dict(
                chain=chain,
                asset=symbol,
                assetAddress=asset["address"],
                receiptAddress=receipt,
                decimals=asset["decimals"],
            )
            quote = _fluid_row(candidate, rows, strict=False)
            candidates.append(
                dict(
                    **candidate,
                    receiptSymbol=row.get("symbol"),
                    providerAssetId=asset.get("coingeckoId"),
                    liquidityId=row.get("liquidityId"),
                    quote=quote,
                )
            )
            if quote.get("bonusUnverified"):
                issues.append(receipt + " incomplete rewards")
        except INVALID:
            issues.append(f"unverified provider row {index}")
    return candidates


# Sui state, coin type and reserve binding are checked independently.
_LENDING = "0xc63078660d7e3ed001e565b8bd7e2e6eb7313ef809051165cda901621e1db842::lending_state::LendingState"
_RESERVE = (
    "0x03dbce0f4cbd6325ca81414cc63a82f35e32bb941610b9120fab0997bc70daa3::reserve::TokenReserve"
)
_SUI = """
query Erebor($keys: [ObjectKey!]!) {
  multiGetObjects(keys: $keys) { asMoveObject { contents { type { repr } json } } }
}
"""


def _sui_row(m, data, price=None):
    state, reserve = data["multiGetObjects"]

    def fields(row, kind, address):
        item = row["asMoveObject"]["contents"]
        require(item["type"]["repr"] == f"{kind}<{m['assetAddress']}>")
        require(item["json"]["id"] == address)
        return item["json"]

    state = fields(state, _LENDING, m["receiptAddress"])
    reserve = fields(reserve, _RESERVE, m["reserveAddress"])
    require(state["reserve_id"] == reserve["id"] and state["rewards_writer"] is None)
    require(fresh(reserve["last_update_timestamp"]["pos0"]))
    pause = reserve["pause"]
    require(type(pause["supply"]) is bool and type(pause["withdraw"]) is bool)
    supply = _raw(reserve["total_supply_with_interest"]) * _raw(reserve["supply_exchange_price"])
    debt = _raw(reserve["total_borrow_with_interest"]) * _raw(reserve["borrow_exchange_price"])
    fee = _raw(reserve["fee"]) / 10000
    require(0 <= fee <= 1 and supply > 0)
    apr = (_raw(reserve["borrow_rate"]) / 100) * (debt / supply) * (1 - fee)
    balances = {"volume": None, "available": None}
    if price is not None:
        scale = price / 10 ** m["decimals"]
        gross = _raw(state["supply"]["value"]) * _raw(state["liquidity_exchange_price"]) / 1e12
        # Idle reserve cash is only an upper bound on the market's exits.
        liquid = 0 if pause["withdraw"] else min(gross, _raw(reserve["vault"]))
        balances = _balances(gross * scale, liquid * scale, "Sui GraphQL")
    return _quote(
        "Fluid · Sui",
        "APR",
        apr,
        frozen=pause["supply"],
        withdrawPaused=pause["withdraw"],
        **balances,
    )


def _sui_price(m, fetch, deadline):
    token = "sui:" + m["assetAddress"]
    require(re.fullmatch(r"sui:0x[0-9a-f]{64}::usdc::USDC", token))
    raw = fetch("https://coins.llama.fi/prices/current/" + token, raw=True, deadline=deadline)
    price = raw["coins"][token]
    require(price["symbol"] == m["asset"] and price["decimals"] == m["decimals"])
    require(fresh(price["timestamp"]) and _number(price["price"]) > 0)
    return _number(price["price"])


def _collect(markets, parse):
    results = {}
    for i, m in enumerate(markets):
        try:
            results[m["id"]] = parse(i, m)
        except INVALID:
            continue
    return results


# V3 supplies a linear APR via DefiLlama. Verify the reserve's operational
# flags directly, without mixing Aave's compounded APY into that series.
_V3 = """
query Markets($input: MarketsRequest!) {
  markets(request: $input) {
    address chain { chainId }
    reserves { underlyingToken { address } isFrozen isPaused aToken { address } supplyInfo { apy { value } } }
  }
}
"""


def _aave_v3(markets, fetch, deadline):
    chains = sorted({_CHAIN[m["chain"]] for m in markets})
    data = fetch(
        "https://api.v3.aave.com/graphql",
        deadline=deadline,
        payload={"query": _V3, "variables": {"input": {"chainIds": chains}}},
    )

    def status(i, m):
        (pool,) = [
            r
            for r in data["markets"]
            if r["chain"]["chainId"] == _CHAIN[m["chain"]]
            and same_token(r["address"], m["poolAddress"])
        ]
        (row,) = [
            r
            for r in pool["reserves"]
            if same_token(r["underlyingToken"]["address"], m["assetAddress"])
            and same_token(r["aToken"]["address"], m["receiptAddress"])
        ]
        require(type(row["isFrozen"]) is bool and type(row["isPaused"]) is bool)
        flags = {"frozen": row["isFrozen"] or row["isPaused"], "withdrawPaused": row["isPaused"]}
        if row.get("supplyInfo"):
            flags["siteBaseApy"] = round(_number(row["supplyInfo"]["apy"]["value"], 1000) * 100, 8)
        return flags

    results = _collect(markets, status)
    return _with_dates(markets, results, fetch, deadline)


def _with_dates(markets, results, fetch, deadline):
    # A missing campaign schedule must not suppress an independently verified
    # pause, shorten an unrelated incentive, or add a second bonus.
    for m in markets:
        data = results.get(m["id"])
        if not m.get("incentiveId") or data is None:
            continue
        try:
            dates = _incentive_dates(m, fetch, deadline)
            if m["project"] == "fluid-lending" and dates["bonusEnd"] != data.get("bonusEnd"):
                continue
            data.update(dates)
        except UNAVAILABLE:
            pass
    return results


def _incentive_dates(m, fetch, deadline):
    """Attach dates only. The token incentive is already in the rate feed."""
    protocol, kind, payout = {
        ("aave-v3", "Plasma"): (
            "aave",
            "AAVE_NET_LENDING",
            "0x461b1d4ae26b4f4cb627c18ad85f223ef8a0dd18",
        ),
        ("fluid-lending", "Ethereum"): ("fluid", "ERC20LOGPROCESSOR", m["assetAddress"]),
    }[m["project"], m["chain"]]
    chain = _CHAIN[m["chain"]]
    require(re.fullmatch(r"[0-9]{1,20}", m["incentiveId"]))
    value = fetch(
        "https://api.merkl.xyz/v4/opportunities/" + m["incentiveId"], raw=True, deadline=deadline
    )
    require(value["id"] == m["incentiveId"] and value["chainId"] == chain)
    require(value["type"] == kind and value["protocol"]["id"] == protocol)
    require(same_token(value["explorerAddress"], m["receiptAddress"]) and value["action"] == "LEND")
    require(value["status"] == "LIVE" and _raw(value["liveCampaigns"]) == 1)
    start, end = timestamp(value["latestCampaignStart"]), timestamp(value["earliestCampaignEnd"])
    require(start <= time.time() < end)
    require(all(fresh(value[key]["timestamp"]) for key in ("aprRecord", "rewardsRecord")))
    (grant,) = [item for item in value["rewardsRecord"]["breakdowns"] if _number(item["value"])]
    token = grant["token"]
    require(token["type"] == "TOKEN" and token["chainId"] == chain)
    require(same_token(token["address"], payout))
    require(re.fullmatch(r"[0-9]+", grant["campaignId"]))
    return _campaign([(grant["campaignId"], start, end)])


def _suilend_interest(row):
    """Suilend SDK, calculateDepositAprPercent. The rate curve uses gross supply."""
    config = row["config"]["element"]
    knots = list(base64.b64decode(config["interest_rate_utils"], validate=True))
    rates = [_raw(v) / 100 for v in config["interest_rate_aprs"]]
    require(len(knots) == len(rates) and knots[0] == 0 and knots[-1] == 100)
    require(all(a < b for a, b in zip(knots, knots[1:])))
    debt = _raw(row["borrowed_amount"]["value"]) / 1e18
    total = debt + _raw(row["available_amount"])
    spread = _raw(config["spread_fee_bps"]) / 10000
    require(total > 0 and 0 <= spread <= 1)
    use = min(100, 100 * debt / total)
    for i in range(1, len(knots)):
        if use <= knots[i]:
            weight = (use - knots[i - 1]) / (knots[i] - knots[i - 1])
            borrow = rates[i - 1] + (rates[i] - rates[i - 1]) * weight
            return borrow * use / 100 * (1 - spread)
    raise ValueError("invalid curve")


def _suilend_rate(row, deposits, active, prices):
    # cToken supply determines each share's value. Rewards go only to
    # shares registered with the deposit manager, never to borrow shares.
    base = _suilend_interest(row)
    asset = row["coin_type"]
    price, decimals = prices[asset]
    require(decimals == row["mint_decimals"] and price > 0)
    value = deposits / 1e18 / 10**decimals * price
    require(value > 0)
    cash = _raw(row["available_amount"]) / 10**decimals * price
    pieces = []
    if active:
        total = _raw(row["ctoken_supply"])
        shares = _raw(row["deposits_pool_reward_manager"]["total_shares"])
        require(0 < shares <= total)
        for g in active:
            reward_price, scale = prices[g["coin_type"]]
            duration = timestamp(g["end_time_ms"]) - timestamp(g["start_time_ms"])
            require(reward_price > 0 and duration > 0)
            reward = _raw(g["total_rewards"]) / 10**scale * reward_price
            pieces.append(round(100 * reward * 31536000 / duration / (value * shares / total), 8))
    return _quote(
        "Suilend",
        "APR",
        base,
        sum(pieces),
        rewardParts=pieces,
        **_balances(value, min(cash, value), "Sui GraphQL"),
    )


def _suilend_prices(raw, addresses, markets, fetch, deadline):
    prices = {}
    has_curve = False
    for i, address in enumerate(addresses):
        try:
            pool = raw["multiGetObjects"][i]["asMoveObject"]["contents"]["json"]
            require(pool["id"] == address)
            for r in pool["reserves"]:
                has_curve |= "interest_rate_utils" in r["config"]["element"]
                if fresh(r.get("price_last_update_timestamp_s")):
                    price = _raw(r["price"]["value"]) / 1e18
                    decimals = _raw(r["mint_decimals"])
                    if price > 0 and decimals <= 24:
                        prices[r["coin_type"]] = (price, decimals)
        except INVALID:
            continue
    # Only ask for known assets. Never place a response-supplied string in a URL.
    allowed = {m["assetAddress"]: m["decimals"] for m in markets}
    allowed.update(
        {
            "0x83556891f4a0f233ce7b05cfe7f957d4020492a34f5405b2cb9377d060bef4bf::spring_sui::SPRING_SUI": 9,
            "0xe1b45a0e641b9955a20aa0ad1c1f4ad86aad8afb07296d4085e349a50e90bdca::blue::BLUE": 9,
        }
    )
    missing = [k for k in allowed if k[2:] not in prices]
    if missing and has_curve:
        try:
            data = fetch(
                "https://coins.llama.fi/prices/current/" + ",".join("sui:" + k for k in missing),
                raw=True,
                deadline=deadline,
            )
            for addr in missing:
                c = data["coins"].get("sui:" + addr)
                if (
                    c
                    and fresh(c["timestamp"])
                    and c["decimals"] == allowed[addr]
                    and _number(c["price"]) > 0
                ):
                    prices[addr[2:]] = (float(c["price"]), allowed[addr])
        except UNAVAILABLE:
            pass
    return prices


def _suilend(markets, fetch, deadline):
    addresses = sorted({m["poolAddress"] for m in markets})
    raw = fetch(
        "https://graphql.mainnet.sui.io/graphql",
        deadline=deadline,
        payload={"query": _SUI, "variables": {"keys": [{"address": a} for a in addresses]}},
        max_bytes=2 << 20,
    )

    prices = _suilend_prices(raw, addresses, markets, fetch, deadline)

    def status(i, m):
        index = addresses.index(m["poolAddress"])
        pool = raw["multiGetObjects"][index]["asMoveObject"]["contents"]["json"]
        require(pool["id"] == m["poolAddress"])
        (row,) = [v for v in pool["reserves"] if v["id"] == m["reserveAddress"]]
        require(
            "0x" + row["coin_type"] == m["assetAddress"] and row["lending_market_id"] == pool["id"]
        )
        config = row["config"]["element"]
        # Limits are in raw token units and whole USD. Debts and fees use
        # WAD precision. A stale oracle cannot establish that a USD cap is full.
        wad = 10**18
        deposits = (
            _raw(row["available_amount"]) * wad
            + _raw(row["borrowed_amount"]["value"])
            - _raw(row["unclaimed_spread_fees"]["value"])
        )
        require(deposits >= 0 and row["mint_decimals"] == m["decimals"])
        usd_limit = _raw(config["deposit_limit_usd"])
        paused = deposits >= _raw(config["deposit_limit"]) * wad or not usd_limit
        if fresh(row["price_last_update_timestamp_s"]):
            usd_price = _raw(row["price"]["value"])
            require(usd_price > 0)
            paused = (
                paused or deposits * usd_price >= usd_limit * 10 ** row["mint_decimals"] * wad**2
            )
        tokens, grants, active = set(), [], []
        manager = row["deposits_pool_reward_manager"]
        for grant in manager["pool_rewards"]:
            if grant and timestamp(grant["start_time_ms"]) <= time.time() < timestamp(
                grant["end_time_ms"]
            ):
                require(re.fullmatch(r"0x[0-9a-f]{64}", grant["id"]))
                require(grant["pool_reward_manager_id"] == manager["id"])
                if not _raw(grant["total_rewards"]):
                    continue
                grants.append(
                    (
                        grant["id"],
                        timestamp(grant["start_time_ms"]),
                        timestamp(grant["end_time_ms"]),
                    )
                )
                active.append(grant)
                tokens.add("0x" + grant["coin_type"])
        result = dict(supplyUnavailable=paused, supplyTokens=tokens, **_campaign(grants))
        if "interest_rate_utils" in config:
            try:
                result["directRate"] = _suilend_rate(row, deposits, active, prices)
            except INVALID:
                result["bonusUnverified"] = bool(active)
        return result

    return _collect(markets, status)


def _kamino_rate(row, market, vault):
    """A vault's gross rate and a borrower's rewards are never depositor yield."""
    require(row.get("managedFarmRewardsUnknown") is False)
    if vault:
        rates = row["apy"]
        base = _number(rates["base"]["net"]) + _number(rates["autoCompounding"])
        reward = _number(rates["farmIncentives"]) + _number(rates["reservesIncentives"])
        grants = row["farmRewards"] + row["managedReserveFarmRewards"]
    else:
        rates = row["supplyApyBreakdown"]
        base = _number(rates["lending"]) + _number(rates["underlying"])
        reward = _number(rates["incentives"]) + _number(rates["seasonRewards"])
        grants = row["supplyRewardApys"]
    total = _number(rates["total"], 1000)
    require(abs(base + reward - total) < 1e-7)
    token = ""
    if (
        reward
        and grants
        and all(same_token(g["rewardToken"], market["assetAddress"]) for g in grants)
    ):
        token = market["asset"]
    return _quote("Kamino", "APY", base * 100, reward * 100, token)


def _kamino(markets, fetch, deadline, vault):
    """Verify the reserve or kVault and use its public cash and deposit limits."""
    if vault:
        path = "/kvaults/vaults/batch/stats"
    else:
        pools = sorted({m["poolAddress"] for m in markets})
        require(all(re.fullmatch("[a-zA-Z0-9]{32,44}", addr) for addr in pools))
        path = "/reserves/batch/stats?market=" + ",".join(pools)
    raw = fetch("https://api.kamino.finance" + path, raw=True, deadline=deadline, max_bytes=4 << 20)

    def balances(i, m):
        row = raw[m["receiptAddress"] if vault else m["reserveAddress"]]
        require(same_token(row["token"], m["assetAddress"]) and row["oracleStatus"] == "live")
        conflict = False
        if vault:
            total = _number(row["holdings"]["availableUsd"]) + _number(
                row["holdings"]["investedUsd"]
            )
            free = _number(row["instantLiquidityUsd"])
            remaining = row["remainingDepositCapacityUsd"]
            blocked = remaining is not None and _number(remaining) == 0
        else:
            require(
                row["rateType"] == "variable"
                and row["fixedTerm"] is None
                and row["debtMaturityTimestamp"] is None
            )
            blocked = row["status"] != "Active" or _number(row["totalSupply"]) >= _number(
                row["depositLimit"]
            )
            total = _number(row["totalSupplyUsd"])
            free = _number(row["liquidityAvailableUsd"])
            usable = _number(row["actualAvailableLiquidityUsd"])
            conflict = bool(usable) != bool(free)
            free = min(free, usable)
        result = dict(supplyUnavailable=blocked, **_balances(total, free, "Kamino"))
        if conflict:
            # Available balances disagree. Preserve the published deposit rate
            # while blocking withdrawal assumptions and marking this for retry.
            result.update(available=None, statusUnverified=True)
        if ("apy" if vault else "supplyApyBreakdown") in row:
            try:
                result["directRate"] = _kamino_rate(row, m, vault)
            except INVALID:
                result["bonusUnverified"] = True
        return result

    return _collect(markets, balances)


def _euler(markets, fetch, deadline):
    """Published labels describe vault discovery, not an on-chain pause."""
    (chain,) = {_CHAIN[m["chain"]] for m in markets}
    addresses = sorted(m["receiptAddress"].lower() for m in markets)
    require(all(_ADDRESS.fullmatch(addr) for addr in addresses))
    url = f"https://app.euler.finance/api/public/metadata?chainId={chain}&addresses=" + ",".join(
        addresses
    )
    raw = fetch(url, raw=True, deadline=deadline)

    def status(i, m):
        (row,) = [v for addr, v in raw.items() if same_token(addr, m["receiptAddress"])]
        require(row["chainId"] == chain and row["type"] == "evk")
        require(
            same_token(row["address"], m["receiptAddress"])
            and same_token(row["asset"]["address"], m["assetAddress"])
        )
        require(type(row["deprecated"]) is bool)
        return {"deprecated": row["deprecated"]}

    return _collect(markets, status)


_COMPOUND = "https://v3-api.compound.xyz/market/all-networks/all-contracts/"
# https://www.comp.xyz/t/8337 · Season 2, Ethereum V3 lending only.
# The claim window for Season 1 overlaps Season 2 but earns no new rewards.
_COMP_START = timestamp("2026-12-07T22:36:35Z")
_COMP_END = timestamp("2027-03-07T22:36:23Z")
_COMP_DAILY = {
    "0xc3d688b66703497daa19211eedff47f25384cdc3": 55,  # USDC
    "0x3afdc9bca9213a35503b077a6072f3d0d5ab0840": 30,  # USDT
}


def _comet(m, rows):
    # The same proxy address can exist on another chain (Arbitrum USDC vs Base USDbC).
    (row,) = [
        r
        for r in rows
        if isinstance(r, dict)
        and type(r.get("chain_id")) is int
        and r["chain_id"] == _CHAIN[m["chain"]]
        and isinstance(r.get("comet"), dict)
        and same_token(r["comet"].get("address"), m["receiptAddress"])
    ]
    require(row["status"] == "success")
    return row


def _compound_row(m, summaries, rewards):
    row = _comet(m, summaries)
    symbol = "USD₮0" if m["asset"] == "USDT0" else m["asset"]
    require(row["is_institutional"] is False and row["display_name"] == symbol)
    require(row["deployment_key"] == m["feedSymbol"].lower())
    base = _number(row["supply_apr"], 1000) * 100
    supply, borrowed = _number(row["total_supply_value"]), _number(row["total_borrow_value"])
    require(supply > 0 and borrowed <= supply)
    details = _balances(supply, supply - borrowed, "Compound III")
    details["frozen"] = m["status"] == "paused"
    try:
        info = _comet(m, rewards)
        require(same_token(info["base_asset"]["address"], m["assetAddress"]))
        require(info["base_asset"]["symbol"] == symbol)
        require(same_token(info["comet_rewards"]["address"], row["comet"]["rewards"]))
        # Legacy on-chain rewards were disabled. Never stack a new native
        # distribution on the season estimate or use the borrowing incentive.
        require(_number(info["earn_rewards_apr"]) == 0)
        require(_COMP_START <= time.time() < _COMP_END)
        if row["chain_id"] != 1:
            return _quote("Compound III", "APR", base, **details)
        token = info["reward_asset"]
        require(token["symbol"] == "COMP" and token["decimals"] == 18)
        require(same_token(token["address"], "0xc00e94Cb662C3520282E6f5717214004A7f26888"))
        price = _number(token["price"])
        require(price > 0)
        daily = _COMP_DAILY[m["receiptAddress"].lower()]
        bonus = daily * price * 365 * 100 / supply
        return _quote(
            "Compound III",
            "APR",
            base,
            bonus,
            "COMP",
            **details,
            **_campaign([("compound-s2-" + row["deployment_key"], _COMP_START, _COMP_END)]),
        )
    except INVALID:
        quote = _quote("Compound III", "APR", base, **details)
        quote.update(bonus=None, bonusUnverified=True)
        return quote


def _compound(markets, fetch, deadline):
    summaries = fetch(_COMPOUND + "summary", raw=True, deadline=deadline)
    require(isinstance(summaries, list))
    try:
        rewards = fetch(_COMPOUND + "rewards/dapp-data", raw=True, deadline=deadline)
        require(isinstance(rewards, list))
    except UNAVAILABLE:
        rewards = []
    return _collect(markets, lambda i, m: _compound_row(m, summaries, rewards))


def is_supplement(key):
    return key in ("suilend", "aave-v3", "kamino-reserves", "kamino-vault") or str(key).startswith(
        "euler-"
    )


def groups(markets):
    """Select only trusted integrations, independent of UI links or user settings."""
    batches = {}
    for m in markets:
        if m["project"] == "euler-v2":
            # An Euler market can also have an independently sourced Merkl rate.
            batches.setdefault(f"euler-{_CHAIN[m['chain']]}", []).append(m)
        if m["project"] == "aave-v4":
            key = "aave"
        elif m["project"] in ("aave-v3", "suilend", "compound-v3"):
            key = m["project"]
        elif m["project"] == "kamino-lend":
            key = "kamino-reserves" if m.get("reserveAddress") else "kamino-vault"
        elif m["project"] == "fluid-lending":
            key = "sui" if m["chain"] == "Sui" else _CHAIN[m["chain"]]
        elif m["project"] == "jupiter-lend":
            key = "solana"
        elif m.get("merklId"):
            key = "merkl-" + m["merklId"]
        else:
            continue
        batches.setdefault(key, []).append(m)
    return batches


def batch(key, markets, fetch, deadline, candidates=None):
    if key == "compound-v3":
        return _compound(markets, fetch, deadline)
    if str(key).startswith("euler-"):
        return _euler(markets, fetch, deadline)
    if key == "aave":
        return _aave(markets, fetch, deadline)
    if key == "aave-v3":
        return _aave_v3(markets, fetch, deadline)
    if key in ("kamino-reserves", "kamino-vault"):
        return _kamino(markets, fetch, deadline, key == "kamino-vault")
    if key == "suilend":
        return _suilend(markets, fetch, deadline)
    if isinstance(key, str) and key.startswith("merkl-"):
        (market,) = markets
        require(re.fullmatch(r"[0-9]{1,20}", market["merklId"]))
        raw = fetch(
            "https://api.merkl.xyz/v4/opportunities/" + market["merklId"],
            raw=True,
            deadline=deadline,
        )
        return {market["id"]: _merkl_row(market, raw)}
    if key == "sui":
        (market,) = markets
        selectors = [{"address": market[k]} for k in ("receiptAddress", "reserveAddress")]
        raw = fetch(
            "https://graphql.mainnet.sui.io/graphql",
            deadline=deadline,
            payload={"query": _SUI, "variables": {"keys": selectors}},
        )
        try:
            price = _sui_price(market, fetch, deadline)
        except UNAVAILABLE:
            price = None  # An unavailable FX quote must not suppress a pause signal.
        return {market["id"]: _sui_row(market, raw, price)}
    rows = _fluid_tokens(key, fetch, deadline)
    if candidates is not None:
        for item in fluid_candidates(markets[0]["chain"], markets, rows, []):
            q = item["quote"]
            if not q.get("bonusUnverified"):
                candidates.append(
                    dict(
                        protocol=q["source"],
                        chain=item["chain"],
                        asset=item["asset"],
                        receiptAddress=item["receiptAddress"],
                        unit=q["unit"],
                        rate=q["rate"],
                        at=q["at"],
                        conditional=q["conditional"],
                        bonusEnd=q.get("bonusEnd"),
                    )
                )
    results = _collect(markets, lambda i, m: _fluid_row(m, rows, strict=False))
    return _with_dates(markets, results, fetch, deadline)
