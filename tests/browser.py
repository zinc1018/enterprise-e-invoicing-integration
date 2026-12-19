"""Run against the seeded Docker service."""
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    page = browser.new_page(viewport={"width":1320,"height":920}, timezone_id="UTC")
    page.set_default_timeout(6000)
    page.goto("http://127.0.0.1:8090/")
    page.wait_for_selector("#records button")
    assert page.locator("#records button").count() == 13
    assert "214.50" in page.inner_text("article")
    page.screenshot(path="dashboard.png", full_page=True)
    for country in ("DE", "NL", "BE"):
        page.select_option("#country", country)
        assert page.locator("#records button").count() == 1
        assert country+"-preview-v1" in page.inner_text("article")
        assert "Preview only" in page.inner_text("article")
        assert page.locator(".tile b").last.inner_text() == "0"
    page.click("#lang")
    assert "Belgique" in page.inner_text("article")
    assert page.input_value("#country") == "BE"
    page.click("#lang")
    page.select_option("#country", "All")
    page.select_option("#filter","Held")
    assert page.locator("#records button").count() == 11
    page.locator("#records button").filter(has_text="FR-102").click()
    assert "Receipt variance" in page.inner_text("article")
    assert page.inner_text("#checks").count("PASS") == 4
    assert page.locator("article table").nth(1).locator("td").all_inner_texts() == ["1","5","3","10.00"]
    page.click("#lang")
    assert "Écart de réception" in page.inner_text("article")
    page.locator("#records button").filter(has_text="FR-103").click()
    assert "0,01" in page.inner_text("article")
    page.locator("#records button").filter(has_text="FR-109").click()
    assert "AP-103" not in page.inner_text("article")
    assert page.locator("code").count() == 2
    page.set_viewport_size({"width":375,"height":760})
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    page.route("**/api/invoices", lambda route: route.fulfill(status=503))
    page.click("#reload")
    page.wait_for_selector("#error:text('Données indisponibles')")
    assert not page.inner_text("#metrics")
    browser.close()
