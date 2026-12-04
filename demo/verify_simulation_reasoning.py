#!/usr/bin/env python3
"""Verify the SIMULATION labels + reasoning fix in the Mya04 demo (local Playwright).

The ~545 MB model cannot load in this sandbox (browser storage quota fills
at ~444 MB), so the live-model end-to-end is the parent's cloud-browser job.
This script verifies:
  (a) labels: eyebrow "PRODUCT SIMULATION", CPU "R5000" / VRAM "0 MB" with
      no "(demo)", SYSTEM note says "simulated hardware", Memory TIER 3 sub
      and Node "Announce simulated peer" and the tool-preview note use
      "simulation", and no "(demo)" remains in visible text;
  (b) reasoning: worker load uses reasoning_budget_tokens:128, display cap
      is 600 chars, the phrase-repeat guard cuts the exact looping thinking
      from Jero's 2026-11-29 screenshot (which the old line-repeat guard
      missed), and a non-looping short thought is NOT cut;
  (c) Tier 5b: UNGROUNDED_SYSTEM FACT/PERSONA carry the directness line,
      and a simulated model-done replaces the pending line with a coherent
      answer labelled ungrounded;
  (d) regressions: Hello / France -> Paris / "capitol of Canada" -> Ottawa /
      "What's a BBS?" grounded.
Usage: python3 ~/workspace/mya04/demo/verify_simulation_reasoning.py
Requires the demo served at http://127.0.0.1:8903/index.html.
"""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

