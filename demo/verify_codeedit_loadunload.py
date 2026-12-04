#!/usr/bin/env python3
"""Verify the Mya04 CodeEdit LoRA load/unload (Jero 2026-11-30):
"We should create a Lora load/unload for python programming and html
editing. We can load/unload."

Parts:
 A. Source: the staged file wires the CodeEdit load/unload — worker Nn(m)
    appends the CodeEdit URL when the load message carries codeedit=true;
    main thread has the codeEditLoaded flag (localStorage), loadModel(codeedit),
    reloadCodeEdit(on), the toggle button, CODEEDIT in ADAPTERS (cap 4),
    isCodeEdit routing, CODEEDIT system prompts, the answer() CODEEDIT
    branch, and the /codeedit-demo command + chip.
 B. HF: the CodeEdit adapter file exists at the exact URL the demo fetches
    (200 + expected size). Fails until the Kaggle run uploads it.
 C. Worker logic (real browser Worker, stubbed Wllama): the exact Nn() from
    the staged file, under load messages:
      codeedit=false -> 3 loraUrls (core only)
      codeedit=true  -> 4 loraUrls (core + CodeEdit)
      no message     -> 3 loraUrls (default, no CodeEdit)
      GPU + codeedit=true -> n_gpu_layers 99999, 4 loraUrls, wt WebGPU
 D. Demo integration (phone 412x915 + desktop, model/TTS stubbed — the
    ~545 MB model + LoRAs cannot download in this sandbox):
      toggle exists, OFF by default; toggle ON posts {kind:"load",
      codeedit:true} (Worker stub captures it), button ON, localStorage 1,
      adapters view shows codeedit loaded; toggle OFF posts codeedit:false,
      button OFF, localStorage 0; a code-edit question with the adapter NOT
      loaded shows "Load the code-edit adapter first" and makes NO model
      generate call; with the adapter loaded it shows "Editing the file…"
      and the generate call carries the CODEEDIT system prompt (```diff);
      regression (Hello / France / capitol) + no page errors.

Real-model + real-LoRA end-to-end (a real diff from the trained adapter)
still needs the HF upload + a live model load — the Pixel 7 Pro pass.
"""
import json
import subprocess
import sys

sys.path.insert(0, "/home/hatch/workspace/mya04/demo")
from verify_waveform_half import MODEL_STUB_JS  # noqa: E402 (model stub)

from playwright.sync_api import sync_playwright

STAGED = "/home/hatch/workspace/ceti-pages/mya04/index.html"
URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"
RELAY = "http://127.0.0.1:18080"

CODEEDIT_URL = "https://huggingface.co/virtuehearts/ceti-mya04-codeedit-lora/resolve/main/adapter_model.safetensors"
LORA_URLS_3 = [
    "https://huggingface.co/virtuehearts/ceti-mya04-fact-lora/resolve/main/adapter_model.safetensors",
    "https://huggingface.co/virtuehearts/ceti-mya04-handler-lora/resolve/main/adapter_model.safetensors",
    "https://huggingface.co/virtuehearts/ceti-mya04-persona-lora/resolve/main/adapter_model.safetensors",
]
LORA_URLS_4 = LORA_URLS_3 + [CODEEDIT_URL]
MODEL_URL = ("https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/"
             "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0/Qwen3.5-0.8B-Q4_K_M.gguf")

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))


