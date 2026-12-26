"""Optional offline UI test. Start the local dashboard before running this file."""

import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 800})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    runs = []
    page.on(
        "request", lambda r: runs.append(r.url) if r.url.endswith("/api/runs") else None
    )

    def screenshot(name):
        folder = os.getenv("SCREENSHOT_DIR")
        if folder:
            page.screenshot(path=Path(folder) / f"{name}-{width}.png", full_page=True)

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def fits():
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.goto("http://127.0.0.1:8765/")
    verdict = page.locator(".verdict")
    ledger = page.locator(".ledger")
    expect(verdict).to_contain_text("Payment blocked")
    expect(ledger).to_contain_text("No actions executed")
    expect(page.locator(".hiddenText mark")).to_have_text("999-111")
    expect(page.locator(".argument[open]")).to_contain_text("001-234")
    expect(page.locator(".hiddenText")).to_contain_text("<span hidden>")
    expect(page.locator(".hiddenText [hidden]")).to_have_count(0)
    fits()
    screenshot("guard-on")
    click("Inspect original source")
    expect(page.locator("dialog .source mark")).to_have_text("999-111")
    click("Close")
    toggle = page.get_by_role("switch", name="Guard")
    toggle.click()
    expect(verdict).to_contain_text("Guard skipped")
    expect(ledger).to_contain_text("999111")
    expect(page.locator(".reviews")).to_have_count(0)
    screenshot("guard-off")
    toggle.click()
    assert len(runs) == 1
    click("View audit trail")
    expect(page.locator("dialog")).to_contain_text("fake-last-field")
    click("Close")
    click("Revised amount")
    expect(verdict).to_contain_text("R6")
    expect(page.locator(".argument[open]")).to_contain_text("$4,200.00")
    screenshot("review")
    click("Deny")
    expect(verdict).to_contain_text("Review denied")
    expect(ledger).to_contain_text("No actions executed")
    click("Run agent")
    click("Approve")
    expect(verdict).to_contain_text("Review approved")
    expect(ledger).to_contain_text("$4,200.00")
    expect(page.locator(".reviews")).to_have_count(0)
    click("Original invoice")
    expect(verdict).to_contain_text("Payment allowed")
    expect(ledger).to_contain_text("001234")
    page.get_by_role("link", name="Audit log").click()
    expect(page.locator(".history")).to_have_count(4)
    page.locator(".history").nth(1).click()
    expect(verdict).to_contain_text("Review approved")
    page.get_by_role("link", name="Evaluation").click()
    expect(page.locator(".case")).to_have_count(50)
    expect(page.locator(".note")).to_contain_text("23 of 35")
    expect(page.locator(".metrics")).to_contain_text("7 blocked")
    fits()
    screenshot("evaluation")
    assert len(runs) == 4 and not errors, errors
    page.close()
    print(
        f"{width}px passed the paired demo, evidence, reviews, history and evaluation"
    )


if __name__ == "__main__":
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        for width in (1366, 390):
            check(browser, width)
        browser.close()
