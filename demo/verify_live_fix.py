#!/usr/bin/env python3
"""Re-verify the LIVE Mya04 demo after the vision + darknet fix.

Hits the LIVE URL (https://ceti.darknet.ca/mya04/) through the egress relay,
with the model worker stubbed (archive answers are model-free, so the chat
checks still exercise the real retrieval + near-match gate).
Checks:
  (a) all 6 command chips fully visible, no clipping (phone + desktop)
  (b) telemetry SYSTEM note fully visible incl. "chars/token"
  (c) Memory tab flow-line visible (not cut off)
  (d) About count reads 478 patterns, 101 files
  (e) "what is a darknet" -> darknet definition, source cassettes/darknet.aiml, NO Bitcoin
  (f) controls: capitol->Ottawa, capital France->Paris, "tell me about bitcoin"->Bitcoin
  (g) zero page errors
Usage: ~/workspace/venvs/preview/bin/python ~/workspace/mya04/demo/verify_live_fix.py
"""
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
except Exception as e:  # noqa: BLE001
    MODEL_STUB_JS = None
    print("MODEL_STUB_JS import failed:", e)

from playwright.sync_api import sync_playwright

URL = "https://ceti.darknet.ca/mya04/"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"
PROXY = {"server": "http://127.0.0.1:18080", "bypass": "127.0.0.1,localhost"}
OUTDIR = "/tmp/live_verify"
os.makedirs(OUTDIR, exist_ok=True)

_started = []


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


