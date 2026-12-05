# Demo video script — Solana Token Due-Diligence Agent (≤ 3:00)

Record: screen capture, 1280×720, terminal + browser. Narration in English
(slow, clear). No slides — everything shown is the real tool running
against the live CoinGecko API. Total 2:50.

---

## 0:00–0:20 — Hook (terminal, BONK memo already open in the editor)
**On screen:** the BONK memo (`memos/bonk.md`) open, cursor on the Verdict line.
**Say:** "Before you buy a Solana meme coin, you get thirty seconds. This
is a due-diligence memo — price, liquidity, holders, risk signals — and
every number links back to its source."

## 0:20–1:20 — CLI: address in, memo out (terminal)
**On screen:** clean terminal.
**Do:**
1. `python agent.py DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`
2. Memo streams out. Pause and highlight (mouse) as you speak:
   - Verdict: LOW RISK, no red flags
   - Market snapshot: price, $150M market cap, 24h volume
   - Liquidity $1.24M + top 5 pools with creation dates
   - Top holders: rank 1 owns 10.4%, top 10 own 40.8%
   - Token safety: 1,015,140 holders, mint/freeze authority "no",
     GeckoTerminal score 59.6
**Say:** "One command, one address. The market data comes from CoinGecko's
public API — no key needed. The onchain part — pools, holders, the safety
checks — uses the free Analyst key. No key, no guessing: the memo just
tells you what it couldn't check."
**Do:** open the CoinGecko coin link from the memo in the browser (one
click) to prove the price matches the source.

## 1:20–2:20 — Web UI: same memo, charts (browser, localhost:8501)
**On screen:** `streamlit run app.py`, BONK pre-filled.
**Do:**
1. Click **Run diligence**.
2. Point at the four metrics, the verdict, the risk signals.
3. Scroll to the **Top holders** bar chart, then the **Token safety**
   panel (holders, top-10 share, GT score, honeypot flag).
4. Scroll to the **Peer comparison** table (SOL, JUP, PYTH, RAY, BONK, WIF).
5. Click **Jupiter (JUP)** and run it: verdict flips to HIGH RISK —
   top 10 holders own 64.7%. "Same tool, different answer — because the
   data is different."
**Say:** "Same engine, web version. And it doesn't just say 'risky' — it
shows you the two wallets holding a quarter of the supply each."

## 2:20–2:50 — Close (terminal + README)
**On screen:** `cat README.md` (top) and the GitHub repo page.
**Say:** "Data from the CoinGecko API, running on Solana. CLI and web UI,
tests included, free to run. Links in the description."
**On screen (final card, 3 seconds):** repo URL + "Data: CoinGecko API ·
Built on Solana · Not financial advice."

---

## Recording notes
- Use the BONK memo for the hook and CLI (LOW RISK reads cleanly); use
  JUP in the web UI to show a HIGH RISK verdict with a visible cause.
- If the API is slow, the CLI prints progress to stderr — keep it in frame,
  it proves the calls are live.
- Do NOT show the `.env` file or the API key on screen at any point.
  The "Full mode" banner in the UI is the only key evidence needed.
- If a take fails on rate limiting (429), wait 60 seconds and re-run;
  the wrapper retries automatically.
