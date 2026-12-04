#!/usr/bin/env python3
"""Verify per-response Mya03 voice in Mya04 chat (Jero 2026-11-29).

Every chat answer gets a Speak button + a waveform slot. The voice is
the in-browser PocketTTS Mya-03 (the Voice tab's "auto" engine) — the
real Mya03 voice, and the only TTS path reachable from a phone browser.
The CETI bridge (127.0.0.1:8000) is NOT reachable from a phone, so
per-response voice never uses it.

The ~235 MB PocketTTS weights cannot download in this sandbox, so the
TTS worker is stubbed (startWorker overridden after load) to return a
small real WAV. That proves the wiring end to end (speak -> worker
called with the answer text + mode "auto" -> waveform mounts -> play
control works); whether the real 0.8B... (the real PocketTTS weights
generate good audio) is a live-phone matter.

Checks:
1. Fix present in source (answerTextOf, theme crt, 52px, voice-row).
2. France capital -> answer shows Speak button + voice row + hidden clip.
3. Click Speak -> stub worker called with the answer text + mode "auto";
   NO request to 127.0.0.1:8000 (bridge never used).
4. Waveform mounts: clip visible, canvas 52px tall, phosphor-green bars
   (G > B, not cyan), play/seek/save/time controls present.
5. Auto-play: Play button toggles to Pause (audio playing).
6. Bridge fallback: Voice tab engine set to "bridge" -> per-response
   Speak STILL calls the in-browser worker (mode "auto"), no :8000 fetch.
7. Regression: Hello / BBS / capitol / Tier 5b goldfish / context-build
   two-turn / pronoun follow-up "And its population?".
8. Fit holds at phone 412x915; no page errors; desktop pass.

Usage: python3 ~/workspace/mya04/demo/verify_per_response_voice.py
Requires the demo served at http://127.0.0.1:8903/index.html and the
egress relay on 127.0.0.1:18080.
"""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

MODEL_STUB_JS = """() => {
  if (modelWorker && typeof modelWorker.terminate === 'function') {
    try { modelWorker.terminate(); } catch (e) {}
  }
  modelWorker = null;
  window.__captured = [];
  window.__stub = { postMessage: (m) => { window.__captured.push(m); } };
  modelWorker = window.__stub;
  modelState = "ready";
  window.__captured = [];
  return true;
}"""

