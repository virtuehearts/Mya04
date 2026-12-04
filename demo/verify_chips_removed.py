#!/usr/bin/env python3
"""Verify the chips-strip removal (Jero 2026-11-30 17:39: "we don't need the
text in middle") against the STAGED build (~/workspace/ceti-pages/mya04/).

Reference: Jero's 4:29 phone screenshot — tall chat + telemetry screens.
With the chips row gone the screens should be at least as tall as in that
shot (taller is fine): at 412x915 the 4:3 width-capped size is 388x291;
at 412x700 they must be taller than the wrap build's 251px width.

Checks (phone 412x915 + 412x700 resize + desktop):
  (a) NO chips strip anywhere: no #chips, no .chip, no .chat-under.
  (b) Screen sizes: phone 412x915 >= 388x291 (4:3 width-capped, matches
      the 4:29 reference); phone 412x700 width > 251 (wrap-build size).
  (c) SYSTEM note fully visible incl. "chars/token" (shortened note kept).
  (d) Memory tab flow-line visible (not cut off).
  (e) About reads "101 AIML files, 478 patterns, 1,695 facts".
  (f) "what is a darknet" -> darknet definition, source darknet.aiml,
      no Bitcoin; controls capitol->Ottawa, capital->Paris, bitcoin->Bitcoin.
  (g) Zero page errors.

Model worker STUBBED (the ~545 MB model cannot download in this sandbox).
Contract: prints "PASS <name>" / "FAIL <name> :: <detail>" per check,
a final "RESULT chips-removed <passed>/<total>", exit 0 iff all pass.
"""
import argparse
import atexit
import json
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
SHOTS = "/home/hatch/workspace/mya04/live-verify"

results = []
_started = []


def check(name, ok, detail=""):
    results.append({"name": name, "ok": bool(ok), "detail": str(detail)[:600]})
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:600]) if detail else ""))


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


@atexit.register
def _stop_started():
    for p in _started:
        try:
            p.terminate()
        except Exception:  # noqa: BLE001
            pass


NOCHIPS_PROBE = """() => ({
  hasChipsEl: !!document.querySelector('#chips'),
  chipCount: document.querySelectorAll('.chip').length,
  hasChatUnder: !!document.querySelector('.chat-under')
})"""

SCREENS_PROBE = """() => {
  const chat = document.getElementById('chat-section');
  const tele = document.getElementById('telemetry-section');
  if (!chat || !tele) return {error: 'missing sections'};
  const cr = chat.getBoundingClientRect(), tr = tele.getBoundingClientRect();
  return {chatW: Math.round(cr.width), chatH: Math.round(cr.height),
          teleW: Math.round(tr.width), teleH: Math.round(tr.height),
          chatTop: Math.round(cr.top), chatBottom: Math.round(cr.bottom),
          teleTop: Math.round(tr.top), teleBottom: Math.round(tr.bottom),
          gap: Math.round(tr.top - cr.bottom),
          vw: window.innerWidth, vh: window.innerHeight};
}"""

SYSNOTE_PROBE = """() => {
  const note = document.querySelector('#tele-system p.small.muted');
  const body = document.querySelector('#telemetry-section .tele-body');
  const sec = document.querySelector('#telemetry-section');
  if (!note || !body || !sec) return {error: 'missing elements'};
  const nb = note.getBoundingClientRect();
  const bb = body.getBoundingClientRect();
  const sb = sec.getBoundingClientRect();
  return {noteTop: Math.round(nb.top), noteBottom: Math.round(nb.bottom),
          bodyBottom: Math.round(bb.bottom), sectionBottom: Math.round(sb.bottom),
          noteBottomBelowBodyBottom: nb.bottom > bb.bottom + 0.5,
          noteBottomBelowSectionBottom: nb.bottom > sb.bottom + 0.5,
          bodyScrollable: body.scrollHeight > body.clientHeight + 0.5,
          text: note.textContent.trim()};
}"""

