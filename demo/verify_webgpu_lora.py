#!/usr/bin/env python3
"""Verify Mya04 WebGPU + LoRA (Jero 2026-11-30 10:07):
"Once the Loras are done, make sure Mya04 uses webgpu if available for
model and Loras."

Parts:
 A. Source: staged file wires loraUrls (Fact/Handler/Persona, retrained),
    n_gpu_layers 99999 on GPU / 0 on CPU, CPU retry on GPU-load failure,
    boot COMPUTE line + computePath WebGPU label.
 B. HF: the 3 adapter files the demo fetches exist at the exact URLs
    (200 + expected sizes).
 C. Worker logic (real browser Worker, stubbed Wllama): the exact Nn()
    from the staged file, under 3 navigator.gpu scenarios:
      no GPU        -> n_gpu_layers 0, 3 loraUrls, wt "WASM CPU"
      GPU adapter   -> n_gpu_layers 99999, 3 loraUrls, wt "WebGPU"
      GPU load fail -> retry on CPU (2 calls, 2nd n_gpu_layers 0), wt "WASM CPU"
 D. Demo integration (phone 412x915 + desktop, model/TTS stubbed as in
    prior verifiers — the ~545 MB model + ~127 MB LoRAs cannot download
    in this sandbox): boot COMPUTE line, computePath pre-ready and on
    ready(device), regression (Hello / France / capitol / BBS / Tier 5b /
    context-build / pronoun follow-up / Speak 26px / session persistence),
    fit, no page errors.

Real-model + real-LoRA end-to-end (and real WebGPU speed) still needs
Jero's Pixel 7 Pro pass — the sandbox Chromium has no GPU.
"""
import json
import subprocess
import sys

sys.path.insert(0, "/home/hatch/workspace/mya04/demo")
from verify_waveform_half import MODEL_STUB_JS  # noqa: E402 (TTS stub is local: preload-aware)

from playwright.sync_api import sync_playwright

STAGED = "/home/hatch/workspace/ceti-pages/mya04/index.html"
URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"
RELAY = "http://127.0.0.1:18080"

LORA_URLS = [
    "https://huggingface.co/virtuehearts/ceti-mya04-fact-lora/resolve/main/adapter_model.safetensors",
    "https://huggingface.co/virtuehearts/ceti-mya04-handler-lora/resolve/main/adapter_model.safetensors",
    "https://huggingface.co/virtuehearts/ceti-mya04-persona-lora/resolve/main/adapter_model.safetensors",
]
LORA_SIZES = [51146224, 51146224, 25587104]
MODEL_URL = ("https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF/resolve/"
             "6ab461498e2023f6e3c1baea90a8f0fe38ab64d0/Qwen3.5-0.8B-Q4_K_M.gguf")

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))


def part_a_source():
    src = open(STAGED, encoding="utf-8").read()
    for u in LORA_URLS:
        check("A: staged file contains LoRA URL " + u.split("/")[-3], u in src, u)
    check("A: loraUrls passed to loadModelFromUrl", "loadModelFromUrl({url:kn,loraUrls:loraUrls}" in src)
    check("A: GPU detection via navigator.gpu.requestAdapter()",
          "navigator.gpu" in src and "requestAdapter()" in src)
    check("A: n_gpu_layers 99999 on GPU / 0 on CPU",
          "n_gpu_layers:useGPU?99999:0" in src)
    check("A: exactly one literal n_gpu_layers:0 (the CPU fallback)",
          src.count("n_gpu_layers:0") == 1, src.count("n_gpu_layers:0"))
    check("A: GPU-load failure retries on WASM CPU",
          "WebGPU load failed" in src and "retrying on WASM CPU" in src)
    check("A: wt reports WebGPU / WASM CPU", 'wt=useGPU?"WebGPU":"WASM CPU"' in src)
    check("A: boot COMPUTE line says WebGPU when available",
          "model runs on WebGPU when available, else WebCPU (WASM)" in src)
    check("A: computePath pre-ready returns WebGPU when browser offers it",
          'if (typeof navigator !== "undefined" && navigator.gpu) return "WebGPU";' in src)
    check("A: no stale 'model runs on WebCPU (WASM)' claim",
          "model runs on WebCPU (WASM)" not in src)
    return src


