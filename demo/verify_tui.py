#!/usr/bin/env python3
"""Verify the Mya04 TUI page in local Playwright/Chromium.
Usage: verify_tui.py [file|live]   (default: file)"""
import sys
from playwright.sync_api import sync_playwright

MODE = sys.argv[1] if len(sys.argv) > 1 else "file"
URL = ("file:///home/hatch/workspace/ceti-pages/mya04/index.html" if MODE == "file"
       else "https://ceti.darknet.ca/mya04/")
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"
SHOT = "/home/hatch/workspace/mya04/demo/tui-screenshot.png"

QUERIES = [
    ("What is the capital of France?",
     ["FACT", "Paris", "confidence 1.00", "ROUTE", "RETRIEVE", "MODEL", "TOOL CALL", "ANSWER"]),
    ("Write a file called notes.txt",
     ["HANDLER", '"tool": "files"', '"path": "notes.txt"', "PREVIEW", "NOT EXECUTED",
      "ROUTE", "RETRIEVE", "MODEL", "TOOL CALL", "ANSWER"]),
    ("Who are you?",
     ["PERSONA", "I am Jero's intellect, running on his iron. Call me Jero.",
      "ROUTE", "RETRIEVE", "MODEL", "TOOL CALL", "ANSWER"]),
    ("Calculate the population of France",
     ["HANDLER", "two-step", '"expr": "69081996"', "69081996", "PREVIEW", "NOT EXECUTED",
      "ROUTE", "RETRIEVE", "MODEL", "TOOL CALL", "ANSWER"]),
    ("What is the capital of Atlantis?",
     ["FACT", "I don’t know from local knowledge", "Tier 5b",
      "ROUTE", "RETRIEVE", "MODEL", "TOOL CALL", "ANSWER"]),
]

errors = []
results = []
with sync_playwright() as p:
    launch_kwargs = {"executable_path": CHROME, "args": ["--no-sandbox"]}
    if MODE == "live":
        # sandbox egress proxy (passwordless, system-wide) + its MITM CA
        launch_kwargs["proxy"] = {"server": "http://hatch-egress-proxy:3128"}
    browser = p.chromium.launch(**launch_kwargs)
    page = browser.new_page(viewport={"width": 900, "height": 1100},
                            ignore_https_errors=(MODE == "live"))
    page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}")
              if m.type == "error" and "mya04.darknet.ca" not in m.text and "ERR_TUNNEL" not in m.text else None)
    page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
    page.goto(URL)
    page.wait_for_timeout(3000)  # boot sequence + link probe

    boot = page.locator("#boot").inner_text()
    print("=== BOOT ===")
    print(boot)
    link = page.locator("#link-badge").inner_text()
    print("link badge:", link)
    print("archive badge:", page.locator("#archive-badge").inner_text())
    boot_ok = all(s in boot for s in ("node id:", "464 patterns", "1695 facts",
                                       "connecting to mya04.darknet.ca"))
    print("boot checks (node id / counts / connecting):", boot_ok)
    results.append(("boot", boot_ok))

    for q, expects in QUERIES:
        page.click(f'.chip[data-q="{q}"]')
        page.wait_for_timeout(600)
        msgs = page.locator("#log .msg")
        last = msgs.nth(msgs.count() - 1)
        text = last.inner_text()
        missing = [e for e in expects if e not in text]
        ok = not missing
        results.append((q, ok))
        print(f"\n--- {q!r}: {'PASS' if ok else 'FAIL missing=' + str(missing)}")
        print("  " + text.replace("\n", "\n  ")[:1600])
        if q == "Calculate the population of France":
            page.screenshot(path=SHOT)
            print("  screenshot:", SHOT)

    browser.close()

print("\n=== SUMMARY ===")
for name, ok in results:
    print(("PASS " if ok else "FAIL ") + name)
print("console/page errors:")
for e in errors:
    print(" ", e)
if not errors:
    print("  none")
print("ALL PASS" if all(ok for _, ok in results) and not errors else "FAILURES PRESENT")
