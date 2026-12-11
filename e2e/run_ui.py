"""Browser end-to-end check. Needs the app running (see README) and `pip install playwright`.
Set CHROME_PATH to use a system Chrome instead of Playwright's Chromium.

    python e2e/run_ui.py http://127.0.0.1:8010 [screenshot_dir]
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8010"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "e2e/out")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CHROME_PATH") or None, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1360, "height": 860})
    problems = []
    pg.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    pg.on("console", lambda m: problems.append(f"console: {m.text}") if m.type == "error" else None)
    pg.on("response", lambda r: problems.append(f"{r.status} {r.url}") if r.status >= 500 else None)

    pg.goto(BASE, wait_until="networkidle")
    expect(pg.get_by_text("Add documents to get started")).to_be_visible()
    pg.screenshot(path=str(OUT / "1_empty.png"))

    pg.get_by_role("button", name="Try with sample policies").click()
    expect(pg.get_by_text("leave_policy.pdf").first).to_be_visible()
    expect(pg.get_by_text("Loaded 6 sample documents")).to_be_visible()

    pg.get_by_label("Question").fill("How many days of annual leave do I get?")
    pg.get_by_test_id("ask-button").click()
    expect(pg.get_by_test_id("answer")).to_contain_text("24 days")
    expect(pg.get_by_test_id("citation")).to_contain_text("leave_policy.pdf")
    assert pg.get_by_test_id("evidence").count() >= 2
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(OUT / "2_answer.png"))

    pg.get_by_label("Question").fill("how often must passwrods be chnaged")
    pg.keyboard.press("Enter")
    expect(pg.get_by_test_id("answer")).to_contain_text("90 days")
    expect(pg.get_by_text("Corrected spelling")).to_be_visible()

    pg.get_by_label("Question").fill("What is the dental insurance deductible?")
    pg.keyboard.press("Enter")
    expect(pg.get_by_text("Not found in your documents")).to_be_visible()
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(OUT / "3_refused.png"))
    pg.get_by_role("button", name="Helpful", exact=True).click()

    pg.get_by_role("button", name="History").click()
    expect(pg.get_by_test_id("history").locator("li")).to_have_count(3)
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(OUT / "4_history.png"))
    pg.get_by_role("button", name="Insights").click()
    expect(pg.get_by_text("Refusal rate")).to_be_visible()
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(OUT / "5_insights.png"))

    pg.get_by_role("button", name="Ask").first.click()
    pg.set_input_files("[data-testid=file-input]", files=[
        {"name": "travel.txt", "mimeType": "text/plain", "buffer": b"Visa fees are reimbursed up to 150 dollars per trip."},
        {"name": "bad.exe", "mimeType": "application/octet-stream", "buffer": b"nope"}])
    expect(pg.get_by_text("Indexed 1 file")).to_be_visible()
    pg.get_by_label("Question").fill("How much are visa fees reimbursed?")
    pg.keyboard.press("Enter")
    expect(pg.get_by_test_id("answer")).to_contain_text("150 dollars")
    pg.get_by_role("button", name="Delete travel.txt").click(force=True)
    expect(pg.get_by_text("Removed travel.txt")).to_be_visible()

    pg.get_by_role("button", name="Toggle dark mode").click()
    pg.get_by_role("button", name="Ask").first.click()
    pg.wait_for_timeout(700)
    pg.screenshot(path=str(OUT / "6_dark.png"))
    pg.reload(wait_until="networkidle")
    expect(pg.locator("html")).to_have_class("dark")
    pg.get_by_role("button", name="History").click()
    expect(pg.get_by_test_id("history").locator("li")).to_have_count(4)  # history survives reload

    m = b.new_page(viewport={"width": 390, "height": 800})
    m.goto(BASE, wait_until="networkidle")
    m.get_by_label("Question").fill("How long is parental leave?")
    m.keyboard.press("Enter")
    expect(m.get_by_test_id("answer")).to_contain_text("16 weeks")
    m.wait_for_timeout(700)
    m.screenshot(path=str(OUT / "7_mobile.png"))
    m.get_by_label("Open menu").click()
    expect(m.get_by_role("button", name="Load sample documents").last).to_be_visible()

    print("problems:", problems)
    b.close()
    sys.exit(1 if problems else 0)
