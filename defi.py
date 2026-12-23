"""Read-only DeFi data adapters. All displayed rates use percentage points.

Sources:
  https://github.com/DefiLlama/yield-server/tree/master/src/adaptors
  https://api-docs.defillama.com/
  https://docs.morpho.org/developers/api/migrate-from-graphql/

The packaged catalogue is a dated reference. Never emit a reference quote as
a live observation, and never assign wallet eligibility to a public incentive.
"""

from __future__ import annotations

import gzip
import json
import math
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import campaigns
import defi_sources as direct
from defi_sources import iso as _now
from defi_sources import same_token as _same_token

_CATALOG = Path(__file__).with_name("catalog.json")
_CHAINS = {
    "Base": 8453,
    "Ethereum": 1,
    "Arbitrum": 42161,
    "Robinhood Chain": 4663,
    "Stable Mainnet": 988,
}
_ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
_ERRORS = direct.UNAVAILABLE
# Prices and states are fetched only from the public Morpho Read API.
_MORPHO = "https://api.morpho.org"
_REFRESH_LIMIT = 36  # total target duration in seconds, DNS resolution excluded


def catalog() -> list[dict]:
    """Return independent records so the UI server can annotate them in place."""
    return json.loads(_CATALOG.read_text(encoding="utf-8"))


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # Never forward the optional Pro credential to another host.
        return None


