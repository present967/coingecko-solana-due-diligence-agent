# Solana Token Due-Diligence Agent

Paste a Solana token mint address. In ~30 seconds you get a **due-diligence
memo**: price, market cap, liquidity, holder concentration, pool age,
mint/freeze authority, honeypot flag, risk signals, and a peer comparison —
**every number linked to its source**. Built for the CoinGecko Long Tail:
AI Agents with CoinGecko Data track (Superteam Earn).

![Web UI — result](screenshots/ui-result.png)

> This is research, not financial advice. The agent reports what the data
> says; it never invents a number. When data is unavailable, the memo says
> so instead of guessing.

## What it does

```
$ python agent.py DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263   # BONK
# Due-Diligence Memo — Bonk (BONK)
# Verdict: LOW RISK (v1 checks)
#   Price $0.00000171 · Market cap $150.27M · 24h volume $38.77M
#   Liquidity (total reserve) $1.24M · Holders 1,015,140 · Top 10 own 40.8%
```

- **CLI** (`agent.py`) — address in, Markdown memo out (stdout + `--out` file,
  `--json` for machines).
- **Web UI** (`app.py`, Streamlit) — same memo, plus a top-holders bar chart,
  token-safety panel, and a peer-comparison table. One-click example tokens.
- **Risk rules** (`checks.py`) — 8 checks, each with the evidence next to the
  verdict: low liquidity, holder concentration, extreme 24h move, new pool,
  micro cap, high turnover, mint/freeze authority, honeypot.
- **Sample memos** in [`memos/`](memos/) (BONK, SOL, JUP, RAY, WIF — real
  data, generated 2026-12-05).

## How CoinGecko API is used

CoinGecko is the data, not a decoration — without it there is no memo.

| Layer | Endpoints | Key needed? |
|---|---|---|
| Market data | `/coins/solana/contract/{address}` (price, mcap, volume, 24h/7d change, ATH, supply, tickers), `/coins/markets` (peer comparison), `/coins/{id}/market_chart` (7-day sparkline) | No — public endpoints |
| Onchain data | `/onchain/networks/solana/tokens/{address}` (price, FDV, total reserve, 24h volume), `…/pools` (reserves, volume, creation time), `…/top_holders` (top 10 wallets), `…/info` (holder count, top-10 distribution, mint/freeze authority, honeypot flag, GeckoTerminal score, dev holding) | Yes — free Analyst key |

Two modes, both honest:

- **Market-only mode** (no key): the memo covers market data and says plainly
  which onchain checks were skipped. Nothing is guessed.
- **Full mode** (Analyst key in `.env`): all onchain sections are filled in.

The Analyst key is a **Pro key**, so it is sent to
`pro-api.coingecko.com` with the `x-cg-pro-api-key` header. (Sending a Pro
key to the public host returns 400 `error_code 10010` — the wrapper
detects that and falls back to the public host with the demo header, then
to no key at all, instead of crashing.)

## How Solana is used

- **Input is a Solana token mint address.** Everything starts from it.
- **Data is Solana onchain data**: pools, reserves, holders and token safety
  come from CoinGecko's Onchain API for the `solana` network.
- **Risk rules target real Solana-meme-coin risks**: thin liquidity, holder
  concentration, fresh pools, active mint/freeze authority, honeypots.
- **Every memo links out** to [Solscan](https://solscan.io) and
  [Dexscreener](https://dexscreener.com) for the same token, so any number
  can be checked independently.

## Run it (3 steps)

```bash
git clone <repo> && cd solana-diligence-agent
pip install -r requirements.txt
cp .env.example .env   # optional: add COINGECKO_API_KEY for full mode
python agent.py So11111111111111111111111111111111111111112   # Wrapped SOL
```

Web UI:

```bash
streamlit run app.py
```

Get the free Analyst key from the access form linked on the
[Superteam Earn listing](https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/)
(50k calls, expires 2026-12-31), then put it in `.env`:

```
COINGECKO_API_KEY=CG-xxxx...
```

`.env` is git-ignored. Never commit a real key — `.env.example` only holds
the placeholder name.

## Screenshots

| | |
|---|---|
| ![Landing](screenshots/ui-landing.png) | ![Result](screenshots/ui-result.png) |
| *Web UI — paste an address, one-click examples* | *Verdict, metrics, risk signals, top-holders chart* |
| ![Peers](screenshots/ui-peers.png) | ![CLI](screenshots/cli-memo.png) |
| *Peer comparison + full memo in the UI* | *CLI memo, terminal* |

## Tests

```bash
python test_agent.py
```

Runs the real CLI against the live CoinGecko API (no key needed for the
market-mode assertions): 5 real tokens (BONK, Wrapped SOL, JUP, RAY, WIF),
peer comparison, negative cases (unlisted token, malformed address), and
JSON mode. With a key configured it additionally asserts the onchain
sections are populated. Last run: **ALL PASS** (2026-12-05).

## Files

```
agent.py            CLI entry: address in, memo out
coingecko.py        API wrapper (public + onchain, key optional, auto-degrade)
checks.py           risk rules (pure functions)
memo.py             Markdown memo renderer (every number sourced)
app.py              Streamlit web UI
test_agent.py       integration tests against the live API
screenshot.py       regenerates screenshots/ (Playwright + local Chromium)
requirements.txt    requests + streamlit + python-dotenv
.env.example        COINGECKO_API_KEY= (placeholder only)
memos/              sample memos for 5 real tokens
screenshots/        UI + CLI screenshots used above
```

## Limitations (read before trusting a verdict)

- **Risk rules are heuristics, not a verdict on the project.** Wrapped SOL
  reads as HIGH RISK on holder concentration because exchanges custody
  large amounts — the flag is real data, the interpretation is yours.
- **Onchain reserve figures are exactly as reported by CoinGecko** and can
  include low-quality pools; the memo links each pool to GeckoTerminal so
  you can inspect it.
- **Top-holders data is Beta** (CoinGecko's own label) and updates ~every
  60 seconds; holder counts move.
- **Free-tier rate limits apply** (~10–30 calls/min on public endpoints);
  the wrapper retries 429s with backoff.
- **Not financial advice.** DYOR.
