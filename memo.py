"""Memo renderer: turns fetched data into a Markdown due-diligence memo.

Rule of the product: every number in the memo links to its source.
CoinGecko numbers link to the CoinGecko coin page (and the API endpoint
they came from); the token itself links to Solscan and Dexscreener.
Nothing is invented — unavailable data is shown as "not available"
with the reason (usually: needs the Analyst key).
"""
from __future__ import annotations

from datetime import datetime, timezone

SPARK_CHARS = "▁▂▃▄▅▆▇█"


def fmt_usd(value) -> str:
    if value is None:
        return "n/a"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return "n/a"
    if v >= 1_000_000_000:
        return f"${v / 1e9:,.2f}B"
    if v >= 1_000_000:
        return f"${v / 1e6:,.2f}M"
    if v >= 1_000:
        return f"${v / 1e3:,.1f}K"
    if v >= 1:
        return f"${v:,.2f}"
    if v > 0:
        # Tiny prices (meme coins): never scientific notation.
        return "$" + f"{v:.10f}".rstrip("0").rstrip(".")
    return "$0"


def _fmt_pct(value) -> str:
    if value is None:
        return "n/a"
    try:
        return f"{float(value):+.2f}%"
    except (TypeError, ValueError):
        return "n/a"


def _sparkline(prices: list[float]) -> str:
    if not prices:
        return ""
    lo, hi = min(prices), max(prices)
    if hi == lo:
        return SPARK_CHARS[3] * len(prices)
    span = hi - lo
    return "".join(SPARK_CHARS[min(7, int((p - lo) / span * 8))] for p in prices)


