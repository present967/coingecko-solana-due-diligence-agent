"""Risk rules for the Solana Token Due-Diligence Agent.

Pure functions: data in, flags out. Every flag carries its level and the
numbers it was computed from, so the memo can show the evidence next to
the verdict. Checks that need onchain data (Analyst key) are reported as
SKIPPED when the data is absent — never silently treated as "passed".
"""
from __future__ import annotations

from datetime import datetime, timezone

LIQUIDITY_FLOOR_USD = 50_000
CONCENTRATION_TOP10_PCT = 50.0
MICRO_CAP_USD = 1_000_000
NEW_POOL_DAYS = 7


def _num(value, default=None):
    try:
        return float(value) if value is not None else default
    except (TypeError, ValueError):
        return default


def _market_data(coin: dict | None) -> dict:
    return (coin or {}).get("market_data", {}) or {}


def _authority_active(value) -> bool:
    """Mint/freeze authority from the info endpoint.

    The API returns the authority address when active, and the string
    "no" (or null) when renounced — a bare truthiness test would flag
    the string "no" as active, which is wrong.
    """
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in ("", "no", "none", "null", "false", "renounced")


def risk_flags(
    coin: dict | None,
    onchain: dict | None,
    pools: dict | None,
    holders: dict | None,
    info: dict | None = None,
) -> dict:
    """Return {'flags': [...], 'skipped': [...]}.

    flag = {'level': 'HIGH'|'MEDIUM'|'INFO', 'code': str, 'message': str}
    Real response shapes (verified 2026-12-05 against the live API):
    - onchain token attributes: price_usd, fdv_usd, market_cap_usd,
      total_reserve_in_usd (no plain 'liquidity_usd' field), volume_usd.h24
    - pools: data[].attributes.{reserve_in_usd, volume_usd.h24, pool_created_at}
    - top_holders: data.attributes.holders[].{rank, address, percentage, value}
    - info: data.attributes.holders.{count, distribution_percentage.top_10},
      mint_authority, freeze_authority, is_honeypot, gt_score,
      developer_holding_percentage
    """
    flags: list[dict] = []
    skipped: list[str] = []
    md = _market_data(coin)

    # --- 1. Liquidity (onchain) / thin volume (market proxy) -------------
    oc_attrs = ((onchain or {}).get("data") or {}).get("attributes") or {}
    # The token endpoint reports total_reserve_in_usd, not liquidity_usd.
    liq = _num(oc_attrs.get("liquidity_usd")) or _num(oc_attrs.get("total_reserve_in_usd"))
    if liq is None and pools is not None:
        # Fallback: sum the reserves of the returned pools.
        liq = sum(
            _num((p.get("attributes") or {}).get("reserve_in_usd")) or 0
            for p in pools.get("data") or []
        ) or None
    if liq is not None:
        if liq < LIQUIDITY_FLOOR_USD:
            flags.append(
                {
                    "level": "HIGH",
                    "code": "LOW_LIQUIDITY",
                    "message": f"Liquidity ${liq:,.0f} (< ${LIQUIDITY_FLOOR_USD:,}) — "
                    "thin market, a single sell can move the price a lot.",
                }
            )
    else:
        skipped.append("liquidity (needs Analyst key — onchain data)")
        vol = _num(md.get("total_volume", {}).get("usd"))
        if vol is not None and vol < LIQUIDITY_FLOOR_USD:
            flags.append(
                {
                    "level": "HIGH",
                    "code": "THIN_VOLUME",
                    "message": f"24h volume only ${vol:,.0f} (< ${LIQUIDITY_FLOOR_USD:,}) — "
                    "very few buyers/sellers; exits may be hard.",
                }
            )

    # --- 2. Holder concentration (onchain) --------------------------------
    top10 = None
    info_attrs = ((info or {}).get("data") or {}).get("attributes") or {}
    dist = (info_attrs.get("holders") or {}).get("distribution_percentage") or {}
    if dist.get("top_10") is not None:
        top10 = _num(dist.get("top_10"))
    elif holders is not None:
        rows = ((holders.get("data") or {}).get("attributes") or {}).get("holders") or []
        shares = [_num(r.get("percentage")) for r in rows[:10]]
        shares = [s for s in shares if s is not None]
        if shares:
            top10 = sum(shares)
    if top10 is not None:
        if top10 > CONCENTRATION_TOP10_PCT:
            flags.append(
                {
                    "level": "HIGH",
                    "code": "HOLDER_CONCENTRATION",
                    "message": f"Top 10 holders own {top10:.1f}% of supply "
                    f"(> {CONCENTRATION_TOP10_PCT:.0f}%) — a few wallets can dump on everyone.",
                }
            )
    else:
        skipped.append("holder concentration (needs Analyst key — onchain data)")

    # --- 3. Extreme 24h move (market data) --------------------------------
    chg24 = _num(md.get("price_change_percentage_24h"))
    if chg24 is not None and (chg24 > 200 or chg24 < -50):
        flags.append(
            {
                "level": "MEDIUM",
                "code": "EXTREME_24H_MOVE",
                "message": f"24h price move {chg24:+.1f}% — verify what caused it before acting.",
            }
        )

    # --- 4. Pool age (onchain): earliest pool is the token's age ---------
    pool_created = None
    if pools is not None:
        created = [
            (p.get("attributes") or {}).get("pool_created_at")
            for p in pools.get("data") or []
        ]
        created = [c for c in created if c]
        if created:
            pool_created = min(created)
            try:
                created_dt = datetime.fromisoformat(pool_created.replace("Z", "+00:00"))
                age_days = (datetime.now(timezone.utc) - created_dt).days
                if age_days < NEW_POOL_DAYS:
                    flags.append(
                        {
                            "level": "MEDIUM",
                            "code": "NEW_POOL",
                            "message": f"Oldest pool created {age_days} day(s) ago "
                            f"(< {NEW_POOL_DAYS} days) — very new, treat as unproven.",
                        }
                    )
            except ValueError:
                pass
    if pool_created is None:
        skipped.append("pool age (needs Analyst key — onchain data)")

    # --- 5. Micro cap (market data) ---------------------------------------
    mcap = _num(md.get("market_cap", {}).get("usd"))
    if mcap is not None and mcap < MICRO_CAP_USD:
        flags.append(
            {
                "level": "MEDIUM",
                "code": "MICRO_CAP",
                "message": f"Market cap ${mcap:,.0f} (< ${MICRO_CAP_USD:,}) — "
                "very early / unverified, expect extreme volatility.",
            }
        )

    # --- 6. Turnover anomaly: 24h volume > market cap ---------------------
    vol = _num(md.get("total_volume", {}).get("usd"))
    if mcap and vol and vol > mcap:
        flags.append(
            {
                "level": "MEDIUM",
                "code": "HIGH_TURNOVER",
                "message": f"24h volume (${vol:,.0f}) exceeds market cap "
                f"(${mcap:,.0f}) — turnover over 100% in a day; check for wash trading.",
            }
        )

    # --- 7. Mint / freeze authority (onchain info endpoint) ---------------
    if info is not None:
        mint_auth = info_attrs.get("mint_authority")
        freeze_auth = info_attrs.get("freeze_authority")
        if _authority_active(mint_auth):
            flags.append(
                {
                    "level": "MEDIUM",
                    "code": "MINT_AUTHORITY_ACTIVE",
                    "message": f"Mint authority is still active ({mint_auth}) — "
                    "new tokens can be created.",
                }
            )
        if _authority_active(freeze_auth):
            flags.append(
                {
                    "level": "MEDIUM",
                    "code": "FREEZE_AUTHORITY_ACTIVE",
                    "message": f"Freeze authority is still active ({freeze_auth}) — "
                    "holder accounts can be frozen.",
                }
            )
        honeypot = info_attrs.get("is_honeypot")
        if honeypot is True:
            flags.append(
                {
                    "level": "HIGH",
                    "code": "HONEYPOT",
                    "message": "Flagged as a honeypot by CoinGecko/GeckoTerminal — "
                    "you may not be able to sell.",
                }
            )
        dev_pct = _num(info_attrs.get("developer_holding_percentage"))
        if dev_pct is not None and dev_pct > 10:
            flags.append(
                {
                    "level": "MEDIUM",
                    "code": "DEV_HOLDING_HIGH",
                    "message": f"Developer still holds {dev_pct:.1f}% of supply.",
                }
            )
    elif onchain is not None:
        skipped.append("mint/freeze authority, honeypot (info endpoint unavailable)")
    else:
        skipped.append("mint/freeze authority, honeypot (needs Analyst key — onchain data)")

    if not flags:
        flags.append(
            {
                "level": "INFO",
                "code": "NO_RED_FLAGS",
                "message": "No red flags in v1 checks — still DYOR. This is not financial advice.",
            }
        )
    return {"flags": flags, "skipped": skipped}


def risk_score(flags: list[dict]) -> str:
    """One-word verdict from the flags."""
    levels = [f["level"] for f in flags]
    if "HIGH" in levels:
        return "HIGH RISK"
    if "MEDIUM" in levels:
        return "MEDIUM RISK"
    return "LOW RISK (v1 checks)"
