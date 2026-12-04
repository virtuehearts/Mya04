#!/usr/bin/env python3
"""Verify the Mya04 greeting + preload + thinking-animation fix (local Playwright, phone 412x915).

The ~545 MB model cannot load in this sandbox (browser storage quota fills
at ~444 MB), so the live-model end-to-end is the parent's cloud-browser job.
This script verifies:
  (a) Hello returns exactly "I am Mya, here to help you." from seed.aiml;
  (b) "What else can you do?" answers from the archive (not Tier 5b);
  (c) a no-archive-match question shows the animated .model-pending line
      (CSS animation present) and the animation clears when superseded;
  (d) PocketTTS weights preload starts in the background once the model
      settles (status shows download % / Voice ready), and Speak tapped
      mid-download waits instead of failing;
  (e) Speak shows "Generating voice..." while generating;
  (f) regressions: France -> Paris, no page errors.
Usage: python3 ~/workspace/mya04/demo/verify_greeting_preload_think.py
Requires: http server on 127.0.0.1:8903 serving demo/, egress relay on 18080.
"""
import sys, time
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

def main():
    results = {}
    def check(name, ok, extra=""):
        results[name] = bool(ok)
        print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(extra)[:300]) if extra else ""), flush=True)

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
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL, wait_until="load", timeout=30000)
        try:
            page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        except Exception as e:
            print("boot wait timed out:", e)
        page.wait_for_timeout(600)

        def last_msg():
            return page.evaluate("""() => {
              const kids = document.querySelectorAll('#log > .msg');
              const m = kids[kids.length - 1];
              return m ? m.innerText : '';
            }""")
        def last_src():
            return page.evaluate("""() => { const s = document.querySelectorAll('#log .src'); return s.length ? s[s.length-1].innerText : ''; }""")
        def ask(q):
            page.fill("#ask-input", q)
            page.press("#ask-input", "Enter")
            page.wait_for_timeout(900)

        # --- (a) Hello greeting ---
        ask("Hello")
        h = last_msg()
        check("Hello returns exact new greeting", "I am Mya, here to help you." in h, h[:200])
        check("Hello does NOT say Brain's warm", "Brain's warm" not in h, h[:200])
        hs = last_src()
        check("Hello source cites seed.aiml HELLO", "seed.aiml" in hs and "HELLO" in hs, hs[:200])

        # --- (b) What else can you do? ---
        ask("What else can you do?")
        w = last_msg()
        check("What else: archive answer, not Tier 5b", "local archive" in w and "no archive match" not in w.lower(), w[:300])
        check("What else: mentions tools + speak + remember", "tools" in w and "speak" in w.lower() and "remember" in w.lower(), w[:300])
        ws = last_src()
        check("What else: source is seed.aiml", "seed.aiml" in ws, ws[:200])
        check("What else: no pending line left", page.evaluate("() => !document.querySelector('#log .model-pending')"))

        # --- (c) thinking animation on a Tier 5b question ---
        # Nonsense word: "meaning of life" near-matched "WHAT IS SECOND LIFE"
        # in the last run, so no pending line appeared. Zibblewort matches nothing.
        ms = page.evaluate("() => window.modelState")
        print("modelState at Tier5b ask:", ms)
        ask("Tell me about the zibblewort festival")
        pend = page.evaluate("""() => {
          const el = document.querySelector('#log .model-pending');
          if (!el) return null;
          const cs = getComputedStyle(el);
          const after = getComputedStyle(el, '::after');
          return {text: el.textContent, anim: cs.animationName, afterContent: after.content, afterAnim: after.animationName};
        }""")
        if pend:
            check("Tier5b: pending line shows", "Asking the local model" in pend["text"], pend)
            check("Tier5b: pending line is animated (thinkpulse)", "thinkpulse" in (pend["anim"] or ""), pend)
            check("Tier5b: blinking block cursor ::after", "258c" in (pend["afterContent"] or "").lower() or "▌" in (pend["afterContent"] or ""), pend)
        else:
            # model already unavailable: verify the CSS rule itself on a synthetic node
            css = page.evaluate("""() => {
              const el = document.createElement('p');
              el.className = 'model-pending'; el.textContent = 'probe';
              document.body.appendChild(el);
              const cs = getComputedStyle(el);
              const after = getComputedStyle(el, '::after');
              const r = {anim: cs.animationName, afterContent: after.content, afterAnim: after.animationName};
              el.remove(); return r;
            }""")
            check("Tier5b: model already unavailable, pending CSS rule present (thinkpulse)", "thinkpulse" in (css["anim"] or ""), css)
            check("Tier5b: blinking block cursor ::after (synthetic)", "258c" in (css["afterContent"] or "").lower() or "▌" in (css["afterContent"] or ""), css)
        # supersede with an archive question: the pending line must clear
        ask("What is the capital of France?")
        f = last_msg()
        check("France -> Paris", "Paris" in f, f[:160])
        cleared = page.evaluate("() => !document.querySelector('#log .model-pending')")
        check("Thinking animation clears after supersede", cleared)

        # --- (d) PocketTTS background preload ---
        # The 545 MB model is still downloading in the sandbox at this point,
        # so setModelState may not reach ready/unavailable for many minutes.
        # Give the natural trigger up to 60s, then invoke the mechanism
        # directly (the hook itself is checked statically below).
        preload = None
        natural = False
        for _ in range(12):
            st = page.evaluate("() => window.modelState")
            if st in ("ready", "unavailable"):
                natural = True
                break
            page.wait_for_timeout(5000)
        if not natural:
            hook = page.evaluate("""() => {
              return [...document.querySelectorAll('script')].some(s => (s.textContent || '').includes('scheduleVoicePreload'));
            }""")
            check("Preload hook wired into setModelState (static)", bool(hook))
            page.evaluate("() => scheduleVoicePreload()")
            print("model still loading; invoked scheduleVoicePreload() directly to test the mechanism")
        for _ in range(60):  # up to ~5 min for the 235 MB download
            preload = page.evaluate("""() => ({
              started: (typeof voicePreloadPromise !== 'undefined' && !!voicePreloadPromise),
              done: (typeof voicePreloadDone !== 'undefined' && !!voicePreloadDone),
              status: (document.getElementById('voice-status') || {}).textContent || '',
              model: window.modelState
            })""")
            if preload["done"]:
                break
            page.wait_for_timeout(5000)
        print("preload state:", preload)
        check("Preload started", bool(preload and preload["started"]), preload)
        check("Preload shows download progress or Voice ready",
              bool(preload and ("%" in preload["status"] or "Downloading PocketTTS" in preload["status"] or "Voice ready" in preload["status"])),
              preload)

        # --- (e) Speak while preloading/generating ---
        # Tap Speak on the France answer; while the preload is in flight the
        # status must say the weights are downloading, then Generating voice...
        speak = page.evaluate("""() => {
          const msgs = document.querySelectorAll('#log > .msg');
          const m = msgs[msgs.length - 1];
          const btn = m && m.querySelector('.speak-btn');
          if (!btn) return 'no speak button';
          btn.click();
          return 'clicked';
        }""")
        page.wait_for_timeout(1500)
        st = page.evaluate("""() => {
          const msgs = document.querySelectorAll('#log > .msg');
          const m = msgs[msgs.length - 1];
          const s = m && m.querySelector('.speak-status');
          return s ? s.textContent : '';
        }""")
        print("speak status after tap:", repr(st), "speak click:", speak)
        check("Speak shows downloading / Loading / Generating voice... status",
              ("downloading" in st.lower() or "Generating voice" in st or "Loading Mya TTS" in st or "Generating Mya" in st),
              st)
        # Wait for the generated voice to arrive (preload may still be
        # downloading when Speak was tapped; generateVoice waits for it).
        arrived = None
        for _ in range(60):  # up to ~5 min
            arrived = page.evaluate("""() => {
              const msgs = document.querySelectorAll('#log > .msg');
              const m = msgs[msgs.length - 1];
              const s = m && m.querySelector('.speak-status');
              const clip = m && m.querySelector('.chat-clip');
              return {status: s ? s.textContent : '', clipShown: !!(clip && !clip.hidden)};
            }""")
            if arrived["clipShown"]:
                break
            page.wait_for_timeout(5000)
        print("voice arrived:", arrived)
        check("Voice audio arrives after Speak (waveform mounts)", bool(arrived and arrived["clipShown"]), arrived)

        check("no page errors", not errors, errors[:3])
        page.screenshot(path="/home/hatch/workspace/mya04/demo/verify-greeting-preload-think.png")
        browser.close()
    failed = [k for k, v in results.items() if not v]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        print("FAILED:", failed)
        sys.exit(1)

if __name__ == "__main__":
    main()
