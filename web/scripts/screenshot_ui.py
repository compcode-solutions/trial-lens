"""Press the real controls at 390 and 1440 px and keep the pictures. Needs: playwright, the API on :8000, next start on :3000."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots" / "c285"
BASE = "http://127.0.0.1:3000"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=sys.argv[1] if len(sys.argv) > 1 else None)
        for w, h in ((390, 844), (1440, 900)):
            page = browser.new_page(viewport={"width": w, "height": h})
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))

            def ask(example: str, name: str, agent: bool = False) -> str:
                page.goto(BASE, wait_until="networkidle")
                if agent:
                    page.get_by_role("button", name="Agent (tools)").click()
                page.get_by_role("button", name=example).click()
                page.get_by_role("button", name="Ask", exact=True).click()
                text = page.locator(".answer").inner_text(timeout=20000)
                page.screenshot(path=str(OUT / f"{name}-{w}.png"), full_page=True)
                return text

            assert "[NCT" in ask("Example: lecanemab", "ask")
            assert "[NCT" in ask("Example: India", "india")
            assert "don't cover" in ask("Example: not covered", "not-covered")
            assert "can't advise" in ask("Example: advice", "advice")
            assert "[NCT" in ask("Example: lecanemab", "agent", agent=True)
            assert page.locator(".trace tbody tr").count() >= 1
            page.goto(f"{BASE}/evals", wait_until="networkidle")
            page.screenshot(path=str(OUT / f"evals-{w}.png"), full_page=True)
            wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert wide <= 0 and not errors, (wide, errors)
            page.close()
        browser.close()
    print("PASS", OUT)


if __name__ == "__main__":
    main()
