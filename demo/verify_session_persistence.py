#!/usr/bin/env python3
"""Verify Mya04 local session persistence (Jero 2026-11-29 23:57).

Flow (phone 412x915, then a desktop smoke pass):
  1. Ask an archive question (France capital) -> exact answer; simulate
     the context-build model call completing -> session context stored.
  2. Ask a Tier 5b question (goldfish juggling) -> pending line, then
     simulate the model answer -> replaced, source Tier 5b.
  3. Speak the France answer (stubbed PocketTTS worker) -> waveform
     mounts; audio bytes land in IndexedDB.
  4. Switch to the Voice tab (active tab persisted).
  5. Reload the page and confirm: both turns restored (questions,
     answers, sources, reasoning toggles), the session context restored,
     the voice clip restored (canvas + Play), the Voice tab still active.
  6. Ask a follow-up after refresh ("Where is Ottawa?") and confirm the
     model call's prompt carries the RESTORED session context.
  7. Regression: Hello, capitol, BBS, pronoun follow-up.
  8. /clear wipes the log AND the stored session; a refresh after /clear
     stays empty.

Requires the demo served at http://127.0.0.1:8903/index.html and the
egress relay on 127.0.0.1:18080. Model + PocketTTS workers are stubbed
(the sandbox cannot download the ~545 MB model or ~235 MB TTS weights);
real-model / real-voice end-to-end still needs a live phone pass.
"""
import sys
sys.path.insert(0, "/home/hatch/workspace/mya04/demo")
from verify_waveform_half import MODEL_STUB_JS, TTS_STUB_JS  # noqa: E402

from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROMIUM = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)) if detail else ""))


