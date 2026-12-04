#!/usr/bin/env python3
"""Verify the "Fix both" LoRA display fix (Jero 2026-12-01 21:20).

The LoRAs DO load with the model (atomic loadModelFromUrl; the loading
investigation proved it), but the telemetry LoRA rows were static HTML no JS
touched, so they read "(not loaded)" forever. Fix 1: the three rows now carry
data-comp="lora-fact|handler|persona" and renderRoutingRow() flips them to
"(loaded)" (lit LED) when modelState is "ready", back to "(not loaded)"
(dim) otherwise. Fix 2: the About tab #about-adapters stale claim ("No LoRA
weights exist yet ...") is reworded to the truth (weights trained, on HF).

The sandbox stubs the model worker (it cannot download the ~545 MB model),
so the ready state is simulated the same way the app drives it: call the
global setModelState('ready') / ('loading') / ('idle') in the page and read
the rows back. No model download is faked.

Checks (phone 412x915 + desktop):
  (a) Source (staged build): data-comp x3, zero stale strings, new About
      text present, no chips references.
  (b) Rendered, model NOT loaded: three LoRA rows read "(not loaded)",
      class dim, sub-label is "trained · on Hugging Face · loads with the
      model".
  (c) Rendered, after setModelState('ready'): three rows read "(loaded)",
      class lit (not dim); base row lit too.
  (d) Rendered, after setModelState('loading'): rows back to "(not loaded)",
      class dim.
  (e) About tab: #about-adapters carries the new sentence, zero stale
      strings anywhere on the page.
  (f) Screens still 388x291 on phone; SYSTEM note fully visible.
  (g) Zero page errors; no chips references.
Contract: prints "PASS <name>" / "FAIL <name> :: <detail>" per check, a
final "RESULT lora-rows-ready <passed>/<total>", exit 0 iff all pass.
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
ABOUT_NEW = "The LoRA weights are trained and live on Hugging Face"
STALE_1 = "No LoRA weights exist yet"
STALE_2 = "no weights trained yet"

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
            comp: r.getAttribute('data-comp'),
            lit: r.classList.contains('lit'), dim: r.classList.contains('dim')};
  });
  const base = box.querySelector('[data-comp="base"]');
  return {rows,
          baseLit: base ? base.classList.contains('lit') : null,
          bodyHasStale1: document.body.innerText.includes('No LoRA weights exist yet'),
          bodyHasStale2: document.body.innerText.includes('no weights trained yet')};
}"""