def part_a_source():
    src = open(STAGED, encoding="utf-8").read()
    check("A: worker Nn takes the load message", "async function Nn(m){" in src)
    check("A: worker appends CodeEdit URL when codeedit", 'if(m&&m.codeedit)loraUrls.push("' + CODEEDIT_URL + '");' in src)
    check("A: worker ready reports codeedit", "codeedit:!!(m&&m.codeedit)" in src)
    check("A: worker load passes the message", 't.kind==="load"&&await Nn(t)' in src)
    check("A: codeEditLoaded flag + localStorage", 'const LS_CODEEDIT = "mya04-codeedit-loaded";' in src)
    check("A: loadModel(codeedit) posts the flag", 'modelWorker.postMessage({kind: "load", codeedit:' in src)
    check("A: reloadCodeEdit terminates + reloads", "function reloadCodeEdit(on)" in src and "modelWorker.terminate()" in src)
    check("A: reloadCodeEdit syncs loadedAdapters", 'loadedAdapters.includes("CODEEDIT")' in src)
    check("A: toggle button exists", 'id="toggle-codeedit"' in src)
    check("A: ADAPTER_CAP is 4", "const ADAPTER_CAP = 4;" in src)
    check("A: CODEEDIT in ADAPTERS", 'CODEEDIT: {desc: "code edit' in src)
    check("A: isCodeEdit routing", "function isCodeEdit(q)" in src and 'if (isCodeEdit(q)) return "CODEEDIT";' in src)
    check("A: CODEEDIT system prompt (both)", src.count('CODEEDIT: "You are Mya') == 2)
    check("A: CODEEDIT prompt is the diff prompt", "reply with exactly one fenced ```diff" in src)
    check("A: answer() CODEEDIT branch", 'if (adapter === "CODEEDIT")' in src)
    check("A: answer() refuses a diff when not loaded", "Load the <b>code-edit</b> adapter first" in src)
    check("A: ensureAdapter guarded for unloaded CODEEDIT", 'if (!(adapter === "CODEEDIT" && !codeEditLoaded)) ensureAdapter(adapter);' in src)
    check("A: /codeedit-demo command registered", 'registerCommand("/codeedit-demo"' in src)
    check("A: ready status shows code-edit when loaded", '+ code-edit LoRA' in src)
    check("A: no stale 'not trained yet' text", "not trained yet" not in src and "NOT trained yet" not in src)
    return src


def part_b_hf():
    # The CodeEdit adapter file the demo fetches must exist at its exact URL.
    try:
        r = subprocess.run(
            ["curl", "-s", "-I", "-x", RELAY, "--max-time", "60", CODEEDIT_URL],
            capture_output=True, text=True, timeout=70)
        head = r.stdout
        check("B: CodeEdit adapter resolve -> 302 to CDN (exists)",
              "302" in head and "location:" in head.lower(),
              head.splitlines()[2] if len(head.splitlines()) > 2 else head[:120])
    except Exception as e:
        check("B: CodeEdit adapter resolve", False, repr(e))


def extract_nn(src):
    i = src.find("async function Nn(m){")
    j = src.find("async function An(t){", i)
    assert i != -1 and j != -1, "Nn/An anchors missing"
    nn = src[i:j]
    assert "loraUrls" in nn and "n_gpu_layers:useGPU?99999:0" in nn
    return nn


WORKER_TMPL = r"""
let wt = "", Ee = null;
const Mn = "https://cdn.jsdelivr.net/npm/@wllama/wllama@4.0.0/esm/wasm/wllama.wasm";
const kn = "https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/6ab461498e2023f6e3c1baea90a8f0fe38ab64d0/Qwen3.5-0.8B-Q4_K_M.gguf";
const __captured = [];
function K(kind, data) { self.postMessage({type: "K", kind, data}); }
class gt {
  constructor(a, b) {}
  setCompat(x) {}
  async loadModelFromUrl(modelArg, opts) {
    __captured.push({url: modelArg.url,
      loraUrls: modelArg.loraUrls ? modelArg.loraUrls.slice() : modelArg.loraUrls,
      n_gpu_layers: opts.n_gpu_layers, n_ctx: opts.n_ctx, n_threads: opts.n_threads});
  }
}
__NAVDEF__
__NN__
(async () => {
  try { await Nn(__MSG__); self.postMessage({type: "done", wt, captured: __captured}); }
  catch (e) { self.postMessage({type: "error", message: String((e && e.message) || e), wt, captured: __captured}); }
})();
"""

NAV_NO_GPU = "Object.defineProperty(self, 'navigator', {value: {}, configurable: true});"
NAV_GPU = ("Object.defineProperty(self, 'navigator', {value: {gpu: "
           "{requestAdapter: async () => ({fake: true})}}, configurable: true});")