def _fetch(url, *, deadline, key=None, max_bytes=1_048_576, timeout=9, raw=False, payload=None):
    """Reject oversized bodies, stale caches and malformed responses."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError()
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "User-Agent": "Erebor/0.3 (personal yield dashboard)",
    }
    if key:
        if not url.startswith("https://pro-api.llama.fi/yields/v1/"):
            raise ValueError("wrong key destination")
        headers["x-api-key"] = key
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    req = Request(url, data=body, headers=headers)
    try:
        response = build_opener(_NoRedirect()).open(req, timeout=min(timeout, remaining))
    except HTTPError as exc:
        # HTTPError owns a response stream even when its body is ignored.
        exc.close()
        raise
    with response as r:
        if not 0 <= int(r.headers.get("Age", "0")) <= 3 * 3600:
            raise ValueError("stale response")
        if r.headers.get("Date"):
            date = parsedate_to_datetime(r.headers["Date"])
            if date.tzinfo is None or not direct.fresh(date.timestamp()):
                raise ValueError("invalid response date")
        stream = gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r
        body = bytearray()
        while len(body) <= max_bytes:
            if time.monotonic() >= deadline:
                raise TimeoutError()
            block = stream.read(min(131072, max_bytes + 1 - len(body)))
            if not block:
                break
            body.extend(block)
        if len(body) > max_bytes:
            raise ValueError("response too large")
    result = json.loads(body)
    if raw:
        return result
    if not isinstance(result, dict) or result.get("status", "success") != "success":
        raise ValueError("bad response")
    return result["data"]


def _number(x, *, minimum=-100, maximum=100000):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x if minimum <= x <= maximum and math.isfinite(x) else None


def _usd(x):
    return _number(x, minimum=0, maximum=1e16)


def _provider_request(url, *, deadline, **kwargs):
    """Retry a transient transport outage once within the existing scan budget."""
    try:
        return _fetch(url, deadline=deadline, **kwargs)
    except HTTPError as error:
        if error.code not in {500, 502, 503, 504} or (
            error.headers and error.headers.get("Retry-After")
        ):
            raise
        if deadline - time.monotonic() < 2:
            raise
    except (OSError, EOFError):
        if deadline - time.monotonic() < 2:
            raise
    time.sleep(0.25)
    return _fetch(url, deadline=deadline, **kwargs)


def _match(market, row):
    if not isinstance(row, dict) or row.get("pool") != market["poolId"]:
        return False
    chain = str(row.get("chain", "")).replace(" ", "").lower()
    expected = market["chain"].removesuffix(" Mainnet").replace(" ", "").lower()
    if chain != expected or row.get("project") != market["project"]:
        return False
    if row.get("exposure", "single") != "single":
        return False
    if row.get("poolMeta") != market.get("feedMeta"):
        return False
    tokens = row.get("underlyingTokens")
    if (
        not isinstance(tokens, list)
        or len(tokens) != 1
        or not _same_token(tokens[0], market["assetAddress"])
    ):
        return False
    vault = row.get("poolTokenAddress")
    expected_vault = market.get("vaultAddress") or market.get("receiptAddress")
    if vault is not None and expected_vault and not _same_token(vault, expected_vault):
        return False
    # A renamed ticker alone must never cause a match on a different UUID.
    return str(row.get("symbol", "")).replace("₮", "T").upper() == market["feedSymbol"].replace(
        "₮", "T"
    ).upper() and (row.get("timestamp") is None or direct.fresh(row["timestamp"]))


# Only name an incentive token if its address matches the observed campaign.
_REWARDS = {
    ("Plasma", "0x461b1d4ae26b4f4cb627c18ad85f223ef8a0dd18"): "WXPL",
    ("Avalanche", "0x9a5926fd88f747c357738b1e82afb46ab80f0a6b"): "USAT",
    ("Monad", "0x3bd359c1119da7da1d913d1c4d2b7c461115433a"): "WMON",
    ("Ethereum", "0xb30fe1cf884b48a22a50d22a9282004f2c5e9406"): "GROVE",
    ("Arbitrum", "0x418716f477ac68e23a8ad74ca8e318a6d0dd7d25"): "ARB",
    ("Robinhood Chain", "0x4377416ec0ccc830664b78d741e9672b8aa00786"): "steakUSDG",
    ("Base", "0xbaa5cc21fd487b8fcc2f632f3f4e8d37262a0842"): "MORPHO",
    ("Base", "0xa0d7a0d7f0a3ce1336b90def568fa83b2db157a8"): "USDC",
    (
        "Sui",
        "0x83556891f4a0f233ce7b05cfe7f957d4020492a34f5405b2cb9377d060bef4bf::spring_sui::SPRING_SUI",
    ): "sSUI",
    (
        "Sui",
        "0xe1b45a0e641b9955a20aa0ad1c1f4ad86aad8afb07296d4085e349a50e90bdca::blue::BLUE",
    ): "BLUE",
}


def _rewards(market, row):
    tokens = row.get("rewardTokens")
    if not isinstance(tokens, list) or not 1 <= len(tokens) <= 4:
        return ""
    names = []
    for token in tokens:
        if not isinstance(token, str):
            return ""
        if _same_token(token, market["assetAddress"]):
            name = market["asset"]
        else:
            key = token.lower() if _ADDRESS.fullmatch(token) else token
            name = _REWARDS.get((market["chain"], key))
        if not name:
            return ""  # Avoid implying the entire reward is paid in the known token.
        if name not in names:
            names.append(name)
    return " + ".join(names)


def _unit(market):
    # The API calls every total 'apy'. The upstream Aave V3/V4, Compound III
    # and Fluid adapters emit simple annualized rates without compounding.
    # Sky's GROVE farm also annualizes linearly, its savings assets do not.
    if market["project"] in {"aave-v3", "aave-v4", "compound-v3", "fluid-lending"}:
        return "APR"
    if market["project"] == "sky-lending" and market["feedSymbol"] == "USDS":
        return "APR"
    return "APY"


def _components(row):
    """Keep one published total, and reconcilable components when available."""
    total = _number(row.get("apy"))
    base = _number(row.get("apyBase"))
    bonus = _number(row.get("apyReward"), minimum=0)
    if (
        total is None
        or (row.get("apyBase") is not None and base is None)
        or (row.get("apyReward") is not None and bonus is None)
    ):
        return None
    if base is None and bonus is not None and abs(total - bonus) <= 0.0001:
        base = 0.0
    if bonus is None and base is not None and abs(total - base) > 0.0001:
        # The provider reported an unexplained increment. Never treat it
        # as earned base interest for this wallet.
        return None
    if bonus is not None and (base is None or abs(base + bonus - total) > 0.0001):
        return None

    return total, base, bonus


def _periods(market, bonus):
    # These are the actual exponents in the source adapters, not assumptions
    # about the user's reinvestment schedule. Suilend adds simple incentive APR.
    project = market.get("project")
    if project == "suilend":
        return 365 * 86400
    if bonus:
        return None
    if project == "jupiter-lend":
        return 365
    if project == "spark-savings" or (
        project == "sky-lending" and market["feedSymbol"] in ("SUSDS", "SDAI", "STUSDS")
    ):
        return 365 * 86400
    return None


def _apr(apy, periods):
    return round(100 * periods * math.expm1(math.log1p(apy / 100) / periods), 8)


def _rates(row, market):
    parts = _components(row)
    if parts is None:
        return None
    total, base, bonus = parts
    periods = _periods(market, bonus)
    if periods:
        if base is None or base <= -100:
            return None
        base = _apr(base, periods)
        return round(base + (bonus or 0), 8), base, bonus, "APR"
    return total, base, bonus, _unit(market)


def chart_points(series, market=None):
    """Normalize individual public observations like current quotes, dropping conflicts."""
    if not isinstance(series, list):
        raise ValueError("expected chart array")
    if market and market.get("localHistoryOnly"):
        return []
    points, now = {}, time.time()
    for row in series:
        if not isinstance(row, dict) or not isinstance(row.get("timestamp"), str):
            continue
        try:
            stamp = direct.timestamp(row["timestamp"])
        except _ERRORS:
            continue
        if not now - 31 * 86400 < stamp <= now + 300:
            continue
        values = _rates(row, market or {"project": ""})
        if values is None:
            continue
        total, base, bonus, unit = values
        if market and _periods(market, None) and unit != "APR":
            continue  # A differing reward convention cannot share this series.
        point = dict(at=_now(stamp), rate=total, base=base, bonus=bonus, unit=unit)
        key = point["at"]
        points[key] = point if key not in points or points[key] == point else None
    return [points[k] for k in sorted(points) if points[k]]


def _defillama_quote(market, row):
    """Use the provider's total exactly once. Never add Merkl on top."""
    if not _match(market, row):
        return None
    values = _rates(row, market)
    if values is None:
        return None
    total, base, bonus, unit = values
    average = _number(row.get("apyMean30d"))
    delta = _number(row.get("apyPct1D"), minimum=-100000)
    periods = _periods(market, bonus)
    if periods:
        # Transforming a mean is not equivalent to averaging transformed rates.
        # Suilend's prior reward split is also unknown, so omit that delta.
        average = None
        if delta is not None and market["project"] != "suilend" and row["apy"] - delta > -100:
            delta = round(total - _apr(row["apy"] - delta, periods), 8)
        else:
            delta = None
    if market.get("localHistoryOnly"):
        # Merkl eligibility and V4 spoke incentives cannot be proved from a hub
        # or a vault-wide aggregate. Use only its known base on failover.
        if base is None:
            return None
        total, bonus, average, delta = base, None, None, None

    # In these reserve adapters TVL is idle liquidity, not total deposits.
    # For vaults, TVL is total capital and says nothing about instant exits.
    tvl = _usd(row.get("tvlUsd"))
    reserve = market.get("liquidTvl", False)
    volume = _usd(row.get("totalSupplyUsd")) if reserve else tvl
    available = tvl if reserve else None
    if available is not None and volume is not None and available > volume:
        return None
    return {
        "rate": total,
        "base": base,
        "unit": unit,
        "bonus": bonus,
        "conditional": bool(bonus),
        "reward": _rewards(market, row) if bonus else "",
        "volume": volume,
        "available": available,
        "source": "DefiLlama",
        "at": _now(direct.timestamp(row["timestamp"]))
        if row.get("timestamp") is not None
        else _now(),
        "snapshot": False,
        "days": 1 if market["project"] == "morpho-blue" else 0,
        "delta24": delta,
        "avg30": average,
        "frozen": market["status"] == "paused"
        or row.get("frozen") is True
        or row.get("paused") is True,
    }


