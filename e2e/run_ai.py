"""Browser check of the streamed AI answer against tests/fake_llm.py (no real model).

    python tests/fake_llm.py 8099 &
    DOCQA_LLM_URL=http://127.0.0.1:8099/v1/chat/completions DOCQA_LLM_MODEL=fake uvicorn server.app:app --port 8011 &
    python e2e/run_ai.py http://127.0.0.1:8011 [screenshot_dir]
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE, OUT = sys.argv[1], Path(sys.argv[2] if len(sys.argv) > 2 else "e2e/out")
OUT.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.getenv("CHROME_PATH") or None, args=["--no-sandbox"])
    pg = b.new_page(viewport={"width": 1360, "height": 860})
    problems = []
    pg.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
    pg.on("console", lambda m: problems.append(f"console: {m.text}") if m.type == "error" else None)
    pg.goto(BASE, wait_until="networkidle")
    pg.get_by_role("button", name="Try with sample policies").click()
    expect(pg.get_by_text("Loaded 6 sample documents")).to_be_visible()
    expect(pg.get_by_role("radio", name="AI answer")).to_have_attribute("aria-checked", "true")
    pg.get_by_label("Question").fill("How many days of annual leave do I get?")
    pg.get_by_test_id("ask-button").click()
    expect(pg.get_by_test_id("writing")).to_be_visible()  # text appears before the answer is finished
    expect(pg.get_by_test_id("answer")).to_contain_text("24 days")
    expect(pg.get_by_test_id("problems")).to_have_count(0)
    number = pg.get_by_test_id("cite").first.inner_text()
    pg.get_by_test_id("cite").first.click()
    expect(pg.locator(f"#passage-{number}")).to_be_in_viewport()
    pg.screenshot(path=str(OUT / "8_ai_answer.png"))
    pg.get_by_label("Question").fill("What is the dental insurance deductible?")
    pg.keyboard.press("Enter")
    expect(pg.get_by_text("Not found in your documents")).to_be_visible()
    print("problems:", problems)
    b.close()
    sys.exit(1 if problems else 0)