ABOUT_PROBE = """() => {
  const sec = document.getElementById('about-adapters');
  if (!sec) return {error: 'missing #about-adapters'};
  return {text: sec.innerText,
          hasNew: sec.innerText.includes('The LoRA weights are trained and live on Hugging Face'),
          hasStale: sec.innerText.includes('No LoRA weights exist yet')};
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

DRIVE_STATE = """(s) => {
  if (typeof setModelState !== 'function') return {error: 'setModelState not global'};
  setModelState(s);
  return {state: window.modelState};
}"""

EXPECTED_TITLES = ("LoRA: fact (not loaded)", "LoRA: handler (not loaded)",
                   "LoRA: persona (not loaded)")
EXPECTED_LOADED = ("LoRA: fact (loaded)", "LoRA: handler (loaded)",
                   "LoRA: persona (loaded)")


def check_lora_rows(page, label, titles, lit_expected):
    r = page.evaluate(LORA_ROWS_PROBE)
    if "error" in r:
        check(label + ": LoRA rows readable", False, r)
        return
    rows = r.get("rows", [])
    check(label + ": three LoRA rows carry data-comp",
          len(rows) == 3 and all(row.get("comp") in
              ("lora-fact", "lora-handler", "lora-persona") for row in rows),
          [row.get("comp") for row in rows])
    check(label + ": LoRA row titles are " + ("(loaded)" if lit_expected else "(not loaded)"),
          len(rows) == 3 and all(row["title"] in titles for row in rows),
          [row["title"] for row in rows])
    check(label + ": LoRA row LEDs are " + ("lit" if lit_expected else "dim"),
          len(rows) == 3 and all(
              (row["lit"] is True and row["dim"] is False) if lit_expected
              else (row["lit"] is False and row["dim"] is True) for row in rows),
          [(row["lit"], row["dim"]) for row in rows])
    check(label + ": sub-label is the new text on all three rows",
          len(rows) == 3 and all(
              row.get("hit") == "\u2014 " + NEW_LABEL for row in rows),
          [row.get("hit") for row in rows])
    check(label + ": no stale LoRA strings anywhere on the page",
          not r.get("bodyHasStale1") and not r.get("bodyHasStale2"),
          (r.get("bodyHasStale1"), r.get("bodyHasStale2")))


def main():
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT lora-rows-ready {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    # --- source checks (staged build) ---
    html = open(STAGED, encoding="utf-8").read()
    check("source: data-comp on all three LoRA rows in staged build",
          all('data-comp="lora-' + n + '"' in html for n in ("fact", "handler", "persona")),
          [html.count('data-comp="lora-' + n + '"') for n in ("fact", "handler", "persona")])
    check("source: zero 'No LoRA weights exist yet' in staged build",
          STALE_1 not in html, html.count(STALE_1))
    check("source: zero 'no weights trained yet' in staged build",
          STALE_2 not in html, html.count(STALE_2))
    check("source: new About sentence present in staged build",
          ABOUT_NEW in html, ABOUT_NEW in html)
    check("source: archive still 478 patterns / 101 files",
          "478 patterns" in html and "101 files" in html)
    check("source: no chips references (chips strip still gone)",
          'id="chips"' not in html and "#chips" not in html)

    if not ensure_infra():
        print(f"RESULT lora-rows-ready {sum(r['ok'] for r in results)}/{len(results)}")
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

        # --- model NOT loaded (initial state) ---
        check_lora_rows(page, "phone idle", EXPECTED_TITLES, False)

        # --- simulate model ready (drives setModelState, as the app does) ---
        d = page.evaluate(DRIVE_STATE, "ready")
        check("phone: setModelState('ready') drives window.modelState",
              d.get("state") == "ready", d)
        page.wait_for_timeout(200)
        check_lora_rows(page, "phone ready", EXPECTED_LOADED, True)
        r = page.evaluate(LORA_ROWS_PROBE)
        check("phone ready: base row lit too", r.get("baseLit") is True, r.get("baseLit"))

        # --- back to loading: rows must revert ---
        d = page.evaluate(DRIVE_STATE, "loading")
        check("phone: setModelState('loading') drives window.modelState",
              d.get("state") == "loading", d)
        page.wait_for_timeout(200)
        check_lora_rows(page, "phone loading", EXPECTED_TITLES, False)
        page.evaluate(DRIVE_STATE, "idle")

        # --- About tab ---
        a = page.evaluate(ABOUT_PROBE)
        check("phone: About #about-adapters carries the new sentence",
              a.get("hasNew") is True, a.get("text", "")[:300])
        check("phone: About #about-adapters has no stale claim",
              a.get("hasStale") is False, a.get("text", "")[:300])

        sc = page.evaluate(SCREENS_PROBE)
        check("phone: screens still 388x291",
              sc.get("chatW") == 388 and sc.get("chatH") == 291 and
              sc.get("teleW") == 388 and sc.get("teleH") == 291, sc)
        sn = page.evaluate(SYSNOTE_PROBE)
        check("phone: SYSTEM note fully visible incl. chars/token",
              not sn.get("cutOff") and "chars/token" in sn.get("text", ""), sn)
        check("phone: zero page errors", len(errors) == 0, errors[:3])

        # --- desktop: idle + ready flip ---
        page2 = browser.new_page(viewport={"width": 1280, "height": 900})
        page2.on("pageerror", lambda e: errors.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function(
            "() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'",
            timeout=15000)
        page2.wait_for_timeout(400)
        check_lora_rows(page2, "desktop idle", EXPECTED_TITLES, False)
        d = page2.evaluate(DRIVE_STATE, "ready")
        check("desktop: setModelState('ready') drives window.modelState",
              d.get("state") == "ready", d)
        page2.wait_for_timeout(200)
        check_lora_rows(page2, "desktop ready", EXPECTED_LOADED, True)
        page2.evaluate(DRIVE_STATE, "idle")
        check("desktop: zero page errors", len(errors) == 0, errors[:3])
        browser.close()

    print(f"RESULT lora-rows-ready {sum(r['ok'] for r in results)}/{len(results)}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
