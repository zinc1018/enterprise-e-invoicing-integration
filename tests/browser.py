"""Optional browser test against the seeded local Compose stack."""
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='chrome')
    page=browser.new_page(viewport={'width':1240,'height':865},timezone_id='UTC')
    page.set_default_timeout(4000)
    page.goto('http://127.0.0.1:8090/')
    page.wait_for_selector('#rows button')
    assert page.locator('#rows button').count()==5
    page.screenshot(path='dashboard.png',full_page=True)
    page.select_option('select','Review')
    assert page.locator('#rows button').count()==3
    page.locator('#rows button').filter(has_text='INV-24').click()
    assert '€0.01' in page.inner_text('aside')
    page.set_viewport_size({'width':375,'height':760})
    assert page.evaluate('document.documentElement.scrollWidth')<=375
    page.route('**/api/invoices',lambda route:route.fulfill(status=503))
    page.click('#refresh')
    page.wait_for_selector('#status:text("Records unavailable")')
    assert not page.inner_text('#metrics')
    print("PASS five rows, filters, penny, mobile and unavailable")
    browser.close()
