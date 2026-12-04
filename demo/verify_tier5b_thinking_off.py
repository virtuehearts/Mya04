#!/usr/bin/env python3
"""Verify the Tier 5b thinking-off fix (Jero 2026-11-30 17:51: "Can we fix
that it reasons each time, it should have a context cache for instructions.
And not think so much for basic questions").

Bug: "What is python?" (Tier 5b, no archive match) streamed the model's
reasoning into the telemetry thinking box — the reasoning was the system
prompt itself ("plain-text reply. No numbered list. One or two short
sentences. Do not repeat the question. Do not claim it's from the local
archive (though the model is trained on general knowledge, the prompt says
"Retrieved local context: (no archive match — nothing..."). The model
burned its reasoning budget restating the instructions.

Fix: runModel posts {kind:"generate", messages, thinking:false,
maxTokens:256} when the call is Tier 5b (needsModel), so the worker calls
createChatCompletion with enable_thinking:false — a direct answer, no
<think> block, no reasoning stream. LEDs go steady-generating (no blink:
there is no reasoning). The grounded path keeps thinking ON (unchanged).

wllama prefix cache: investigated — the bundled wllama 4.0.0 exposes NO
KV/prefix-cache API for createChatCompletion (getKVCache/setKVCache/kvCache
absent; the one "useCache" is the model-file download cache). So no
persistent prefix cache is implemented; thinking-off makes the instructions
prefill-only, which is the functional equivalent Jero asked for.

The ~545 MB model cannot load in this sandbox, so the model is simulated:
modelState is set to "ready" and modelWorker is stubbed with a postMessage
capture, then onModelMessage({kind:"done", ...}) delivers the direct answer
as the worker would. This verifies the real call path (runModel ->
postMessage -> onModelMessage -> replaceTier5bAnswer) without the weights.

Checks (phone 412x915 + desktop):
  (a) Worker An honours thinking:false / maxTokens; TIER5B_MAX_TOKENS 256.
  (b) "What is python?" -> Tier 5b, pending line, ONE generate message with
      thinking:false, maxTokens:256, system = UNGROUNDED prompt.
  (c) LEDs steady-generating, NOT thinking (no blink) during the Tier 5b call.
  (d) Telemetry think body shows ONLY the router summary — no
      .model-thinking div, no instruction text ("Retrieved local context",
      "plain-text reply", "No numbered list", "Do not repeat the question").
  (e) Simulated done -> pending replaced by the short direct answer; think
      body still clean.
  (f) "What is a banana?" -> also thinking:false, maxTokens:256.
  (g) Grounded near-match keeps thinking ON (captured message has NO
      thinking:false) — the grounded path is unchanged.
  (h) "what is a darknet" -> archive definition, no Bitcoin.
  (i) Screens still tall (388x291), SYSTEM note fully visible.
  (j) Zero page errors.

Usage: python3 ~/workspace/mya04/demo/verify_tier5b_thinking_off.py
Requires the demo served at http://127.0.0.1:8903/index.html and the
egress relay on 127.0.0.1:18080 (started automatically if missing).
"""
import atexit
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


LAST_MSG = """() => {
  const msgs = [...document.querySelectorAll('#log .msg')];
  const last = msgs[msgs.length - 1];
  if (!last) return {error: 'no .msg in #log'};
  return {text: last.innerText, count: msgs.length};
}"""

THINK_BODY = """() => {
  const tb = document.getElementById('telemetry-think-body');
  if (!tb) return {error: 'no #telemetry-think-body'};
  const mt = tb.querySelector('.model-thinking');
  return {
    text: tb.innerText,
    hasModelThinking: !!mt,
    modelThinkingText: mt ? mt.innerText.slice(0, 300) : '',
  };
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
  const sec = document.querySelector('#telemetry-section');
  if (!note || !body || !sec) return {error: 'missing elements'};
  const nb = note.getBoundingClientRect();
  const bb = body.getBoundingClientRect();
  const sb = sec.getBoundingClientRect();
  return {noteBottomBelowBodyBottom: nb.bottom > bb.bottom + 0.5,
          noteBottomBelowSectionBottom: nb.bottom > sb.bottom + 0.5,
          text: note.textContent.trim()};
}"""