# Stub the PocketTTS worker: record calls, return a small real WAV.
TTS_STUB_JS = """() => {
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
        window.__voiceCalls.push({text: msg.text, mode: msg.mode});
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

LAST_MSG = ("(function(){const kids=document.querySelectorAll('#log > .msg');"
            "const m=kids[kids.length-1];return m ? m.innerText : '';})()")


def main():
    results = {}

    def check(name, ok, extra=""):
        results[name] = bool(ok)
        print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(extra)) if extra else ""))

    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=CHROME,
            args=["--no-sandbox", "--ignore-certificate-errors"],
        )
        ctx = browser.new_context(viewport={"width": 412, "height": 915},
                                  proxy={"server": "http://127.0.0.1:18080",
                                         "bypass": "127.0.0.1,localhost"})
        page = ctx.new_page()
        errors = []
        bridge_hits = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: bridge_hits.append(r.url) if ":8000" in r.url else None)
        page.goto(URL, wait_until="load", timeout=30000)
        page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page.wait_for_timeout(600)

        src = page.evaluate("""() => ({
          helper: document.documentElement.innerHTML.includes('function answerTextOf'),
          theme: document.documentElement.innerHTML.includes('theme: "crt"'),
          css52: document.documentElement.innerHTML.includes('.msg .clip canvas{height:52px}'),
          voiceRow: document.documentElement.innerHTML.includes('voice-row'),
          autoMode: document.documentElement.innerHTML.includes('generateVoice(text, "auto"'),
        })""")
        check("fix present: answerTextOf + crt theme + 52px clip + voice row + auto mode",
              all(src.values()), src)
        page.evaluate(MODEL_STUB_JS)
        page.evaluate(TTS_STUB_JS)

        # --- 2. France capital: answer shows Speak + voice row + hidden clip ---
        fr = page.evaluate("""() => {
          const res = render("What is the capital of France?");
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const row = m ? m.querySelector('.voice-row') : null;
          const btn = m ? m.querySelector('.speak-btn') : null;
          const clip = m ? m.querySelector('.chat-clip') : null;
          const status = m ? m.querySelector('.speak-status') : null;
          return {
            grounded: res.grounded, model: res.model,
            hasParis: m && m.innerText.includes('Paris'),
            hasRow: !!row, hasBtn: !!btn && btn.innerText.includes('Speak'),
            hasClip: !!clip, clipHidden: clip ? clip.hidden : null,
            clipEmpty: clip ? clip.children.length === 0 : null,
            hasStatus: !!status,
          };
        }""")
        check("France capital: exact answer + Speak button + voice row + hidden empty clip",
              fr["grounded"] and fr["model"] == "archive-exact" and fr["hasParis"]
              and fr["hasRow"] and fr["hasBtn"] and fr["hasClip"] and fr["clipHidden"]
              and fr["clipEmpty"] and fr["hasStatus"], fr)
        # finish the context-build so the model is free
        page.evaluate("""() => { onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France?"}); return !modelBusy; }""")

        # --- 3+4+5. Click Speak (REAL click: user activation, so auto-play is allowed) ---
        page.locator("#log > .msg").last.locator(".speak-btn").click()
        page.wait_for_timeout(900)
        voice = page.evaluate("""() => {
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const clip = m ? m.querySelector('.chat-clip') : null;
          const canvas = clip ? clip.querySelector('canvas') : null;
          const playBtn = clip ? [...clip.querySelectorAll('button')].find(b => b.innerText.includes('Play') || b.innerText.includes('Pause')) : null;
          const seek = clip ? clip.querySelector('input[type=range]') : null;
          const save = clip ? clip.querySelector('a') : null;
          const time = clip ? clip.querySelector('time') : null;
          const heading = clip ? clip.querySelector('.clip-name') : null;
          let green = null;
          if (canvas) {
            const c = canvas.getContext('2d');
            const w = canvas.width, h = canvas.height;
            const d = c.getImageData(Math.floor(w / 2), Math.floor(h / 2), Math.max(1, Math.floor(w / 4)), Math.max(1, Math.floor(h / 2))).data;
            let g = 0, b = 0, n = 0;
            for (let i = 0; i < d.length; i += 4) {
              if (d[i + 3] > 0 && (d[i] + d[i + 1] + d[i + 2]) > 30) { g += d[i + 1]; b += d[i + 2]; n++; }
            }
            green = n ? {pixels: n, avgG: Math.round(g / n), avgB: Math.round(b / n), greenBeatsBlue: (g / n) > (b / n)} : {pixels: 0};
          }
          const box = canvas ? canvas.getBoundingClientRect() : null;
          const cs = clip ? getComputedStyle(clip) : null;
          const logBox = document.getElementById('log').getBoundingClientRect();
          const clipBox = clip ? clip.getBoundingClientRect() : null;
          const clipInView = clipBox ? (clipBox.top >= logBox.top - 1 && clipBox.bottom <= logBox.bottom + 1) : false;
          return {
            calls: window.__voiceCalls,
            clipVisible: clip ? !clip.hidden : false,
            clipInView: clipInView,
            hasCanvas: !!canvas,
            canvasH: box ? Math.round(box.height) : null,
            canvasW: box ? Math.round(box.width) : null,
            heading: heading ? heading.innerText : null,
            hasPlay: !!playBtn, playText: playBtn ? playBtn.innerText : null,
            hasSeek: !!seek, seekDisabled: seek ? seek.disabled : null,
            hasSave: !!save, hasTime: !!time, timeText: time ? time.innerText : null,
            green: green,
            clipBg: cs ? cs.backgroundColor : null,
            waveAttr: clip ? clip.dataset.wave : null,
          };
        }""")
        check("Speak: TTS worker called with the answer text + mode 'auto'",
              len(voice["calls"]) == 1 and "Paris" in voice["calls"][0]["text"]
              and voice["calls"][0]["mode"] == "auto", voice["calls"])
        check("Speak: NO request to the CETI bridge (127.0.0.1:8000) — in-browser voice only",
              len(bridge_hits) == 0, bridge_hits[:3])
        check("Speak: waveform mounts (clip visible, canvas + heading + save + time)",
              voice["clipVisible"] and voice["hasCanvas"] and voice["heading"]
              and "Mya" in voice["heading"] and voice["hasSave"] and voice["hasTime"], voice)
        check("Speak: mounted waveform scrolls INTO VIEW (not below the fold)",
              voice["clipInView"], voice)
        check("Speak: canvas is 52px tall (30% less than the 74px Mya03 lab waveform)",
              voice["canvasH"] == 52, voice["canvasH"])
        check("Speak: waveform bars are phosphor GREEN (G > B), not Mya03 cyan",
              voice["green"] and voice["green"]["pixels"] > 0 and voice["green"]["greenBeatsBlue"], voice["green"])
        check("Speak: clip has the CRT dark-green background",
              voice["clipBg"] in ("rgb(4, 20, 10)", "rgba(4, 20, 10, 1)"), voice["clipBg"])
        check("Speak: seek enabled + audio duration read (3.0s stub)",
              voice["hasSeek"] and voice["seekDisabled"] is False and voice["timeText"] == "0:00 / 0:03", voice)
        check("Speak: auto-play after generation (Play toggles to Pause)",
              voice["playText"] == "Pause", voice["playText"])

        # --- 6. Bridge fallback: engine set to "bridge" -> still in-browser ---
        page.evaluate("""() => {
          window.__voiceCalls = [];
          const sel = document.getElementById('engine');
          sel.value = 'bridge';
          const res = render("What is the capital of Canada?");
          return true;
        }""")
        page.locator("#log > .msg").last.locator(".speak-btn").click()
        page.wait_for_timeout(900)
        fb = page.evaluate("""() => ({
          calls: window.__voiceCalls,
          engine: document.getElementById('engine').value,
        })""")
        check("bridge fallback: engine 'bridge' -> per-response Speak STILL uses in-browser worker (mode auto)",
              len(fb["calls"]) == 1 and fb["calls"][0]["mode"] == "auto"
              and "Ottawa" in fb["calls"][0]["text"], fb)
        check("bridge fallback: still NO request to 127.0.0.1:8000",
              len(bridge_hits) == 0, bridge_hits[:3])
        page.evaluate("""() => { onModelMessage({kind: "done", text: "Ottawa is the capital of Canada, a city in Ontario. Likely follow-ups: Where is Ottawa?"}); return true; }""")

        # --- 7. regression ---
        reg = page.evaluate("""() => {
          const lastMsg = () => { const kids = document.querySelectorAll('#log > .msg'); const m = kids[kids.length - 1]; return m ? m.innerText : ''; };
          const hello = render("Hello");
          const helloOk = lastMsg().includes("Hey. Brain's warm");
          const bbs = render("What's a BBS?");
          const bbsOk = bbs.grounded && bbs.model === "archive-exact";
          const cap = render("What is the capitol of Canada?");
          const capOk = cap.grounded && lastMsg().includes('The capital of Canada is Ottawa.');
          const gold = render("How do I teach my goldfish to juggle?");
          const goldOk = gold.needsModel && !!document.querySelector('#log .model-pending');
          return { helloOk: !!helloOk, bbsOk, capOk, goldOk };
        }""")
        check("regression: Hello / BBS grounded / capitol -> Ottawa / goldfish Tier 5b pending",
              reg["helloOk"] and reg["bbsOk"] and reg["capOk"] and reg["goldOk"], reg)
        page.evaluate("""() => { onModelMessage({kind: "done", text: "Goldfish cannot juggle — they lack hands and the water makes it tricky. You can teach them to swim through hoops instead."}); return true; }""")
        page.evaluate("""() => { onModelMessage({kind: "done", text: "Ottawa is the capital of Canada, a city in Ontario on the Ottawa River. Likely follow-ups: Where is Ottawa?"}); return true; }""")
        pron = page.evaluate("""() => {
          render("What is the capital of France?");
          onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France?"});
          const res = render("And its population?");
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return {
            effectiveQ: res.effectiveQ,
            answerHasPop: m && (m.innerText.includes('69,081,996') || m.innerText.includes('69081996')),
            latestQ: latestQuestion, thinkQ: modelThinkQ,
            hasSpeak: !!m.querySelector('.speak-btn'),
          };
        }""")
        check("regression: pronoun follow-up 'And its population?' resolves + answers + has Speak",
              pron["effectiveQ"] == "And  France  population?" and pron["answerHasPop"]
              and pron["latestQ"] == pron["thinkQ"] == "And  France  population?" and pron["hasSpeak"], pron)
        page.evaluate("""() => { onModelMessage({kind: "done", text: "France has a population of about 69 million. Paris is its capital. Likely follow-ups: What is the largest city in France?"}); return true; }""")
        cb = page.evaluate("""() => {
          const res = render("What is the capitol of Canada?");
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const row = m ? m.querySelector('.voice-row') : null;
          return {
            grounded: res.grounded, model: res.model,
            answerHasOttawa: m && m.innerText.includes('The capital of Canada is Ottawa.'),
            isBuild: !!(modelCurrent && modelCurrent.contextBuild),
            hasSpeak: !!row,
          };
        }""")
        check("regression: context-build flow intact (capitol -> context-build, Speak present)",
              cb["grounded"] and cb["model"] == "archive-exact" and cb["answerHasOttawa"] and cb["isBuild"] and cb["hasSpeak"], cb)
        page.evaluate("""() => { onModelMessage({kind: "done", text: "Ottawa is the capital of Canada. Likely follow-ups: Where is Ottawa?"}); return true; }""")
        cb2 = page.evaluate("""() => {
          window.__captured = [];
          const res = render("Where is Ottawa?");
          const cap = window.__captured[window.__captured.length - 1] || null;
          return {
            needsModel: res.needsModel,
            fed: cap ? (cap.messages[0].content.includes('Session context (built by the model from the previous archive answer')
                       && cap.messages[0].content.includes('Ottawa is the capital of Canada')) : false,
          };
        }""")
        check("regression: 'Where is Ottawa?' follow-up is FED the built context",
              cb2["needsModel"] and cb2["fed"], "")
        page.evaluate("""() => { onModelMessage({kind: "done", text: "Ottawa is in Ontario, on the Ottawa River — it is Canada's capital and the seat of Parliament."}); return true; }""")
        fit = page.evaluate("""() => ({
          scrollH: document.documentElement.scrollHeight,
          innerH: window.innerHeight,
          scrollW: document.documentElement.scrollWidth,
          innerW: window.innerWidth,
        })""")
        check("fit holds at phone 412x915 (scrollHeight == viewport, no h-overflow)",
              fit["scrollH"] == fit["innerH"] and fit["scrollW"] <= fit["innerW"], fit)
        check("no page errors", len(errors) == 0, errors[:3])
        check("no bridge requests in the whole run", len(bridge_hits) == 0, bridge_hits[:3])

        # --- desktop pass: core voice flow + fit ---
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 800},
                                   proxy={"server": "http://127.0.0.1:18080",
                                          "bypass": "127.0.0.1,localhost"})
        page2 = ctx2.new_page()
        errors2 = []
        page2.on("pageerror", lambda e: errors2.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page2.wait_for_timeout(600)
        page2.evaluate(MODEL_STUB_JS)
        page2.evaluate(TTS_STUB_JS)
        desk = page2.evaluate("""() => {
          const res = render("What is the capital of France?");
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return { grounded: res.grounded, hasBtn: !!m.querySelector('.speak-btn') };
        }""")
        page2.locator("#log > .msg").last.locator(".speak-btn").click()
        page2.wait_for_timeout(900)
        desk2 = page2.evaluate("""() => {
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const clip = m ? m.querySelector('.chat-clip') : null;
          const canvas = clip ? clip.querySelector('canvas') : null;
          const box = canvas ? canvas.getBoundingClientRect() : null;
          return {
            calls: window.__voiceCalls,
            clipVisible: clip ? !clip.hidden : false,
            canvasH: box ? Math.round(box.height) : null,
            playText: clip ? ([...clip.querySelectorAll('button')].find(b => b.innerText.includes('Play') || b.innerText.includes('Pause')) || {}).innerText : null,
          };
        }""")
        check("desktop: Speak -> in-browser worker (auto) -> waveform mounts at 52px, auto-plays",
              desk["grounded"] and desk["hasBtn"] and len(desk2["calls"]) == 1
              and desk2["calls"][0]["mode"] == "auto" and desk2["clipVisible"]
              and desk2["canvasH"] == 52 and desk2["playText"] == "Pause", desk2)
        dfit = page2.evaluate("""() => ({
          scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth,
        })""")
        check("desktop: no horizontal overflow", dfit["scrollW"] <= dfit["innerW"], dfit)
        check("desktop: no page errors", len(errors2) == 0, errors2[:3])

        browser.close()

    failed = [k for k, v in results.items() if not v]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed")
    if failed:
        print("FAILED:", failed)
        sys.exit(1)


if __name__ == "__main__":
    main()
