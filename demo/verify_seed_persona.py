#!/usr/bin/env python3
"""Verify the demo archive stale-persona fix (Jero 2026-12-01 20:50: "Yes,
fix the demo line too").

The divergence: the Linode harness fix changed the box seed.aiml
WHAT IS YOUR NAME line to Mya, but the demo archive (source of truth,
~/workspace/mya04/brain/) still had the old CETI persona line
"I am Jero's intellect, running on his iron. Call me Jero." A future sync
from the demo archive would have reverted the box fix.

The fix (two lines, both the same stale phrase):
  (a) brain/seed.aiml WHAT IS YOUR NAME -> "I am Mya, Jero's local agent
      — a small model on your own iron." (identical to the box fix; WHO ARE
      YOU is an srai to it, so both patterns are fixed).
  (b) demo/index.template.html About-tab copy (line 715) -> "Mya is Jero's
      local agent, running on his iron." — the same stale phrase survived
      there in descriptive copy; reworded so the built page carries zero
      occurrences of "Jero's intellect" (the task's verification criterion).
NOT changed: cassettes/ceti.aiml was NOT added to the demo archive (it
lives on the box harness only, by design); pattern count unchanged
(478 patterns / 101 files — text change only).

Checks (phone 412x915 + desktop):
  (a) Source (staged build): new Mya line present, zero "Jero's intellect",
      zero "Call me Jero", no chips references.
  (b) "Who are you?" -> the new Mya line (not "Jero's intellect").
  (c) "What is your name?" -> the new Mya line.
  (d) "Hello" -> "I am Mya, here to help you." (unchanged).
  (e) Screens still 388x291 on phone; SYSTEM note fully visible.
  (f) Zero page errors.
Model worker STUBBED (the ~545 MB model cannot download in this sandbox);
archive-exact answers are instant, so no model call is needed for these.
Contract: prints "PASS <name>" / "FAIL <name> :: <detail>" per check, a
final "RESULT seed-persona <passed>/<total>", exit 0 iff all pass.
"""
import os
import socket
import subprocess
import sys
import time

_VENV_PY = "/home/hatch/workspace/venvs/preview/bin/python"
if os.path.exists(_VENV_PY) and os.path.abspath(sys.executable) != _VENV_PY:
    os.execv(_VENV_PY, [_VENV_PY] + sys.argv)

sys.path.insert(0, "/home/hatch/workspace/mya04/demo")
try:
    from verify_waveform_half import MODEL_STUB_JS
    _IMPORT_ERROR = None
except Exception as e:  # noqa: BLE001
    MODEL_STUB_JS = None
    _IMPORT_ERROR = e

try:
    from playwright.sync_api import sync_playwright
except Exception as e:  # noqa: BLE001
    sync_playwright = None
    _PW_ERROR = e
else:
    _PW_ERROR = None

DOCROOT = "/home/hatch/workspace/ceti-pages/mya04"
URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"
PROXY = {"server": "http://127.0.0.1:18080", "bypass": "127.0.0.1,localhost"}
STAGED = "/home/hatch/workspace/ceti-pages/mya04/index.html"
NEW_LINE = "I am Mya, Jero's local agent \u2014 a small model on your own iron."

results = []
_started = []


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:500]) if detail else ""))


def _port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


