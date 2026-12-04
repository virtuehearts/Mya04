#!/usr/bin/env python3
"""Verify the Mya04 stale-call guard fix for pronoun follow-ups (Jero 2026-11-29).

The guard compared modelThinkQ / modelCurrent.q (the EFFECTIVE,
follow-up-resolved question, e.g. "And  France  population?") to
latestQuestion (the RAW input, e.g. "And its population?"). When they
differed, that call's thinking/trace updates were dropped as stale.

Fix: render() stores res.effectiveQ as latestQuestion. This verifier
proves, on simulated model output (the ~545 MB model cannot load in
this sandbox — modelState is set to "ready" and modelWorker is stubbed):

1. France capital (exact) -> context-build shows "building context…".
2. Pronoun follow-up "And its population?" (resolves to
   "And  France  population?") -> the follow-up's thinking/trace updates
   DISPLAY (not dropped): latestQuestion == modelThinkQ == the resolved
   form, "building context…" shows, and the simulated done shows
   "context built" + the note and updates the MODEL tier row.
3. Tier 5b pronoun follow-up ("And its favourite food?" -> no archive
   match) -> streamed thinking lands in the thinking box and the done
   answer replaces the pending line (both were dropped before the fix).
4. Negative control — the guard's real job is intact: a Tier 5b call
   for an older question, answered after a newer question rendered,
   has its thinking AND its done answer dropped (no stale text lands).
5. Context-build two-turn flow still works (capitol of Canada ->
   context built -> "Where is Ottawa?" fed the note).
6. Regression basics: Hello / BBS grounded / goldfish Tier 5b.

Usage: python3 ~/workspace/mya04/demo/verify_pronoun_guard.py
Requires the demo served at http://127.0.0.1:8903/index.html and the
egress relay on 127.0.0.1:18080.
"""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

FRANCE_NOTE = (
    "France has a population of about 69 million. Paris is its capital "
    "and largest city. Likely follow-ups: What is the largest city in "
    "France? What language is spoken in France? What currency does "
    "France use?"
)
CANADA_NOTE = (
    "Ottawa is the capital of Canada, a city in Ontario on the Ottawa River. "
    "It is the seat of the federal government and Parliament. "
    "Likely follow-ups: Where is Ottawa? What is the population of Ottawa? "
    "What province is Ottawa in?"
)
FOOD_ANSWER = "France is famous for baguettes, cheese, and wine — its cuisine is one of the most celebrated in the world."
FOLLOWUP_ANSWER = (
    "Ottawa is in Ontario, on the Ottawa River — it is Canada's capital "
    "and the seat of Parliament."
)