# The exact looping thinking from Jero's 8:59 PM screenshot (2nd screen).
LOOP_THINK = (
    '2. **Analyze the User\'s Input:**\n'
    '  * "Hello" -> "Warm in what way?" -> "Hello" -> "Warm in what way?" -> "Hello" -> "Warm in what way?"\n'
    '  * Wait,'
)
# A short, non-looping thought that must NOT be cut.
CLEAN_THINK = (
    "The user asks how to teach a goldfish to juggle. Goldfish cannot juggle; "
    "they are aquatic and lack hands. Answer briefly and plainly."
)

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
        # ---------- PHONE 412x915 ----------
        ctx = browser.new_context(viewport={"width": 412, "height": 915},
                                  proxy={"server": "http://127.0.0.1:18080",
                                         "bypass": "127.0.0.1,localhost"})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL, wait_until="load", timeout=30000)
        page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page.wait_for_timeout(600)

        # --- Fix 2: eyebrow ---
        eyebrow = page.evaluate("() => document.querySelector('.eyebrow').innerText")
        check("eyebrow says PRODUCT SIMULATION", "PRODUCT SIMULATION" in eyebrow and "DEMO" not in eyebrow, eyebrow)
        nav_label = page.evaluate("() => document.querySelector('.tabs').getAttribute('aria-label')")
        check("nav aria-label says simulation", "simulation" in nav_label.lower(), nav_label)

        # --- Fix 1: SYSTEM labels ---
        cpu = page.evaluate("() => document.getElementById('tele-cpu-val').innerText")
        vram = page.evaluate("() => document.getElementById('tele-vram-val').innerText")
        check("CPU reads R5000, no (demo)", cpu.strip() == "R5000", cpu)
        check("VRAM reads 0 MB, no (demo)", vram.strip() == "0 MB", vram)
        sysnote = page.evaluate("() => document.querySelector('#tele-system .small.muted').innerText")
        check("SYSTEM note says simulated hardware, no demo",
              "simulated hardware" in sysnote and "demo" not in sysnote.lower(), sysnote[:160])
        # Memory tab TIER 3 sub + Node announce button (switch tabs to read them)
        page.evaluate("() => document.getElementById('tab-memory').click()")
        page.wait_for_timeout(300)
        t3 = page.evaluate("() => document.querySelector('#panel-memory .mod-sub, #panel-memory .slab-sub') ? document.querySelector('#panel-memory').innerText : ''")
        check("Memory tab: lexicon says browser simulation, no demo",
              "browser simulation" in t3 and "browser demo" not in t3, t3[t3.find("lexicon"):t3.find("lexicon")+90] if "lexicon" in t3 else t3[:120])
        page.evaluate("() => document.getElementById('tab-node').click()")
        page.wait_for_timeout(300)
        ann = page.evaluate("() => document.getElementById('views-node-announce').innerText")
        check("Node tab: Announce simulated peer", "simulated peer" in ann and "demo" not in ann.lower(), ann)
        page.evaluate("() => document.getElementById('tab-chat').click()")
        page.wait_for_timeout(300)

        # No "(demo)" anywhere in visible text.
        body = page.evaluate("() => document.body.innerText")
        check("no (demo) anywhere in visible text", "(demo)" not in body, "")
        check("no PRODUCT DEMO anywhere in visible text", "PRODUCT DEMO" not in body, "")

        # --- Fix 3: budget + cap in the served page ---
        budget = page.evaluate("""() => {
          const w = document.getElementById('model-worker').textContent;
          return {has128: w.includes('reasoning_budget_tokens:128'),
                  has256: w.includes('reasoning_budget_tokens:256')};
        }""")
        check("worker load uses reasoning_budget_tokens:128 (not 256)",
              budget["has128"] and not budget["has256"], budget)
        cap = page.evaluate("""() => {
          // appendModelThinking caps the displayed thinking; find its bound
          // by feeding a long thought and watching thinkStopped.
          return {srcHas600: document.documentElement.innerHTML.includes('textContent.length > 600')};
        }""")
        check("thinking display cap is 600 chars (source)", cap["srcHas600"], cap)

        # --- Fix 3: phrase-repeat guard cuts the screenshot loop ---
        guard = page.evaluate("""(loop) => {
          const lineMiss = thinkRepeatAt(loop);
          const phraseHit = thinkPhraseRepeatAt(loop);
          return {lineRepeatAt: lineMiss, phraseRepeatAt: phraseHit};
        }""", LOOP_THINK)
        check("old line-repeat guard MISSES the screenshot loop (proves the bug)",
              guard["lineRepeatAt"] == -1, guard)
        check("phrase-repeat guard CATCHES the screenshot loop",
              guard["phraseRepeatAt"] >= 0, guard)

        # Stream the loop through the real handler and check the trim.
        streamed = page.evaluate("""(loop) => {
          modelThinking = "";
          thinkStopped = false;
          latestQuestion = "Warm in what way?";
          modelThinkQ = "Warm in what way?";
          // ensure a think body exists for the current question
          currentThinkBody = document.getElementById('telemetry-think-body');
          // stream the loop in two chunks (as the worker would)
          const half = Math.floor(loop.length / 2);
          onModelMessage({kind: "thinking", text: loop.slice(0, half)});
          const midStopped = thinkStopped;
          onModelMessage({kind: "thinking", text: loop.slice(half)});
          const body = (document.getElementById('telemetry-think-body') || {}).innerText || "";
          return {
            midStopped, stopped: thinkStopped,
            trimmedNote: body.includes("reasoning trimmed"),
            loopGone: (body.match(/Warm in what way\\?/g) || []).length <= 1,
            bodyLen: body.length,
            thinkLen: modelThinking.length,
          };
        }""", LOOP_THINK)
        check("streamed loop: guard stops appending (thinkStopped)",
              streamed["stopped"], streamed)
        check("streamed loop: trimmed note shown, phrase appears at most once",
              streamed["trimmedNote"] and streamed["loopGone"], streamed)

        # Non-looping thought must NOT be cut.
        clean = page.evaluate("""(clean) => {
          modelThinking = "";
          thinkStopped = false;
          latestQuestion = "How do I teach my goldfish to juggle?";
          modelThinkQ = "How do I teach my goldfish to juggle?";
          currentThinkBody = document.getElementById('telemetry-think-body');
          onModelMessage({kind: "thinking", text: clean});
          const body = (document.getElementById('telemetry-think-body') || {}).innerText || "";
          return {
            stopped: thinkStopped,
            phraseHit: thinkPhraseRepeatAt(clean),
            bodyHasText: body.toLowerCase().includes("goldfish cannot juggle"),
          };
        }""", CLEAN_THINK)
        check("clean thought: NOT cut, no false positive",
              (not clean["stopped"]) and clean["phraseHit"] == -1 and clean["bodyHasText"], clean)

        # Display cap: a long non-repeating thought stops at ~600 chars.
        captest = page.evaluate("""() => {
          modelThinking = "";
          thinkStopped = false;
          latestQuestion = "cap test";
          modelThinkQ = "cap test";
          currentThinkBody = document.getElementById('telemetry-think-body');
          // long text with no 30-char repeat: numbered unique segments
          let long = "";
          for (let i = 0; i < 40; i++) long += "segment " + i + " unique words here; ";
          onModelMessage({kind: "thinking", text: long});
          const body = (document.getElementById('telemetry-think-body') || {}).innerText || "";
          return {stopped: thinkStopped, trimmed: body.includes("reasoning trimmed"),
                  bodyLen: body.length};
        }""")
        check("display cap: long thought trimmed at ~600 chars",
              captest["stopped"] and captest["trimmed"] and captest["bodyLen"] < 900, captest)

        # --- Fix 3: UNGROUNDED_SYSTEM directness ---
        prompt = page.evaluate("""() => ({
          fact: UNGROUNDED_SYSTEM.FACT,
          persona: UNGROUNDED_SYSTEM.PERSONA,
        })""")
        check("UNGROUNDED FACT: answer directly, don't restate/analyse",
              "Answer the question itself, directly" in prompt["fact"]
              and "do not repeat the question" in prompt["fact"], prompt["fact"][:200])
        check("UNGROUNDED PERSONA: answer directly, don't restate/analyse",
              "Answer the question itself, directly" in prompt["persona"]
              and "do not repeat the question" in prompt["persona"], prompt["persona"][:200])

        # --- Tier 5b sim: coherent answer replaces pending line ---
        def last_msg():
            return page.evaluate("""() => {
              const kids = document.querySelectorAll('#log > .msg');
              const m = kids[kids.length - 1];
              return m ? m.innerText : '';
            }""")
        def ask(q):
            page.fill("#ask-input", q)
            page.press("#ask-input", "Enter")
            page.wait_for_timeout(900)

        sim = page.evaluate("""() => {
          // The sandbox cannot load the real model, so render() would show
          // the idle-model refusal; simulate the model being available
          // (loading) so render() produces the Tier 5b pending line, as it
          // does on Jero's phone where the model is loaded.
          modelState = "loading";
          const res = render("Warm in what way?");
          modelCurrent = {q: "Warm in what way?", needsModel: true, tier5b: true, adapter: "persona"};
          latestQuestion = "Warm in what way?";
          modelThinkQ = "Warm in what way?";
          modelBusy = true;
          onModelMessage({kind: "done", text: "Warm as in ready and running — the model is loaded, the archive is in memory, and the brain is up."});
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const srcs = document.querySelectorAll('#log .src');
          const s = srcs[srcs.length - 1];
          return {
            needsModel: res.needsModel,
            answerCoherent: m && m.innerText.includes("ready and running") && !m.innerText.includes("Hello. I'm warm."),
            srcLine: s ? s.innerText : "",
            pendingGone: !document.querySelector('#log .model-pending'),
          };
        }""")
        check("Tier 5b sim: coherent answer replaces pending line",
              sim["needsModel"] and sim["answerCoherent"] and sim["pendingGone"], sim)
        check("Tier 5b sim: source labelled local-model-ungrounded",
              "local-model-ungrounded" in sim["srcLine"], sim["srcLine"][:160])

        # --- regressions ---
        ask("Hello")
        h = last_msg()
        check("Hello still answers", len(h) > 10 and "don't know" not in h.lower(), h[:160])
        ask("What is the capital of France?")
        f = last_msg()
        check("France -> Paris", "Paris" in f, f[:160])
        ask("What is the capitol of Canada?")
        c = last_msg()
        check("capitol of Canada -> Ottawa", "Ottawa" in c, c[:160])
        ask("What's a BBS?")
        b = last_msg()
        check("BBS still grounded", "Bulletin Board System" in b and "don't know" not in b.lower(), b[:200])

        # Fit still holds (screens square, no scroll).
        fit = page.evaluate("""() => ({
          scrollH: document.documentElement.scrollHeight,
          vh: window.innerHeight,
          screens: [...document.querySelectorAll('#chat-section, #telemetry-section')].map(s => {
            const r = s.getBoundingClientRect();
            return Math.round(r.width) + 'x' + Math.round(r.height);
          }),
        })""")
        check("fit: page fits viewport (scrollHeight == vh)", fit["scrollH"] == fit["vh"], fit)
        page.screenshot(path="/home/hatch/workspace/mya04/demo/verify-simulation-phone.png")
        check("no page errors (phone)", len(errors) == 0, errors[:3])
        ctx.close()

        # ---------- DESKTOP 1280x800 (spot check) ----------
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 800},
                                   proxy={"server": "http://127.0.0.1:18080",
                                          "bypass": "127.0.0.1,localhost"})
        page2 = ctx2.new_page()
        errors2 = []
        page2.on("pageerror", lambda e: errors2.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page2.wait_for_timeout(600)
        eb2 = page2.evaluate("() => document.querySelector('.eyebrow').innerText")
        check("desktop eyebrow: SIMULATION", "PRODUCT SIMULATION" in eb2 and "DEMO" not in eb2, eb2)
        cpu2 = page2.evaluate("() => document.getElementById('tele-cpu-val').innerText")
        vram2 = page2.evaluate("() => document.getElementById('tele-vram-val').innerText")
        check("desktop CPU/VRAM: R5000 / 0 MB, no (demo)",
              cpu2.strip() == "R5000" and vram2.strip() == "0 MB", (cpu2, vram2))
        page2.fill("#ask-input", "What's a BBS?")
        page2.press("#ask-input", "Enter")
        page2.wait_for_timeout(900)
        bbs2 = page2.evaluate("() => { const k = document.querySelectorAll('#log > .msg'); return k[k.length-1].innerText; }")
        check("desktop BBS: grounded answer", "Bulletin Board System" in bbs2 and "don't know" not in bbs2.lower(), bbs2[:200])
        check("no page errors (desktop)", len(errors2) == 0, errors2[:3])
        ctx2.close()
        browser.close()

    n_pass = sum(1 for v in results.values() if v)
    print(f"\n{n_pass}/{len(results)} checks passed")
    return 0 if n_pass == len(results) else 1

if __name__ == "__main__":
    sys.exit(main())