def render_memo(
    address: str,
    coin: dict | None,
    onchain: dict | None,
    pools: dict | None,
    holders: dict | None,
    risk: dict,
    peers: list[dict] | None = None,
    chart_prices: list[float] | None = None,
    info: dict | None = None,
) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []

    if coin:
        name = coin.get("name", "Unknown")
        symbol = (coin.get("symbol") or "?").upper()
        coin_id = coin.get("id", "")
    else:
        name, symbol, coin_id = "Unknown token", "?", ""

    cg_url = f"https://www.coingecko.com/en/coins/{coin_id}" if coin_id else "https://www.coingecko.com"
    lines.append(f"# Due-Diligence Memo — {name} ({symbol})")
    lines.append("")
    lines.append(f"- **Token:** `{address}`")
    lines.append(f"- **Sources:** [CoinGecko]({cg_url}) · "
                 f"[Solscan](https://solscan.io/token/{address}) · "
                 f"[Dexscreener](https://dexscreener.com/solana/{address})")
    lines.append(f"- **Generated:** {now} · **Mode:** "
                 f"{'full (market + onchain)' if onchain is not None else 'market-only (no Analyst key)'}")
    lines.append("")

    # ---- verdict ----------------------------------------------------------
    from checks import risk_score

    verdict = risk_score(risk["flags"])
    lines.append(f"## Verdict: {verdict}")
    lines.append("")
    for flag in risk["flags"]:
        mark = {"HIGH": "🔴", "MEDIUM": "🟡", "INFO": "ℹ️"}.get(flag["level"], "•")
        lines.append(f"- {mark} **[{flag['level']}] {flag['code']}** — {flag['message']}")
    lines.append("")

    # ---- market snapshot --------------------------------------------------
    md = (coin or {}).get("market_data", {}) or {}
    price = (md.get("current_price") or {}).get("usd")
    mcap = (md.get("market_cap") or {}).get("usd")
    vol = (md.get("total_volume") or {}).get("usd")
    chg24 = md.get("price_change_percentage_24h")
    chg7 = md.get("price_change_percentage_7d")
    ath = (md.get("ath") or {}).get("usd")
    circ = md.get("circulating_supply")
    rank = coin.get("market_cap_rank") if coin else None

    lines.append("## Market snapshot")
    lines.append("")
    lines.append("| Metric | Value | Source |")
    lines.append("|---|---|---|")
    lines.append(f"| Price | {fmt_usd(price)} | [CoinGecko]({cg_url}) |")
    lines.append(f"| Market cap | {fmt_usd(mcap)} | [CoinGecko]({cg_url}) |")
    lines.append(f"| 24h volume | {fmt_usd(vol)} | [CoinGecko]({cg_url}) |")
    lines.append(f"| 24h change | {_fmt_pct(chg24)} | [CoinGecko]({cg_url}) |")
    lines.append(f"| 7d change | {_fmt_pct(chg7)} | [CoinGecko]({cg_url}) |")
    lines.append(f"| All-time high | {fmt_usd(ath)} | [CoinGecko]({cg_url}) |")
    lines.append(f"| Circulating supply | {f'{circ:,.0f}' if circ else 'n/a'} | [CoinGecko]({cg_url}) |")
    lines.append(f"| Market-cap rank | #{rank} | [CoinGecko]({cg_url}) |" if rank else "| Market-cap rank | n/a | [CoinGecko](https://www.coingecko.com) |")
    if chart_prices:
        lines.append("")
        lines.append(f"**7-day price:** `{_sparkline(chart_prices)}` "
                     f"(low {fmt_usd(min(chart_prices))} → high {fmt_usd(max(chart_prices))})")
    lines.append("")

    # ---- onchain: liquidity & pools ---------------------------------------
    lines.append("## Liquidity & pools (onchain)")
    lines.append("")
    if onchain is not None:
        attrs = (onchain.get("data") or {}).get("attributes") or {}
        # The token endpoint reports total_reserve_in_usd, not liquidity_usd.
        liq = attrs.get("liquidity_usd") or attrs.get("total_reserve_in_usd")
        fdv = attrs.get("fdv_usd") or attrs.get("market_cap_usd")
        vol24 = (attrs.get("volume_usd") or {}).get("h24")
        lines.append(f"- **Liquidity (total reserve across pools):** {fmt_usd(liq)}")
        lines.append(f"- **Fully diluted valuation:** {fmt_usd(fdv)}")
        lines.append(f"- **24h onchain volume:** {fmt_usd(vol24)}")
        lines.append(f"- **Source:** [CoinGecko Onchain API]"
                     f"(https://www.coingecko.com/en/api) — "
                     f"[token](https://www.geckoterminal.com/solana/pools/{address})")
        if pools is not None:
            lines.append("")
            lines.append("| Pool | Reserve | 24h volume | Created |")
            lines.append("|---|---|---|---|")
            for pool in (pools.get("data") or [])[:5]:
                pa = pool.get("attributes") or {}
                lines.append(
                    f"| {pa.get('name', 'pool')} | {fmt_usd(pa.get('reserve_in_usd'))} | "
                    f"{fmt_usd((pa.get('volume_usd') or {}).get('h24'))} | "
                    f"{pa.get('pool_created_at', 'n/a')[:10]} |"
                )
    else:
        lines.append("- **Not available in market-only mode.** Onchain liquidity, "
                     "pools and holder data need the free CoinGecko Analyst API key "
                     "(set `COINGECKO_API_KEY` in `.env`). No numbers are guessed here.")
    lines.append("")

    # ---- holders ----------------------------------------------------------
    lines.append("## Holder concentration")
    lines.append("")
    holder_rows = []
    if holders is not None:
        # Real shape: data.attributes.holders[].{rank, address, percentage, value}
        holder_rows = ((holders.get("data") or {}).get("attributes") or {}).get("holders") or []
    if holder_rows:
        lines.append("| Rank | Holder | Share | Value |")
        lines.append("|---|---|---|---|")
        for row in holder_rows[:10]:
            lines.append(
                f"| {row.get('rank', '?')} | `{str(row.get('address', ''))[:12]}…` | "
                f"{row.get('percentage', 'n/a')}% | {fmt_usd(row.get('value'))} |"
            )
    elif holders is not None:
        lines.append("Onchain API returned no holder rows for this token.")
    else:
        lines.append("Not available in market-only mode (needs Analyst key).")
    lines.append("")

    # ---- token safety (onchain info endpoint) -----------------------------
    lines.append("## Token safety (onchain info)")
    lines.append("")
    if info is not None:
        ia = ((info.get("data") or {}).get("attributes") or {})
        h = ia.get("holders") or {}
        dist = h.get("distribution_percentage") or {}
        lines.append(f"- **Holders:** {h.get('count', 'n/a'):,}" if isinstance(h.get("count"), int) else f"- **Holders:** {h.get('count', 'n/a')}")
        lines.append(
            "- **Supply distribution:** top 10 "
            f"{dist.get('top_10', 'n/a')}% · 11–20 {dist.get('11_20', 'n/a')}% · "
            f"21–40 {dist.get('21_40', 'n/a')}% · rest {dist.get('rest', 'n/a')}%"
        )
        lines.append(f"- **Mint authority:** {ia.get('mint_authority') or 'none (renounced/unknown)'}")
        lines.append(f"- **Freeze authority:** {ia.get('freeze_authority') or 'none (renounced/unknown)'}")
        lines.append(f"- **Honeypot flag:** {ia.get('is_honeypot')}")
        gt = ia.get("gt_score")
        gt_str = f"{float(gt):.1f}" if isinstance(gt, (int, float)) else str(gt)
        lines.append(f"- **GeckoTerminal score:** {gt_str} "
                     f"(verified: {ia.get('gt_verified')})")
        dev = ia.get("developer_holding_percentage")
        lines.append(f"- **Developer holding:** {dev}%" if dev is not None else "- **Developer holding:** n/a")
        lines.append("- **Source:** [CoinGecko Onchain API — token info]"
                     "(https://docs.coingecko.com/reference/token-info-by-token-address)")
    else:
        lines.append("Not available in market-only mode (needs Analyst key).")
    lines.append("")

    # ---- peer comparison --------------------------------------------------
    if peers:
        lines.append("## Peer comparison (Solana tokens, CoinGecko markets)")
        lines.append("")
        lines.append("| Token | Price | Market cap | 24h | 7d | 24h volume |")
        lines.append("|---|---|---|---|---|---|")
        for p in peers:
            lines.append(
                f"| {p.get('name', p.get('id', '?'))} ({(p.get('symbol') or '').upper()}) | "
                f"{fmt_usd(p.get('current_price'))} | {fmt_usd(p.get('market_cap'))} | "
                f"{_fmt_pct(p.get('price_change_percentage_24h_in_currency'))} | "
                f"{_fmt_pct(p.get('price_change_percentage_7d_in_currency'))} | "
                f"{fmt_usd(p.get('total_volume'))} |"
            )
        lines.append("")
        lines.append("_Source: [CoinGecko /coins/markets]"
                     "(https://www.coingecko.com/en/api/documentation) — "
                     "same request that priced the token above._")
        lines.append("")

    # ---- skipped checks ---------------------------------------------------
    if risk.get("skipped"):
        lines.append("## Checks not run (data unavailable)")
        lines.append("")
        for item in risk["skipped"]:
            lines.append(f"- {item}")
        lines.append("")

    lines.append("---")
    lines.append(
        "_Generated by the Solana Token Due-Diligence Agent. Market data: CoinGecko API "
        "(`/coins/solana/contract`, `/coins/markets`, `/coins/{id}/market_chart`). "
        "Onchain data: CoinGecko Onchain API (requires free Analyst key). "
        "This memo is research, not financial advice. DYOR._"
    )
    lines.append("")
    return "\n".join(lines)
