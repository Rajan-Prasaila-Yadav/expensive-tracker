"""Browser smoke test for the local CI stack. No remote requests are allowed."""
import secrets
from datetime import date
from calendar import monthrange
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

WEB = "http://127.0.0.1:4173"
API = "http://127.0.0.1:8000/api"
OWNER = secrets.token_hex(6) + "@example.invalid"
PASSWORD = secrets.token_urlsafe(20)


def local_only(route):
    if urlsplit(route.request.url).netloc in {"127.0.0.1:4173", "127.0.0.1:8000"}:
        route.continue_()
    else:
        route.abort()


def account(browser, email, register):
    page = browser.new_page(service_workers="block")
    page.route("**/*", local_only)
    page.on("pageerror", lambda err: print("Browser error:", err.message[:160]))
    page.set_default_timeout(15000)
    page.goto(WEB + ("/sign-up" if register else "/sign-in"))
    if register:
        page.locator("input").first.fill("Ledger Tester")
    page.locator('input[type="email"]').fill(email)
    page.locator('input[type="password"]').fill(PASSWORD)
    endpoint = "/auth/register/" if register else "/auth/login/"
    with page.expect_response(lambda r: r.url == API + endpoint and r.request.method == "POST") as response:
        page.get_by_role("button", name="Create Account" if register else "Sign In", exact=True).click()
    assert response.value.ok, response.value.status
    page.wait_for_url(WEB + "/")
    print("Registration passed" if register else "Fresh login passed")
    return page


def add(page, kind, title, amount):
    page.goto(WEB + "/" + kind + ("s" if kind == "expense" else ""))
    page.get_by_role("button", name="Add " + kind.title(), exact=True).first.click()
    page.locator('input[placeholder^="e.g."]').last.fill(title)
    page.get_by_placeholder("0.00", exact=True).last.fill(str(amount))
    with page.expect_response(lambda r: r.url == API + "/transactions/" and r.request.method == "POST") as response:
        page.get_by_role("button", name="Save Transaction", exact=True).click()
    assert response.value.status == 201, response.value.status
    record = response.value.json()
    assert (record["title"], record["type"], record["amount"]) == (title, kind, amount)
    print(kind, "saved")


def ledger(page):
    with page.expect_response(lambda r: r.url == API + "/transactions/" and r.request.method == "GET") as response:
        page.goto(WEB + "/transactions")
    assert response.value.ok
    return {item["title"]: item["amount"] for item in response.value.json()["results"]}


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    owner = account(browser, OWNER, True)
    add(owner, "expense", "Test notebook", 12.35)
    add(owner, "income", "Test stipend", 60.25)
    owner.close()
    returning = account(browser, OWNER, False)
    assert ledger(returning) == {"Test notebook": 12.35, "Test stipend": 60.25}
    expect(returning.get_by_text("Test notebook", exact=True).first).to_be_visible()
    returning.close()
    other = account(browser, secrets.token_hex(6) + "@example.invalid", True)
    assert ledger(other) == {}
    expect(other.get_by_text("Test notebook", exact=True)).to_have_count(0)
    with other.expect_response(lambda r: r.url == API + "/transactions/" and r.request.method == "GET") as response:
        other.goto(WEB + "/transactions")
    headers = {"Authorization": response.value.request.header_value("authorization")}

    def create(resource, **data):
        result = other.request.post(API + "/" + resource + "/", headers=headers, data=data, max_redirects=0)
        assert result.status == 201, (resource, result.status)
        return result.json()

    today = date.fromisoformat(other.evaluate("new Date().toLocaleDateString('sv-SE')"))
    start = today.replace(day=1).isoformat()
    end = today.replace(day=monthrange(today.year, today.month)[1]).isoformat()
    category = create("categories", name="Study Food", type="expense")["id"]
    bank = create("payment-methods", name="Study Bank")["id"]
    for title, amount, day, status in [("Lunch", 80, start, "completed"), ("Tea", 20, end, "completed"),
                                      ("Dinner", 30, start, "pending")]:
        create("transactions", title=title, amount=amount, date=day, status=status,
               categoryId=category, paymentMethodId=bank, type="expense")
    assert create("budgets", categoryId=category, limit=150, startDate=start, endDate=end)["spent"] == 100
    other.goto(WEB + "/budget")
    expect(other.get_by_text("₹50 remaining", exact=True).first).to_be_visible()
    other.goto(WEB + "/reports")
    expect(other.get_by_text("Lunch", exact=True).first).to_be_visible()
    with other.expect_download() as download:
        other.get_by_role("button", name="Export CSV / Excel").click()
    content = download.value.path().read_text(encoding="utf-8-sig")
    assert "Net contribution" in content and "Lunch" in content
    print("Budget and CSV passed")
    browser.close()
    print("Ledger persistence and account separation passed")
