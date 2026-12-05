"""Integration tests for the Solana Token Due-Diligence Agent.

Runs the real CLI against the live CoinGecko public API (no key).
Checks: exit codes, memo sections, real numbers present, no invented
data, correct peer ids (JUP = jupiter-exchange-solana, WIF = dogwifcoin).

Run:  .venv/bin/python test_agent.py
"""
from __future__ import annotations

import subprocess
import sys

PY = sys.executable  # the venv python

TOKENS = {
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "Wrapped SOL": "So11111111111111111111111111111111111111112",
    "JUP": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    # NOTE: RAY ends in X6R and WIF ends in zcjm — truncated versions 404.
    "RAY": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
    "WIF": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
}

# A real-looking but unlisted mint (44-char base58). CoinGecko should 404 it.
UNLISTED = "Hx7P3mK9qW2vR8tY4nB6cD1fG5hJ3kL9mN2pQ4rS7tU"
BAD = "not-an-address"


def run_cli(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PY, "agent.py", *args], capture_output=True, text=True, timeout=120
    )


def has_key() -> bool:
    """True when a real Analyst key is configured (env var or .env)."""
    import os
    from pathlib import Path

    if os.getenv("COINGECKO_API_KEY", "").strip():
        return True
    env_file = Path(".env")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith("COINGECKO_API_KEY=") and line.split("=", 1)[1].strip():
                return True
    return False


def check(name: str, cond: bool, detail: str = "") -> bool:
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f" — {detail}" if detail and not cond else ""))
    return cond


def main() -> int:
    ok = True
    for name, addr in TOKENS.items():
        print(f"== {name} ({addr[:8]}…) ==")
        r = run_cli(addr, "--no-peers")
        ok &= check("exit 0", r.returncode == 0, f"exit={r.returncode} stderr={r.stderr[:200]}")
        memo = r.stdout
        ok &= check("memo title", memo.startswith("# Due-Diligence Memo"))
        ok &= check("verdict section", "## Verdict:" in memo)
        ok &= check("market snapshot", "## Market snapshot" in memo)
        ok &= check("price present, not n/a", "| Price | $" in memo and "| Price | n/a" not in memo)
        ok &= check("mcap present", "| Market cap | $" in memo and "| Market cap | n/a" not in memo)
        ok &= check("24h change present", "| 24h change |" in memo and "n/a" not in memo.split("| 24h change |")[1].split("\n")[0])
        ok &= check("no scientific notation", "e-0" not in memo and "e+0" not in memo)
        ok &= check("source links", "coingecko.com/en/coins/" in memo and "solscan.io/token/" in memo)
        if has_key():
            ok &= check("full mode", "Mode:** full (market + onchain)" in memo)
            ok &= check("onchain liquidity", "Liquidity (total reserve" in memo)
            ok &= check("holder table", "## Holder concentration" in memo and "|" in memo)
            ok &= check("token safety", "## Token safety (onchain info)" in memo)
            ok &= check("no 'not available' for onchain", "Not available in market-only mode" not in memo)
        else:
            ok &= check("market-only honesty", "market-only" in memo)
            ok &= check("skipped checks listed", "## Checks not run" in memo)
        ok &= check("7d sparkline", "7-day price:" in memo)

    print("== peer comparison (BONK, with peers) ==")
    r = run_cli(TOKENS["BONK"])
    ok &= check("exit 0", r.returncode == 0, f"exit={r.returncode}")
    memo = r.stdout
    ok &= check("peer table", "## Peer comparison" in memo)
    for peer in ("Solana (SOL)", "Bonk (BONK)", "dogwifhat (WIF)", "Jupiter (JUP)", "Raydium (RAY)", "Pyth Network (PYTH)"):
        ok &= check(f"peer row: {peer}", peer in memo)
    ok &= check("no wrong Jupiter Project row", "Jupiter Project" not in memo)

    print("== negative: unlisted token ==")
    r = run_cli(UNLISTED)
    ok &= check("exit 2", r.returncode == 2, f"exit={r.returncode}")
    ok &= check("clear message", "no listing" in r.stderr.lower())

    print("== negative: malformed address ==")
    r = run_cli(BAD)
    ok &= check("exit 2", r.returncode == 2, f"exit={r.returncode}")

    print("== JSON mode ==")
    r = run_cli(TOKENS["BONK"], "--json", "--no-peers")
    import json

    try:
        data = json.loads(r.stdout)
        ok &= check("valid JSON", True)
        expected_mode = "full" if has_key() else "market-only"
        ok &= check("mode field", data.get("mode") == expected_mode, f"mode={data.get('mode')}")
        ok &= check("risk flags", isinstance(data.get("risk", {}).get("flags"), list))
        if has_key():
            oc = data.get("onchain_attributes") or {}
            ok &= check("onchain attrs present", bool(oc.get("fdv_usd") or oc.get("market_cap_usd")))
            info_attrs = data.get("info_attributes") or {}
            ok &= check("info attrs present", "holders" in info_attrs)
    except json.JSONDecodeError as exc:
        ok &= check("valid JSON", False, str(exc))

    print("\nALL PASS" if ok else "\nSOME FAILURES")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