def part_b_hf():
    # LoRA adapters: HF API tree lists the file size directly (the resolve
    # URL 302-redirects to a signed CDN URL, so a HEAD on it only shows the
    # redirect page, not the file size).
    import json as _json
    for repo, size in zip(
            ["ceti-mya04-fact-lora", "ceti-mya04-handler-lora", "ceti-mya04-persona-lora"],
            LORA_SIZES):
        try:
            r = subprocess.run(
                ["curl", "-s", "-x", RELAY, "--max-time", "60",
                 "https://huggingface.co/api/models/virtuehearts/%s/tree/main" % repo],
                capture_output=True, text=True, timeout=70)
            files = _json.loads(r.stdout)
            entry = [f for f in files if f.get("path") == "adapter_model.safetensors"]
            got = entry[0].get("size") if entry else -1
            check("B: HF API %s adapter_model.safetensors = %d B" % (repo, size),
                  got == size, "got=" + str(got))
        except Exception as e:
            check("B: HF API " + repo, False, repr(e))
    # Base model: the resolve URL must exist (302 to the CDN proves it).
    try:
        r = subprocess.run(
            ["curl", "-s", "-I", "-x", RELAY, "--max-time", "60", MODEL_URL],
            capture_output=True, text=True, timeout=70)
        head = r.stdout
        check("B: base model Qwen3.5-0.8B-Q4_K_M.gguf resolve -> 302 to CDN (exists)",
              "302" in head and "location:" in head.lower(), head.splitlines()[2] if len(head.splitlines()) > 2 else head[:120])
    except Exception as e:
        check("B: base model resolve", False, repr(e))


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
let __failFirst = __FAILFIRST__;
function K(kind, data) { self.postMessage({type: "K", kind, data}); }
class gt {
  constructor(a, b) {}
  setCompat(x) {}
  async loadModelFromUrl(modelArg, opts) {
    __captured.push({url: modelArg.url,
      loraUrls: modelArg.loraUrls ? modelArg.loraUrls.slice() : modelArg.loraUrls,
      n_gpu_layers: opts.n_gpu_layers, n_ctx: opts.n_ctx, n_threads: opts.n_threads});
    if (__failFirst && __captured.length === 1) throw new Error("simulated GPU load failure");
  }
}
__NAVDEF__
__NN__
(async () => {
  try { await Nn(); self.postMessage({type: "done", wt, captured: __captured}); }
  catch (e) { self.postMessage({type: "error", message: String((e && e.message) || e), wt, captured: __captured}); }
})();
"""

NAV_NO_GPU = "Object.defineProperty(self, 'navigator', {value: {}, configurable: true});"
NAV_GPU = ("Object.defineProperty(self, 'navigator', {value: {gpu: "
           "{requestAdapter: async () => ({fake: true})}}, configurable: true});")


def run_worker_scenario(page, nn, name, navdef, fail_first):
    code = (WORKER_TMPL.replace("__FAILFIRST__", "true" if fail_first else "false")
            .replace("__NAVDEF__", navdef)
            .replace("__NN__", nn))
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
    # --- scenario 1: no GPU ---
    r1 = run_worker_scenario(page, nn, "no-gpu", NAV_NO_GPU, False)
    c1 = (r1 or {}).get("captured") or []
    check("C: no GPU -> 1 load call, n_gpu_layers 0, 3 loraUrls, wt WASM CPU",
          r1 and r1.get("type") == "done" and len(c1) == 1
          and c1[0]["n_gpu_layers"] == 0 and c1[0]["loraUrls"] == LORA_URLS
          and r1.get("wt") == "WASM CPU" and c1[0]["url"] == MODEL_URL, r1)
    # --- scenario 2: GPU adapter present ---
    r2 = run_worker_scenario(page, nn, "gpu", NAV_GPU, False)
    c2 = (r2 or {}).get("captured") or []
    check("C: GPU adapter -> 1 load call, n_gpu_layers 99999, 3 loraUrls, wt WebGPU",
          r2 and r2.get("type") == "done" and len(c2) == 1
          and c2[0]["n_gpu_layers"] == 99999 and c2[0]["loraUrls"] == LORA_URLS
          and r2.get("wt") == "WebGPU" and c2[0]["url"] == MODEL_URL, r2)
    # --- scenario 3: GPU load fails -> CPU retry ---
    r3 = run_worker_scenario(page, nn, "gpu-fail", NAV_GPU, True)
    c3 = (r3 or {}).get("captured") or []
    check("C: GPU load fails -> retries on CPU (2 calls: 99999 then 0), wt WASM CPU",
          r3 and r3.get("type") == "done" and len(c3) == 2
          and c3[0]["n_gpu_layers"] == 99999 and c3[1]["n_gpu_layers"] == 0
          and c3[1]["loraUrls"] == LORA_URLS and r3.get("wt") == "WASM CPU", r3)
    browser.close()


# Preload-aware TTS stub: same small real WAV as verify_waveform_half, but
# it also answers the background voice preload ({kind:"preload"}) with
# {kind:"preloaded"} — otherwise generateVoice waits forever on the preload
# promise (the stock stub never sends "preloaded"). The preload call is
# recorded with kind "preload" so Speak checks filter for the generate call.
TTS_STUB_WEBGPU = """() => {
  window.__voiceCalls = [];
  window.__makeWav = () => {
    const sr = 22050, dur = 3.0, n = Math.floor(sr * dur);
    const buf = new ArrayBuffer(44 + n * 2);
    const v = new DataView(buf);
    const ws = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    ws(0, "RIFF"); v.setUint32(4, 36 + n * 2, true); ws(8, "WAVE"); ws(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, sr, true); v.setUint32(28, sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
    ws(36, "data"); v.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) v.setInt16(44 + i * 2, Math.floor(12000 * Math.sin(2 * Math.PI * 440 * i / sr)), true);
    return new Blob([buf], {type: "audio/wav"});
  };
  window.startWorker = () => {
    const stub = {
      onmessage: null, onerror: null, terminated: false,
      postMessage: (msg) => {
        window.__voiceCalls.push({text: msg.text, mode: msg.mode, kind: msg.kind});
        if (msg.kind === "preload") {
          setTimeout(() => { if (stub.onmessage && !stub.terminated) stub.onmessage({data: {kind: "preloaded"}}); }, 30);
          return;
        }
        setTimeout(() => { if (stub.onmessage) stub.onmessage({data: {kind: "status", text: "Generating on WebGPU (stub) · 3.0 s of audio"}}); }, 30);
        setTimeout(() => { if (stub.onmessage && !stub.terminated) stub.onmessage({data: {kind: "result", audio: window.__makeWav(), label: "WebGPU (stub)"}}); }, 120);
      },
      terminate: () => { stub.terminated = true; }
    };
    window.__voiceWorker = stub;
    return stub;
  };
  return true;
}"""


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

    gpu = page.evaluate("() => ({hasGpu: typeof navigator !== 'undefined' && !!navigator.gpu})")
    check("D: sandbox Chromium WebGPU availability recorded", True, gpu)
    print("    sandbox navigator.gpu present:", gpu["hasGpu"],
          "(expect false -> CPU fallback path in this sandbox)")

    boot = page.evaluate("""() => {
      const el = document.getElementById('boot-screen');
      return {text: el ? el.textContent : '', compute: (typeof computePath !== 'undefined') ? computePath() : 'UNDEF'};
    }""")
    expect_compute = "WebGPU" if gpu["hasGpu"] else "WebCPU (WASM)"
    check("D: boot COMPUTE line mentions WebGPU-when-available",
          "WebGPU when available" in boot["text"], boot["text"][:200])
    check("D: computePath() pre-ready = " + expect_compute,
          boot["compute"] == expect_compute, boot["compute"])

    page.evaluate(MODEL_STUB_JS)
    page.evaluate(TTS_STUB_WEBGPU)
    # simulate the worker reporting ready on the CPU path
    page.evaluate("""() => { onModelMessage({kind: "ready", device: "WASM CPU"}); return true; }""")
    cp = page.evaluate("() => ({cp: computePath(), state: modelState, dev: modelDevice})")
    check("D: on ready(device WASM CPU) computePath() = WASM CPU",
          cp["cp"] == "WASM CPU" and cp["state"] == "ready" and cp["dev"] == "WASM CPU", cp)

    # --- regression: Hello / France / capitol / BBS ---
    fr = page.evaluate("""() => {
      const res = render("What is the capital of France?");
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {grounded: res.grounded, model: res.model,
              hasParis: m && m.innerText.includes('Paris'),
              hasSpeak: !!(m && m.querySelector('.speak-btn'))};
    }""")
    check("D: France capital exact + Speak", fr["grounded"] and fr["model"] == "archive-exact" and fr["hasParis"] and fr["hasSpeak"], fr)
    page.evaluate("""() => { onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France? Where is Ottawa?"}); return !modelBusy; }""")
    hello = page.evaluate("""() => { const r = render("Hello"); const m = document.querySelectorAll('#log > .msg'); return {ok: m[m.length - 1].innerText.length > 5, model: r.model}; }""")
    check("D: Hello answers", hello["ok"], hello)
    cap = page.evaluate("""() => { const r = render("What is the capitol of Canada?"); const m = document.querySelectorAll('#log > .msg'); return {ok: m[m.length - 1].innerText.includes('Ottawa'), model: r.model}; }""")
    check("D: capitol -> Ottawa", cap["ok"], cap)
    bbs = page.evaluate("""() => { const r = render("What is a BBS?"); const m = document.querySelectorAll('#log > .msg'); return {ok: m[m.length - 1].innerText.includes('Bulletin Board'), grounded: r.grounded}; }""")
    check("D: BBS grounded answer", bbs["ok"] and bbs["grounded"], bbs)
    # --- Tier 5b ---
    gf = page.evaluate("""() => {
      const res = render("How do I teach my goldfish to juggle?");
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {model: res.model, pending: !!(m && m.querySelector('.model-pending'))};
    }""")
    check("D: Tier 5b goldfish shows pending line", gf["pending"], gf)
    page.evaluate("""() => { onModelMessage({kind: "done", text: "Goldfish cannot juggle — they have no hands and no concept of it. A better trick is target training with a floating ring."}); return !modelBusy; }""")
    page.wait_for_timeout(200)
    # --- context-build + pronoun follow-up ---
    page.evaluate("""() => { render("What is the capital of France?"); return true; }""")
    page.evaluate("""() => { onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France?"}); return true; }""")
    pron = page.evaluate("""() => {
      const r = render("And its population?");
      const m = document.querySelectorAll('#log > .msg');
      const last = m[m.length - 1];
      return {ok: last.innerText.includes('69,081,996'), model: r.model, eq: r.effectiveQ};
    }""")
    check("D: pronoun follow-up resolves to France population", pron["ok"], pron)
    # --- Speak waveform 26px ---
    page.locator("#log > .msg").first.locator(".speak-btn").click()
    page.wait_for_timeout(900)
    voice = page.evaluate("""() => {
      const m = document.querySelectorAll('#log > .msg')[0];
      const clip = m ? m.querySelector('.chat-clip') : null;
      const canvas = clip ? clip.querySelector('canvas') : null;
      const cs = canvas ? getComputedStyle(canvas) : null;
      return {visible: clip ? !clip.hidden : false, hasCanvas: !!canvas,
              height: cs ? cs.height : null, calls: window.__voiceCalls};
    }""")
    gen = [c for c in (voice["calls"] or []) if c.get("mode") == "auto" and c.get("text")]
    check("D: Speak mounts 26px waveform + generate call (auto, Paris)",
          voice["visible"] and voice["hasCanvas"] and voice["height"] == "26px"
          and len(gen) >= 1 and "Paris" in (gen[0]["text"] or ""), voice)
    # --- session persistence: reload restores ---
    page.reload(wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(1200)
    restored = page.evaluate("""() => {
      const msgs = [...document.querySelectorAll('#log > .msg')];
      return {n: msgs.length,
              hasParis: msgs.some(m => m.innerText.includes('Paris')),
              hasSpeak: msgs.every(m => !!m.querySelector('.speak-btn'))};
    }""")
    check("D: refresh restores session turns (Paris + Speak)", restored["n"] >= 2 and restored["hasParis"] and restored["hasSpeak"], restored)
    fit = page.evaluate("""() => ({scrollH: document.documentElement.scrollHeight,
      innerH: window.innerHeight, scrollW: document.documentElement.scrollWidth,
      innerW: window.innerWidth})""")
    check("D: fit holds at phone 412x915", fit["scrollH"] == fit["innerH"] and fit["scrollW"] <= fit["innerW"], fit)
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
    page.wait_for_timeout(600)
    page.evaluate(MODEL_STUB_JS)
    page.evaluate(TTS_STUB_WEBGPU)
    page.evaluate("""() => { onModelMessage({kind: "ready", device: "WASM CPU"}); return true; }""")
    desk = page.evaluate("""() => {
      const res = render("What is the capital of France?");
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {grounded: res.grounded, hasSpeak: !!m.querySelector('.speak-btn'),
              cp: computePath()};
    }""")
    check("D: desktop France exact + Speak + computePath WASM CPU",
          desk["grounded"] and desk["hasSpeak"] and desk["cp"] == "WASM CPU", desk)
    page.locator("#log > .msg").last.locator(".speak-btn").click()
    page.wait_for_timeout(900)
    dvoice = page.evaluate("""() => {
      const m = document.querySelectorAll('#log > .msg');
      const last = m[m.length - 1];
      const clip = last ? last.querySelector('.chat-clip') : null;
      const canvas = clip ? clip.querySelector('canvas') : null;
      const box = canvas ? canvas.getBoundingClientRect() : null;
      return {calls: window.__voiceCalls, clipVisible: clip ? !clip.hidden : false,
              canvasH: box ? Math.round(box.height) : null};
    }""")
    dgen = [c for c in (dvoice["calls"] or []) if c.get("mode") == "auto" and c.get("text")]
    check("D: desktop Speak -> waveform 26px + generate call (auto, Paris)",
          dvoice["clipVisible"] and dvoice["canvasH"] == 26
          and len(dgen) >= 1 and "Paris" in (dgen[0]["text"] or ""), dvoice)
    dfit = page.evaluate("""() => ({scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth})""")
    check("D: desktop no horizontal overflow", dfit["scrollW"] <= dfit["innerW"], dfit)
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
