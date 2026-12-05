"""CoinGecko API wrapper for the Solana Token Due-Diligence Agent.

Two tiers, by design:
  * PUBLIC (no key needed) — /ping, /simple/price, /coins/markets,
    /coins/solana/contract/{address}, /coins/{id}/market_chart.
    Verified 2026-12-05: all return 200 without an API key.
  * ONCHAIN (Analyst API key required) — /onchain/networks/solana/...
    Returns 401 without a key ("Requests without API key are not allowed
    for this endpoint"). Callers must handle OnchainUnavailable and
    degrade to market-only mode instead of inventing data.

Key routing (verified 2026-12-05): the Analyst key is a Pro key, so it
goes to pro-api.coingecko.com with x-cg-pro-api-key. Sending a Pro key
to the public host returns 400 error_code 10010. The wrapper tries
pro -> demo -> bare candidates in order, so a wrong key type degrades
instead of crashing.

The key is read from the COINGECKO_API_KEY environment variable only.
It is never logged, never hardcoded, and never sent unless present.
"""
from __future__ import annotations

import os
import time

import requests
from dotenv import load_dotenv

load_dotenv()  # reads .env in the project dir, if present; no-op otherwise

BASE_PUBLIC = "https://api.coingecko.com/api/v3"
BASE_PRO = "https://pro-api.coingecko.com/api/v3"
KEY = os.getenv("COINGECKO_API_KEY", "").strip()

# Well-known Solana tokens used for the peer-comparison table.
# Ids verified against the live API 2026-12-05: "jupiter" is a different
# tiny token (Jupiter Project); real JUP is "jupiter-exchange-solana",
# real WIF is "dogwifcoin".
PEER_IDS = ["solana", "bonk", "dogwifcoin", "jupiter-exchange-solana", "raydium", "pyth-network"]


class OnchainUnavailable(Exception):
    """Onchain API could not be used (no key / 401 / forbidden)."""


class TokenNotListed(Exception):
    """CoinGecko has no listing for this contract address (404)."""


class RateLimited(Exception):
    """CoinGecko rate limit hit even after retries."""


def has_key() -> bool:
    return bool(KEY)


def _candidates() -> list[tuple[str, dict]]:
    """(base URL, headers) pairs to try, in order.

    The free Analyst key is a Pro key, so it goes to pro-api.coingecko.com
    with x-cg-pro-api-key. Sending a Pro key to the public host returns
    400 error_code 10010 ("change your root URL to pro-api..."). If the
    key ever turns out to be a demo key instead, the public host with
    x-cg-demo-api-key is tried next; finally the key is dropped and the
    public endpoint is used bare. No key -> public host, no header.
    """
    if KEY:
        return [
            (BASE_PRO, {"x-cg-pro-api-key": KEY}),
            (BASE_PUBLIC, {"x-cg-demo-api-key": KEY}),
            (BASE_PUBLIC, {}),
        ]
    return [(BASE_PUBLIC, {})]


def _get(path: str, params: dict | None = None, retries: int = 3) -> dict | list:
    """GET with retries for 429s and auth fallback across base URLs.

    404 is raised immediately (the resource does not exist, whatever the
    auth). 401 / 400-with-error_code-10010 move to the next candidate
    (pro -> demo -> bare). If every candidate is exhausted, the last auth
    error becomes OnchainUnavailable so callers can degrade to market-only
    mode instead of crashing.
    """
    last_exc: Exception | None = None
    candidates = _candidates()
    for ci, (base, headers) in enumerate(candidates):
        for attempt in range(retries):
            try:
                r = requests.get(
                    base + path, params=params or {}, headers=headers, timeout=20
                )
            except requests.RequestException as exc:  # network blip: retry
                last_exc = exc
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code == 429:
                last_exc = RateLimited(f"429 on {path}; retry {attempt + 1}/{retries}")
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 404:
                raise TokenNotListed(f"404 on {path}: not found on CoinGecko")
            if r.status_code in (401, 403):
                last_exc = OnchainUnavailable(
                    f"{r.status_code} from CoinGecko on {path}: "
                    "this endpoint needs a valid Analyst API key "
                    "(set COINGECKO_API_KEY in .env)"
                )
                break  # try the next candidate
            if r.status_code == 400:
                try:
                    code = (r.json().get("status") or {}).get("error_code")
                except ValueError:
                    code = None
                if code == 10010 and ci + 1 < len(candidates):
                    # Wrong root URL for this key type — try the next host.
                    last_exc = OnchainUnavailable("10010: wrong root URL for key")
                    break
                r.raise_for_status()
            r.raise_for_status()
            return r.json()
    assert last_exc is not None
    raise last_exc


