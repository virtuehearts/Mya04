#!/usr/bin/env python3
"""Verify the demo CETI fix (Jero 2026-12-02 00:21: "What is this ?? It
should refer to our project").

The bug: the demo archive had NO "WHAT IS CETI" pattern, so "Tell me about
CETI" fell to Tier 5b (ungrounded) and the local model confabulated
"CETI (Central European Technical Institute) ... Czech Republic". The box
harness already had the correct answer (cassettes/ceti.aiml, added during
the 2026-12-01 bug fixes) but it was deliberately NOT added to the demo
archive then. Jero has now explicitly asked for it in the demo.

The fix:
  (a) brain/cassettes/ceti.aiml copied byte-identical from the box
      (/root/ceti/mya04-agent/brain/cassettes/ceti.aiml) — 3 patterns
      (WHAT IS CETI, TELL ME ABOUT CETI, DEFINE CETI) with the demo's own
      guide wording. Archive is now 481 patterns / 102 files, 1,695 facts.
  (b) Static counts in index.template.html updated 478->481 / 101->102
      (telemetry row, Tier 2 module + slab, About tab, boot line, termLog,
      setModelStatus, embedded-archive comment) and the build_merged.py
      assertion 478->481.
NOT changed: loading logic, model URLs, answer flow, the Linode harness.

Checks (phone 412x915 + desktop):
  (a) Source (staged build): CETI answer present, zero "Central European
      Technical Institute", "cassettes/ceti.aiml" present, counts read
      481 patterns / 102 files, zero "478 patterns" / "101 files".
      (Note: "Czech Republic" legitimately appears 7x as geography facts
      — capital Prague, currency koruna — so it is NOT asserted zero;
      only the institute name is.)
  (b) "Tell me about CETI" -> Jero's CETI (archive-exact, source
      cassettes/ceti.aiml, NOT Tier 5b / ungrounded).
  (c) "What is CETI?" -> same.  (d) "Define CETI" -> same.
  (e) "Hello" -> "I am Mya, here to help you." (unchanged control).
  (f) Screens still 388x291 on phone; SYSTEM note fully visible.
  (g) Zero page errors.
Model worker STUBBED (the ~545 MB model cannot download in this sandbox);
archive-exact answers are instant, so no model call is needed for these.
Contract: prints "PASS <name>" / "FAIL <name> :: <detail>" per check, a
final "RESULT ceti-demo <passed>/<total>", exit 0 iff all pass.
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
CETI_ANSWER = ("CETI is Jero's local-first agent: a small model on your own iron, "
               "with a personal memory store that you own. No cloud, no account, "
               "no one else's model shaping your answers.")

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


def ask_ceti(page, q, label):
    m = ask(page, q)
    txt = m.get("text", "") if isinstance(m, dict) else ""
    ok = (CETI_ANSWER in txt
          and "cassettes/ceti.aiml" in txt
          and "Central European Technical Institute" not in txt
          and "Czech Republic" not in txt
          and "ungrounded" not in txt
          and "Tier 5b" not in txt)
    check(label, ok, txt[:240])
    return ok


def main():
    if _IMPORT_ERROR is not None or MODEL_STUB_JS is None:
        check("infra: MODEL_STUB_JS import", False, _IMPORT_ERROR)
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT ceti-demo {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    # --- source checks (staged build) ---
    html = open(STAGED, encoding="utf-8").read()
    check("source: CETI answer present in staged build",
          CETI_ANSWER in html, html.count(CETI_ANSWER))
    check("source: zero 'Central European Technical Institute'",
          "Central European Technical Institute" not in html,
          html.count("Central European Technical Institute"))
    check("source: 'cassettes/ceti.aiml' present",
          "cassettes/ceti.aiml" in html, html.count("cassettes/ceti.aiml"))
    check("source: counts read 1,364 patterns / 103 files / 1,956 facts",
          "1,364 patterns" in html and "103 files" in html and "1,956 facts" in html,
          f"1364x{html.count('1,364 patterns')} 103x{html.count('103 files')} 1956x{html.count('1,956 facts')}")
    check("source: zero stale display counts '481 patterns' / '102 files'",
          "481 patterns" not in html and "102 files" not in html,
          f"481x{html.count('481 patterns')} 102x{html.count('102 files')}")
    check("source: no chips references (chips strip still gone)",
          'id="chips"' not in html and "#chips" not in html)

    if not ensure_infra():
        print(f"RESULT ceti-demo {sum(r['ok'] for r in results)}/{len(results)}")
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

        ask_ceti(page, "Tell me about CETI",
                 "phone: 'Tell me about CETI' -> Jero's CETI (archive-exact, not Tier 5b)")
        ask_ceti(page, "What is CETI?",
                 "phone: 'What is CETI?' -> Jero's CETI (archive-exact, not Tier 5b)")
        ask_ceti(page, "Define CETI",
                 "phone: 'Define CETI' -> Jero's CETI (archive-exact, not Tier 5b)")
        m = ask(page, "Hello")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: 'Hello' -> 'I am Mya, here to help you.' (unchanged control)",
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
        ask_ceti(page2, "Tell me about CETI",
                 "desktop: 'Tell me about CETI' -> Jero's CETI")
        ask_ceti(page2, "What is CETI?",
                 "desktop: 'What is CETI?' -> Jero's CETI")
        check("desktop: zero page errors", len(errors) == 0, errors[:3])
        browser.close()

    print(f"RESULT ceti-demo {sum(r['ok'] for r in results)}/{len(results)}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
