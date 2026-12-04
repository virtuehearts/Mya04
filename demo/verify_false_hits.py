#!/usr/bin/env python3
"""Verify the false-near-match fix (Jero 2026-11-30 21:25: "We are getting
many false hits.") against the STAGED build (~/workspace/ceti-pages/mya04/).

The fix: near-match Dice is now Content-Dice — computed over stopword-
stripped tokens only, bar 0.6. Full-word Dice inflated short generic
questions ("What is your purpose?" scored 0.60 vs "WHAT IS PURPOSE OF
GOPHER PROTOCOL"). Content-Dice for that pair is 0.50, below the bar.

Checks (phone 412x915 + desktop):
  (a) Source contains the Content-Dice gate.
  (b) "What is your purpose?" does NOT return the Gopher answer — it falls
      to Tier 5b (captured generate, thinking:false; chat shows the Tier 5b
      pending line, no gopher-protocol source).
  (c) "What is your purpose in life?" does NOT return Second Life; Tier 5b.
  (d) "What is the purpose of life?" does NOT return Gopher; Tier 5b.
  (e) Legitimate near-match preserved: "What is the purpose of Gopher
      protocol?" -> the Gopher purpose answer, source gopher-protocol.aiml.
  (f) Controls: "what is a darknet" -> darknet definition, no Bitcoin;
      "What is the capitol of Canada?" -> Ottawa; "What is the capital of
      France?" -> Paris; "tell me about bitcoin" -> Bitcoin; "What is
      gopher?" -> the Gopher answer.
  (g) Screens still 388x291 on phone; SYSTEM note fully visible.
  (h) Zero page errors.

Model worker STUBBED (the ~545 MB model cannot download in this sandbox);
Tier 5b questions therefore stay on the "Asking the local model..." pending
line and the captured generate message is the proof they fell to Tier 5b.
Contract: prints "PASS <name>" / "FAIL <name> :: <detail>" per check, a
final "RESULT false-hits <passed>/<total>", exit 0 iff all pass.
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

CAPTURED = """() => {
  const cap = window.__captured || [];
  const last = cap[cap.length - 1] || null;
  return {n: cap.length,
          last: last ? {kind: last.kind, thinking: last.thinking,
                        maxTokens: last.maxTokens} : null};
}"""


def ask(page, q):
    page.fill("#ask-input", q)
    page.click("#ask-form button[type='submit']")
    page.wait_for_timeout(2500)
    return page.evaluate(LAST_MSG)


def ask_tier5b(page, q, forbidden, label):
    """Ask a question that must fall to Tier 5b. Returns True if the chat
    shows the Tier 5b pending line, the captured generate is thinking:false,
    and the answer text contains none of the forbidden strings. Simulates
    the worker 'done' afterwards so the model is free for the next ask
    (the stub never resolves on its own, and modelBusy would block it)."""
    page.evaluate("""() => { window.__captured = []; return true; }""")
    m = ask(page, q)
    txt = m.get("text", "") if isinstance(m, dict) else ""
    cap = page.evaluate(CAPTURED)
    is_t5b = ("Asking the local model" in txt) or ("Tier 5b" in txt)
    gen = cap.get("last") or {}
    gen_ok = gen.get("kind") == "generate" and gen.get("thinking") is False
    bad = [f for f in forbidden if f in txt]
    ok = is_t5b and gen_ok and not bad
    check(label, ok, {"tier5b": is_t5b, "gen": gen, "forbidden_found": bad,
                      "text": txt[:220]})
    page.evaluate("""() => { onModelMessage({kind: "done", text: "stub answer."});
                             return true; }""")
    page.wait_for_timeout(300)
    return ok


def main():
    if _IMPORT_ERROR is not None or MODEL_STUB_JS is None:
        check("infra: MODEL_STUB_JS import", False, _IMPORT_ERROR)
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT false-hits {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    # --- source check (staged build) ---
    html = open(STAGED, encoding="utf-8").read()
    check("source: Content-Dice gate present in staged build",
          "Content-Dice gate" in html and "pToks" in html and
          "2 * inter / (qToks.size + pToks.size)" in html)
    check("source: no chips references (chips strip still gone)",
          "id=\"chips\"" not in html and "#chips" not in html)

    if not ensure_infra():
        print(f"RESULT false-hits {sum(r['ok'] for r in results)}/{len(results)}")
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

        # --- the reported false hit + siblings: must fall to Tier 5b ---
        ask_tier5b(page, "What is your purpose?",
                   ["Gopher is an application-layer protocol", "gopher-protocol"],
                   "phone: 'What is your purpose?' -> Tier 5b, NOT Gopher")
        ask_tier5b(page, "What is your purpose in life?",
                   ["Second Life", "Linden Lab"],
                   "phone: 'What is your purpose in life?' -> Tier 5b, NOT Second Life")
        ask_tier5b(page, "What is the purpose of life?",
                   ["Gopher is an application-layer protocol", "gopher-protocol"],
                   "phone: 'What is the purpose of life?' -> Tier 5b, NOT Gopher")

        # --- legitimate near-match preserved ---
        m = ask(page, "What is the purpose of Gopher protocol?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: 'What is the purpose of Gopher protocol?' -> Gopher purpose (kept)",
              "Gopher is an application-layer protocol" in txt and
              "gopher-protocol.aiml" in txt, txt[:220])

        # --- controls ---
        m = ask(page, "what is a darknet")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: 'what is a darknet' -> darknet definition, no Bitcoin",
              "overlay network" in txt and "Bitcoin" not in txt and
              "darknet.aiml" in txt, txt[:220])
        m = ask(page, "What is the capitol of Canada?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: capitol of Canada -> Ottawa", "Ottawa" in txt, txt[:160])
        m = ask(page, "What is the capital of France?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: capital of France -> Paris", "Paris" in txt, txt[:160])
        m = ask(page, "tell me about bitcoin")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: 'tell me about bitcoin' -> Bitcoin",
              "Bitcoin" in txt and "bitcoin.aiml" in txt, txt[:160])
        m = ask(page, "What is gopher?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: 'What is gopher?' -> the Gopher answer",
              "Gopher is a communication protocol" in txt, txt[:160])
        check("phone: 'What is gopher?' source flags 'matched on: gopher'",
              "matched on: gopher" in txt, txt[:400])

        # --- "matched on" flag renders on the source line ---
        m = ask(page, "What is the purpose of Gopher protocol?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: Gopher purpose source flags 'matched on: purpose, gopher, protocol'",
              "matched on: purpose, gopher, protocol" in txt, txt[:400])
        m = ask(page, "what is a darknet")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: darknet source flags 'matched on: darknet'",
              "matched on: darknet" in txt, txt[:400])
        m = ask(page, "What is the capital of France?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: France capital source flags 'matched on: capital, france'",
              "matched on: capital, france" in txt, txt[:400])
        m = ask(page, "tell me about bitcoin")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("phone: bitcoin source flags 'matched on: bitcoin'",
              "matched on: bitcoin" in txt, txt[:400])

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
        ask_tier5b(page2, "What is your purpose?",
                   ["Gopher is an application-layer protocol", "gopher-protocol"],
                   "desktop: 'What is your purpose?' -> Tier 5b, NOT Gopher")
        m = ask(page2, "What is the purpose of Gopher protocol?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("desktop: Gopher purpose near-match kept",
              "Gopher is an application-layer protocol" in txt, txt[:160])
        m = ask(page2, "what is a darknet")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("desktop: darknet -> definition, no Bitcoin",
              "overlay network" in txt and "Bitcoin" not in txt, txt[:160])
        m = ask(page2, "What is gopher?")
        txt = m.get("text", "") if isinstance(m, dict) else ""
        check("desktop: 'What is gopher?' source flags 'matched on: gopher'",
              "matched on: gopher" in txt, txt[:400])
        check("desktop: zero page errors", len(errors) == 0, errors[:3])
        browser.close()

    print(f"RESULT false-hits {sum(r['ok'] for r in results)}/{len(results)}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
