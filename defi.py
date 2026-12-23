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
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

_CATALOG = Path(__file__).with_name("catalog.json")
_CHAINS = {
    "Base": 8453,
    "Ethereum": 1,
    "Arbitrum": 42161,
    "Robinhood Chain": 4663,
    "Stable Mainnet": 988,
}
_ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
_ERRORS = (
    OSError,
    HTTPException,
    ValueError,
    TypeError,
    KeyError,
    OverflowError,
    EOFError,
    RecursionError,
)
# Prices and states are fetched only from the public Morpho Read API.
_MORPHO = "https://api.morpho.org"
_REFRESH_LIMIT = 26  # total target duration in seconds, DNS resolution excluded


def catalog() -> list[dict]:
    """Return independent records so the UI server can annotate them in place."""
    return json.loads(_CATALOG.read_text(encoding="utf-8"))


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # Never forward the optional Pro credential to another host.
        return None


def _fetch(url, *, deadline, key=None, max_bytes=1_048_576, timeout=8):
    """Reject oversized bodies, stale caches and malformed responses."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError()
    headers = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "User-Agent": "Erebor/0.1 (personal yield dashboard)",
    }
    if key:
        headers["x-api-key"] = key
    req = Request(url, headers=headers)
    with build_opener(_NoRedirect()).open(req, timeout=min(timeout, remaining)) as r:
        if int(r.headers.get("Age", "0")) > 3 * 3600:
            raise ValueError("stale response")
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
    if not isinstance(result, dict) or result.get("status", "success") != "success":
        raise ValueError("bad response")
    return result["data"]


def _number(x, *, minimum=-100, maximum=100000):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    return x if minimum <= x <= maximum and math.isfinite(x) else None


def _usd(x):
    return _number(x, minimum=0, maximum=1e16)


def _fresh(timestamp):
    if timestamp is None:
        return True  # /pools has no per-row time, record the time of retrieval.
    try:
        if isinstance(timestamp, str) and not timestamp.isdecimal():
            t = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if not t.tzinfo:
                return False
            seconds = t.timestamp()
        else:
            seconds = float(timestamp)
            if seconds > 10**12:
                seconds /= 1000
        return -600 <= time.time() - seconds <= 3 * 3600
    except (ValueError, TypeError, OverflowError, OSError):
        return False


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _same_token(left, right):
    # Solana mint IDs are case sensitive. EVM checksums are optional.
    if not isinstance(left, str) or not isinstance(right, str):
        return False
    if _ADDRESS.fullmatch(right):
        return left.lower() == right.lower()
    return left == right


def _match(market, row):
    if not isinstance(row, dict) or row.get("pool") != market["poolId"]:
        return False
    chain = str(row.get("chain", "")).replace(" ", "").lower()
    expected = market["chain"].removesuffix(" Mainnet").replace(" ", "").lower()
    if chain != expected or row.get("project") != market["project"]:
        return False
    tokens = row.get("underlyingTokens")
    if tokens is not None and (
        not isinstance(tokens, list)
        or len(tokens) != 1
        or not _same_token(tokens[0], market["assetAddress"])
    ):
        return False
    vault = row.get("poolTokenAddress")
    if vault and market.get("vaultAddress") and not _same_token(vault, market["vaultAddress"]):
        return False
    # A renamed ticker alone must never cause a match on a different UUID.
    return str(row.get("symbol", "")).replace("₮", "T").upper() == market["feedSymbol"].replace(
        "₮", "T"
    ).upper() and _fresh(row.get("timestamp"))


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
    if not isinstance(tokens, list) or not tokens:
        return ""
    names = []
    for token in tokens[:4]:
        if not isinstance(token, str):
            return ""
        if _same_token(token, market["assetAddress"]):
            name = market["asset"]
        else:
            key = token.lower() if _ADDRESS.fullmatch(token) else token
            name = _REWARDS.get((market["chain"], key))
        if name and name not in names:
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


def _defillama_quote(market, row):
    """Use the provider's total exactly once. Never add Merkl on top."""
    if not _match(market, row):
        return None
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

    # In these reserve adapters TVL is idle liquidity, not total deposits.
    # For vaults, TVL is total capital and says nothing about instant exits.
    tvl = _usd(row.get("tvlUsd"))
    reserve = market.get("liquidTvl", False)
    volume = _usd(row.get("totalSupplyUsd")) if reserve else tvl
    available = tvl if reserve else None
    if available is None and reserve and volume is not None:
        debt = _usd(row.get("totalBorrowUsd"))
        if debt is not None:
            available = max(0, volume - debt)
    return {
        "rate": total,
        "base": base,
        "unit": _unit(market),
        "bonus": bonus,
        "conditional": bool(bonus),
        "reward": _rewards(market, row) if bonus else "",
        "volume": volume,
        "available": available,
        "source": "DefiLlama",
        "at": _now(),
        "snapshot": False,
        "days": 1 if market["project"] == "morpho-blue" else 0,
        "delta24": _number(row.get("apyPct1D"), minimum=-100000),
        "avg30": _number(row.get("apyMean30d")),
        "frozen": market["status"] == "paused" or row.get("frozen") is True,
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
    if not usd or not price.get("timestamp") or not _fresh(price["timestamp"]):
        return None
    total = int(state["total_assets"])
    free = int(state["withdrawable_assets"])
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


def _morpho_allowed():
    global _next_morpho
    with _morpho_lock:
        now = time.monotonic()
        if now < _next_morpho:
            return False
        _next_morpho = now + 60
        return True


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
    except _ERRORS:
        return None


def refresh() -> tuple[dict[str, dict], list[str]]:
    """Return only successful live quotes. Callers retain last-good values."""
    markets = catalog()
    wanted = {m["poolId"] for m in markets}
    vaults = [m for m in markets if m["project"] == "morpho-blue"]
    deadline = time.monotonic() + _REFRESH_LIMIT
    key = os.getenv("DEFILLAMA_API_KEY", "").strip() or None
    warnings = []
    quotes = {}
    # /poolsBorrow provides gross deposits and idle amounts together. It
    # does not cover every pool. Never mix the rates from the two responses.
    with ThreadPoolExecutor(max_workers=9, thread_name_prefix="defi") as workers:
        pools = workers.submit(_feed, "pools", wanted, deadline, key)
        lending = workers.submit(_feed, "poolsBorrow", wanted, deadline, key)
        extra = {}
        if _morpho_allowed():
            extra = {m["id"]: workers.submit(_morpho_balances, m, deadline) for m in vaults}
        try:
            all_pools = pools.result()
        except HTTPError as e:
            warnings.append(f"DefiLlama · HTTP {e.code}. Проверьте доступ к API.")
            all_pools = {}
        except _ERRORS:
            warnings.append("DefiLlama · Не удалось получить список рынков.")
            all_pools = {}
        reserves = _value(lending) or {}
        if not reserves:
            warnings.append("DefiLlama · Часть данных об объёме вкладов недоступна.")
        fallback = {}
        for market in markets:
            mid = market["id"]
            uid = market["poolId"]
            quote = _defillama_quote(market, reserves.get(uid)) or _defillama_quote(
                market, all_pools.get(uid)
            )
            if quote is not None:
                primary = all_pools.get(uid)
                if _match(market, primary) and primary.get("frozen") is True:
                    quote["frozen"] = True
                quotes[mid] = quote
            elif mid in extra:
                fallback[mid] = workers.submit(_morpho_native, market, deadline)
        for mid, future in fallback.items():
            quote = _value(future)
            if quote:
                quotes[mid] = quote
        for vault in vaults:
            mid = vault["id"]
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
    if len(quotes) != len(markets):
        warnings.append(
            f"DeFi · Для {len(markets) - len(quotes)} из {len(markets)} рынков нет свежей ставки."
        )
    return quotes, warnings