def _feed(path, wanted, deadline, key):
    host = "https://pro-api.llama.fi/yields/v1/" if key else "https://yields.llama.fi/"
    rows = _fetch(host + path, deadline=deadline, key=key, max_bytes=48 << 20, timeout=20)
    if not isinstance(rows, list):
        raise ValueError("expected pool array")
    # An exact UUID must be unique within each feed.
    found = {}
    for row in rows:
        pool = row.get("pool") if isinstance(row, dict) else None
        if isinstance(pool, str) and pool in wanted:
            found[pool] = row if pool not in found else None
    return found


def _spark(m, deadline):
    """The public mainnet Spark API publishes APY as a decimal fraction."""
    direct.require(m["project"] == "spark-savings" and m["chain"] == "Ethereum")
    direct.require(m["asset"] in ("USDC", "USDT"))
    raw = _provider_request(
        "https://api.spark.finance/v1/savings/spark/mainnet/" + m["asset"].lower(),
        deadline=deadline,
    )
    direct.require(_same_token(raw["vault"]["address"], m["receiptAddress"]))
    direct.require(_same_token(raw["asset"]["address"], m["assetAddress"]))
    direct.require(raw["asset"]["symbol"] == m["asset"])
    apy = direct._number(raw["apy"], 1000) * 100
    return direct._quote(
        "Spark",
        "APR",
        _apr(apy, 31536000),
        siteApy=apy,
        volume=direct._number(raw["tvl"]),
        available=None,
    )