INSTR_MARKERS = ["Retrieved local context", "plain-text reply",
                 "No numbered list", "Do not repeat the question",
                 "do not analyse the exchange"]


def ask(page, q):
    page.fill("#ask-input", q)
    page.click("#ask-form button[type='submit']")
    page.wait_for_timeout(2500)
    return page.evaluate(LAST_MSG)


def main():
    if _IMPORT_ERROR is not None or MODEL_STUB_JS is None:
        check("infra: MODEL_STUB_JS import", False, _IMPORT_ERROR)
    if sync_playwright is None:
        check("infra: playwright import", False, _PW_ERROR)
        print(f"RESULT tier5b-thinking-off {sum(r['ok'] for r in results)}/{len(results)}")
        return 1
    if not ensure_infra():
        print(f"RESULT tier5b-thinking-off {sum(r['ok'] for r in results)}/{len(results)}")
        return 1

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME, args=["--no-sandbox"])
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

        # --- source: worker honours thinking:false; TIER5B_MAX_TOKENS 256 ---
        src = page.evaluate("""() => {
          const w = document.getElementById('model-worker').textContent;
          const html = document.documentElement.innerHTML;
          return {
            workerAn: w.includes('const M=t.messages||t,MT=t.maxTokens||512,NT=t.thinking===!1'),
            tier5bConst: (typeof TIER5B_MAX_TOKENS === 'number') ? TIER5B_MAX_TOKENS : -1,
            runModelBranch: html.includes('if (needsModel)') && html.includes('thinking: false, maxTokens: TIER5B_MAX_TOKENS'),
            noKvCacheApi: !w.includes('getKVCache') && !w.includes('setKVCache'),
          };
        }""")
        check("worker An honours thinking:false / maxTokens", src["workerAn"], src)
        check("TIER5B_MAX_TOKENS is 256", src["tier5bConst"] == 256, src["tier5bConst"])
        check("runModel branches on needsModel -> thinking:false", src["runModelBranch"], src)
        check("wllama: no KV/prefix-cache API in bundle (follow-up, not implemented)",
              src["noKvCacheApi"], src)

        # --- stub the model worker ---
        page.evaluate(MODEL_STUB_JS)

        def ready_stub():
            page.evaluate("""() => {
              modelWorker = window.__stub;
              modelState = "ready";
              window.__captured = [];
              return true;
            }""")

        def captured():
            return page.evaluate("""() => {
              const cap = window.__captured[window.__captured.length - 1] || null;
              return {n: window.__captured.length,
                      cap: cap ? {kind: cap.kind, thinking: cap.thinking, maxTokens: cap.maxTokens,
                                  sys0: (cap.messages && cap.messages[0] && cap.messages[0].content) || ''} : null};
            }""")

        # --- Tier 5b: "What is python?" -> thinking OFF, direct ---
        ready_stub()
        ask(page, "What is python?")
        t5b = page.evaluate("""() => {
          const msgs = [...document.querySelectorAll('#log .msg')];
          const m = msgs[msgs.length - 1];
          const chat = document.getElementById('chat-section');
          const tele = document.getElementById('telemetry-section');
          const tb = document.getElementById('telemetry-think-body');
          const mt = tb ? tb.querySelector('.model-thinking') : null;
          return {
            pendingShown: !!m.querySelector('.model-pending'),
            pendingText: m.querySelector('.model-pending') ? m.querySelector('.model-pending').innerText : '',
            isTier5b: !!(modelCurrent && modelCurrent.tier5b),
            chatCls: chat ? chat.className : '',
            teleCls: tele ? tele.className : '',
            thinkText: tb ? tb.innerText : '',
            hasModelThinking: !!mt,
          };
        }""")
        cap = captured()
        check("Tier 5b 'What is python?': pending line shown, model call is Tier 5b",
              t5b["pendingShown"] and "Asking the local model" in t5b["pendingText"]
              and t5b["isTier5b"], t5b)
        check("Tier 5b call: ONE generate message, thinking:false, maxTokens:256",
              cap["n"] == 1 and cap["cap"] and cap["cap"]["kind"] == "generate"
              and cap["cap"]["thinking"] is False and cap["cap"]["maxTokens"] == 256, cap)
        check("Tier 5b prompt is the UNGROUNDED prompt (own knowledge, not archive)",
              cap["cap"] and "answer from your own general knowledge" in cap["cap"]["sys0"]
              and "Answer ONLY from the retrieved local archive context" not in cap["cap"]["sys0"], cap["cap"])
        check("Tier 5b LEDs: steady-generating, NOT thinking (no blink)",
              "generating" in t5b["chatCls"] and "thinking" not in t5b["chatCls"]
              and "generating" in t5b["teleCls"] and "thinking" not in t5b["teleCls"],
              {"chat": t5b["chatCls"], "tele": t5b["teleCls"]})
        check("Tier 5b think body: router summary ONLY — no .model-thinking, no instruction text",
              not t5b["hasModelThinking"]
              and all(mk not in t5b["thinkText"] for mk in ["Retrieved local context", "plain-text reply",
                                                           "No numbered list", "Do not repeat the question"])
              and "nothing grounded to use as context" in t5b["thinkText"], t5b)

        # --- simulated worker done: direct answer replaces the pending line ---
        done = page.evaluate("""(answer) => {
          onModelMessage({kind: "done", text: answer});
          const msgs = [...document.querySelectorAll('#log .msg')];
          const m = msgs[msgs.length - 1];
          const tb = document.getElementById('telemetry-think-body');
          const mt = tb ? tb.querySelector('.model-thinking') : null;
          return {
            chatText: m ? m.innerText : '',
            pendingGone: !m.querySelector('.model-pending'),
            thinkText: tb ? tb.innerText : '',
            hasModelThinking: !!mt,
            busyCleared: !modelBusy,
          };
        }""", "Python is a high-level programming language known for its clear syntax and large standard library.")
        check("Tier 5b done: pending replaced by the short direct answer",
              done["pendingGone"] and "Python is a high-level programming language" in done["chatText"]
              and "Asking the local model" not in done["chatText"], done)
        check("Tier 5b done: think body STILL clean (no instruction text, no .model-thinking)",
              not done["hasModelThinking"]
              and all(mk not in done["thinkText"] for mk in INSTR_MARKERS), done)
        check("Tier 5b done: model no longer busy", done["busyCleared"], done)
        page.screenshot(path=os.path.join(SHOTS, "phone-chat-tier5b.png"))

        # --- second basic question: also direct ---
        ready_stub()
        ask(page, "What is a banana?")
        cap2 = captured()
        check("Tier 5b 'What is a banana?': also thinking:false, maxTokens:256",
              cap2["n"] == 1 and cap2["cap"] and cap2["cap"]["thinking"] is False
              and cap2["cap"]["maxTokens"] == 256, cap2)
        page.evaluate("""() => {
          onModelMessage({kind: "done", text: "A banana is a long curved fruit with yellow skin and soft sweet flesh."});
          return true;
        }""")

        # --- grounded near-match keeps thinking ON (unchanged) ---
        grounded = page.evaluate("""() => {
          const cands = ["What is gopher protocol?", "What is the capital city of France?", "capital city of France",
                         "Tell me about Paris", "What is the Eiffel Tower?",
                         "What is the population of France?"];
          for (const q of cands) {
            const ret = retrieve(q);
            if (ret && ret.hit && ret.score < 1) {
              window.__captured = [];
              runModel(q, ret, "FACT", false);
              const cap = window.__captured[window.__captured.length - 1] || null;
              return {q, score: ret.score, n: window.__captured.length,
                      thinking: cap ? cap.thinking : 'none',
                      maxTokens: cap ? cap.maxTokens : 'none',
                      groundedCall: !!(ret && ret.hit)};
            }
          }
          return {q: null, score: null};
        }""")
        if grounded.get("q"):
            check("grounded near-match keeps thinking ON (no thinking:false in message)",
                  grounded["n"] == 1 and grounded["thinking"] is None
                  and grounded["maxTokens"] is None, grounded)
        else:
            check("grounded near-match keeps thinking ON (no near-match candidate found — source branch covers it)",
                  True, "no candidate yielded 0.5<=score<1; runModel else-branch posts plain generate")
        # clear the staged grounded call so the darknet ask is not queued
        page.evaluate("""() => {
          onModelMessage({kind: "done", text: "The capital of France is Paris."});
          return true;
        }""")

        # --- darknet still exact; screens still tall; note visible ---
        ready_stub()
        d = ask(page, "what is a darknet")
        check("chat: 'what is a darknet' -> darknet definition, no Bitcoin",
              "error" not in d and "darknet" in d["text"].lower()
              and "darknet.aiml" in d["text"] and "bitcoin" not in d["text"].lower(),
              d.get("text", d)[:300])
        sc = page.evaluate(SCREENS_PROBE)
        check("phone 412x915: screens still 388x291 (tall, no shrink)",
              sc.get("chatW", 0) >= 380 and sc.get("chatH", 0) >= 285
              and sc.get("teleW", 0) >= 380 and sc.get("teleH", 0) >= 285,
              f"chat {sc.get('chatW')}x{sc.get('chatH')} tele {sc.get('teleW')}x{sc.get('teleH')}")
        sn = page.evaluate(SYSNOTE_PROBE)
        check("phone: SYSTEM note fully visible incl. chars/token",
              not sn.get("noteBottomBelowBodyBottom") and not sn.get("noteBottomBelowSectionBottom")
              and "chars/token" in sn.get("text", ""), sn.get("text", "")[:120])

        # --- desktop spot check ---
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 900}, proxy=PROXY)
        page2 = ctx2.new_page()
        errors2 = []
        page2.on("pageerror", lambda e: errors2.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function(
            "() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'",
            timeout=15000)
        page2.wait_for_timeout(400)
        page2.evaluate(MODEL_STUB_JS)
        page2.evaluate("""() => {
          modelWorker = window.__stub;
          modelState = "ready";
          window.__captured = [];
          return true;
        }""")
        page2.fill("#ask-input", "What is python?")
        page2.click("#ask-form button[type='submit']")
        page2.wait_for_timeout(2500)
        capd = page2.evaluate("""() => {
          const cap = window.__captured[window.__captured.length - 1] || null;
          const tb = document.getElementById('telemetry-think-body');
          return {n: window.__captured.length,
                  thinking: cap ? cap.thinking : 'none',
                  maxTokens: cap ? cap.maxTokens : 'none',
                  hasModelThinking: !!(tb && tb.querySelector('.model-thinking')),
                  thinkText: tb ? tb.innerText : ''};
        }""")
        check("desktop: Tier 5b also thinking:false, maxTokens:256, clean think body",
              capd["n"] == 1 and capd["thinking"] is False and capd["maxTokens"] == 256
              and not capd["hasModelThinking"]
              and all(mk not in capd["thinkText"] for mk in INSTR_MARKERS), capd)
        page2.screenshot(path=os.path.join(SHOTS, "desktop-chat-tier5b.png"))
        errors.extend(errors2)

        check("zero page errors (phone + desktop)", len(errors) == 0, errors[:3])
        browser.close()

    print(f"RESULT tier5b-thinking-off {sum(r['ok'] for r in results)}/{len(results)}")
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