# ---------------------------------------------------------------- public ----
def ping() -> dict:
    return _get("/ping")  # type: ignore[return-value]


def simple_price(coin_id: str = "solana") -> dict:
    """Price / market cap / 24h volume for a CoinGecko id. No key needed."""
    return _get(  # type: ignore[return-value]
        "/simple/price",
        {
            "ids": coin_id,
            "vs_currencies": "usd",
            "include_market_cap": "true",
            "include_24hr_vol": "true",
            "include_24hr_change": "true",
        },
    )


def contract_coin(address: str) -> dict:
    """Full coin record for a Solana mint address. No key needed.

    Returns market_data (price, mcap, volume, 24h/7d change, ATH/ATL,
    supply), tickers (top 100 trading pairs), links and images.
    Raises TokenNotListed (404) when CoinGecko has no listing for it.
    """
    return _get(f"/coins/solana/contract/{address}")  # type: ignore[return-value]


def market_chart(coin_id: str, days: int = 7) -> dict:
    """Historical prices [[timestamp_ms, price], ...]. No key needed."""
    return _get(  # type: ignore[return-value]
        f"/coins/{coin_id}/market_chart",
        {"vs_currency": "usd", "days": str(days)},
    )


def peer_markets(coin_ids: list[str] | None = None) -> list[dict]:
    """Market snapshot for a peer set, for the comparison table."""
    ids = ",".join(coin_ids or PEER_IDS)
    return _get(  # type: ignore[return-value]
        "/coins/markets",
        {
            "vs_currency": "usd",
            "ids": ids,
            "price_change_percentage": "24h,7d",
            "per_page": "20",
        },
    )


# --------------------------------------------------------------- onchain ----
# All three need the free Analyst key. Without it they raise
# OnchainUnavailable (401) and the caller degrades to market-only mode.
def onchain_token(address: str, network: str = "solana") -> dict:
    """Token attributes: price, liquidity, FDV, pool counts. Needs key."""
    return _get(f"/onchain/networks/{network}/tokens/{address}")  # type: ignore[return-value]


def onchain_pools(address: str, network: str = "solana") -> dict:
    """Pools for the token: reserve, volume, creation time. Needs key."""
    return _get(f"/onchain/networks/{network}/tokens/{address}/pools")  # type: ignore[return-value]


def top_holders(address: str, network: str = "solana", count: int = 10) -> dict:
    """Top holders. Needs key (Analyst+).

    Real path is /top_holders (not /holders — that 404s). Response shape:
    data.attributes.holders = [{rank, address, label, amount,
    percentage, value}, ...]. Also see onchain_token_info() for the
    aggregate top-10 distribution.
    """
    return _get(  # type: ignore[return-value]
        f"/onchain/networks/{network}/tokens/{address}/top_holders",
        {"holders": str(count)},
    )


def onchain_token_info(address: str, network: str = "solana") -> dict:
    """Token safety/profile info. Needs key (Analyst+).

    Response shape: data.attributes holds holders {count,
    distribution_percentage {top_10, 11_20, 21_40, rest}, last_updated},
    mint_authority, freeze_authority, is_honeypot, gt_score,
    gt_score_details, gt_verified, developer_address,
    developer_holding_percentage, description, websites, social handles.
    """
    return _get(f"/onchain/networks/{network}/tokens/{address}/info")  # type: ignore[return-value]