STUB_JS = """() => {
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
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL, wait_until="load", timeout=30000)
        page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page.wait_for_timeout(600)

        # --- source: the fix is in the template ---
        src = page.evaluate("""() => ({
          fix: document.documentElement.innerHTML.includes('latestQuestion = res.effectiveQ || q'),
          decl: document.documentElement.innerHTML.includes('RESOLVED question of the most recently rendered answer'),
        })""")
        check("fix present: render stores res.effectiveQ as latestQuestion", src["fix"] and src["decl"], src)
        page.evaluate(STUB_JS)

        def last_msg_js():
            return ("(function(){const kids=document.querySelectorAll('#log > .msg');"
                    "const m=kids[kids.length-1];return m ? m.innerText : '';})()")

        # --- 1. baseline: France capital (exact) -> context-build shows ---
        base = page.evaluate("""() => {
          const res = render("What is the capital of France?");
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          return {
            grounded: res.grounded, model: res.model,
            answerHasParis: """ + last_msg_js() + """.includes('Paris'),
            latestQ: latestQuestion, thinkQ: modelThinkQ,
            isBuild: !!(modelCurrent && modelCurrent.contextBuild),
            buildingShown: !!cb && cb.innerText.includes('building context'),
          };
        }""")
        check("baseline France capital: exact archive answer (Paris), context-build starts",
              base["grounded"] and base["model"] == "archive-exact" and base["answerHasParis"] and base["isBuild"], base)
        check("baseline: 'building context…' shows in the thinking box", base["buildingShown"], "")
        check("baseline: latestQuestion == modelThinkQ (no pronoun, same form)",
              base["latestQ"] == base["thinkQ"] == "What is the capital of France?", base)

        done1 = page.evaluate("""(note) => {
          onModelMessage({kind: "done", text: note});
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          return {
            stored: sessionContext, storedQ: sessionContextQ,
            builtShown: !!cb && cb.innerText.includes('context built'),
            busyCleared: !modelBusy,
          };
        }""", "France is in Western Europe. Paris is its capital and largest city. Likely follow-ups: What is the population of France? What language is spoken in France?")
        check("baseline context-build done: note stored, 'context built' shown",
              done1["storedQ"] == "What is the capital of France?" and done1["builtShown"] and done1["busyCleared"], done1)

        # --- 2. THE FIX: pronoun follow-up "And its population?" ---
        pron = page.evaluate("""() => {
          const res = render("And its population?");
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return {
            effectiveQ: res.effectiveQ,
            grounded: res.grounded, model: res.model,
            answerHasPop: m && (m.innerText.includes('69,081,996') || m.innerText.includes('69081996')),
            rawShown: m && m.innerText.includes('And its population?'),
            latestQ: latestQuestion, thinkQ: modelThinkQ,
            guardSeesCurrent: modelThinkQ === latestQuestion,
            isBuild: !!(modelCurrent && modelCurrent.contextBuild),
            buildQ: modelCurrent ? modelCurrent.q : null,
            buildingShown: !!cb && cb.innerText.includes('building context'),
          };
        }""")
        check("pronoun follow-up resolves to 'And France population?'",
              pron["effectiveQ"] == "And  France  population?", pron["effectiveQ"])
        check("pronoun follow-up answers correctly (France population 69,081,996)",
              pron["grounded"] and pron["model"] == "archive-exact" and pron["answerHasPop"] and pron["rawShown"], pron)
        check("guard now sees the follow-up as CURRENT (latestQuestion == modelThinkQ == resolved form)",
              pron["guardSeesCurrent"] and pron["latestQ"] == "And  France  population?" and pron["thinkQ"] == "And  France  population?", pron)
        check("pronoun follow-up's context-build runs (not dropped at start)",
              pron["isBuild"] and pron["buildQ"] == "And  France  population?", pron)
        check("pronoun follow-up's 'building context…' DISPLAYS (was dropped before the fix)",
              pron["buildingShown"], "")

        done2 = page.evaluate("""(note) => {
          onModelMessage({kind: "done", text: note});
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          const row = document.querySelector('#tele-rack .tele-row[data-tier="model"] [data-hit]');
          return {
            stored: sessionContext, storedQ: sessionContextQ,
            builtShown: !!cb && cb.innerText.includes('context built') && cb.innerText.includes('69 million'),
            rowSaysContext: row ? row.innerText.includes('session context built for the next question:') : false,
            busyCleared: !modelBusy,
          };
        }""", FRANCE_NOTE)
        check("pronoun follow-up's done DISPLAYS 'context built' + note (was dropped before the fix)",
              done2["builtShown"] and done2["storedQ"] == "And  France  population?" and done2["rowSaysContext"], done2)

        # --- 3. Tier 5b pronoun follow-up: thinking stream + done must display ---
        t5 = page.evaluate("""() => {
          const ret = retrieve("And  France  favourite food?");
          const res = render("And its favourite food?");
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return {
            retHit: !!ret.hit, effectiveQ: res.effectiveQ,
            needsModel: res.needsModel,
            pendingShown: !!m.querySelector('.model-pending'),
            latestQ: latestQuestion, thinkQ: modelThinkQ,
            guardSeesCurrent: modelThinkQ === latestQuestion,
            isTier5b: !!(modelCurrent && modelCurrent.tier5b),
          };
        }""")
        check("Tier 5b pronoun follow-up: no archive match, pending line, model call starts",
              not t5["retHit"] and t5["needsModel"] and t5["pendingShown"] and t5["isTier5b"]
              and t5["effectiveQ"] == "And  France  favourite food?", t5)
        check("Tier 5b pronoun follow-up: guard sees it as CURRENT",
              t5["guardSeesCurrent"] and t5["latestQ"] == "And  France  favourite food?", t5)

        think = page.evaluate("""() => {
          onModelMessage({kind: "thinking", text: "France is known for its cuisine"});
          const tb = document.getElementById('telemetry-think-body');
          const mt = tb ? tb.querySelector('.model-thinking') : null;
          return { shown: !!mt && mt.innerText.includes('France is known for its cuisine') };
        }""")
        check("Tier 5b pronoun follow-up: streamed thinking DISPLAYS (was dropped before the fix)",
              think["shown"], "")
        t5done = page.evaluate("""(ans) => {
          onModelMessage({kind: "done", text: ans});
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const row = document.querySelector('#tele-rack .tele-row[data-tier="model"] [data-hit]');
          const srcs = document.querySelectorAll('#log .src');
          const s = srcs[srcs.length - 1];
          return {
            replaced: m && m.innerText.includes('baguettes') && !m.innerText.includes('Asking the local model'),
            rowHasAnswer: row ? row.innerText.includes('baguettes') : false,
            srcLine: s ? s.innerText : '',
            pendingGone: !document.querySelector('#log .model-pending'),
          };
        }""", FOOD_ANSWER)
        check("Tier 5b pronoun follow-up: done answer REPLACES the pending line (was dropped before the fix)",
              t5done["replaced"] and t5done["pendingGone"], t5done)
        check("Tier 5b pronoun follow-up: MODEL tier row + source labelled ungrounded",
              t5done["rowHasAnswer"] and "local-model-ungrounded" in t5done["srcLine"], t5done["srcLine"][:120])

        # --- 4. NEGATIVE CONTROL: an older call's updates are still dropped ---
        neg = page.evaluate("""() => {
          // Q1: goldfish Tier 5b, model call in flight.
          const res1 = render("How do I teach my goldfish to juggle?");
          const q1 = { latestQ: latestQuestion, thinkQ: modelThinkQ, busy: modelBusy,
                       pending: !!document.querySelector('#log .model-pending') };
          // Q2 renders while the model is busy: its build is QUEUED, modelThinkQ stays Q1.
          const res2 = render("What is the capital of France?");
          const q2 = { latestQ: latestQuestion, thinkQ: modelThinkQ,
                       queued: !!pendingModelQuery, queuedQ: pendingModelQuery ? pendingModelQuery.q : null };
          // Q1's late thinking must NOT land in Q2's thinking box.
          onModelMessage({kind: "thinking", text: "STALE-THINK-MARKER"});
          const tb = document.getElementById('telemetry-think-body');
          const thinkLeaked = tb ? tb.innerText.includes('STALE-THINK-MARKER') : false;
          // Q1's late done must NOT replace anything or show its answer.
          onModelMessage({kind: "done", text: "STALE-ANSWER-MARKER"});
          const logText = document.getElementById('log').innerText;
          const answerLeaked = logText.includes('STALE-ANSWER-MARKER');
          const parisIntact = logText.includes('Paris');
          // The queued Q2 build must then start (flush on done).
          const flushed = { isBuild: !!(modelCurrent && modelCurrent.contextBuild),
                            buildQ: modelCurrent ? modelCurrent.q : null,
                            thinkQ: modelThinkQ };
          return { q1, q2, thinkLeaked, answerLeaked, parisIntact, flushed };
        }""")
        check("negative control: Q1 in flight, Q2 queued while model busy",
              neg["q1"]["busy"] and neg["q1"]["pending"] and neg["q2"]["queued"]
              and neg["q2"]["queuedQ"] == "What is the capital of France?"
              and neg["q2"]["thinkQ"] == "How do I teach my goldfish to juggle?", neg)
        check("negative control: stale thinking DROPPED (guard's real job intact)",
              not neg["thinkLeaked"], "")
        check("negative control: stale done answer DROPPED, Paris answer intact",
              not neg["answerLeaked"] and neg["parisIntact"], "")
        check("negative control: queued Q2 context-build then starts",
              neg["flushed"]["isBuild"] and neg["flushed"]["buildQ"] == "What is the capital of France?"
              and neg["flushed"]["thinkQ"] == "What is the capital of France?", neg["flushed"])
        # finish the queued build so the model is free for the next checks
        page.evaluate("""() => {
          onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France?"});
          return !modelBusy;
        }""")

        # --- 5. Context-build two-turn flow still works ---
        page.evaluate(STUB_JS)
        cb1 = page.evaluate("""() => {
          const res = render("What is the capitol of Canada?");
          const cap = window.__captured[window.__captured.length - 1] || null;
          return {
            grounded: res.grounded, model: res.model,
            answerHasOttawa: """ + last_msg_js() + """.includes('The capital of Canada is Ottawa.'),
            isBuild: !!(modelCurrent && modelCurrent.contextBuild),
            buildMsg: cap ? {thinking: cap.thinking, maxTokens: cap.maxTokens} : null,
          };
        }""")
        check("context-build flow: capitol of Canada -> archive answer, context-build (not re-answer)",
              cb1["grounded"] and cb1["model"] == "archive-exact" and cb1["answerHasOttawa"] and cb1["isBuild"]
              and cb1["buildMsg"] and cb1["buildMsg"]["thinking"] is False and cb1["buildMsg"]["maxTokens"] == 256, cb1)
        page.evaluate("""(note) => { onModelMessage({kind: "done", text: note}); return sessionContextQ; }""", CANADA_NOTE)
        cb2 = page.evaluate("""() => {
          window.__captured = [];
          const res = render("Where is Ottawa?");
          const cap = window.__captured[window.__captured.length - 1] || null;
          return {
            needsModel: res.needsModel,
            fed: cap ? (cap.messages[0].content.includes('Session context (built by the model from the previous archive answer')
                       && cap.messages[0].content.includes('Ottawa is the capital of Canada, a city in Ontario')) : false,
          };
        }""")
        check("context-build flow: 'Where is Ottawa?' follow-up is FED the built context",
              cb2["needsModel"] and cb2["fed"], "")
        page.evaluate("""(ans) => { onModelMessage({kind: "done", text: ans}); return true; }""", FOLLOWUP_ANSWER)

        # --- 6. regression basics ---
        reg = page.evaluate("""() => {
          const lastMsg = () => { const kids = document.querySelectorAll('#log > .msg'); const m = kids[kids.length - 1]; return m ? m.innerText : ''; };
          const hello = render("Hello");
          const helloOk = lastMsg().includes("Hey. Brain's warm");
          const bbs = render("What's a BBS?");
          const bbsOk = bbs.grounded && bbs.model === "archive-exact";
          const cap = render("What is the capitol of Canada?");
          const capOk = cap.grounded && lastMsg().includes('The capital of Canada is Ottawa.');
          return { helloOk: !!helloOk, bbsOk, capOk };
        }""")
        check("regression: Hello / BBS grounded / capitol -> Ottawa still work",
              reg["helloOk"] and reg["bbsOk"] and reg["capOk"], reg)
        fit = page.evaluate("""() => ({
          scrollH: document.documentElement.scrollHeight,
          innerH: window.innerHeight,
          scrollW: document.documentElement.scrollWidth,
          innerW: window.innerWidth,
        })""")
        check("fit holds at phone 412x915 (scrollHeight == viewport, no h-overflow)",
              fit["scrollH"] == fit["innerH"] and fit["scrollW"] <= fit["innerW"], fit)
        check("no page errors", len(errors) == 0, errors[:3])

        # --- desktop pass: core pronoun flow + fit ---
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 800},
                                   proxy={"server": "http://127.0.0.1:18080",
                                          "bypass": "127.0.0.1,localhost"})
        page2 = ctx2.new_page()
        errors2 = []
        page2.on("pageerror", lambda e: errors2.append(str(e)))
        page2.goto(URL, wait_until="load", timeout=30000)
        page2.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page2.wait_for_timeout(600)
        page2.evaluate(STUB_JS)
        desk = page2.evaluate("""() => {
          render("What is the capital of France?");
          onModelMessage({kind: "done", text: "France is in Western Europe. Paris is its capital. Likely follow-ups: What is the population of France?"});
          const res = render("And its population?");
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          return {
            effectiveQ: res.effectiveQ,
            latestQ: latestQuestion, thinkQ: modelThinkQ,
            buildingShown: !!cb && cb.innerText.includes('building context'),
          };
        }""")
        check("desktop: pronoun follow-up resolves + 'building context…' displays",
              desk["effectiveQ"] == "And  France  population?" and desk["latestQ"] == desk["thinkQ"] == "And  France  population?"
              and desk["buildingShown"], desk)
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