def _selector(market):
    address = market["vaultAddress"]
    if not _ADDRESS.fullmatch(address):
        raise ValueError("invalid vault")
    return str(_CHAINS[market["chain"]]) + ":" + address


def _morpho_data(path, chain_id, address, deadline):
    data = _fetch(_MORPHO + path, deadline=deadline)
    if (
        not isinstance(data, dict)
        or data.get("chain_id") != chain_id
        or not _same_token(data.get("address") or data.get("vault_address"), address)
    ):
        raise ValueError("selector mismatch")
    return data


def _hourly_incentive(offer, deadline):
    """The venue screen can pair a base with the current hourly incentive.

    Merkl's opportunity card may publish a different (daily) observation.
    Never reuse the headline, an untrusted rate, or a previous grant here.
    """
    oid = offer["opportunityId"]
    direct.require(re.fullmatch(r"[0-9]{1,20}", oid))
    hour = int(time.time() // 3600) * 3600
    rows = _provider_request(
        f"https://api.merkl.xyz/v4/opportunities/{oid}/apr-records"
        f"?from={hour - 3600}&to={hour}&grain=HOUR&items=3&page=0",
        raw=True,
        deadline=deadline,
        timeout=6,
    )
    direct.require(isinstance(rows, list) and len(rows) <= 2)
    valid = {}
    for row in rows:
        stamp = direct.timestamp(row["timestamp"])
        direct.require(stamp in {hour - 3600, hour} and stamp not in valid)
        valid[stamp] = row
    stamp = max(valid)
    row = valid[stamp]
    direct.require(row["hasUntrustedContribution"] is False and direct._raw(row["samples"]) > 0)
    direct.require(
        direct.timestamp(offer["bonusStart"]) <= stamp < direct.timestamp(offer["bonusEnd"])
    )
    return direct._number(row["apr"], 100000), direct.iso(stamp)


def _morpho_native(market, deadline):
    path = "/v1/vaults-v2/" + _selector(market) + "/apy-averages?lookback=seven_days"
    data = _morpho_data(path, _CHAINS[market["chain"]], market["vaultAddress"], deadline)
    raw = _number(data.get("apy"), minimum=-1, maximum=1000)
    if data.get("lookback") != "seven_days" or raw is None:
        return None
    base = round(raw * 100, 8)
    return {
        "rate": base,
        "unit": "APY",
        "base": base,
        "bonus": None,
        "reward": "",
        "volume": None,
        "available": None,
        "conditional": False,
        "days": 7,
        "source": "Morpho · без бонусов",
        "at": _now(),
        "snapshot": False,
    }


def _morpho_balances(market, deadline):
    chain = _CHAINS[market["chain"]]
    token = market["assetAddress"]
    if not _ADDRESS.fullmatch(token):
        raise ValueError("invalid asset")
    state = _morpho_data(
        "/v1/vaults-v2/" + _selector(market) + "/state", chain, market["vaultAddress"], deadline
    )
    # Morpho returns raw token units, including EUR-denominated assets.
    price = _morpho_data(f"/v0/tokens/{chain}:{token}/price", chain, token, deadline)
    usd = _usd(price.get("price"))
    if not usd or not price.get("timestamp") or not direct.fresh(price["timestamp"]):
        return None
    total = direct._raw(state["total_assets"])
    free = direct._raw(state["withdrawable_assets"])
    if not 0 <= free <= total:
        return None
    scale = usd / 10 ** market["decimals"]
    values = (total * scale, free * scale)
    if all(_usd(x) is not None for x in values):
        return tuple(round(x, 2) for x in values)
    return None


# Prevent repeated clicks from approaching the public read endpoint's quota.
_morpho_lock = threading.Lock()
_next_morpho = 0.0
_recent_balances = {}
_recent_native = {}


def _morpho_allowed():
    global _next_morpho
    with _morpho_lock:
        now = time.monotonic()
        if now < _next_morpho:
            return False
        _next_morpho = now + 60
        return True


def _native_for_display(mid, data):
    # Do not switch observation windows while a quick retry is rate-limited.
    with _morpho_lock:
        if data is not None:
            _recent_native[mid] = (time.monotonic(), dict(data))
        if mid in _recent_native:
            created, q = _recent_native[mid]
            if time.monotonic() - created < 60:
                return dict(q)
    return None


def _balances_for_display(mid, data):
    # Keep residual liquidity on rapid manual refreshes, but never renew its
    # timestamp if the upstream call failed or was throttled.
    now = time.monotonic()
    with _morpho_lock:
        if data is not None:
            _recent_balances[mid] = (now, data)
        if mid in _recent_balances:
            created, amounts = _recent_balances[mid]
            if now - created < 60:
                return amounts
    return None


def _value(future):
    try:
        return future.result()
    except _ERRORS as exc:
        if isinstance(exc, HTTPError):
            exc.close()
        return None


def _supplement(market, quote, data):
    if market["project"] in ("kamino-lend", "euler-v2"):
        quote.update(data)
        return
    if market["project"] == "aave-v3":
        quote["frozen"] = quote["frozen"] or data["frozen"]
        if data["withdrawPaused"]:
            quote.update(withdrawPaused=True, available=0)
        if "siteBaseApy" in data:
            quote["siteBaseApy"] = data["siteBaseApy"]
            if quote.get("unit") == "APR" and quote.get("base") is not None:
                base = _apr(data["siteBaseApy"], 31536000)
                quote.update(
                    base=base,
                    rate=round(base + (quote.get("bonus") or 0), 8),
                    source="Aave V3",
                    liquiditySource="DefiLlama",
                    delta24=None,
                    avg30=None,
                )
                quote["siteApy"] = round(data["siteBaseApy"] + (quote.get("bonus") or 0), 8)
        if quote["reward"] == "WXPL" and quote["bonus"] and "bonusEnd" in data:
            quote.update({k: data[k] for k in ("campaignId", "bonusStart", "bonusEnd")})
        return
    quote["supplyUnavailable"] = data["supplyUnavailable"]
    if data.get("bonusUnverified"):
        quote["bonusUnverified"] = True
    if not quote["bonus"]:
        return
    # The yield feed may combine deposit and borrower token lists. Only a
    # reconciled set of active depositor grants can establish expiry.
    rewards = _rewards(market, {"rewardTokens": sorted(data["supplyTokens"])})
    if quote.get("source") == "Suilend":
        quote["reward"] = rewards
    if rewards and set(rewards.split(" + ")) == set(quote["reward"].split(" + ")):
        quote.update({k: data[k] for k in ("campaignId", "bonusStart", "bonusEnd")})
    elif not data["supplyTokens"]:
        quote.update(rate=quote["base"], bonus=0, reward="", conditional=False, expired=True)
    else:
        quote["reward"] = ""


def refresh(*, only=None, inventory=None) -> tuple[dict[str, dict], list[str]]:
    """Return only successful live quotes. Callers retain last-good values."""
    markets = [m for m in catalog() if only is None or m["id"] in only]
    if only is not None and not markets:
        return {}, []
    wanted = {m["poolId"] for m in markets}
    vaults = [m for m in markets if m["project"] == "morpho-blue"]
    deadline = time.monotonic() + _REFRESH_LIMIT
    key = os.getenv("DEFILLAMA_API_KEY", "").strip() or None
    warnings = []
    quotes = {}
    # /poolsBorrow provides gross deposits and idle amounts together. It
    # does not cover every pool. Never mix the rates from the two responses.
    # The global list also covers new promotions on already reviewed markets.
    batches = {k: v for k, v in direct.groups(markets).items() if not str(k).startswith("merkl-")}
    unverified = set()
    with ThreadPoolExecutor(max_workers=12, thread_name_prefix="defi") as workers:
        pools = workers.submit(_feed, "pools", wanted, deadline, key)
        lending = workers.submit(_feed, "poolsBorrow", wanted, deadline, key)
        discovery = workers.submit(campaigns.resolve, markets, _provider_request, deadline)
        # A retry sees only part of the catalogue. Do not classify the remaining
        # markets as new. Each full-scan worker owns its own candidate list.
        candidates = {key: [] for key in batches} if inventory is not None and only is None else {}
        tasks = {
            k: workers.submit(
                direct.batch,
                k,
                [dict(m, incentiveId=None) for m in group],
                _provider_request,
                deadline,
                candidates.get(k),
            )
            for k, group in batches.items()
        }
        spark = {
            m["id"]: workers.submit(_spark, m, deadline)
            for m in markets
            if m["project"] == "spark-savings"
            and m["chain"] == "Ethereum"
            and m["asset"] in ("USDC", "USDT")
        }
        extra, averages = {}, {}
        if vaults and _morpho_allowed():
            extra = {m["id"]: workers.submit(_morpho_balances, m, deadline) for m in vaults}
            averages = {m["id"]: workers.submit(_morpho_native, m, deadline) for m in vaults}
        try:
            all_pools = pools.result()
        except HTTPError as e:
            e.close()
            warnings.append(f"DefiLlama · HTTP {e.code}. Проверьте доступ к API.")
            all_pools = {}
        except _ERRORS:
            warnings.append("DefiLlama · Не удалось получить список рынков.")
            all_pools = {}
        reserves = _value(lending) or {}
        if not reserves:
            warnings.append("DefiLlama · Часть данных об объёме вкладов недоступна.")
        verified, supplements = {}, {}
        missing_direct = 0
        for mid, task in spark.items():
            result = _value(task)
            if result:
                verified[mid] = result
            else:
                missing_direct += 1
        for source, task in tasks.items():
            result = _value(task) or {}
            if direct.is_supplement(source) or source in ("sui", "aave"):
                unverified.update(m["id"] for m in batches[source] if m["id"] not in result)
            if direct.is_supplement(source):
                supplements.update(result)
            else:
                verified.update(result)
            missing_direct += len(batches[source]) - len(result)
        offers, rejected, scan = discovery.result()
        if inventory is not None:
            inventory.update(scan)
        hourly = {
            v["id"]: workers.submit(_hourly_incentive, offers[v["id"]], deadline)
            for v in markets
            if v["project"] in ("morpho-blue", "aave-v3")
            and not v.get("merklWhitelist")
            and v["id"] in offers
        }
        for mid, data in offers.items():
            if data.get("source") == "Merkl":
                verified[mid] = data
        if missing_direct:
            warnings.append(
                f"DeFi · Прямые данные недоступны для {missing_direct} рынков. Проверьте условия на площадке."
            )
        for market in markets:
            mid = market["id"]
            uid = market["poolId"]
            quote = _defillama_quote(market, reserves.get(uid)) or _defillama_quote(
                market, all_pools.get(uid)
            )
            if mid in supplements and "directRate" in supplements[mid]:
                verified[mid] = supplements[mid].pop("directRate")
            if mid in verified:
                # Choose a single rate source. Do not stack base, rewards, or
                # time windows from different providers in the same quote.
                primary = verified[mid]
                if market["project"] == "euler-v2" and quote is not None:
                    primary.update(
                        volume=quote["volume"],
                        available=quote["available"],
                        liquiditySource="DefiLlama",
                    )
                quote = primary
            if quote and mid in supplements:
                _supplement(market, quote, supplements[mid])
            elif quote and mid in unverified:
                quote["statusUnverified"] = True
            if quote is not None:
                for feed in (all_pools, reserves):
                    row = feed.get(uid)
                    if _match(market, row) and (
                        row.get("frozen") is True or row.get("paused") is True
                    ):
                        quote["frozen"] = True
                quotes[mid] = quote
        for m in markets:
            if m["project"] != "aave-v3" or m["id"] not in hourly:
                continue
            mid = m["id"]
            q = quotes.get(mid)
            current = _value(hourly[mid])
            if not q or not current or q.get("source") != "Aave V3":
                continue
            rate, at = current
            if rate > 0 and abs(rate - offers[mid]["checkBonus"]) < 0.1:
                # Identity and reward token were validated on this specific
                # reserve. A matching hourly figure supersedes an older estimate.
                q.update(
                    bonus=rate,
                    rate=round(q["base"] + rate, 8),
                    conditional=True,
                    reward="WXPL",
                    rewardHour=at,
                    siteApy=round(q["siteBaseApy"] + rate, 8),
                )
        for vault in vaults:
            mid = vault["id"]
            observed = _value(averages[mid]) if mid in averages else None
            # A cached 7-day component alone cannot revive a failed market.
            native = _native_for_display(mid, observed) if observed or mid in quotes else None
            if native:
                q = quotes.setdefault(mid, native)
                if not q.get("bonus") and q.get("source") == "DefiLlama":
                    q.update(native)
                    q.pop("avg30", None)
                    q.pop("delta24", None)
                # Seven-day realized vault yield and public campaign APR are
                # separate observations. Never apply an app-only whitelist to
                # the public Morpho vault, or add rewards to an aggregate APY.
                q["vaultBase7d"] = native["base"]
                if (
                    q.get("source") == "Merkl"
                    and q.get("publicBonus")
                    and not vault.get("merklWhitelist")
                ):
                    incentive = _value(hourly[mid]) if mid in hourly else None
                    if incentive:
                        q["vaultRewardNow"], q["vaultRewardAt"] = incentive
                        q["vaultNet7d"] = round(native["base"] + q["vaultRewardNow"], 8)
                    else:
                        q["vaultRewardUnverified"] = True
                elif not q.get("bonus") or vault.get("merklWhitelist"):
                    q["vaultNet7d"] = native["base"]
            amounts = _balances_for_display(mid, _value(extra[mid]) if mid in extra else None)
            if amounts and mid in quotes:
                quotes[mid].update(
                    volume=amounts[0], available=amounts[1], liquiditySource="Morpho"
                )
        if extra:
            missing = sum(
                q["id"] in quotes and quotes[q["id"]]["available"] is None for q in vaults
            )
            if missing:
                warnings.append(f"Morpho · Нет данных о свободных средствах у {missing} хранилищ.")
    for market in markets:
        mid = market["id"]
        quote = quotes.get(mid)
        if quote is None:
            warnings.append(f"DeFi · {mid} · нет свежей ставки.")
            continue
        if mid not in verified or market["project"] not in ("morpho-blue", "euler-v2"):
            try:
                campaigns.apply(market, quote, offers.get(mid))
            except direct.INVALID:
                rejected.add(mid)
        if mid in rejected or (market["project"] == "compound-v3" and mid not in verified):
            quote["bonusUnverified"] = True
        if quote["source"] == "Compound III":
            # Compound Markets truncates each field, including the final net
            # rate, independently. Keep the precise rate in the portfolio.
            quote["siteApr"] = math.floor(quote["rate"] * 100 + 1e-8) / 100
        if market["project"] in campaigns.SUPPORTED:
            quote["campaignScan"] = "complete" if scan["complete"] else "partial"
            if (
                not scan["complete"]
                and mid not in offers
                and not (quote.get("source") in {"Aave V4", "Fluid"} and quote.get("bonus"))
            ):
                quote["bonusUnverified"] = True
        if quote.get("bonusUnverified") and quote.get("bonus") and quote.get("base") is not None:
            # Do not persist an unreconciled yield in history or a confirmed portfolio.
            quote.update(rate=quote["base"], bonus=None, reward="", conditional=False)
            for field in (
                "publicRate",
                "publicUnit",
                "publicBase",
                "publicBonus",
                "merklApr",
                "campaignId",
                "bonusStart",
                "bonusEnd",
                "siteApy",
                "delta24",
                "avg30",
            ):
                quote.pop(field, None)
        if quote.get("bonus") and not quote.get("expired") and not quote.get("bonusUnverified"):
            quote.setdefault("publicRate", quote["rate"])
            quote.setdefault("publicBase", quote["base"])
            quote.setdefault("publicBonus", quote["bonus"])
            quote.setdefault("publicUnit", quote["unit"])
        if (
            market["project"] in ("spark-savings", "sky-lending")
            and not quote.get("siteApy")
            and _periods(market, quote.get("bonus"))
        ):
            apr = quote["rate"]
            quote["siteApy"] = round(100 * math.expm1(31536000 * math.log1p(apr / 3153600000)), 8)
        if market["project"] == "jupiter-lend" and quote["source"] == "Jupiter Lend":
            # Jupiter shows daily-compounded APY alongside the supply APR.
            quote["siteApy"] = round(100 * math.expm1(365 * math.log1p(quote["rate"] / 36500)), 8)
    if inventory is not None:
        inventory["rejectedIds"] = sorted(rejected)
        inventory["candidates"] = [r for found in candidates.values() for r in found]
    if rejected:
        warnings.append("Merkl · " + str(len(rejected)) + " " + "программ требуют проверки.")
    if not scan["complete"]:
        warnings.append("Merkl · Список кампаний получен не полностью.")
    if len(quotes) != len(markets):
        warnings.append(
            f"DeFi · Для {len(markets) - len(quotes)} из {len(markets)} рынков нет свежей ставки."
        )
    return quotes, warnings