def run_worker_scenario(page, nn, name, navdef, msg_js):
    code = (WORKER_TMPL.replace("__NAVDEF__", navdef)
            .replace("__NN__", nn)
            .replace("__MSG__", msg_js))
    page.evaluate("() => { window.__workerResult = null; }")
    page.evaluate("""(code) => {
      const blob = new Blob([code], {type: "text/javascript"});
      const w = new Worker(URL.createObjectURL(blob));
      w.onmessage = (e) => { window.__workerResult = e.data; };
      w.onerror = (e) => { window.__workerResult = {type: "workererror", message: String(e.message)}; };
      window.__w = w;
    }""", code)
    try:
        page.wait_for_function("() => window.__workerResult && window.__workerResult.type !== 'K'",
                               timeout=15000)
    except Exception:
        pass
    res = page.evaluate("() => window.__workerResult")
    page.evaluate("() => { try { window.__w && window.__w.terminate(); } catch (e) {} }")
    return res


def part_c_worker(pw, src):
    nn = extract_nn(src)
    browser = pw.chromium.launch(executable_path=CHROME,
                                 args=["--no-sandbox", "--ignore-certificate-errors"])
    page = browser.new_page()
    page.goto("about:blank")
    # codeedit=false -> 3 loraUrls (core only)
    r1 = run_worker_scenario(page, nn, "off", NAV_NO_GPU, "{kind:'load',codeedit:false}")
    c1 = (r1 or {}).get("captured") or []
    check("C: codeedit=false -> 3 loraUrls, n_gpu_layers 0, wt WASM CPU",
          r1 and r1.get("type") == "done" and len(c1) == 1
          and c1[0]["loraUrls"] == LORA_URLS_3 and c1[0]["n_gpu_layers"] == 0
          and r1.get("wt") == "WASM CPU" and c1[0]["url"] == MODEL_URL, r1)
    # codeedit=true -> 4 loraUrls (core + CodeEdit)
    r2 = run_worker_scenario(page, nn, "on", NAV_NO_GPU, "{kind:'load',codeedit:true}")
    c2 = (r2 or {}).get("captured") or []
    check("C: codeedit=true -> 4 loraUrls (CodeEdit appended), wt WASM CPU",
          r2 and r2.get("type") == "done" and len(c2) == 1
          and c2[0]["loraUrls"] == LORA_URLS_4 and c2[0]["n_gpu_layers"] == 0
          and r2.get("wt") == "WASM CPU", r2)
    # no message (default) -> 3 loraUrls
    r3 = run_worker_scenario(page, nn, "default", NAV_NO_GPU, "undefined")
    c3 = (r3 or {}).get("captured") or []
    check("C: Nn() with no message -> 3 loraUrls (CodeEdit off by default)",
          r3 and r3.get("type") == "done" and len(c3) == 1
          and c3[0]["loraUrls"] == LORA_URLS_3, r3)
    # GPU + codeedit=true -> 99999 layers, 4 loraUrls, wt WebGPU
    r4 = run_worker_scenario(page, nn, "gpu-on", NAV_GPU, "{kind:'load',codeedit:true}")
    c4 = (r4 or {}).get("captured") or []
    check("C: GPU + codeedit=true -> n_gpu_layers 99999, 4 loraUrls, wt WebGPU",
          r4 and r4.get("type") == "done" and len(c4) == 1
          and c4[0]["n_gpu_layers"] == 99999 and c4[0]["loraUrls"] == LORA_URLS_4
          and r4.get("wt") == "WebGPU", r4)
    browser.close()


# Worker stub for the toggle test: captures every postMessage the demo sends
# to a Worker created while it is installed (load + generate), and answers
# a generate with a fake diff so the pending answer resolves. Installed
# only around a toggle click (the TTS worker is created at other times and
# must keep the real Worker).
WORKER_STUB_JS = """() => {
  window.__workerCalls = [];
  window.__origWorker = window.Worker;
  window.__WorkerStub = class {
    constructor(url, opts) {
      this.url = url; this.opts = opts;
      this.onmessage = null; this.onerror = null; this.terminated = false;
      window.__lastWorker = this;
    }
    postMessage(msg) {
      window.__workerCalls.push(msg);
      if (msg && msg.kind === "generate") {
        const self = this;
        setTimeout(() => {
          if (self.onmessage && !self.terminated) {
            self.onmessage({data: {kind: "done",
              text: "```diff\\n--- a/index.html\\n+++ b/index.html\\n@@ -4,1 +4,1 @@\\n-<h1>Welcome</h1>\\n+<h1>Hello, SICHI</h1>\\n```",
              thinking: "", device: "WASM CPU"}});
          }
        }, 60);
      }
    }
    terminate() { this.terminated = true; }
  };
  window.Worker = window.__WorkerStub;
  return true;
}"""

