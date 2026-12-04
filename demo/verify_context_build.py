#!/usr/bin/env python3
"""Verify the Mya04 context-build change (Jero 2026-11-29 21:47/21:48 EST).

When the archive (Tier 1 fact / Tier 2 AIML exact) answers, the model must
NOT re-derive the answer. Instead it builds a short context note (background
+ likely follow-ups) from the question + archive answer, stored as session
context and fed into the NEXT question's model call. Telemetry shows
"building context..." then the context summary.

The ~545 MB model cannot load in this sandbox, so the model is simulated:
modelState is set to "ready" and modelWorker is stubbed with a postMessage
capture, then onModelMessage({kind:"done", ...}) delivers the context note
as the worker would. This verifies the real call path (runContextBuild ->
postMessage -> onModelMessage -> sessionContext -> next runModel) without
the model weights.

Usage: python3 ~/workspace/mya04/demo/verify_context_build.py
Requires the demo served at http://127.0.0.1:8903/index.html and the
egress relay on 127.0.0.1:18080.
"""
import sys
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:8903/index.html"
CHROME = "/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome"

CONTEXT_NOTE = (
    "Ottawa is the capital of Canada, a city in Ontario on the Ottawa River. "
    "It is the seat of the federal government and Parliament. "
    "Likely follow-ups: Where is Ottawa? What is the population of Ottawa? "
    "What province is Ottawa in?"
)
FOLLOWUP_ANSWER = (
    "Ottawa is in Ontario, on the Ottawa River — it is Canada's capital "
    "and the seat of Parliament."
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
        ctx = browser.new_context(viewport={"width": 412, "height": 915},
                                  proxy={"server": "http://127.0.0.1:18080",
                                         "bypass": "127.0.0.1,localhost"})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL, wait_until="load", timeout=30000)
        page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=15000)
        page.wait_for_timeout(600)

        # --- source: worker honours thinking:false / maxTokens ---
        worker = page.evaluate("""() => {
          const w = document.getElementById('model-worker').textContent;
          return {
            newAn: w.includes('const M=t.messages||t,MT=t.maxTokens||512,NT=t.thinking===!1'),
            newCall: w.includes('await An(t)') && !w.includes('await An(t.messages)'),
            oldCallGone: !w.includes('An(t.messages)'),
          };
        }""")
        check("worker An honours thinking:false / maxTokens",
              worker["newAn"] and worker["newCall"] and worker["oldCallGone"], worker)
        prompt = page.evaluate("""() => ({
          sys: typeof CONTEXT_BUILD_SYSTEM === 'string' ? CONTEXT_BUILD_SYSTEM : '',
          maxTok: typeof CONTEXT_BUILD_MAX_TOKENS === 'number' ? CONTEXT_BUILD_MAX_TOKENS : -1,
          feed: document.documentElement.innerHTML.includes('Session context (built by the model from the previous archive answer'),
        })""")
        check("CONTEXT_BUILD_SYSTEM: short, direct, no re-answer / no analyse",
              "do NOT answer the question again" in prompt["sys"]
              and "Likely follow-ups:" in prompt["sys"]
              and "Do not repeat the question" in prompt["sys"]
              and "do not analyse the exchange" in prompt["sys"], prompt["sys"][:220])
        check("context-build budget is 256 (thinking off, max 256)",
              prompt["maxTok"] == 256, prompt["maxTok"])
        check("runModel feeds session context into the next call",
              prompt["feed"], "")

        # --- stub the worker so the real call path runs without weights ---
        page.evaluate("""() => {
          if (modelWorker && typeof modelWorker.terminate === 'function') {
            try { modelWorker.terminate(); } catch (e) {}
          }
          modelWorker = null;
          window.__captured = [];
          window.__stub = { postMessage: (m) => { window.__captured.push(m); } };
          return true;
        }""")
        def ready_stub():
            page.evaluate("""() => {
              modelWorker = window.__stub;
              modelState = "ready";
              window.__captured = [];
              return true;
            }""")
        def last_msg():
            return page.evaluate("""() => {
              const kids = document.querySelectorAll('#log > .msg');
              const m = kids[kids.length - 1];
              return m ? m.innerText : '';
            }""")

        # --- exact answer -> context-build (not a re-derived answer) ---
        ready_stub()
        exact = page.evaluate("""() => {
          const res = render("What is the capitol of Canada?");
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const trace = document.getElementById('telemetry-trace');
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          const cap = window.__captured[window.__captured.length - 1] || null;
          return {
            grounded: res.grounded, model: res.model, adapter: res.adapter,
            answerHasOttawa: m && m.innerText.includes('The capital of Canada is Ottawa.'),
            noPending: !document.querySelector('#log .model-pending'),
            isContextBuild: !!(modelCurrent && modelCurrent.contextBuild),
            notTier5b: !(modelCurrent && modelCurrent.tier5b),
            captured: cap ? {kind: cap.kind, thinking: cap.thinking, maxTokens: cap.maxTokens,
                             sys0: (cap.messages && cap.messages[0] && cap.messages[0].content) || '',
                             user1: (cap.messages && cap.messages[1] && cap.messages[1].content) || ''} : null,
            nCaptured: window.__captured.length,
            buildingShown: !!cb && cb.innerText.includes('building context'),
            traceSaysContext: trace ? trace.innerText.includes('builds session context in the background') : false,
            thinkSaysContext: thinkBody ? thinkBody.innerText.includes('the archive answers directly; the model builds session context') : false,
          };
        }""")
        check("exact answer: archive answers instantly (Ottawa), no pending line",
              exact["grounded"] and exact["model"] == "archive-exact" and exact["answerHasOttawa"] and exact["noPending"], exact)
        check("exact answer: model call is a context-build, not an answer call",
              exact["isContextBuild"] and exact["notTier5b"], exact)
        check("context-build message: thinking:false, maxTokens:256, one call only",
              exact["nCaptured"] == 1 and exact["captured"] and exact["captured"]["kind"] == "generate"
              and exact["captured"]["thinking"] is False and exact["captured"]["maxTokens"] == 256, exact["captured"])
        check("context-build prompt is the context prompt (not the answer prompt)",
              exact["captured"] and "do NOT answer the question again" in exact["captured"]["sys0"]
              and "Answer ONLY from the retrieved local archive context" not in exact["captured"]["sys0"]
              and "Question: What is the capitol of Canada?" in exact["captured"]["user1"]
              and "Archive answer: The capital of Canada is Ottawa." in exact["captured"]["user1"], exact["captured"])
        check("telemetry thinking box shows 'building context…'",
              exact["buildingShown"], "")
        check("MODEL trace step says the model builds session context",
              exact["traceSaysContext"], "")
        check("THINK text says the archive answers directly, model builds context",
              exact["thinkSaysContext"], "")

        # --- simulated worker done: the note is stored, chat untouched ---
        done = page.evaluate("""(note) => {
          onModelMessage({kind: "done", text: note});
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          const row = document.querySelector('#tele-rack .tele-row[data-tier="model"] [data-hit]');
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return {
            stored: sessionContext,
            storedQ: sessionContextQ,
            builtShown: !!cb && cb.innerText.includes('context built') && cb.innerText.includes('Ottawa is the capital of Canada'),
            rowSaysContext: row ? row.innerText.includes('session context built for the next question:') : false,
            chatStillArchive: m && m.innerText.includes('The capital of Canada is Ottawa.')
              && !m.innerText.includes('Ottawa is the capital of Canada, a city in Ontario'),
            busyCleared: !modelBusy,
          };
        }""", CONTEXT_NOTE)
        check("context-build done: note stored as session context (capped)",
              done["stored"] == CONTEXT_NOTE and done["storedQ"] == "What is the capitol of Canada?", done)
        check("thinking box now shows 'context built' + the note",
              done["builtShown"], "")
        check("MODEL tier row shows 'session context built for the next question'",
              done["rowSaysContext"], "")
        check("chat answer UNCHANGED after context-build done (archive stands)",
              done["chatStillArchive"] and done["busyCleared"], done)

        # --- follow-up uses the built context ---
        follow = page.evaluate("""() => {
          const ret = retrieve("Where is Ottawa?");
          window.__captured = [];
          const res = render("Where is Ottawa?");
          const cap = window.__captured[window.__captured.length - 1] || null;
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return {
            retHit: !!ret.hit,
            needsModel: res.needsModel,
            pendingShown: !!m.querySelector('.model-pending'),
            captured: cap ? {sys0: (cap.messages && cap.messages[0] && cap.messages[0].content) || ''} : null,
            nCaptured: window.__captured.length,
          };
        }""")
        check("follow-up 'Where is Ottawa?' is Tier 5b (no archive match)",
              not follow["retHit"] and follow["needsModel"] and follow["pendingShown"], follow)
        check("follow-up model call is FED the built context",
              follow["nCaptured"] == 1 and follow["captured"]
              and "Session context (built by the model from the previous archive answer" in follow["captured"]["sys0"]
              and "Ottawa is the capital of Canada, a city in Ontario" in follow["captured"]["sys0"], follow["captured"])
        fdone = page.evaluate("""(ans) => {
          onModelMessage({kind: "done", text: ans});
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          const srcs = document.querySelectorAll('#log .src');
          const s = srcs[srcs.length - 1];
          return {
            replaced: m && m.innerText.includes("Ottawa is in Ontario") && !m.innerText.includes("Asking the local model"),
            srcLine: s ? s.innerText : "",
            pendingGone: !document.querySelector('#log .model-pending'),
          };
        }""", FOLLOWUP_ANSWER)
        check("follow-up answer (from the context) replaces the pending line",
              fdone["replaced"] and fdone["pendingGone"], fdone)
        check("follow-up source still labelled local-model-ungrounded",
              "local-model-ungrounded" in fdone["srcLine"], fdone["srcLine"][:160])

        # --- queued path: exact answer while loading queues a context-build ---
        queued = page.evaluate("""() => {
          modelState = "loading";
          modelWorker = null;
          window.__captured = [];
          const res = render("What is the capital of France?");
          const pend = pendingModelQuery;
          modelWorker = window.__stub;
          onModelMessage({kind: "ready", device: "WASM CPU"});
          const cap = window.__captured[window.__captured.length - 1] || null;
          return {
            queuedIsContextBuild: !!(pend && pend.contextBuild),
            queuedQ: pend ? pend.q : "",
            ranContextBuild: !!cap && cap.thinking === false && cap.maxTokens === 256,
            isContextBuild: !!(modelCurrent && modelCurrent.contextBuild),
          };
        }""")
        check("queued path: exact answer while loading queues a context-build",
              queued["queuedIsContextBuild"] and queued["queuedQ"] == "What is the capital of France?", queued)
        check("queued path: on ready, the context-build runs (thinking:false)",
              queued["ranContextBuild"] and queued["isContextBuild"], queued)
        # clean up the queued build's state
        page.evaluate("""() => {
          onModelMessage({kind: "done", text: "Paris is the capital of France, in the north of the country on the Seine. Likely follow-ups: Where is Paris? What is the population of Paris?"});
          sessionContext = ""; sessionContextQ = "";
          return true;
        }""")

        # --- error path: a failed context-build is not a failed reply ---
        err = page.evaluate("""() => {
          modelWorker = window.__stub;
          modelState = "ready";
          window.__captured = [];
          sessionContext = ""; sessionContextQ = "";
          const warnsBefore = document.querySelectorAll('#log .tline.warn').length;
          render("What is the capitol of Canada?");
          onModelMessage({kind: "error", phase: "generate", text: "boom"});
          const warnsAfter = document.querySelectorAll('#log .tline.warn').length;
          const thinkBody = document.getElementById('telemetry-think-body');
          const cb = thinkBody ? thinkBody.querySelector('.context-building') : null;
          const kids = document.querySelectorAll('#log > .msg');
          const m = kids[kids.length - 1];
          return {
            noNewWarn: warnsAfter == warnsBefore,
            failedShown: !!cb && cb.innerText.includes('context build failed'),
            contextEmpty: sessionContext === "",
            chatStillArchive: m && m.innerText.includes('The capital of Canada is Ottawa.'),
            busyCleared: !modelBusy,
          };
        }""")
        check("error path: no warn line for a failed context-build",
              err["noNewWarn"], err)
        check("error path: thinking box says 'context build failed', no context stored",
              err["failedShown"] and err["contextEmpty"], err)
        check("error path: archive answer stands, model free",
              err["chatStillArchive"] and err["busyCleared"], err)

        # --- regressions (UI-driven) ---
        def ask(q):
            page.fill("#ask-input", q)
            page.press("#ask-input", "Enter")
            page.wait_for_timeout(900)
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
        ask("How do I teach my goldfish to juggle?")
        g = last_msg()
        check("Tier 5b goldfish still asks the model (pending, not refusal)",
              "Asking the local model" in g or "don't know" not in g.lower(), g[:200])

        fit = page.evaluate("""() => ({
          scrollH: document.documentElement.scrollHeight,
          vh: window.innerHeight,
        })""")
        check("fit: page fits viewport (scrollHeight == vh)", fit["scrollH"] == fit["vh"], fit)
        page.screenshot(path="/home/hatch/workspace/mya04/demo/verify-contextbuild-phone.png")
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
        page2.evaluate("""() => {
          if (modelWorker && typeof modelWorker.terminate === 'function') {
            try { modelWorker.terminate(); } catch (e) {}
          }
          modelWorker = null;
          window.__captured = [];
          window.__stub = { postMessage: (m) => { window.__captured.push(m); } };
          modelWorker = window.__stub;
          modelState = "ready";
          return true;
        }""")
        desk = page2.evaluate("""() => {
          const res = render("What is the capitol of Canada?");
          const cap = window.__captured[window.__captured.length - 1] || null;
          return {
            grounded: res.grounded,
            isContextBuild: !!(modelCurrent && modelCurrent.contextBuild),
            thinkingOff: !!cap && cap.thinking === false && cap.maxTokens === 256,
          };
        }""")
        check("desktop: exact answer -> context-build (thinking off)",
              desk["grounded"] and desk["isContextBuild"] and desk["thinkingOff"], desk)
        check("no page errors (desktop)", len(errors2) == 0, errors2[:3])
        ctx2.close()
        browser.close()

    n_pass = sum(1 for v in results.values() if v)
    print(f"\n{n_pass}/{len(results)} checks passed")
    return 0 if n_pass == len(results) else 1

if __name__ == "__main__":
    sys.exit(main())