def ensure_relay():
    if not _port_open(18080):
        p = subprocess.Popen([sys.executable, "/home/hatch/workspace/mya04/demo/egress_relay.py"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _started.append(p)
        if not _wait_port(18080):
            print("FAIL infra: egress relay 18080 did not come up")
            return False
    return True


@atexit.register
def _stop_started():
    for p in _started:
        try:
            p.terminate()
        except Exception:  # noqa: BLE001
            pass


def wait_boot(page):
    page.wait_for_function(
        "document.querySelector('#boot-screen') && "
        "document.querySelector('#boot-screen').classList.contains('done')",
        timeout=60000)


CHIP_PROBE = """() => {
  const strip = document.querySelector('#chips');
  const r = strip.getBoundingClientRect();
  const chips = [...strip.querySelectorAll('.chip')].map(c => {
    const b = c.getBoundingClientRect();
    return {text: c.textContent.trim(), left: Math.round(b.left), right: Math.round(b.right),
            clippedRight: b.right > r.right + 0.5, clippedBottom: b.bottom > r.bottom + 0.5};
  });
  return {stripLeft: Math.round(r.left), stripRight: Math.round(r.right),
          stripWidth: Math.round(r.width), scrollWidth: strip.scrollWidth,
          clientWidth: strip.clientWidth, scrollable: strip.scrollWidth > strip.clientWidth + 0.5,
          chips};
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
          noteHeight: Math.round(nb.height),
          bodyTop: Math.round(bb.top), bodyBottom: Math.round(bb.bottom),
          sectionBottom: Math.round(sb.bottom),
          noteBottomBelowBodyBottom: nb.bottom > bb.bottom + 0.5,
          noteBottomBelowSectionBottom: nb.bottom > sb.bottom + 0.5,
          bodyScrollHeight: body.scrollHeight, bodyClientHeight: body.clientHeight,
          bodyScrollable: body.scrollHeight > body.clientHeight + 0.5,
          text: note.textContent.trim()};
}"""

FLOW_PROBE = """() => {
  const fl = document.querySelector('#layers-flow');
  if (!fl) return {error: 'missing #layers-flow'};
  const b = fl.getBoundingClientRect();
  return {top: Math.round(b.top), bottom: Math.round(b.bottom), height: Math.round(b.height),
          left: Math.round(b.left), right: Math.round(b.right),
          vw: window.innerWidth, vh: window.innerHeight,
          belowViewport: b.bottom > window.innerHeight + 0.5,
          clippedRight: b.right > window.innerWidth + 0.5,
          text: fl.textContent.trim().slice(0, 100)};
}"""

LAST_MSG = """() => {
  const msgs = [...document.querySelectorAll('#log .msg')];
  const last = msgs[msgs.length - 1];
  if (!last) return {error: 'no .msg in #log', logText: document.querySelector('#log').innerText.slice(0, 500)};
  return {text: last.innerText, count: msgs.length};
}"""

ABOUT_PROBE = """() => {
  const txt = document.body.innerText;
  return {has478: (txt.match(/478 patterns/g) || []).length,
          has101: (txt.match(/101 files/g) || []).length,
          has473: (txt.match(/473 patterns/g) || []).length,
          has472: (txt.match(/472 patterns/g) || []).length,
          has100files: (txt.match(/100 files/g) || []).length};
}"""


def ask(page, q):
    page.fill("#ask-input", q)
    page.click("#ask-form button[type='submit']")
    page.wait_for_timeout(2500)
    return page.evaluate(LAST_MSG)


def main():
    if not ensure_relay():
        return 1
    results = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
        # --- phone 412x915, LIVE ---
        ctx = browser.new_context(viewport={"width": 412, "height": 915},
                                  device_scale_factor=2, is_mobile=True,
                                  has_touch=True, proxy=PROXY)
        page = ctx.new_page()
        if MODEL_STUB_JS:
            page.add_init_script(MODEL_STUB_JS)
        page.on("pageerror", lambda e: results.setdefault("pageerrors", []).append(str(e)))
        page.goto(URL, timeout=90000)
        wait_boot(page)
        page.wait_for_timeout(800)
        results["phone_chips"] = page.evaluate(CHIP_PROBE)
        results["phone_sysnote"] = page.evaluate(SYSNOTE_PROBE)
        page.screenshot(path=f"{OUTDIR}/phone-chat.png")
        # Memory tab
        page.click("#tab-memory")
        page.wait_for_timeout(600)
        page.evaluate("document.querySelector('#layers-flow').scrollIntoView({block:'center'})")
        page.wait_for_timeout(400)
        results["phone_memory_flow"] = page.evaluate(FLOW_PROBE)
        page.screenshot(path=f"{OUTDIR}/phone-memory.png")
        # About tab
        page.click("#tab-about") if page.query_selector("#tab-about") else None
        page.wait_for_timeout(400)
        results["about"] = page.evaluate(ABOUT_PROBE)
        page.screenshot(path=f"{OUTDIR}/phone-about.png")
        # Chat tab: ask the questions
        page.click("#tab-chat") if page.query_selector("#tab-chat") else None
        page.wait_for_timeout(400)
        results["ask_darknet"] = ask(page, "what is a darknet")
        results["ask_capitol"] = ask(page, "What is the capitol of Canada?")
        results["ask_france"] = ask(page, "What is the capital of France?")
        results["ask_bitcoin"] = ask(page, "tell me about bitcoin")
        page.screenshot(path=f"{OUTDIR}/phone-chat-after.png")
        ctx.close()
        # --- desktop 1280x800, LIVE ---
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 800}, proxy=PROXY)
        page2 = ctx2.new_page()
        if MODEL_STUB_JS:
            page2.add_init_script(MODEL_STUB_JS)
        page2.on("pageerror", lambda e: results.setdefault("pageerrors", []).append(str(e)))
        page2.goto(URL, timeout=90000)
        wait_boot(page2)
        page2.wait_for_timeout(800)
        results["desktop_chips"] = page2.evaluate(CHIP_PROBE)
        results["desktop_sysnote"] = page2.evaluate(SYSNOTE_PROBE)
        page2.screenshot(path=f"{OUTDIR}/desktop-chat.png")
        ctx2.close()
        browser.close()
    print(json.dumps(results, indent=2))
    print("\n=== VERDICTS ===")
    def verdict(name, ok, detail=""):
        print(("PASS " if ok else "FAIL ") + name + ((" :: " + detail) if detail else ""))
    pc = results.get("phone_chips", {})
    clipped = [c["text"] for c in pc.get("chips", []) if c.get("clippedRight") or c.get("clippedBottom")]
    verdict("phone chips: all 6 fully visible, not scrollable",
            len(pc.get("chips", [])) == 6 and not clipped and not pc.get("scrollable"),
            f"n={len(pc.get('chips', []))} clipped={clipped} scrollable={pc.get('scrollable')} scrollWidth={pc.get('scrollWidth')} clientWidth={pc.get('clientWidth')}")
    dc = results.get("desktop_chips", {})
    dclipped = [c["text"] for c in dc.get("chips", []) if c.get("clippedRight") or c.get("clippedBottom")]
    verdict("desktop chips: no chip clipped",
            not dclipped and not dc.get("scrollable"),
            f"clipped={dclipped} scrollable={dc.get('scrollable')}")
    sn = results.get("phone_sysnote", {})
    verdict("phone SYSTEM note fully visible incl. chars/token",
            not sn.get("noteBottomBelowBodyBottom") and not sn.get("noteBottomBelowSectionBottom") and "chars/token" in sn.get("text", ""),
            f"noteBottom={sn.get('noteBottom')} bodyBottom={sn.get('bodyBottom')} sectionBottom={sn.get('sectionBottom')} text={sn.get('text','')[:100]}")
    fl = results.get("phone_memory_flow", {})
    verdict("phone Memory flow-line fully visible",
            not fl.get("belowViewport") and not fl.get("clippedRight"),
            f"bottom={fl.get('bottom')} vh={fl.get('vh')} right={fl.get('right')} vw={fl.get('vw')}")
    ab = results.get("about", {})
    verdict("About count reads 478 patterns, 101 files",
            ab.get("has478", 0) > 0 and ab.get("has101", 0) > 0 and ab.get("has473", 0) == 0 and ab.get("has472", 0) == 0,
            f"478x{ab.get('has478')} 101x{ab.get('has101')} 473x{ab.get('has473')} 472x{ab.get('has472')}")
    dn = results.get("ask_darknet", {}).get("text", "")
    verdict("darknet: definition, source darknet.aiml, NO Bitcoin",
            "overlay network" in dn and "darknet.aiml" in dn and "bitcoin" not in dn.lower(),
            f"has_def={'overlay network' in dn} has_src={'darknet.aiml' in dn} has_bitcoin={'bitcoin' in dn.lower()}")
    cp = results.get("ask_capitol", {}).get("text", "")
    verdict("control capitol -> Ottawa", "Ottawa" in cp, cp[:120].replace("\n", " | "))
    fr = results.get("ask_france", {}).get("text", "")
    verdict("control capital France -> Paris", "Paris" in fr, fr[:120].replace("\n", " | "))
    bc = results.get("ask_bitcoin", {}).get("text", "")
    verdict("control tell me about bitcoin -> Bitcoin",
            "bitcoin" in bc.lower() and "bitcoin.aiml" in bc.lower(),
            bc[:120].replace("\n", " | "))
    errs = results.get("pageerrors", [])
    verdict("zero page errors", not errs, "; ".join(errs[:3]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
