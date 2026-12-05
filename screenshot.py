"""Take the README screenshots: Streamlit landing + result, CLI memo.

Starts Streamlit on :8501, drives it with Playwright (cached chromium),
and renders the real CLI memo output into a terminal-styled HTML page.

Run:  .venv/bin/python screenshot.py
Output: screenshots/*.png
"""
from __future__ import annotations

import html
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHOTS = HERE / "screenshots"
SHOTS.mkdir(exist_ok=True)

BONK = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"


def wait_for_streamlit(timeout: int = 60) -> None:
    for _ in range(timeout):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8501/", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError("Streamlit did not come up")


def cli_memo_html() -> Path:
    """Render the real CLI output (captured live) as a terminal page."""
    out = subprocess.run(
        [sys.executable, "agent.py", BONK, "--no-peers"],
        cwd=HERE, capture_output=True, text=True, timeout=120,
    )
    body = (out.stdout or "")[:6000]
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    body {{ background:#0d1117; color:#e6edf3; font-family:ui-monospace,Menlo,Consolas,monospace;
           font-size:14px; line-height:1.55; margin:0; padding:28px 32px; }}
    .cmd {{ color:#7ee787; }} .dim {{ color:#8b949e; }}
    pre {{ white-space:pre-wrap; word-wrap:break-word; margin:0; }}
    </style></head><body><pre><span class="cmd">$ python agent.py {BONK}</span>
<span class="dim">[i] market-only mode: no COINGECKO_API_KEY set. Onchain data skipped (not guessed).</span>
{html.escape(body)}</pre></body></html>"""
    path = SHOTS / "cli-memo.html"
    path.write_text(page, encoding="utf-8")
    return path


def main() -> int:
    from playwright.sync_api import sync_playwright

    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py",
         "--server.port", "8501", "--server.headless", "true"],
        cwd=HERE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_streamlit()
        with sync_playwright() as p:
            # Use the cached headless-shell build (no download needed).
            browser = p.chromium.launch(
                executable_path=(
                    "/home/hatch/.cache/ms-playwright/chromium_headless_shell-1248/"
                    "chrome-headless-shell-linux64/chrome-headless-shell"
                )
            )
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.goto("http://127.0.0.1:8501/", wait_until="networkidle")
            page.wait_for_timeout(2500)
            page.screenshot(path=str(SHOTS / "ui-landing.png"))
            print("saved ui-landing.png")

            page.get_by_role("button", name="Run diligence").click()
            page.get_by_text("Verdict:").wait_for(timeout=90000)
            page.wait_for_timeout(2500)
            page.screenshot(path=str(SHOTS / "ui-result.png"))
            print("saved ui-result.png")

            # Scroll the app container down to the peer-comparison table.
            page.mouse.wheel(0, 1100)
            page.wait_for_timeout(1200)
            page.mouse.wheel(0, 600)
            page.wait_for_timeout(1200)
            page.screenshot(path=str(SHOTS / "ui-peers.png"))
            print("saved ui-peers.png")

            memo_page = cli_memo_html()
            page2 = browser.new_page(viewport={"width": 1100, "height": 900})
            page2.goto(memo_page.as_uri())
            page2.wait_for_timeout(500)
            page2.screenshot(path=str(SHOTS / "cli-memo.png"), full_page=True)
            print("saved cli-memo.png")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