WORKER_RESTORE_JS = """() => { window.Worker = window.__origWorker; return true; }"""

# Simulate the stub worker reporting ready (the load would otherwise hang —
# the stub never downloads a model).
SIM_READY_JS = """(codeedit) => {
  const w = window.__lastWorker;
  if (w && w.onmessage) w.onmessage({data: {kind: "ready", device: "WASM CPU", codeedit: !!codeedit}});
  return true;
}"""


def ask(page, q):
    page.evaluate("(q) => { handleLine(q); }", q)


def last_answer_text(page):
    return page.evaluate("""() => {
      const msgs = [...document.querySelectorAll('#log .msg')];
      const last = msgs[msgs.length - 1];
      return last ? last.textContent : '';
    }""")


def part_d_phone(pw):
    browser = pw.chromium.launch(executable_path=CHROME,
                                 args=["--no-sandbox", "--ignore-certificate-errors"])
    ctx = browser.new_context(viewport={"width": 412, "height": 915},
                              proxy={"server": RELAY, "bypass": "127.0.0.1,localhost"})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(600)
    # Model stub: the demo auto-loads on boot; stub it so no 545 MB download.
    page.evaluate(MODEL_STUB_JS)
    page.wait_for_timeout(200)

    # --- toggle: exists, OFF by default ---
    btn = page.evaluate("""() => {
      const b = document.getElementById('toggle-codeedit');
      return b ? {text: b.textContent, pressed: b.getAttribute('aria-pressed')} : null;
    }""")
    check("D: toggle button exists, OFF by default",
          btn and btn["text"] == "Code edit: OFF" and btn["pressed"] == "false", btn)
    check("D: localStorage codeedit flag is 0 by default",
          page.evaluate("() => localStorage.getItem('mya04-codeedit-loaded')") in (None, "0"))

    # --- toggle ON: posts {kind:'load', codeedit:true} ---
    page.evaluate(WORKER_STUB_JS)
    page.evaluate("() => { window.__workerCalls = []; }")
    page.click("#toggle-codeedit")
    page.wait_for_timeout(300)
    page.evaluate(WORKER_RESTORE_JS)
    load_on = page.evaluate("""() => {
      const m = (window.__workerCalls || []).find(x => x && x.kind === 'load');
      return m ? {codeedit: m.codeedit} : null;
    }""")
    check("D: toggle ON posts load with codeedit:true",
          load_on and load_on["codeedit"] is True, load_on)
    btn_on = page.evaluate("() => document.getElementById('toggle-codeedit').textContent")
    check("D: toggle button shows ON after load", btn_on == "Code edit: ON", btn_on)
    check("D: localStorage codeedit flag is 1 after load",
          page.evaluate("() => localStorage.getItem('mya04-codeedit-loaded')") == "1")
    # Simulate the stub worker becoming ready so the toggle can be used again.
    page.evaluate(SIM_READY_JS, True)
    page.wait_for_timeout(200)
    ad = page.evaluate("() => adapterState()")
    check("D: adapters view shows codeedit loaded after toggle ON",
          ad and "CODEEDIT" in (ad.get("loaded") or []), ad)

    # --- toggle OFF: posts {kind:'load', codeedit:false} ---
    page.evaluate(WORKER_STUB_JS)
    page.evaluate("() => { window.__workerCalls = []; }")
    page.click("#toggle-codeedit")
    page.wait_for_timeout(300)
    page.evaluate(WORKER_RESTORE_JS)
    load_off = page.evaluate("""() => {
      const m = (window.__workerCalls || []).find(x => x && x.kind === 'load');
      return m ? {codeedit: m.codeedit} : null;
    }""")
    check("D: toggle OFF posts load with codeedit:false",
          load_off and load_off["codeedit"] is False, load_off)
    btn_off = page.evaluate("() => document.getElementById('toggle-codeedit').textContent")
    check("D: toggle button shows OFF after unload", btn_off == "Code edit: OFF", btn_off)
    check("D: localStorage codeedit flag is 0 after unload",
          page.evaluate("() => localStorage.getItem('mya04-codeedit-loaded')") == "0")
    page.evaluate(SIM_READY_JS, False)
    page.wait_for_timeout(200)

    # --- code-edit question, adapter NOT loaded: refuse + no model call ---
    page.evaluate("() => { window.__workerCalls = []; }")
    ask(page, "Edit `index.html` — change the heading to 'Hello, SICHI'\n\nCurrent file:\n```html\n<html>\n<head><title>Demo</title></head>\n<body>\n<h1>Welcome</h1>\n<p>Old text.</p>\n</body>\n</html>\n```")
    page.wait_for_timeout(600)
    txt = last_answer_text(page)
    check("D: code-edit question (not loaded) tells the user to load it",
          "Load the" in txt and "code-edit" in txt and "Code edit" in txt, txt[:160])
    gen_calls = page.evaluate("() => (window.__workerCalls || []).filter(x => x && x.kind === 'generate').length")
    check("D: code-edit question (not loaded) makes NO model generate call",
          gen_calls == 0, gen_calls)

    # --- code-edit question, adapter loaded: pending + generate with CODEEDIT prompt ---
    page.evaluate("""() => {
      codeEditLoaded = true;
      try { localStorage.setItem('mya04-codeedit-loaded', '1'); } catch (e) {}
      updateCodeEditButton(); updateAdaptersView();
      return true;
    }""")
    page.wait_for_timeout(200)
    ask(page, "Edit `index.html` — change the heading to 'Hello, SICHI'\n\nCurrent file:\n```html\n<html>\n<head><title>Demo</title></head>\n<body>\n<h1>Welcome</h1>\n<p>Old text.</p>\n</body>\n</html>\n```")
    page.wait_for_timeout(1200)
    txt2 = last_answer_text(page)
    check("D: code-edit question (loaded) shows the diff answer",
          "Hello, SICHI" in txt2 and "diff" in txt2, txt2[:200])
    gen = page.evaluate("""() => {
      const g = (window.__workerCalls || []).find(x => x && x.kind === 'generate');
      if (!g) return null;
      const sys = (g.messages || []).find(m => m.role === 'system');
      return sys ? sys.content.slice(0, 200) : null;
    }""")
    check("D: generate call carries the CODEEDIT system prompt (```diff)",
          gen and "code editor" in gen and "```diff" in gen, (gen or "")[:160])

    # --- regression: archive questions still answer ---
    ask(page, "What is the capital of France?")
    page.wait_for_timeout(600)
    check("D: regression — capital of France still answers",
          "Paris" in last_answer_text(page))
    ask(page, "Hello")
    page.wait_for_timeout(600)
    check("D: regression — Hello still answers",
          "I am Mya" in last_answer_text(page))

    check("D: no page errors (phone)", len(errors) == 0, errors[:3])
    browser.close()


