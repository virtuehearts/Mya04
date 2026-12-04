#!/usr/bin/env python3
"""Verify the BBS + Tier 5b ungrounded + LED fix in the Mya04 demo (local Playwright).

The ~545 MB model cannot load in this sandbox (browser storage quota fills
at ~444 MB), so the live-model end-to-end is the parent's cloud-browser job.
This script verifies:
  (a) router-level: BBS + Jero Node get REAL grounded archive answers;
  (b) router-level: a no-archive-match question shows the "Asking the local
      model..." pending line while the model is loading/ready;
  (c) logic-level (direct function calls): the UNGROUNDED_SYSTEM prompt has
      no refusal instruction, runModel's prompt selection, replaceTier5bAnswer
      replaces a pending line with a real model answer + ungrounded label,
      stale thinking is dropped, the busy queue works, LEDs blink only while
      reasoning and go steady while generating, still/off at idle;
  (d) regressions: Hello / France -> Paris / "capitol of Canada" -> Ottawa.
Usage: python3 ~/workspace/mya04/demo/verify_bbs_tier5b.py
"""
import time, sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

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

        def last_msg():
            return page.evaluate("""() => {
              const kids = document.querySelectorAll('#log > .msg');
              const m = kids[kids.length - 1];
              return m ? m.innerText : '';
            }""")

        def ask(q):
            page.fill("#ask-input", q)
            page.press("#ask-input", "Enter")
            page.wait_for_timeout(900)  # thinking beat ~550ms + render

        # --- BBS: grounded archive answer ---
        ask("What's a BBS?")
        bbs = last_msg()
        check("BBS: real grounded answer (not I don't know)", "don't know" not in bbs.lower() and "Bulletin Board System" in bbs, bbs[:220])
        check("BBS: mentions Jero's C64 / 2400 baud", "Commodore 64" in bbs and "2400" in bbs, bbs[:220])
        check("BBS: mentions renegade BBS / Jero Node", "renegade" in bbs.lower(), bbs[:220])
        src = page.evaluate("() => { const s = document.querySelectorAll('#log .src'); return s[s.length-1].innerText; }")
        check("BBS: source line cites the archive file", "bulletin-board-system-history.aiml" in src, src[:200])

        # --- Jero Node ---
        ask("What is the Jero Node?")
        jn = last_msg()
        check("Jero Node: renegade BBS answer", "renegade" in jn.lower() and "Jero Node" in jn, jn[:220])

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

        # --- no-archive-match question (router level) ---
        # confirm the router genuinely has no match for it first
        nomatch = page.evaluate("""() => {
          const r = retrieve("How do I train a pet rock?");
          return {hit: r.hit, candidates: (r.candidates || []).length};
        }""")
        check("pet rock: router has no match", nomatch["hit"] is False, nomatch)
        state = page.evaluate("() => ({modelState, modelBusy})")
        ask("How do I train a pet rock?")
        pr = last_msg()
        if state["modelState"] in ("loading", "ready"):
            check("pet rock: pending line shown (model %s)" % state["modelState"],
                  "Asking the local model" in pr, pr[:160])
        else:
            check("pet rock: model unavailable, honest refusal (model %s)" % state["modelState"],
                  "don't know" in pr.lower(), pr[:160])
            print("  NOTE: model state %s — live-model Tier 5b pass needs the parent's cloud browser" % state["modelState"])

        # --- logic-level: prompt selection + UNGROUNDED_SYSTEM ---
        prompt = page.evaluate("""() => {
          const ret = retrieve("How do I train a pet rock?");
          const sys = ret.hit ? ADAPTER_SYSTEM.FACT : UNGROUNDED_SYSTEM.FACT;
          const gsys = ADAPTER_SYSTEM.FACT;
          return {
            hit: ret.hit,
            ungroundedHasOwnKnowledge: sys.includes("your own general knowledge"),
            ungroundedNoRefusal: !sys.includes("say exactly"),
            groundedStillRefuses: gsys.includes("say exactly"),
          };
        }""")
        check("Tier 5b prompt: ungrounded system used, no refusal instruction",
              prompt["hit"] is False and prompt["ungroundedHasOwnKnowledge"] and prompt["ungroundedNoRefusal"], prompt)
        check("grounded prompt still refuses only when context lacks the answer",
              prompt["groundedStillRefuses"], "")

        # --- logic-level: replaceTier5bAnswer (simulated model done) ---
        sim = page.evaluate("""() => {
          // Ask a no-match question through render() so a pending line is
          // actually in the log, then simulate the model finishing.
          const res = render("How do I train a pet rock?");
          const before = document.querySelectorAll('#log .msg').length;
          // modelCurrent / modelBusy are set by maybeModelAnswer only when a worker
          // exists; emulate the in-flight state directly:
          modelCurrent = {q: "How do I train a pet rock?", needsModel: true, tier5b: true, adapter: "fact"};
          latestQuestion = "How do I train a pet rock?";
          modelThinkQ = "How do I train a pet rock?";
          modelBusy = true;
          onModelMessage({kind: "done", text: "Start with short daily sessions and reward calm behaviour; pet rocks are low-maintenance, so keep expectations modest."});
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const srcs = document.querySelectorAll('#log .src');
          const s = srcs[srcs.length - 1];
          return {
            needsModel: res.needsModel,
            answerHasModelText: m && m.innerText.includes("pet rocks are low-maintenance"),
            srcLine: s ? s.innerText : "",
            pendingGone: !document.querySelector('#log .model-pending'),
            thinkBody: (document.getElementById('telemetry-think-body') || {}).innerText || "",
          };
        }""")
        check("Tier 5b sim: answer() flags needsModel", sim["needsModel"] is True, sim)
        check("Tier 5b sim: pending replaced by real model answer",
              sim["answerHasModelText"] and sim["pendingGone"], sim)
        check("Tier 5b sim: source line labelled local-model-ungrounded",
              "local-model-ungrounded" in sim["srcLine"] and "Tier 5b" in sim["srcLine"], sim["srcLine"][:160])

        # --- logic-level: refusal only when the model genuinely cannot answer ---
        sim2 = page.evaluate("""() => {
          const res = render("How do I train a pet rock?");
          modelCurrent = {q: "How do I train a pet rock?", needsModel: true, tier5b: true, adapter: "fact"};
          latestQuestion = "How do I train a pet rock?";
          modelThinkQ = "How do I train a pet rock?";
          modelBusy = true;
          onModelMessage({kind: "done", text: "I don't know from local knowledge."});
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          // (the refusal is rendered with a curly apostrophe, so match the
          // apostrophe-free tail)
          return {refusalStands: m && m.innerText.includes("know from local knowledge")};
        }""")
        check("Tier 5b sim: model refusal stands (only when the model itself refuses)",
              sim2["refusalStands"], sim2)

        # --- logic-level: stale thinking dropped ---
        stale = page.evaluate("""() => {
          const before = document.getElementById('telemetry-think-body').innerText;
          latestQuestion = "What is the capital of France?";
          modelThinkQ = "Hello";  // stale: a different, older question
          appendModelThinking("STALE-TOKEN-XYZ");
          const after = document.getElementById('telemetry-think-body').innerText;
          return {dropped: !after.includes("STALE-TOKEN-XYZ"), beforeLen: before.length};
        }""")
        check("stale thinking: older question's tokens dropped", stale["dropped"], stale)

        # --- logic-level: busy queue (latest wins) ---
        q = page.evaluate("""() => {
          modelBusy = true;
          const ok = maybeModelAnswer("How do I train a pet rock?", {hit: false});
          const queued = pendingModelQuery && pendingModelQuery.q === "How do I train a pet rock?";
          modelBusy = false;
          return {ok, queued};
        }""")
        check("busy queue: question queued while model busy (not dropped)", q["ok"] is True and q["queued"], q)

        # --- LED behaviour (direct) ---
        # The blink/steady classes live on the SECTIONS (#chat-section,
        # #telemetry-section, #layers-rack), not on the .think-led dot itself;
        # the dot's computed animation is what the eye sees.
        led = page.evaluate("""() => {
          const read = () => {
            const led = document.querySelector('.think-led');
            const sec = (id) => (document.getElementById(id) || {}).className || '';
            return {
              chatCls: sec('chat-section'), teleCls: sec('telemetry-section'),
              rackCls: sec('layers-rack'),
              anim: led ? getComputedStyle(led).animationName : 'missing',
            };
          };
          setRackThinking(false); setRackGenerating(false);
          const idle = read();
          setRackThinking(true);
          const thinking = read();
          setRackThinking(false); setRackGenerating(true);
          const generating = read();
          setRackGenerating(false);
          const after = read();
          return {idle, thinking, generating, after};
        }""")
        check("LEDs idle: sections still, LED animation none",
              "thinking" not in led["idle"]["chatCls"] and "generating" not in led["idle"]["chatCls"]
              and led["idle"]["anim"] == "none", led["idle"])
        check("LEDs thinking: sections thinking, LED blinks",
              "thinking" in led["thinking"]["chatCls"] and led["thinking"]["anim"] == "ledBlink", led["thinking"])
        check("LEDs generating: sections generating (not thinking), LED steady",
              "generating" in led["generating"]["chatCls"] and "thinking" not in led["generating"]["chatCls"]
              and led["generating"]["anim"] == "none", led["generating"])
        check("LEDs after: back to still",
              "thinking" not in led["after"]["chatCls"] and "generating" not in led["after"]["chatCls"]
              and led["after"]["anim"] == "none", led["after"])

        # --- telemetry shows the current question's thinking ---
        tele = page.evaluate("""() => {
          // render() set latestQuestion to the last asked question; the think
          // body must not still carry a stale 'Hello' trace.
          return {thinkBody: (document.getElementById('telemetry-think-body') || {}).innerText.slice(0, 300)};
        }""")
        print("  telemetry think body (current):", tele["thinkBody"][:200].replace("\n", " | "))

        page.screenshot(path="/home/hatch/workspace/mya04/demo/verify-bbs-phone.png")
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
