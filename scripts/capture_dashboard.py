"""Capture current dashboard evidence for the Word report (requires Playwright)."""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main():
    target = ROOT / "docs/images"
    target.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 1100}, device_scale_factor=2)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((ROOT / "dashboard/index.html").as_uri(), wait_until="load")
        page.wait_for_selector("#qualityList .q-item")
        for view in ["overview", "dashboard", "funnel", "retention", "product", "user"]:
            page.locator(f'[data-view="{view}"]').click()
            page.wait_for_timeout(400)  # let ECharts finish its animation before capture
            card = page.locator(f"#view-{view} .card").first
            if view == "overview":
                page.screenshot(path=str(target / "shot_overview.png"))
            else:
                card.screenshot(path=str(target / f"shot_{view}.png"))
            print(f"captured {view}")
        browser.close()
    if errors:
        raise RuntimeError("Browser errors: " + "; ".join(errors))


if __name__ == "__main__":
    main()