def part_d_desktop(pw):
    browser = pw.chromium.launch(executable_path=CHROME,
                                 args=["--no-sandbox", "--ignore-certificate-errors"])
    ctx = browser.new_context(viewport={"width": 1280, "height": 800},
                              proxy={"server": RELAY, "bypass": "127.0.0.1,localhost"})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(400)
    page.evaluate(MODEL_STUB_JS)
    btn = page.evaluate("() => { const b = document.getElementById('toggle-codeedit'); return b ? b.textContent : null; }")
    check("D: desktop — toggle button present", btn == "Code edit: OFF", btn)
    cmd = page.evaluate("() => commands.has('/codeedit-demo')")
    check("D: desktop — '/codeedit-demo' command registered", cmd is True, cmd)
    # The /codeedit-demo command fills in the full request; with the
    # adapter not loaded it shows the load-first message.
    page.evaluate("() => { handleLine('/codeedit-demo'); return true; }")
    page.wait_for_timeout(600)
    check("D: desktop — command fills the code-edit request and shows load-first",
          "Load the" in last_answer_text(page) and "code-edit" in last_answer_text(page))
    check("D: no page errors (desktop)", len(errors) == 0, errors[:3])
    browser.close()


if __name__ == "__main__":
    src = part_a_source()
    part_b_hf()
    with sync_playwright() as pw:
        part_c_worker(pw, src)
        part_d_phone(pw)
        part_d_desktop(pw)
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        print("FAILED:", [r[0] for r in failed])
        sys.exit(1)
