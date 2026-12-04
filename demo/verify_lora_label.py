#!/usr/bin/env python3
"""Verify the stale LoRA label fix (Jero 2026-12-01 19:28: "why is this the
case?" — telemetry LoRA rows said "no weights trained yet" when Fact v5
20/20, Handler v7 20/20, Persona v1 5/5 are trained and live on HF).

The fix: the three MODEL COMPONENTS LoRA rows keep "(not loaded)" (correct —
the LoRAs load together with the model, so until the model loads they stay
not loaded) but the sub-label now reads "trained · on Hugging Face · loads
with the model" instead of "no weights trained yet".

Checks (phone 412x915 + desktop), model NOT loaded (as in Jero's screenshot):
  (a) Source (staged build): new label x3, zero "no weights trained yet".
  (b) Rendered: each LoRA row title reads "(not loaded)" and its sub-label
      reads the new text; page text contains zero "no weights trained yet".
  (c) The new sub-label fits its row (no horizontal overflow).
  (d) "Load Qwen3.5-0.8B model" button still present (model-not-loaded state).
  (e) Screens still 388x291 on phone; SYSTEM note fully visible.
  (f) Zero page errors; no chips references.
The sandbox cannot load the real ~545 MB model, so the model-LOADED state
of the LoRA rows is untestable here — reported, not faked.
Contract: prints "PASS <name>" / "FAIL <name> :: <detail>" per check, a
final "RESULT lora-label <passed>/<total>", exit 0 iff all pass.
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
NEW_LABEL = "trained \u00b7 on Hugging Face \u00b7 loads with the model"
STALE = "no weights trained yet"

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


LORA_ROWS_PROBE = """() => {
  const box = document.getElementById('tele-components');
  if (!box) return {error: 'missing #tele-components'};
  const rows = [...box.querySelectorAll('.tele-row')].filter(r => {
    const t = r.querySelector('.tele-row-title');
    return t && t.textContent.trim().startsWith('LoRA:');
  }).map(r => {
    const title = r.querySelector('.tele-row-title').textContent.trim();
    const hit = r.querySelector('.tele-row-hit');
    return {title, hit: hit ? hit.textContent.trim() : null,
            overflowX: hit ? (hit.scrollWidth > hit.clientWidth + 1) : null,
            hitVisible: hit ? (hit.scrollHeight <= hit.clientHeight + 1) : null};
  });
  return {rows, bodyHasStale: document.body.innerText.includes('no weights trained yet'),
          loadBtn: !!document.getElementById('load-model')};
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


def check_lora_rows(page, label):
    r = page.evaluate(LORA_ROWS_PROBE)
    if "error" in r:
        check(label + ": LoRA rows readable", False, r)
        return
    rows = r.get("rows", [])
    titles_ok = (len(rows) == 3 and all(
        row["title"] in ("LoRA: fact (not loaded)", "LoRA: handler (not loaded)",
                         "LoRA: persona (not loaded)") for row in rows))
    check(label + ": three LoRA rows still read '(not loaded)'",
          titles_ok, [row["title"] for row in rows])
    hits_ok = (len(rows) == 3 and all(
        row["hit"] == "\u2014 " + NEW_LABEL for row in rows))
    check(label + ": sub-label is the new text on all three rows",
          hits_ok, [row.get("hit") for row in rows])
    check(label + ": no 'no weights trained yet' anywhere on the page",
          not r.get("bodyHasStale"), r.get("bodyHasStale"))
    fit_ok = (len(rows) == 3 and all(
        row.get("overflowX") is False for row in rows))
    check(label + ": new sub-label fits its row (no horizontal overflow)",
          fit_ok, rows)
    check(label + ": 'Load Qwen3.5-0.8B model' button still present",
          bool(r.get("loadBtn")), r.get("loadBtn"))


def main():
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT lora-label {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    # --- source checks (staged build) ---
    html = open(STAGED, encoding="utf-8").read()
    check("source: new LoRA sub-label present x3 in staged build",
          html.count(NEW_LABEL) == 3, html.count(NEW_LABEL))
    check("source: zero 'no weights trained yet' in staged build",
          STALE not in html, html.count(STALE))
    check("source: no chips references (chips strip still gone)",
          'id="chips"' not in html and "#chips" not in html)

    if not ensure_infra():
        print(f"RESULT lora-label {sum(r['ok'] for r in results)}/{len(results)}")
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
        # NOTE: model deliberately NOT stubbed to "ready" — the screenshot
        # under test is the model-NOT-loaded state (Load button showing).

        check_lora_rows(page, "phone")

        sc = page.evaluate(SCREENS_PROBE)
        check("phone: screens still 388x291",
              sc.get("chatW") == 388 and sc.get("chatH") == 291 and
              sc.get("teleW") == 388 and sc.get("teleH") == 291, sc)
        sn = page.evaluate(SYSNOTE_PROBE)
        check("phone: SYSTEM note fully visible incl. chars/token",
              not sn.get("cutOff") and "chars/token" in sn.get("text", ""), sn)
        check("phone: zero page errors", len(errors) == 0, errors[:3])

        # --- desktop ---
        page2 = browser.new_page(viewport={"width": 1280, "height": 900})
        page2.on("pageerror", lambda e: errors.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function(
            "() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'",
            timeout=15000)
        page2.wait_for_timeout(400)
        check_lora_rows(page2, "desktop")
        check("desktop: zero page errors", len(errors) == 0, errors[:3])
        browser.close()

    print(f"RESULT lora-label {sum(r['ok'] for r in results)}/{len(results)}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
