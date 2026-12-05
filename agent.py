"""Solana Token Due-Diligence Agent — CLI.

Usage:
    python agent.py <solana-token-mint-address> [--out memo.md] [--json] [--no-peers]

Examples:
    python agent.py DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263   # BONK
    python agent.py So11111111111111111111111111111111111111112   # Wrapped SOL

Modes:
    * No COINGECKO_API_KEY -> market-only mode: CoinGecko public endpoints
      (contract lookup, markets, 7d chart). Onchain sections say so.
    * With the free Analyst key in .env -> full mode: + onchain pools,
      liquidity and top holders.

Exit codes: 0 ok, 2 bad usage / token not listed, 3 API failure.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # reads .env if present; harmless when absent

import coingecko
from checks import risk_flags
from memo import render_memo


def run(address: str, want_peers: bool = True) -> dict:
    """Fetch everything and return the report dict (also rendered as memo)."""
    coin = None
    onchain = pools = holders = info = None
    coin_error: str | None = None

    try:
        coin = coingecko.contract_coin(address)
    except coingecko.TokenNotListed:
        coin_error = (
            f"CoinGecko has no listing for {address}. Market data is unavailable; "
            "onchain data needs the Analyst key."
        )
    except coingecko.OnchainUnavailable:
        coin_error = (
            "CoinGecko refused the public lookup (401). If you set a key, check "
            "that COINGECKO_API_KEY is valid; otherwise the public endpoints "
            "may have changed — see the README."
        )
    except coingecko.RateLimited as exc:
        raise SystemExit(f"[!] CoinGecko rate limit: {exc}. Wait a minute and retry.") from exc

    if coingecko.has_key() and coin is not None:
        # Full mode: try onchain, degrade per-endpoint on 401.
        for name, fn in (
            ("token", coingecko.onchain_token),
            ("pools", coingecko.onchain_pools),
            ("holders", coingecko.top_holders),
            ("info", coingecko.onchain_token_info),
        ):
            try:
                result = fn(address)
            except coingecko.OnchainUnavailable as exc:
                print(f"[!] onchain {name} skipped: {exc}", file=sys.stderr)
                result = None
            except coingecko.TokenNotListed as exc:
                # e.g. an onchain sub-endpoint with no data for this token
                print(f"[!] onchain {name} unavailable: {exc}", file=sys.stderr)
                result = None
            except Exception as exc:  # noqa: BLE001 - keep the memo going
                print(f"[!] onchain {name} failed: {exc}", file=sys.stderr)
                result = None
            if name == "token":
                onchain = result
            elif name == "pools":
                pools = result
            elif name == "holders":
                holders = result
            else:
                info = result
    elif coingecko.has_key():
        print("[!] onchain lookup skipped: token has no CoinGecko listing.", file=sys.stderr)
    else:
        print(
            "[i] market-only mode: no COINGECKO_API_KEY set. "
            "Onchain liquidity/pools/holders are skipped (not guessed). "
            "Get the free Analyst key to unlock full mode.",
            file=sys.stderr,
        )

    # 7-day price history for the sparkline (public endpoint).
    chart_prices: list[float] = []
    if coin is not None:
        try:
            chart = coingecko.market_chart(coin["id"], days=7)
            chart_prices = [p[1] for p in chart.get("prices", [])][::6]  # thin it out
        except Exception as exc:  # noqa: BLE001 - sparkline is optional
            print(f"[!] 7d chart skipped: {exc}", file=sys.stderr)

    # Peer comparison (one public request for the whole set).
    peers: list[dict] = []
    if want_peers:
        try:
            peers = coingecko.peer_markets()
        except Exception as exc:  # noqa: BLE001 - comparison is optional
            print(f"[!] peer comparison skipped: {exc}", file=sys.stderr)

    risk = risk_flags(coin, onchain, pools, holders, info)
    memo = render_memo(
        address, coin, onchain, pools, holders, risk,
        peers=peers, chart_prices=chart_prices, info=info,
    )
    return {
        "address": address,
        "coin": coin,
        "coin_error": coin_error,
        "onchain": onchain,
        "pools": pools,
        "holders": holders,
        "info": info,
        "risk": risk,
        "peers": peers,
        "memo": memo,
        "mode": "full" if onchain is not None else "market-only",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="Solana token mint address")
    parser.add_argument("--out", default=None, help="also save the memo to this file")
    parser.add_argument("--json", action="store_true", help="print machine-readable JSON instead of the memo")
    parser.add_argument("--no-peers", action="store_true", help="skip the peer-comparison request")
    args = parser.parse_args(argv)

    address = args.address.strip()
    if len(address) < 32 or len(address) > 44:
        print(f"[!] '{address}' does not look like a Solana mint address.", file=sys.stderr)
        return 2

    report = run(address, want_peers=not args.no_peers)

    if report["coin"] is None:
        print(f"[!] {report['coin_error']}", file=sys.stderr)
        if report["mode"] == "market-only":
            print(
                "[i] Without a CoinGecko listing and without an Analyst key, "
                "there is nothing to report. Get the free key and retry.",
                file=sys.stderr,
            )
        return 2

    if args.json:
        slim = {
            "address": address,
            "mode": report["mode"],
            "name": report["coin"].get("name"),
            "symbol": report["coin"].get("symbol"),
            "risk": report["risk"],
            "market_data": report["coin"].get("market_data"),
            "onchain_attributes": ((report["onchain"] or {}).get("data") or {}).get("attributes"),
            "info_attributes": ((report["info"] or {}).get("data") or {}).get("attributes"),
        }
        print(json.dumps(slim, indent=2, default=str))
    else:
        print(report["memo"])

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report["memo"], encoding="utf-8")
        print(f"[i] memo saved to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
