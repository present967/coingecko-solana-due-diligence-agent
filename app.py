"""Streamlit web UI for the Solana Token Due-Diligence Agent.

Run:  streamlit run app.py
Then paste a Solana token mint address and get the same memo the CLI
produces, plus a holder-concentration chart and a peer table.
"""
from __future__ import annotations

import streamlit as st

import coingecko
from agent import run
from checks import risk_score
from memo import fmt_usd

EXAMPLES = {
    "BONK": "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    "Wrapped SOL": "So11111111111111111111111111111111111111112",
    "Jupiter (JUP)": "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN",
    "Raydium (RAY)": "4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R",
    "dogwifhat (WIF)": "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm",
}

st.set_page_config(page_title="Solana Token Due-Diligence Agent", layout="wide")
st.title("🔍 Solana Token Due-Diligence Agent")
st.markdown(
    "Paste a Solana token mint address. In ~30 seconds you get a memo with "
    "price, market cap, liquidity, holder concentration and risk signals — "
    "every number linked to its [CoinGecko](https://www.coingecko.com) source. "
    "Research, not financial advice."
)

if coingecko.has_key():
    st.success("Full mode: Analyst API key detected — onchain data included.")
else:
    st.info(
        "Market-only mode: no `COINGECKO_API_KEY` set. The memo covers market "
        "data; onchain liquidity / pools / holders need the free Analyst key."
    )

if "addr_input" not in st.session_state:
    st.session_state.addr_input = EXAMPLES["BONK"]

col_input, col_btn = st.columns([4, 1])
with col_input:
    address = st.text_input(
        "Token mint address",
        key="addr_input",
        placeholder="DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
    )
with col_btn:
    st.write("")
    st.write("")
    go = st.button("Run diligence", type="primary")

st.markdown("**Try one:**")
cols = st.columns(len(EXAMPLES))
for col, (label, addr) in zip(cols, EXAMPLES.items()):
    if col.button(label):
        st.session_state.addr_input = addr
        st.session_state.report = None
        st.rerun()

if go and address:
    with st.spinner("Fetching CoinGecko data…"):
        report = run(address.strip())
    if report["coin"] is None:
        st.error(report["coin_error"])
        st.stop()
    st.session_state.report = report

report = st.session_state.get("report")
if report:
    verdict = risk_score(report["risk"]["flags"])
    md = (report["coin"] or {}).get("market_data", {}) or {}
    price = (md.get("current_price") or {}).get("usd")
    mcap = (md.get("market_cap") or {}).get("usd")
    vol = (md.get("total_volume") or {}).get("usd")
    chg24 = md.get("price_change_percentage_24h")

    st.header(f"Verdict: {verdict}")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Price", fmt_usd(price))
    m2.metric("Market cap", fmt_usd(mcap))
    m3.metric("24h volume", fmt_usd(vol))
    m4.metric("24h change", f"{chg24:+.2f}%" if chg24 is not None else "n/a")

    st.subheader("Risk signals")
    for flag in report["risk"]["flags"]:
        icon = {"HIGH": "🔴", "MEDIUM": "🟡", "INFO": "ℹ️"}.get(flag["level"], "•")
        st.write(f"{icon} **[{flag['level']}] {flag['code']}** — {flag['message']}")
    if report["risk"]["skipped"]:
        st.caption("Not checked (data unavailable): " + "; ".join(report["risk"]["skipped"]))

    holders = report.get("holders")
    holder_rows = []
    if holders is not None:
        holder_rows = ((holders.get("data") or {}).get("attributes") or {}).get("holders") or []
    if holder_rows:
        st.subheader("Top holders")
        st.bar_chart(
            [
                {
                    "holder": str(r.get("address", ""))[:10] + "…",
                    "share %": float(r.get("percentage") or 0),
                }
                for r in holder_rows[:10]
            ],
            x="holder",
            y="share %",
        )

    info = report.get("info")
    if info is not None:
        ia = ((info.get("data") or {}).get("attributes") or {})
        h = ia.get("holders") or {}
        dist = h.get("distribution_percentage") or {}
        st.subheader("Token safety")
        s1, s2, s3, s4 = st.columns(4)
        s1.metric("Holders", f"{h.get('count', 'n/a'):,}" if isinstance(h.get("count"), int) else "n/a")
        s2.metric("Top 10 share", f"{dist.get('top_10', 'n/a')}%")
        _gt = ia.get("gt_score")
        s3.metric("GT score", f"{float(_gt):.1f}" if isinstance(_gt, (int, float)) else "n/a")
        s4.metric("Honeypot", str(ia.get("is_honeypot")))
        st.write(
            f"Mint authority: `{ia.get('mint_authority') or 'none'}` · "
            f"Freeze authority: `{ia.get('freeze_authority') or 'none'}` · "
            f"Developer holding: {ia.get('developer_holding_percentage', 'n/a')}%"
        )

    if report.get("peers"):
        st.subheader("Peer comparison")
        st.dataframe(
            [
                {
                    "Token": f"{p.get('name')} ({(p.get('symbol') or '').upper()})",
                    "Price": fmt_usd(p.get("current_price")),
                    "Market cap": fmt_usd(p.get("market_cap")),
                    "24h %": (
                        f"{p.get('price_change_percentage_24h_in_currency'):+.2f}%"
                        if p.get("price_change_percentage_24h_in_currency") is not None
                        else "n/a"
                    ),
                    "7d %": (
                        f"{p.get('price_change_percentage_7d_in_currency'):+.2f}%"
                        if p.get("price_change_percentage_7d_in_currency") is not None
                        else "n/a"
                    ),
                    "24h volume": fmt_usd(p.get("total_volume")),
                }
                for p in report["peers"]
            ],
            use_container_width=True,
        )

    st.subheader("Full memo")
    st.markdown(report["memo"])
    st.download_button(
        "Download memo (.md)",
        data=report["memo"],
        file_name=f"diligence-{report['address'][:8]}.md",
        mime="text/markdown",
    )