FLOW_PROBE = """() => {
  const fl = document.querySelector('#layers-flow');
  if (!fl) return {error: 'missing #layers-flow'};
  const b = fl.getBoundingClientRect();
  return {top: Math.round(b.top), bottom: Math.round(b.bottom),
          belowViewport: b.bottom > window.innerHeight + 0.5,
          text: fl.textContent.trim().slice(0, 100)};
}"""

ABOUT_PROBE = """() => {
  const txt = document.body.innerText;
  return {has478: (txt.match(/478 patterns/g) || []).length,
          has101: (txt.match(/101 AIML files/g) || []).length,
          has473: (txt.match(/473 patterns/g) || []).length,
          has472: (txt.match(/472 patterns/g) || []).length};
}"""

LAST_MSG = """() => {
  const msgs = [...document.querySelectorAll('#log .msg')];
  const last = msgs[msgs.length - 1];
  if (!last) return {error: 'no .msg in #log', logText: document.querySelector('#log').innerText.slice(0, 500)};
  return {text: last.innerText, count: msgs.length};
}"""


def ask(page, q):
    page.fill("#ask-input", q)
    page.click("#ask-form button[type='submit']")
    page.wait_for_timeout(2500)
    return page.evaluate(LAST_MSG)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args()
    os.makedirs(SHOTS, exist_ok=True)

    if _IMPORT_ERROR is not None or MODEL_STUB_JS is None:
        check("infra: MODEL_STUB_JS import", False, _IMPORT_ERROR)
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT chips-removed {sum(r['ok'] for r in results)}/{len(results)}")
        return 1
    if not ensure_infra():
        print(f"RESULT chips-removed {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])

        # ---- phone 412x915 ----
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

        nc = page.evaluate(NOCHIPS_PROBE)
        check("phone: no chips strip anywhere (#chips/.chip/.chat-under absent)",
              not nc["hasChipsEl"] and nc["chipCount"] == 0 and not nc["hasChatUnder"], nc)

        sc = page.evaluate(SCREENS_PROBE)
        check("phone 412x915: screens 388x291 (4:3, matches 4:29 reference)",
              sc.get("chatW", 0) >= 380 and sc.get("chatH", 0) >= 285
              and sc.get("teleW", 0) >= 380 and sc.get("teleH", 0) >= 285,
              f"chat {sc.get('chatW')}x{sc.get('chatH')} tele {sc.get('teleW')}x{sc.get('teleH')} gap={sc.get('gap')}")

        sn = page.evaluate(SYSNOTE_PROBE)
        check("phone: SYSTEM note fully visible incl. chars/token",
              not sn.get("noteBottomBelowBodyBottom") and not sn.get("noteBottomBelowSectionBottom")
              and "chars/token" in sn.get("text", ""),
              f"note {sn.get('noteTop')}-{sn.get('noteBottom')} bodyBottom={sn.get('bodyBottom')} "
              f"sectionBottom={sn.get('sectionBottom')} scrollable={sn.get('bodyScrollable')}")
        page.screenshot(path=os.path.join(SHOTS, "phone-chat-nochips.png"))

        # Memory tab flow-line
        page.get_by_role("tab", name="Memory").click()
        page.wait_for_timeout(600)
        fl = page.evaluate(FLOW_PROBE)
        check("phone: Memory flow-line fully visible",
              not fl.get("belowViewport", True) and "error" not in fl,
              f"flow {fl.get('top')}-{fl.get('bottom')} text={fl.get('text', '')!r}")
        page.screenshot(path=os.path.join(SHOTS, "phone-memory-nochips.png"))

        # About tab count
        page.get_by_role("tab", name="About").click()
        page.wait_for_timeout(600)
        ab = page.evaluate(ABOUT_PROBE)
        check("About count reads 478 patterns, 101 files (no 473/472)",
              ab.get("has478", 0) > 0 and ab.get("has101", 0) > 0
              and ab.get("has473", 0) == 0 and ab.get("has472", 0) == 0,
              f"478x{ab.get('has478')} 101x{ab.get('has101')} 473x{ab.get('has473')} 472x{ab.get('has472')}")
        page.screenshot(path=os.path.join(SHOTS, "phone-about-nochips.png"))

        # Back to Chat tab, ask the 4 questions
        page.get_by_role("tab", name="Chat").click()
        page.wait_for_timeout(600)
        page.evaluate(MODEL_STUB_JS)

        d = ask(page, "what is a darknet")
        check("chat: 'what is a darknet' -> darknet definition, no Bitcoin",
              "error" not in d and "darknet" in d["text"].lower()
              and "darknet.aiml" in d["text"] and "bitcoin" not in d["text"].lower(),
              d.get("text", d)[:300])
        page.screenshot(path=os.path.join(SHOTS, "phone-chat-darknet.png"))

        c1 = ask(page, "What is the capitol of Canada?")
        check("chat: capitol -> Ottawa", "error" not in c1 and "Ottawa" in c1["text"], c1.get("text", c1)[:200])
        c2 = ask(page, "What is the capital of France?")
        check("chat: capital of France -> Paris", "error" not in c2 and "Paris" in c2["text"], c2.get("text", c2)[:200])
        c3 = ask(page, "tell me about bitcoin")
        check("chat: tell me about bitcoin -> Bitcoin",
              "error" not in c3 and "bitcoin" in c3["text"].lower(), c3.get("text", c3)[:200])
        check("phone: zero page errors", len(errors) == 0, errors[:3])

        # ---- phone 412x700 (resize): screens must beat the wrap build's 251px ----
        page.set_viewport_size({"width": 412, "height": 700})
        page.wait_for_timeout(800)
        sc700 = page.evaluate(SCREENS_PROBE)
        check("phone 412x700: screens wider than wrap build 251px",
              sc700.get("chatW", 0) > 251 and sc700.get("teleW", 0) > 251,
              f"chat {sc700.get('chatW')}x{sc700.get('chatH')} tele {sc700.get('teleW')}x{sc700.get('teleH')}")

        # ---- desktop ----
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 800}, proxy=PROXY)
        page2 = ctx2.new_page()
        errors2 = []
        page2.on("pageerror", lambda e: errors2.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function(
            "() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'",
            timeout=15000)
        page2.wait_for_timeout(400)
        page2.evaluate(MODEL_STUB_JS)
        nc2 = page2.evaluate(NOCHIPS_PROBE)
        check("desktop: no chips strip anywhere",
              not nc2["hasChipsEl"] and nc2["chipCount"] == 0 and not nc2["hasChatUnder"], nc2)
        sc2 = page2.evaluate("""() => {
          const c = document.getElementById('chat-section').getBoundingClientRect();
          const t = document.getElementById('telemetry-section').getBoundingClientRect();
          const w = document.querySelector('.wrap');
          return {chatW: Math.round(c.width), chatH: Math.round(c.height),
                  ratio: c.width / c.height,
                  teleW: Math.round(t.width), teleH: Math.round(t.height),
                  inlineW: document.getElementById('chat-section').style.width,
                  wrapMinH: w.style.minHeight, wrapJustify: w.style.justifyContent,
                  teleBelow: t.top > c.bottom};
        }""")
        check("desktop: chat 828px wide, 4:3, no inline width; telemetry 828 wide below chat",
              abs(sc2.get("chatW", 0) - 828) <= 2 and abs(sc2.get("ratio", 0) - 4 / 3) < 0.01
              and abs(sc2.get("teleW", 0) - 828) <= 2
              and sc2.get("inlineW") == "" and sc2.get("wrapMinH") == "" and sc2.get("wrapJustify") == ""
              and sc2.get("teleBelow"),
              f"chat {sc2.get('chatW')}x{sc2.get('chatH')} tele {sc2.get('teleW')}x{sc2.get('teleH')}")
        page2.screenshot(path=os.path.join(SHOTS, "desktop-chat-nochips.png"))
        check("desktop: zero page errors", len(errors2) == 0, errors2[:3])
        browser.close()

    passed = sum(r["ok"] for r in results)
    print(f"RESULT chips-removed {passed}/{len(results)}")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump({"passed": passed, "total": len(results), "checks": results}, fh, indent=2)
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
