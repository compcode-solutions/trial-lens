"""Capture 390 and 1440 screenshots for C-285. Needs: playwright, next start on :3000."""
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots" / "c285"
BASE = "http://127.0.0.1:3000"


def shot(page, w: int, h: int, name: str) -> None:
    page.set_viewport_size({"width": w, "height": h})
    page.goto(BASE, wait_until="networkidle")
    page.screenshot(path=str(OUT / f"{name}-{w}.png"), full_page=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for w in (390, 1440):
            shot(page, w, 844 if w == 390 else 900, "ask")
            page.goto(f"{BASE}/evals", wait_until="networkidle")
            page.screenshot(path=str(OUT / f"evals-{w}.png"), full_page=True)
        browser.close()
    print("wrote", OUT)


if __name__ == "__main__":
    main()