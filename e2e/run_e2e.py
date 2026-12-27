"""Browser test of the whole workflow. Needs a running app with freshly seeded demo data.

  pip install playwright && playwright install chromium
  BASE_URL=http://localhost:5173 python e2e/run_e2e.py
"""
import io
import os
import re
import tempfile

from PIL import Image
from playwright.sync_api import expect, sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:5173")
SHOTS = os.environ.get("SHOTS", tempfile.mkdtemp())
errors: list[str] = []


def sign_in(browser, who, **kw):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900}, **kw)
    page = ctx.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{BASE}/login")
    page.get_by_label("Email").fill(f"{who}@demo.civiclens.app")
    page.get_by_label("Password").fill("DemoPass123")
    page.get_by_role("button", name="Sign in").click()
    page.wait_for_url(re.compile("dashboard|authority"))
    return page


def shot(page, name):
    page.wait_for_timeout(700)
    page.screenshot(path=f"{SHOTS}/{name}.png", full_page=True)


photo = f"{SHOTS}/upload.jpg"
Image.new("RGB", (640, 420), (90, 80, 70)).save(photo)

with sync_playwright() as p:
    browser = p.chromium.launch()

    landing = browser.new_page(viewport={"width": 1280, "height": 900})
    landing.on("pageerror", lambda e: errors.append(str(e)))
    landing.goto(BASE)
    expect(landing.get_by_text("include clearly marked demo data")).to_be_visible()
    shot(landing, "1-landing")

    citizen = sign_in(browser, "citizen")
    citizen.goto(f"{BASE}/report")
    citizen.get_by_label("Title").fill("Huge pothole beside the bus stand")
    citizen.get_by_label("Description").fill("Huge deep pothole near the bus stand, someone was hurt.")
    citizen.locator("input[type=file]").set_input_files(photo)
    citizen.locator(".leaflet-container").click(position={"x": 200, "y": 140})
    citizen.get_by_role("button", name="Preview analysis").click()
    expect(citizen.get_by_text("Suggested: Pothole")).to_be_visible()
    shot(citizen, "2-submit")
    citizen.get_by_role("button", name="Submit report").click()
    citizen.wait_for_url(re.compile(r"/reports/\d+"))
    expect(citizen.get_by_text("Demo mode: rule-based")).to_be_visible()
    expect(citizen.get_by_role("img", name="Reported issue")).to_be_visible()
    url = citizen.url
    rid = url.rsplit("/", 1)[1]

    admin = sign_in(browser, "admin")
    # The seeded reports 1 and 2 are a nearby pair waiting for review.
    admin.goto(f"{BASE}/reports/1")
    admin.get_by_role("button", name="Same issue: link").first.click()
    expect(admin.get_by_text("Linked:").first).to_be_visible()
    admin.goto(url)
    admin.get_by_label("Department", exact=True).select_option(label="Roads")
    admin.get_by_role("button", name="Assign", exact=True).click()
    expect(admin.get_by_text("Department: Roads")).to_be_visible()
    shot(admin, "3-report-admin")

    officer = sign_in(browser, "officer")
    officer.goto(url)
    for status, note in (("in_progress", "Crew on site"), ("resolved", "Pothole filled and levelled")):
        officer.get_by_label("New status").select_option(status)
        officer.get_by_label("Note").fill(note)
        officer.get_by_role("button", name="Update status").click()
        expect(officer.get_by_role("listitem").filter(has_text=note)).to_be_visible()
    officer.get_by_label("Proof photos").set_input_files(photo)
    officer.get_by_role("button", name="Upload proof").click()
    expect(officer.get_by_role("img", name="Proof of work")).to_be_visible()

    citizen.reload()
    citizen.get_by_role("button", name=re.compile("Notifications")).click()
    expect(citizen.get_by_text(f"Report #{rid} is now resolved")).to_be_visible()
    citizen.get_by_role("button", name=re.compile("Notifications")).click()
    citizen.get_by_role("button", name="5 stars").click()
    citizen.get_by_label("Comment").fill("Fixed quickly")
    citizen.get_by_role("button", name="Send feedback").click()
    expect(citizen.get_by_text("5/5 Fixed quickly")).to_be_visible()
    shot(citizen, "4-resolved")
    citizen.goto(f"{BASE}/dashboard")
    expect(citizen.get_by_text("Huge pothole beside the bus stand")).to_be_visible()
    shot(citizen, "5-dashboard")

    for path, name, marker in (("/authority", "6-authority", "Verify, assign"), ("/analytics", "7-analytics", "Geographic hotspots"),
                               ("/admin", "8-admin", "Admin panel"), ("/map", "9-map", "shown"), ("/profile", "10-profile", "Your details")):
        admin.goto(BASE + path)
        expect(admin.get_by_text(marker).first).to_be_visible()
        shot(admin, name)
    for tab in ("Departments", "AI accuracy", "Audit trail"):
        admin.goto(BASE + "/admin")
        admin.get_by_role("tab", name=tab).click()
        admin.wait_for_timeout(500)
        expect(admin.get_by_role("alert")).to_have_count(0)

    mobile = sign_in(browser, "citizen", is_mobile=True)
    mobile.set_viewport_size({"width": 390, "height": 844})
    for path, name in (("/", "11-mobile-landing"), ("/report", "12-mobile-submit"), (f"/reports/{rid}", "13-mobile-report")):
        mobile.goto(BASE + path)
        mobile.wait_for_timeout(800)
        overflow = mobile.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        if overflow > 1:
            errors.append(f"{path} overflows horizontally by {overflow}px on mobile")
        shot(mobile, name)

    browser.close()

if errors:
    raise SystemExit("Errors:\n" + "\n".join(errors))
print(f"END-TO-END PASSED. Screenshots in {SHOTS}")