def run_phone(pw):
    browser = pw.chromium.launch(executable_path=CHROMIUM,
                                 args=["--no-sandbox", "--ignore-certificate-errors"])
    ctx = browser.new_context(viewport={"width": 412, "height": 915},
                              proxy={"server": "http://127.0.0.1:18080",
                                     "bypass": "127.0.0.1,localhost"})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(600)

    page.evaluate(MODEL_STUB_JS)
    page.evaluate(TTS_STUB_JS)

    # --- 0. clean slate: no session stored yet ---
    s0 = page.evaluate("() => localStorage.getItem('mya04-session-v1')")
    check("phone: no session stored on first load", s0 is None, s0)

    # --- 1. France capital (exact archive) + context-build ---
    fr = page.evaluate("""() => {
      const res = render("What is the capital of France?");
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {grounded: res.grounded, model: res.model,
              hasParis: m && m.innerText.includes('Paris'),
              hasSpeak: !!(m && m.querySelector('.speak-btn'))};
    }""")
    check("phone: France capital exact + Speak button", fr["grounded"] and fr["model"] == "archive-exact" and fr["hasParis"] and fr["hasSpeak"], fr)
    page.evaluate("""() => { onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France? Where is Ottawa?"}); return !modelBusy; }""")
    page.wait_for_timeout(200)
    ctx1 = page.evaluate("() => ({ctx: (typeof sessionContext !== 'undefined') ? sessionContext.slice(0, 60) : 'UNDEF'})")
    check("phone: context-build note stored in sessionContext", "Western Europe" in ctx1["ctx"], ctx1)
    s1 = page.evaluate("() => { const s = JSON.parse(localStorage.getItem('mya04-session-v1') || 'null'); return s ? {n: s.messages.length, ctx: (s.sessionContext || '').slice(0, 40), tab: s.tab} : null; }")
    check("phone: localStorage holds 1 turn + context after France", s1 and s1["n"] == 1 and "Western Europe" in s1["ctx"], s1)

    # --- 2. Tier 5b: goldfish juggling ---
    gf = page.evaluate("""() => {
      const res = render("How do I teach my goldfish to juggle?");
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {model: res.model, pending: !!(m && m.querySelector('.model-pending'))};
    }""")
    check("phone: Tier 5b goldfish shows pending line", gf["pending"], gf)
    page.evaluate("""() => { onModelMessage({kind: "done", text: "Goldfish cannot juggle — they have no hands and no concept of it. A better trick is target training with a floating ring."}); return !modelBusy; }""")
    page.wait_for_timeout(300)
    gf2 = page.evaluate("""() => {
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {pending: !!(m && m.querySelector('.model-pending')),
              hasAnswer: m && m.innerText.includes('target training'),
              src: m && m.querySelector('.src') ? m.querySelector('.src').textContent : ''};
    }""")
    check("phone: Tier 5b answer replaces pending line, Tier 5b source", (not gf2["pending"]) and gf2["hasAnswer"] and "Tier 5b" in gf2["src"], gf2)
    s2 = page.evaluate("() => { const s = JSON.parse(localStorage.getItem('mya04-session-v1') || 'null'); return s ? {n: s.messages.length, lastSrc: s.messages[s.messages.length - 1].source} : null; }")
    check("phone: localStorage holds 2 turns, last source Tier 5b", s2 and s2["n"] == 2 and "Tier 5b" in s2["lastSrc"], s2)

    # --- 3. Speak the France answer -> waveform + IDB clip ---
    page.locator("#log > .msg").first.locator(".speak-btn").click()
    page.wait_for_timeout(1200)
    voice = page.evaluate("""() => {
      const m = document.querySelectorAll('#log > .msg')[0];
      const clip = m ? m.querySelector('.chat-clip') : null;
      const canvas = clip ? clip.querySelector('canvas') : null;
      const playBtn = clip ? [...clip.querySelectorAll('button')].find(b => b.innerText.includes('Play') || b.innerText.includes('Pause')) : null;
      const cs = canvas ? getComputedStyle(canvas) : null;
      return {visible: clip ? !clip.hidden : false, hasCanvas: !!canvas,
              height: cs ? cs.height : null, hasPlay: !!playBtn, calls: window.__voiceCalls};
    }""")
    check("phone: Speak mounts 26px waveform + Play (stubbed TTS)", voice["visible"] and voice["hasCanvas"] and voice["height"] == "26px" and voice["hasPlay"], voice)
    idb = page.evaluate("""() => new Promise((resolve) => {
      const req = indexedDB.open("mya04-voice", 1);
      req.onsuccess = () => {
        const r = req.result.transaction("clips", "readonly").objectStore("clips").getAll();
        r.onsuccess = () => resolve({n: r.result.length, keys: r.result.map(x => x.key)});
        r.onerror = () => resolve({error: "getAll failed"});
      };
      req.onerror = () => resolve({error: "open failed"});
    })""")
    check("phone: IndexedDB holds 1 voice clip", idb.get("n") == 1, idb)

    # --- 4. switch to Voice tab (active tab persisted) ---
    page.locator("#tab-voice").click()
    page.wait_for_timeout(300)
    s3 = page.evaluate("() => { const s = JSON.parse(localStorage.getItem('mya04-session-v1') || 'null'); return s ? s.tab : null; }")
    check("phone: active tab persisted as voice", s3 == "voice", s3)

    # --- 5. RELOAD: restore ---
    page.reload(wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(1500)  # IDB clip mount is async
    restored = page.evaluate("""() => {
      const msgs = [...document.querySelectorAll('#log > .msg')];
      return {
        n: msgs.length,
        hasParis: msgs[0] && msgs[0].innerText.includes('Paris'),
        hasGoldfish: msgs[1] && msgs[1].innerText.includes('target training'),
        hasSrc: msgs.every(m => !!m.querySelector('.src')),
        hasSpeak: msgs.every(m => !!m.querySelector('.speak-btn')),
        hasToggle: msgs.every(m => !!m.querySelector('.reasoning-toggle')),
        ctx: (typeof sessionContext !== 'undefined') ? sessionContext.slice(0, 60) : 'UNDEF',
        history: (typeof chatHistory !== 'undefined') ? chatHistory.length : -1,
        tab: (document.querySelector('[role="tab"][aria-selected="true"]') || {}).id,
      };
    }""")
    check("phone after refresh: 2 turns restored (Paris + goldfish)", restored["n"] == 2 and restored["hasParis"] and restored["hasGoldfish"], restored)
    check("phone after refresh: sources + Speak + reasoning toggles restored", restored["hasSrc"] and restored["hasSpeak"] and restored["hasToggle"], restored)
    check("phone after refresh: session context restored", "Western Europe" in restored["ctx"], restored["ctx"])
    check("phone after refresh: model-prompt history rebuilt (2 turns)", restored["history"] == 2, restored["history"])
    check("phone after refresh: Voice tab still active", restored["tab"] == "tab-voice", restored["tab"])
    clip_restored = page.evaluate("""() => {
      const m = document.querySelectorAll('#log > .msg')[0];
      const clip = m ? m.querySelector('.chat-clip') : null;
      const canvas = clip ? clip.querySelector('canvas') : null;
      const playBtn = clip ? [...clip.querySelectorAll('button')].find(b => b.innerText.includes('Play') || b.innerText.includes('Pause')) : null;
      const cs = canvas ? getComputedStyle(canvas) : null;
      return {visible: clip ? !clip.hidden : false, hasCanvas: !!canvas,
              height: cs ? cs.height : null, hasPlay: !!playBtn};
    }""")
    check("phone after refresh: voice clip restored (canvas 26px + Play)", clip_restored["visible"] and clip_restored["hasCanvas"] and clip_restored["height"] == "26px" and clip_restored["hasPlay"], clip_restored)

    # reasoning toggle works on a restored turn
    tog = page.evaluate("""() => {
      const m = document.querySelectorAll('#log > .msg')[0];
      const btn = m.querySelector('.reasoning-toggle');
      const body = m.querySelector('.reasoning-body');
      if (!btn || !body) return {ok: false};
      btn.click();
      return {ok: !body.hidden, label: btn.textContent, hasSteps: body.innerText.length > 0};
    }""")
    check("phone after refresh: reasoning toggle expands on restored turn", tog["ok"] and "hide reasoning" in tog["label"], tog)

    # --- 6. follow-up after refresh uses the RESTORED context ---
    page.evaluate(MODEL_STUB_JS)
    page.evaluate(TTS_STUB_JS)
    page.locator("#tab-chat").click()
    page.wait_for_timeout(300)
    fu = page.evaluate("""() => {
      const res = render("Where is Ottawa?");
      const caps = window.__captured || [];
      const last = caps[caps.length - 1];
      const txt = JSON.stringify(last || {});
      return {needsModel: res.needsModel, model: res.model,
              capturedHasCtx: txt.includes('Session context') && txt.includes('Western Europe'),
              capN: caps.length};
    }""")
    check("phone after refresh: follow-up model call carries restored context", fu["needsModel"] and fu["capturedHasCtx"], fu)
    page.evaluate("""() => { onModelMessage({kind: "done", text: "Ottawa is in Ontario, Canada, on the Ottawa River."}); return !modelBusy; }""")
    page.wait_for_timeout(300)
    fu2 = page.evaluate("""() => {
      const kids = document.querySelectorAll('#log > .msg');
      const m = kids[kids.length - 1];
      return {hasAnswer: m && m.innerText.includes('Ottawa River')};
    }""")
    check("phone after refresh: follow-up answered (3 turns now)", fu2["hasAnswer"], fu2)

    # --- 7. regression: Hello / capitol / BBS / pronoun follow-up ---
    hello = page.evaluate("""() => { const r = render("Hello"); const m = document.querySelectorAll('#log > .msg'); return {ok: m[m.length - 1].innerText.length > 5, model: r.model}; }""")
    check("regression: Hello answers", hello["ok"], hello)
    cap = page.evaluate("""() => { const r = render("What is the capitol of Canada?"); const m = document.querySelectorAll('#log > .msg'); return {ok: m[m.length - 1].innerText.includes('Ottawa'), model: r.model}; }""")
    check("regression: capitol -> Ottawa", cap["ok"], cap)
    bbs = page.evaluate("""() => { const r = render("What is a BBS?"); const m = document.querySelectorAll('#log > .msg'); return {ok: m[m.length - 1].innerText.includes('Bulletin Board'), grounded: r.grounded}; }""")
    check("regression: BBS grounded answer", bbs["ok"] and bbs["grounded"], bbs)
    page.evaluate("""() => { render("What is the capital of France?"); return true; }""")
    page.evaluate("""() => { onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France?"}); return true; }""")
    pron = page.evaluate("""() => {
      const r = render("And its population?");
      const m = document.querySelectorAll('#log > .msg');
      const last = m[m.length - 1];
      return {ok: last.innerText.includes('69,081,996'), model: r.model, eq: r.effectiveQ};
    }""")
    check("regression: pronoun follow-up resolves to France population", pron["ok"], pron)

    # --- 8. /clear wipes log AND stored session; refresh stays empty ---
    page.evaluate("() => handleLine('/clear')")
    page.wait_for_timeout(300)
    cleared = page.evaluate("""() => ({
      logEmpty: document.querySelectorAll('#log > .msg').length === 0,
      stored: localStorage.getItem('mya04-session-v1'),
    })""")
    check("phone: /clear empties log and stored session", cleared["logEmpty"] and cleared["stored"] is None, cleared)
    page.reload(wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(600)
    after_clear = page.evaluate("() => document.querySelectorAll('#log > .msg').length")
    check("phone: refresh after /clear stays empty", after_clear == 0, after_clear)

    check("phone: no page errors", len(errors) == 0, errors[:3])
    browser.close()


def run_desktop(pw):
    browser = pw.chromium.launch(executable_path=CHROMIUM,
                                 args=["--no-sandbox", "--ignore-certificate-errors"])
    ctx = browser.new_context(viewport={"width": 1280, "height": 800},
                              proxy={"server": "http://127.0.0.1:18080",
                                     "bypass": "127.0.0.1,localhost"})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL, wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(600)
    page.evaluate(MODEL_STUB_JS)
    page.evaluate(TTS_STUB_JS)
    page.evaluate("""() => { render("What is the capital of France?"); return true; }""")
    page.evaluate("""() => { onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital."}); return true; }""")
    page.wait_for_timeout(200)
    page.reload(wait_until="load", timeout=30000)
    page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
    page.wait_for_timeout(800)
    d = page.evaluate("""() => {
      const msgs = [...document.querySelectorAll('#log > .msg')];
      return {n: msgs.length, hasParis: msgs[0] && msgs[0].innerText.includes('Paris'),
              hasSpeak: msgs[0] && !!msgs[0].querySelector('.speak-btn')};
    }""")
    check("desktop: refresh restores the France turn", d["n"] == 1 and d["hasParis"] and d["hasSpeak"], d)
    check("desktop: no page errors", len(errors) == 0, errors[:3])
    browser.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        run_phone(pw)
        run_desktop(pw)
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)