def _wait_port(port, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if _port_open(port):
            return True
        time.sleep(0.3)
    return False


def ensure_infra():
    if not _port_open(8903):
        p = subprocess.Popen([sys.executable, "-m", "http.server", "8903",
                              "--bind", "127.0.0.1", "--directory", DOCROOT],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _started.append(p)
        if not _wait_port(8903):
            check("infra: local demo server on 8903", False, "http.server did not come up")
            return False
    if not _port_open(18080):
        p = subprocess.Popen([sys.executable, "/home/hatch/workspace/mya04/demo/egress_relay.py"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _started.append(p)
        if not _wait_port(18080):
            check("infra: egress relay on 18080", False, "egress_relay.py did not come up")
            return False
    return True


LAST_MSG = """() => {
  const msgs = [...document.querySelectorAll('#log .msg')];
  const last = msgs[msgs.length - 1];
  if (!last) return {error: 'no .msg in #log'};
  return {text: last.innerText, count: msgs.length};
}"""

SCREENS_PROBE = """() => {
  const chat = document.getElementById('chat-section');
  const tele = document.getElementById('telemetry-section');
  if (!chat || !tele) return {error: 'missing sections'};
  const cr = chat.getBoundingClientRect(), tr = tele.getBoundingClientRect();
  return {chatW: Math.round(cr.width), chatH: Math.round(cr.height),
          teleW: Math.round(tr.width), teleH: Math.round(tr.height)};
}"""

SYSNOTE_PROBE = """() => {
  const note = document.querySelector('#tele-system p.small.muted');
  const body = document.querySelector('#telemetry-section .tele-body');
  if (!note || !body) return {error: 'missing elements'};
  const nb = note.getBoundingClientRect(), bb = body.getBoundingClientRect();
  return {cutOff: nb.bottom > bb.bottom + 0.5, text: note.textContent.trim()};
}"""


def ask(page, q):
    page.fill("#ask-input", q)
    page.click("#ask-form button[type='submit']")
    page.wait_for_timeout(2500)
    return page.evaluate(LAST_MSG)


def ask_persona(page, q, label):
    m = ask(page, q)
    txt = m.get("text", "") if isinstance(m, dict) else ""
    ok = NEW_LINE in txt and "Jero's intellect" not in txt and "Call me Jero" not in txt
    check(label, ok, txt[:220])
    return ok


def main():
    if _IMPORT_ERROR is not None or MODEL_STUB_JS is None:
        check("infra: MODEL_STUB_JS import", False, _IMPORT_ERROR)
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT seed-persona {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    # --- source checks (staged build) ---
    html = open(STAGED, encoding="utf-8").read()
    check("source: new Mya line present in staged build",
          NEW_LINE in html, html.count(NEW_LINE))
    check("source: zero \"Jero's intellect\" in staged build",
          "Jero's intellect" not in html, html.count("Jero's intellect"))
    check("source: zero 'Call me Jero' in staged build",
          "Call me Jero" not in html, html.count("Call me Jero"))
    check("source: no chips references (chips strip still gone)",
          'id="chips"' not in html and "#chips" not in html)

    if not ensure_infra():
        print(f"RESULT seed-persona {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME,
                                     args=["--no-sandbox", "--ignore-certificate-errors"])
        ctx = browser.new_context(viewport={"width": 412, "height": 915},
                                  device_scale_factor=2, proxy=PROXY)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL, wait_until="load", timeout=30000)
        page.wait_for_function(
            "() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'",
            timeout=15000)
        page.wait_for_timeout(400)
        page.evaluate(MODEL_STUB_JS)
        page.evaluate("""() => { modelWorker = window.__stub; modelState = "ready";
                                   window.__captured = []; return true; }""")

        ask_persona(page, "Who are you?",
                    "phone: 'Who are you?' -> new Mya line, not Jero's intellect")
        ask_persona(page, "What is your name?",
                    "phone: 'What is your name?' -> new Mya line")
        m = ask(page, "Hello")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: 'Hello' -> 'I am Mya, here to help you.' (unchanged)",
              "I am Mya, here to help you." in txt, txt[:160])

        sc = page.evaluate(SCREENS_PROBE)
        check("phone: screens still 388x291",
              sc.get("chatW") == 388 and sc.get("chatH") == 291 and
              sc.get("teleW") == 388 and sc.get("teleH") == 291, sc)
        sn = page.evaluate(SYSNOTE_PROBE)
        check("phone: SYSTEM note fully visible incl. chars/token",
              not sn.get("cutOff") and "chars/token" in sn.get("text", ""), sn)
        check("phone: zero page errors", len(errors) == 0, errors[:3])

        # --- desktop: key checks ---
        page2 = browser.new_page(viewport={"width": 1280, "height": 900})
        page2.on("pageerror", lambda e: errors.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function(
            "() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'",
            timeout=15000)
        page2.wait_for_timeout(400)
        page2.evaluate(MODEL_STUB_JS)
        page2.evaluate("""() => { modelWorker = window.__stub; modelState = "ready";
                                    window.__captured = []; return true; }""")
        ask_persona(page2, "Who are you?",
                    "desktop: 'Who are you?' -> new Mya line")
        ask_persona(page2, "What is your name?",
                    "desktop: 'What is your name?' -> new Mya line")
        check("desktop: zero page errors", len(errors) == 0, errors[:3])
        browser.close()

    print(f"RESULT seed-persona {sum(r['ok'] for r in results)}/{len(results)}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
