#!/usr/bin/env python3
"""Verify ~/workspace/mya04/demo/index.html in local Playwright/Chromium via file://"""
import json, sys
from playwright.sync_api import sync_playwright

URL = "file:///home/hatch/workspace/mya04/demo/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

QUERIES = [
    ("What is the capital of France?", "FACT"),
    ("Write a file called notes.txt", "HANDLER"),
    ("Who are you?", "PERSONA"),
    ("Calculate the population of France", "HANDLER two-step"),
    ("What is the capital of Atlantis?", "FACT Tier 5b"),
]

errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
    page = browser.new_page(viewport={"width": 900, "height": 1000})
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}") if m.type in ("error", "warning") else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(URL)
    page.wait_for_timeout(800)

    badge = page.locator("#archive-badge").inner_text()
    print("archive badge:", badge)
    page.screenshot(path="/home/hatch/workspace/mya04/demo/demo-screenshot.png")

    for q, expect in QUERIES:
        page.fill("#ask-input", q)
        page.click("button[type=submit]")
        page.wait_for_timeout(400)
        msgs = page.locator("#log .msg")
        last = msgs.nth(msgs.count() - 1)
        text = last.inner_text()
        has_trace = all(s in text for s in ("ROUTER", "RETRIEVE", "ADAPTER", "ANSWER"))
        print(f"\n--- {q!r} (expect {expect})")
        print("  trace steps present:", has_trace)
        print("  " + text.replace("\n", "\n  ")[:1400])
        if q == "What is the capital of France?":
            page.screenshot(path="/home/hatch/workspace/mya04/demo/demo-relay.png")

    # model button fallback
    page.click("#load-model")
    page.wait_for_timeout(1500)
    print("\nmodel status:", page.locator("#model-status").inner_text())

    browser.close()

print("\nconsole/page errors:")
for e in errors:
    print(" ", e)
if not errors:
    print("  none")
