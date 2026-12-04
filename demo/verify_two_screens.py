#!/usr/bin/env python3
"""Verify the two-screen Mya04 Chat redesign (local Playwright, Chromium 1248).

Serves ~/workspace/ceti-pages/mya04/ on 127.0.0.1:8903. The Chain tab
fetches https://relay.darknet.ca, which needs the egress proxy: this script
expects a dumb TCP relay on 127.0.0.1:18080 forwarding to 198.19.0.1:3128
(see egress_relay.py) and points Playwright at it, bypassing localhost
so the CETI voice bridge on 127.0.0.1:8000 stays direct.
The ~545 MB model cannot load in this sandbox (browser storage quota
fills at ~444 MB) — model checks are code-path + archive only; the
cloud-browser live pass with the real model is the parent's job.
Usage: python3 ~/workspace/mya04/demo/verify_two_screens.py [url]
"""
import sys, time
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8903/index.html"
SHOT = "/home/hatch/workspace/mya04/demo/verify-twoscreen-%s.png"

def wave_pixels(page, sel):
    return page.evaluate("""(sel) => {
      const c = document.querySelector(sel + " canvas");
      if (!c || !c.width || !c.height) return {canvas: !!c, w: c ? c.width : 0, h: c ? c.height : 0, lit: 0};
      const ctx = c.getContext("2d");
      const d = ctx.getImageData(0, 0, c.width, c.height).data;
      let lit = 0;
      for (let i = 0; i < d.length; i += 400) { if (d[i] || d[i+1] || d[i+2]) lit++; }
      return {canvas: true, w: c.width, h: c.height, lit};
    }""", sel)

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
            args=["--no-sandbox", "--ignore-certificate-errors"],
        )
        ctx = browser.new_context(viewport={"width": 1280, "height": 800},
                                  proxy={"server": "http://127.0.0.1:18080",
                                          "bypass": "127.0.0.1,localhost"})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        results = {}
        skips = []
        def check(name, ok, extra=""):
            results[name] = bool(ok)
            print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(extra)) if extra else ""))

        t0 = time.time()
        page.goto(URL, wait_until="load", timeout=30000)
        # POST lines print ~200ms apart; wait for the full POST before sampling.
        page.wait_for_function("() => (document.getElementById('boot-screen') || {}).innerText.includes('MODEL:')", timeout=8000)
        # ---- boot/POST playing ----
        boot_mid = page.evaluate("""() => ({
          overlay: !!document.getElementById('boot-screen'),
          txt: (document.getElementById('boot-screen') || {}).innerText || '',
          done: document.getElementById('chat-section').getAttribute('data-boot'),
        })""")
        check("boot overlay present on load", boot_mid["overlay"])
        check("boot POST: CETI BIOS", "CETI BIOS" in boot_mid["txt"], boot_mid["txt"][:120])
        check("boot POST: MEM TEST", "MEM TEST" in boot_mid["txt"])
        check("boot POST: node id MYA04-E07826", "MYA04-E07826" in boot_mid["txt"])
        check("boot POST: archive 473/1695/100", "473 patterns" in boot_mid["txt"] and "100 files" in boot_mid["txt"])
        check("boot POST: ENGINE SICHI", "SICHI" in boot_mid["txt"])
        page.screenshot(path=SHOT % "boot")
        # ---- boot transitions to clean chat ----
        try:
            page.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=10000)
            boot_ok = True
        except Exception:
            boot_ok = False
        boot_secs = time.time() - t0
        check("boot transitions to clean chat", boot_ok)
        check("boot plays quickly (under 8s)", boot_secs < 8, f"{boot_secs:.1f}s")
        page.wait_for_timeout(700)  # fade-out
        boot_after = page.evaluate("""() => ({
          overlayDisplay: getComputedStyle(document.getElementById('boot-screen')).display,
          logKids: document.getElementById('log').children.length,
          logTxt: document.getElementById('log').innerText,
        })""")
        check("boot overlay hidden after POST", boot_after["overlayDisplay"] == "none", boot_after["overlayDisplay"])
        check("clean chat: log empty after boot", boot_after["logKids"] == 0, repr(boot_after["logTxt"][:200]))
        check("no stale 'Loading Qwen3.5-0.8B' intro in log", "Loading Qwen3.5-0.8B" not in boot_after["logTxt"])

        # ---- upper screen: square, just a chat terminal ----
        geo = page.evaluate("""() => {
          const sec = document.getElementById('chat-section');
          const r = sec.getBoundingClientRect();
          const tele = document.getElementById('telemetry-section').getBoundingClientRect();
          return {
            w: r.width, h: r.height, ratio: r.width / r.height,
            teleBelow: tele.top > r.bottom,
            routingRow: !!document.getElementById('routing-row'),
            chipsInChat: !!sec.querySelector('#chips'),
            modelRowInChat: !!sec.querySelector('#load-model'),
            statusInChat: !!sec.querySelector('#model-status'),
            traceInChat: !!sec.querySelector('.trace'),
            thinkInChat: !!sec.querySelector('.think-block'),
            badgesInChat: !!sec.querySelector('.badges'),
            crtCount: document.querySelectorAll('.crt').length,
            tabs: [...document.querySelectorAll('[role=tab]')].map(t => t.textContent),
            vis: [...document.querySelectorAll('[role=tabpanel]')].filter(p => !p.hidden).map(p => p.id),
            title: (document.querySelector('#chat-section h2') || {}).textContent || '',
          };
        }""")
        check("upper screen square 4:3-ish", 1.25 < geo["ratio"] < 1.42, f"{geo['w']:.0f}x{geo['h']:.0f} ratio {geo['ratio']:.3f}")
        check("telemetry screen sits below chat screen", geo["teleBelow"])
        check("no routing row anywhere", not geo["routingRow"])
        check("no chips inside chat screen", not geo["chipsInChat"])
        check("no load-model button inside chat screen", not geo["modelRowInChat"])
        check("no model-status inside chat screen", not geo["statusInChat"])
        check("no trace inside chat screen (pre-query)", not geo["traceInChat"])
        check("no think block inside chat screen (pre-query)", not geo["thinkInChat"])
        check("two CRTs (chat + telemetry)", geo["crtCount"] == 2, geo["crtCount"])
        check("six tabs in order", geo["tabs"] == ["Chat", "Voice", "Memory", "Node", "Chain", "About"], geo["tabs"])
        check("only Chat visible at boot", geo["vis"] == ["panel-chat"], geo["vis"])
        check("chat title CETI // MYA04 -- CHAT", "CETI // MYA04 -- CHAT" in geo["title"], geo["title"])

        # ---- second screen: telemetry + thinking structure ----
        tele = page.evaluate("""() => ({
          title: (document.querySelector('#telemetry-section h2') || {}).textContent || '',
          sysRows: [...document.querySelectorAll('#tele-system .sys-row')].map(r => r.innerText.replace(/\\n/g, ' ')),
          ctxVal: (document.getElementById('tele-ctx-val') || {}).textContent || '',
          layerRows: document.querySelectorAll('#tele-rack .tele-row').length,
          layerNames: [...document.querySelectorAll('#tele-rack .tele-row-title')].map(e => e.textContent),
          compTxt: (document.getElementById('tele-components') || {}).innerText || '',
          modelState: (document.getElementById('tele-model-state') || {}).textContent || '',
          modelStatus: (document.getElementById('model-status') || {}).textContent || '',
          traceTxt: (document.getElementById('telemetry-trace') || {}).innerText || '',
          thinkTxt: (document.getElementById('telemetry-think-body') || {}).innerText || '',
          nodeFooter: (document.querySelector('#telemetry-section .tele-body') || {}).innerText || '',
          flicker: getComputedStyle(document.getElementById('telemetry-section')).animationName,
          afterBg: getComputedStyle(document.getElementById('telemetry-section'), '::after').backgroundImage,
          beforeBg: getComputedStyle(document.getElementById('telemetry-section'), '::before').backgroundImage,
        })""")
        check("telemetry title MODEL TELEMETRY", "MODEL TELEMETRY" in tele["title"], tele["title"])
        check("SYSTEM bars: CPU/RAM/VRAM/CTX", len(tele["sysRows"]) == 4 and all(k in " ".join(tele["sysRows"]) for k in ["CPU", "RAM", "VRAM", "CTX"]), tele["sysRows"])
        check("CTX bar present (0/4096, no model call yet)", "4096" in tele["ctxVal"], tele["ctxVal"])
        check("MEMORY LAYERS: 7 rows", tele["layerRows"] == 7, tele["layerRows"])
        check("MEMORY LAYERS: all tiers named", all(n in tele["layerNames"] for n in ["TIER 0 · MATH", "TIER 1 · FACTS", "TIER 2 · AIML", "TIER 3 · WORDNET + MOBY", "TIER 4 · VECTOR", "TIER 5b · UNGROUNDED", "MODEL · Qwen3.5-0.8B"]), tele["layerNames"])
        check("MODEL COMPONENTS: base model state", "Qwen3.5-0.8B" in tele["modelState"] and "MYA04-E07826" in tele["modelState"], tele["modelState"])
        check("MODEL COMPONENTS: LoRAs honestly not loaded", tele["compTxt"].count("not loaded") == 3, tele["compTxt"][:300])
        check("MODEL COMPONENTS: AIML Files 100", "100 files" in tele["compTxt"])
        check("MODEL COMPONENTS: load button + status live here", "Load Qwen3.5-0.8B model" in tele["compTxt"] and tele["modelStatus"] != "", tele["modelStatus"])
        check("THINKING trace placeholder pre-query", "no query yet" in tele["traceTxt"] and "no query yet" in tele["thinkTxt"])
        check("telemetry footer carries node id", "MYA04-E07826" in tele["nodeFooter"])
        check("telemetry CRT flicker", "crtFlicker" in tele["flicker"], tele["flicker"])
        check("telemetry scanlines + static", "repeating-linear-gradient" in tele["afterBg"] and "data:image/svg+xml" in tele["afterBg"])
        check("telemetry vignette", "radial-gradient" in tele["beforeBg"])

        # ---- CRT character kept on the chat screen ----
        crt = page.evaluate("""() => {
          const sec = document.getElementById('chat-section');
          const after = getComputedStyle(sec, '::after');
          const before = getComputedStyle(sec, '::before');
          const log = document.getElementById('log');
          const cur = document.getElementById('block-cursor');
          const inp = document.getElementById('ask-input');
          const styleTxt = [...document.querySelectorAll('style')].map(s => s.textContent).join('\\n');
          return {
            cursorExists: !!cur && cur.textContent === '█',
            cursorAnim: cur ? getComputedStyle(cur).animationName : '',
            afterBg: after.backgroundImage,
            afterAnim: after.animationName,
            beforeBg: before.backgroundImage,
            logColor: getComputedStyle(log).color,
            logShadow: getComputedStyle(log).textShadow,
            secBg: getComputedStyle(sec).backgroundImage,
            secRadius: getComputedStyle(sec).borderRadius,
            flicker96: styleTxt.includes('opacity:.96'),
            inputCaret: getComputedStyle(inp).caretColor,
          };
        }""")
        check("block cursor present (█)", crt["cursorExists"])
        check("block cursor blink animation", "cursorBlink" in crt["cursorAnim"], crt["cursorAnim"])
        check("chat scanlines + static", "repeating-linear-gradient" in crt["afterBg"] and "data:image/svg+xml" in crt["afterBg"])
        check("chat static animation crtStatic", "crtStatic" in crt["afterAnim"], crt["afterAnim"])
        check("chat vignette", "radial-gradient" in crt["beforeBg"])
        check("phosphor green log text", crt["logColor"] == "rgb(157, 240, 182)", crt["logColor"])
        check("phosphor glow text-shadow", crt["logShadow"] != "none" and "51, 255, 153" in crt["logShadow"])
        check("flicker dips to .96", crt["flicker96"])
        check("native caret hidden", crt["inputCaret"] in ("rgba(0, 0, 0, 0)", "transparent"), crt["inputCaret"])
        page.click("#ask-input")
        page.wait_for_timeout(200)
        vis = page.evaluate("""async () => {
          const cur = document.getElementById('block-cursor');
          const seen = new Set();
          for (let i = 0; i < 14; i++) {
            seen.add(getComputedStyle(cur).visibility);
            await new Promise(r => setTimeout(r, 100));
          }
          return [...seen];
        }""")
        check("block cursor blinks (both states seen)", "visible" in vis and "hidden" in vis, vis)

        # ---- chat: Hello — answer in chat, trace + think in telemetry ----
        page.fill("#ask-input", "Hello")
        page.click("button[type=submit]")
        page.wait_for_timeout(1200)
        hello = page.evaluate("""() => {
          const log = document.getElementById('log');
          const tele = document.getElementById('telemetry-section');
          const msg = log.querySelector('.msg');
          return {
            answer: /Hey\\. Brain's warm, what's up\\?/.test(log.innerText),
            msgHasTrace: !!msg && !!msg.querySelector('.trace'),
            msgHasThink: !!msg && !!msg.querySelector('.think-block'),
            msgHasBadges: !!msg && !!msg.querySelector('.badges'),
            teleTrace: (document.getElementById('telemetry-trace') || {}).innerText || '',
            teleThink: (document.getElementById('telemetry-think-body') || {}).innerText || '',
            teleFlow: (document.getElementById('tele-flow') || {}).innerText || '',
            tier2Lit: !!document.querySelector('#tele-rack .tele-row[data-tier="2"].lit'),
          };
        }""")
        check("Hello answer correct (in chat)", hello["answer"])
        check("Hello msg has NO visible inline trace (reasoning collapsed)", not hello["msgHasTrace"])
        check("Hello msg has NO inline think block", not hello["msgHasThink"])
        check("Hello msg has NO badges", not hello["msgHasBadges"])
        check("Hello trace in telemetry (6 steps)", all(s in hello["teleTrace"] for s in ["ROUTE", "RETRIEVE", "THINK", "MODEL", "TOOL CALL", "ANSWER"]), hello["teleTrace"][:200])
        check("Hello thinking in telemetry", "considering:" in hello["teleThink"], hello["teleThink"][:200])
        check("Hello flow line in telemetry", "FLOW" in hello["teleFlow"], hello["teleFlow"][:160])
        check("Hello Tier 2 LED lit in telemetry", hello["tier2Lit"])

        # ---- chat: "show reasoning" toggle — collapsed by default ----
        reason = page.evaluate("""() => {
          const msg = document.querySelector('#log .msg');
          const tgl = msg ? msg.querySelector('.reasoning-toggle') : null;
          const body = msg ? msg.querySelector('.reasoning-body') : null;
          const src = msg ? msg.querySelector('.src') : null;
          return {
            toggle: !!tgl, label: tgl ? tgl.textContent : '',
            expanded: tgl ? tgl.getAttribute('aria-expanded') : '',
            bodyHidden: body ? body.hidden : null,
            bodyHasRoute: body ? /ROUTE/.test(body.innerText) : false,
            bodyHasThink: body ? /considering:/.test(body.innerText) : false,
            toggleBeforeSrc: !!(tgl && src && (tgl.compareDocumentPosition(src) & 4)),
          };
        }""")
        check("reasoning toggle present, collapsed, before source line", reason["toggle"] and reason["label"] == "show reasoning \u25b8" and reason["expanded"] == "false" and reason["bodyHidden"] and reason["toggleBeforeSrc"], reason)
        check("reasoning body holds trace + thinking (hidden)", reason["bodyHasRoute"] and reason["bodyHasThink"])
        page.click("#log .msg .reasoning-toggle")
        page.wait_for_timeout(300)
        open1 = page.evaluate("""() => {
          const body = document.querySelector('#log .msg .reasoning-body');
          const tgl = document.querySelector('#log .msg .reasoning-toggle');
          return {hidden: body ? body.hidden : null, label: tgl ? tgl.textContent : '',
                  route: body ? /ROUTE/.test(body.innerText) : false,
                  think: body ? /THINK/.test(body.innerText) : false,
                  model: body ? /MODEL/.test(body.innerText) : false};
        }""")
        check("reasoning expands on click (ROUTE/THINK/MODEL visible)", open1["hidden"] is False and open1["label"] == "hide reasoning \u25be" and open1["route"] and open1["think"] and open1["model"], open1)
        page.click("#log .msg .reasoning-toggle")
        page.wait_for_timeout(300)
        shut = page.evaluate("""() => {
          const body = document.querySelector('#log .msg .reasoning-body');
          const tgl = document.querySelector('#log .msg .reasoning-toggle');
          return {hidden: body ? body.hidden : null, label: tgl ? tgl.textContent : ''};
        }""")
        check("reasoning collapses on second click", shut["hidden"] is True and shut["label"] == "show reasoning \u25b8", shut)

        # ---- chat: France — Paris + full trace in telemetry ----
        page.fill("#ask-input", "What is the capital of France?")
        page.click("button[type=submit]")
        page.wait_for_timeout(1500)
        france = page.evaluate("""() => {
          const log = document.getElementById('log');
          const teleTrace = (document.getElementById('telemetry-trace') || {}).innerText || '';
          const steps = ["ROUTE", "RETRIEVE", "THINK", "MODEL", "TOOL CALL", "ANSWER"];
          return {
            parisInChat: /Paris/.test(log.innerText),
            stepsPresent: steps.filter(s => teleTrace.includes(s)),
            teleThink: (document.getElementById('telemetry-think-body') || {}).innerText || '',
            tier1Lit: !!document.querySelector('#tele-rack .tele-row[data-tier="1"].lit'),
            tier1Hit: (document.querySelector('#tele-rack .tele-row[data-tier="1"] [data-hit]') || {}).textContent || '',
            flow: (document.getElementById('tele-flow') || {}).innerText || '',
          };
        }""")
        check("France -> Paris (in chat)", france["parisInChat"])
        check("France full trace 6/6 (in telemetry)", len(france["stepsPresent"]) == 6, france["stepsPresent"])
        check("France thinking mentions Tier 1", "Tier 1" in france["teleThink"], france["teleThink"][:200])
        check("France Tier 1 LED lit in telemetry", france["tier1Lit"], france["tier1Hit"])
        check("France flow line mentions T1", "T1" in france["flow"], france["flow"][:160])
        page.screenshot(path=SHOT % "chat")
        page.locator("#telemetry-section").screenshot(path=SHOT % "telemetry")
        page.locator("#chat-section").screenshot(path=SHOT % "chat-screen")

        # ---- chat: /help /model /config (terminal commands still in chat) ----
        page.fill("#ask-input", "/help")
        page.click("button[type=submit]")
        page.wait_for_timeout(800)
        help_txt = page.evaluate("() => document.getElementById('log').innerText")
        check("/help lists commands with descriptions", "/model" in help_txt and "model management" in help_txt and "/peer" in help_txt and "/config" in help_txt, help_txt[-400:])
        page.fill("#ask-input", "/model")
        page.click("button[type=submit]")
        page.wait_for_timeout(800)
        model_txt = page.evaluate("() => document.getElementById('log').innerText")
        check("/model shows status", "model: Qwen3.5-0.8B (base)" in model_txt and "Context: 4096" in model_txt, model_txt[-300:])
        page.fill("#ask-input", "/config")
        page.click("button[type=submit]")
        page.wait_for_timeout(800)
        cfg_txt = page.evaluate("() => document.getElementById('log').innerText")
        check("/config shows system settings", "config — node MYA04-E07826" in cfg_txt, cfg_txt[-300:])
        page.fill("#ask-input", "/peer")
        page.click("button[type=submit]")
        page.wait_for_timeout(800)
        peer_vis = page.evaluate("() => [...document.querySelectorAll('[role=tabpanel]')].filter(p => !p.hidden).map(p => p.id)")
        check("/peer opens Node tab", peer_vis == ["panel-node"], peer_vis)
        page.click("#tab-chat")
        page.wait_for_timeout(500)

        # ---- memory: graph + aiml + rack (via terminal commands, as a user would) ----
        page.click("#tab-chat")
        page.fill("#ask-input", "/graph")
        page.click("button[type=submit]")
        page.wait_for_timeout(1200)
        page.click("#tab-chat")
        page.fill("#ask-input", "/aiml")
        page.click("button[type=submit]")
        page.wait_for_timeout(1200)
        page.click("#tab-memory")
        page.wait_for_timeout(800)
        mem = page.evaluate("""() => ({
          graphCount: (document.getElementById('views-graph-count') || {}).textContent || '',
          aimlFiles: document.querySelectorAll('#views-aiml-files li').length,
          aimlSummary: (document.getElementById('views-aiml-summary') || {}).textContent || '',
          modules: document.querySelectorAll('#layers-rack .module').length,
          tier1Lit: !!document.querySelector('#layers-rack .module[data-tier="1"].lit'),
          tier1Hit: (document.querySelector('#layers-rack .module[data-tier="1"] [data-hit]') || {}).textContent || '',
        })""")
        check("memory graph node count", "nodes" in mem["graphCount"] and "2,168" in mem["graphCount"], mem["graphCount"])
        check("AIML browser pages at 40 + more-line", mem["aimlFiles"] == 41, mem["aimlFiles"])
        check("AIML summary 99 files", "99 files" in mem["aimlSummary"], mem["aimlSummary"])
        check("AIML summary 473 patterns", "473" in mem["aimlSummary"], mem["aimlSummary"])
        check("7 rack modules", mem["modules"] == 7, mem["modules"])
        check("Tier 1 LED lit after France (Memory rack too)", mem["tier1Lit"], mem["tier1Hit"])
        page.screenshot(path=SHOT % "memory")

        # ---- node: pinned id + announce + share (simulated peers only) ----
        page.click("#tab-node")
        page.wait_for_timeout(800)
        nid = page.evaluate("() => ({fn: nodeId(), ls: localStorage.getItem('mya04-node-id')})")
        check("node id pinned MYA04-E07826", nid["fn"] == "MYA04-E07826" and nid["ls"] == "MYA04-E07826", nid)
        page.click("#views-node-announce")
        page.wait_for_timeout(800)
        ann = page.evaluate("() => document.getElementById('views-node-status').textContent")
        check("node announce", "ANNOUNCED" in ann.upper() or "announced" in ann.lower(), ann)
        page.click("#views-node-share")
        try:
            page.wait_for_function("() => /verif/i.test(document.getElementById('views-node-result').textContent)", timeout=30000)
        except Exception:
            print("  (share wait timed out)")
        share = page.evaluate("""() => ({
          result: document.getElementById('views-node-result').textContent,
          flow: [...document.querySelectorAll('#views-node-flow li')].map(li => li.dataset.state || ''),
          ledger: document.getElementById('node-ledger').innerText.slice(0, 400),
        })""")
        check("node share verifies (simulated peer)", "verif" in share["result"].lower(), share["result"])
        check("share flow all done", share["flow"] == ["done"] * 5, share["flow"])
        check("ledger receipt recorded", "node" in share["ledger"].lower(), share["ledger"][:200])
        page.screenshot(path=SHOT % "node")

        # ---- chain: read-only, height 9, tip fc71... ----
        page.click("#tab-chain")
        try:
            page.wait_for_function("() => /height 9/.test(document.getElementById('chain-status').textContent)", timeout=30000)
        except Exception:
            print("  (chain wait timed out)")
        chain = page.evaluate("""() => ({
          status: document.getElementById('chain-status').textContent,
          items: document.querySelectorAll('#chain-list li').length,
          first: (document.querySelector('#chain-list li') || {}).textContent || '',
        })""")
        if "Relay unreachable" in chain["status"]:
            print("SKIP chain height 9 (localhost CORS — relay allows ceti.darknet.ca only)")
            print("SKIP chain tip fc71e693ac7825de (localhost CORS)")
            print("SKIP chain verifies (localhost CORS)")
            print("SKIP chain events listed (localhost CORS)")
            skips.extend(["chain height 9", "chain tip", "chain verifies", "chain events"])
        else:
            check("chain height 9", "height 9" in chain["status"], chain["status"][:160])
            check("chain tip fc71e693ac7825de", "fc71e693ac7825de" in chain["status"], chain["status"][:160])
            check("chain verifies", "verifies" in chain["status"], chain["status"][:160])
            check("chain events listed", chain["items"] >= 5, chain["items"])
        page.screenshot(path=SHOT % "chain")

        # ---- voice: intro waveform + bridge generate ----
        page.click("#tab-voice")
        page.wait_for_timeout(1500)
        intro = wave_pixels(page, "#lab-clip")
        check("voice intro waveform drawn", intro["lit"] > 0, intro)
        page.click("#play-sample")
        page.wait_for_timeout(1200)
        vs = page.evaluate("() => document.getElementById('voice-status').textContent")
        check("play CETI intro", "CETI introduction" in vs, vs)
        page.select_option("#engine", "bridge")
        page.click("#generate")
        try:
            page.wait_for_function("() => /generated/.test(document.getElementById('voice-status').textContent)", timeout=90000)
        except Exception:
            print("  (bridge generate wait timed out)")
        gen = page.evaluate("() => ({status: document.getElementById('voice-status').textContent, wave: document.getElementById('lab-clip').dataset.wave || ''})")
        gen_wave = wave_pixels(page, "#lab-clip")
        check("voice bridge generate", "generated" in gen["status"].lower(), gen)
        check("voice waveform after generate", gen_wave["lit"] > 0, gen_wave)
        page.screenshot(path=SHOT % "voice")

        # ---- about: images ----
        page.click("#tab-about")
        page.wait_for_timeout(800)
        imgs = page.evaluate("() => [...document.querySelectorAll('#about-section img')].map(im => ({src: im.getAttribute('src'), w: im.naturalWidth}))")
        check("About SICHI engine image", any(i["src"] == "sichi-engine.webp" and i["w"] > 0 for i in imgs), imgs)
        check("About Mya mirror image", any(i["src"] == "mya-mirror.webp" and i["w"] > 0 for i in imgs), imgs)
        check("About SICHI copy", "Sovereign Intelligence Core, Human Interface" in page.evaluate("() => document.body.innerText"))
        page.screenshot(path=SHOT % "about")


        # ---- phone fit pass: 9:16 portrait (412x915 CSS) ----
        # Same page in a phone viewport: both screens + eyebrow + tabs +
        # chips must fit without page scrolling; tabs one row; chips one
        # scrollable row; screens still 4:3; text legible (>=12px).
        pctx = browser.new_context(viewport={"width": 412, "height": 915},
                                   proxy={"server": "http://127.0.0.1:18080",
                                          "bypass": "127.0.0.1,localhost"})
        ppage = pctx.new_page()
        perrors = []
        ppage.on("pageerror", lambda e: perrors.append(str(e)))
        ppage.goto(URL, wait_until="load", timeout=30000)
        ppage.wait_for_function("() => document.getElementById('chat-section').getAttribute('data-boot') === 'done'", timeout=10000)
        ppage.wait_for_timeout(700)
        fit = ppage.evaluate("""() => {
          const tabs = [...document.querySelectorAll('[role=tab]')];
          const tabTops = tabs.map(t => Math.round(t.getBoundingClientRect().top));
          const tablist = document.querySelector('.tabs');
          const chips = [...document.querySelectorAll('.chip')];
          const chipTops = chips.map(c => Math.round(c.getBoundingClientRect().top));
          const chipsEl = document.getElementById('chips');
          const chat = document.getElementById('chat-section').getBoundingClientRect();
          const tele = document.getElementById('telemetry-section').getBoundingClientRect();
          const cs = getComputedStyle;
          return {
            pageScroll: document.scrollingElement.scrollHeight,
            vh: window.innerHeight,
            tabsOneRow: Math.max(...tabTops) - Math.min(...tabTops) <= 1,
            tabsAllVisible: tablist.scrollWidth <= tablist.clientWidth + 1,
            chipsOneRow: Math.max(...chipTops) - Math.min(...chipTops) <= 1,
            chipsScrollable: chipsEl.scrollWidth > chipsEl.clientWidth + 1,
            chipsOverflowX: cs(chipsEl).overflowX,
            chatW: chat.width, chatH: chat.height, chatRatio: chat.width / chat.height,
            teleW: tele.width, teleH: tele.height, teleRatio: tele.width / tele.height,
            teleBottom: tele.bottom, teleBelowChat: tele.top > chat.bottom,
            widthsEqual: Math.abs(chat.width - tele.width) <= 1,
            bodyFont: cs(document.body).fontSize,
            logFont: cs(document.getElementById('log')).fontSize,
            inputFont: cs(document.getElementById('ask-input')).fontSize,
            chipFont: cs(chips[0]).fontSize,
            tabFont: cs(tabs[0]).fontSize,
            footerBottom: (document.querySelector('footer') || {getBoundingClientRect: () => ({bottom: 0})}).getBoundingClientRect().bottom,
            chatTitleOneLine: (() => { const h = document.querySelector('#chat-section .crt-head h2'); return h.scrollWidth <= h.clientWidth + 1 && h.getBoundingClientRect().height < 30; })(),
            teleTitleOneLine: (() => { const h = document.querySelector('#telemetry-section .crt-head h2'); return h.scrollWidth <= h.clientWidth + 1 && h.getBoundingClientRect().height < 30; })(),
            sysRowsClipped: (() => { const tb = document.querySelector('#telemetry-section .tele-body').getBoundingClientRect(); return [...document.querySelectorAll('.sys-val')].filter(v => v.getBoundingClientRect().right > tb.right + 1 || v.scrollWidth > v.clientWidth + 1).map(v => v.id); })(),
            jsWidthSet: document.getElementById('chat-section').style.width !== '',
            fitFn: typeof window.fitScreens === "function",
            chatInlineW: document.getElementById('chat-section').style.width,
            // Expected width from the BASE chrome (spread temporarily off,
            // same measurement fitScreens uses) — the distributed slack must
            // not pollute it, or the expectation is a fixed point at the
            // current size. Telemetry bottom margin counts (flex items do
            // not collapse margins).
            expectedW: (() => { const wrap = document.querySelector('.wrap'); const savedJ = wrap.style.justifyContent, savedM = wrap.style.minHeight; wrap.style.justifyContent = 'flex-start'; wrap.style.minHeight = 'auto'; void wrap.offsetHeight; const c = document.getElementById('chat-section').getBoundingClientRect(), t = document.getElementById('telemetry-section').getBoundingClientRect(), f = document.querySelector('footer'), fc = getComputedStyle(f), tele = document.getElementById('telemetry-section'), wc = getComputedStyle(wrap); const chrome = (c.top + window.scrollY) + (t.top - c.bottom) + parseFloat(getComputedStyle(tele).marginBottom) + f.offsetHeight + parseFloat(fc.marginTop) + parseFloat(fc.marginBottom) + parseFloat(wc.paddingBottom); const availH = window.innerHeight - chrome; const availW = wrap.clientWidth - parseFloat(wc.paddingLeft) - parseFloat(wc.paddingRight); wrap.style.justifyContent = savedJ; wrap.style.minHeight = savedM; void wrap.offsetHeight; return Math.max(220, Math.min(availW, (availH / 2) * 4 / 3)); })(),
            chromeMeasured: (() => { const wrap = document.querySelector('.wrap'); const savedJ = wrap.style.justifyContent, savedM = wrap.style.minHeight; wrap.style.justifyContent = 'flex-start'; wrap.style.minHeight = 'auto'; void wrap.offsetHeight; const c = document.getElementById('chat-section').getBoundingClientRect(), t = document.getElementById('telemetry-section').getBoundingClientRect(), f = document.querySelector('footer'), fc = getComputedStyle(f), tele = document.getElementById('telemetry-section'), wc = getComputedStyle(wrap); const chrome = (c.top + window.scrollY) + (t.top - c.bottom) + parseFloat(getComputedStyle(tele).marginBottom) + f.offsetHeight + parseFloat(fc.marginTop) + parseFloat(fc.marginBottom) + parseFloat(wc.paddingBottom); wrap.style.justifyContent = savedJ; wrap.style.minHeight = savedM; void wrap.offsetHeight; return Math.round(chrome); })(),
          };
        }""")
        check("phone: no page scroll (all chrome + both screens fit)", fit["pageScroll"] <= fit["vh"] + 1, f"scrollHeight {fit['pageScroll']} vs viewport {fit['vh']}")
        check("phone: tabs on one row", fit["tabsOneRow"])
        check("phone: all six tabs visible, no tab scroll needed", fit["tabsAllVisible"])
        check("phone: chips on one row", fit["chipsOneRow"])
        check("phone: chips scrollable (overflow-x auto, wider than viewport)", fit["chipsScrollable"] and fit["chipsOverflowX"] in ("auto", "scroll"), fit["chipsOverflowX"])
        check("phone: chat screen square 4:3-ish", 1.25 < fit["chatRatio"] < 1.42, f"{fit['chatW']:.0f}x{fit['chatH']:.0f} ratio {fit['chatRatio']:.3f}")
        check("phone: telemetry screen square 4:3-ish", 1.25 < fit["teleRatio"] < 1.42, f"{fit['teleW']:.0f}x{fit['teleH']:.0f} ratio {fit['teleRatio']:.3f}")
        check("phone: both screens same width", fit["widthsEqual"], f"chat {fit['chatW']:.0f} tele {fit['teleW']:.0f}")
        check("phone: telemetry below chat, bottom inside viewport", fit["teleBelowChat"] and fit["teleBottom"] <= fit["vh"] + 1, f"tele bottom {fit['teleBottom']:.0f} vs {fit['vh']}")
        check("phone: footer inside viewport too", fit["footerBottom"] <= fit["vh"] + 1, f"footer bottom {fit['footerBottom']:.0f}")
        check("phone: text legible (body/log/input 13px, chips/tabs 11px)", fit["bodyFont"] == "13px" and fit["logFont"] == "13px" and fit["inputFont"] == "13px" and float(fit["chipFont"].replace("px", "")) >= 11 and float(fit["tabFont"].replace("px", "")) >= 11, f"body {fit['bodyFont']} log {fit['logFont']} input {fit['inputFont']} chip {fit['chipFont']} tab {fit['tabFont']}")
        check("phone: chat title one line (no wrap)", fit["chatTitleOneLine"])
        check("phone: telemetry title one line (no wrap)", fit["teleTitleOneLine"])
        check("phone: telemetry SYSTEM rows not clipped", not fit["sysRowsClipped"], fit["sysRowsClipped"])
        check("phone: measured fit function present (JS detection)", fit["fitFn"])
        check("phone: screen width matches measured fit", abs(fit["chatW"] - fit["expectedW"]) <= 2, f"actual {fit['chatW']:.0f} expected {fit['expectedW']:.0f} chrome {fit['chromeMeasured']}px")
        check("phone: screens fill window (footer near bottom, no empty area)", fit["footerBottom"] >= fit["vh"] - 24, f"footer bottom {fit['footerBottom']:.0f} vs viewport {fit['vh']}")
        ppage.screenshot(path=SHOT % "phone")
        # phone: "Who are you" — the exact exchange from Jero's screenshots.
        # Thinking dots must show mid-beat, then clear; the answer must be
        # clean (no MODEL lines); reasoning hides behind its toggle.
        ppage.fill("#ask-input", "Who are you")
        ppage.click("button[type=submit]")
        ppage.wait_for_timeout(200)
        thinking = ppage.evaluate("""() => {
          const el = document.querySelector('#log .tline.thinking');
          if (!el) return {present: false};
          const dots = el.querySelectorAll('.think-dots i');
          return {present: true, dots: dots.length,
                  anim: dots.length ? getComputedStyle(dots[0]).animationName : '',
                  text: el.textContent};
        }""")
        check("phone: thinking animation shows while answer builds", thinking["present"] and thinking["dots"] == 3 and "thinkPulse" in thinking["anim"], thinking)
        ppage.wait_for_timeout(1200)
        who = ppage.evaluate("""() => {
          const log = document.getElementById('log');
          const msg = log.querySelector('.msg');
          const tgl = msg ? msg.querySelector('.reasoning-toggle') : null;
          const body = msg ? msg.querySelector('.reasoning-body') : null;
          const src = msg ? msg.querySelector('.src') : null;
          const over = [];
          for (const el of [document.documentElement, document.getElementById('chat-section'), document.getElementById('log'), msg]) {
            if (el && el.scrollWidth > el.clientWidth + 1) over.push((el.id || el.className) + ' sw' + el.scrollWidth + ' cw' + el.clientWidth);
          }
          return {
            answer: /I am Jero's intellect, running on his iron/.test(log.innerText),
            noModelLines: !/MODEL \u00b7/.test(log.innerText),
            thinkingGone: !log.querySelector('.tline.thinking'),
            toggle: !!tgl, label: tgl ? tgl.textContent : '',
            expanded: tgl ? tgl.getAttribute('aria-expanded') : '',
            bodyHidden: body ? body.hidden : null,
            toggleBeforeSrc: !!(tgl && src && (tgl.compareDocumentPosition(src) & 4)),
            srcText: src ? src.textContent : '',
            overflow: over,
            docScrollW: document.scrollingElement.scrollWidth, winW: window.innerWidth,
          };
        }""")
        check("phone: Who-are-you answer clean, no MODEL lines in chat", who["answer"] and who["noModelLines"], who["srcText"])
        check("phone: thinking indicator clears when answer lands", who["thinkingGone"])
        check("phone: show-reasoning toggle present, collapsed, before source", who["toggle"] and who["label"] == "show reasoning \u25b8" and who["expanded"] == "false" and who["bodyHidden"] and who["toggleBeforeSrc"], who["label"])
        check("phone: source line kept (seed.aiml anchor)", "seed.aiml" in who["srcText"] and "WHO ARE YOU" in who["srcText"], who["srcText"])
        check("phone: no horizontal overflow (nothing runs off right edge)", not who["overflow"] and who["docScrollW"] <= who["winW"] + 1, f"overflow={who['overflow']} docW={who['docScrollW']} winW={who['winW']}")
        ppage.click("#log .msg .reasoning-toggle")
        ppage.wait_for_timeout(300)
        who_open = ppage.evaluate("""() => {
          const body = document.querySelector('#log .msg .reasoning-body');
          const over = [];
          for (const el of [document.documentElement, document.getElementById('chat-section'), document.getElementById('log')]) {
            if (el && el.scrollWidth > el.clientWidth + 1) over.push(el.id + ' sw' + el.scrollWidth);
          }
          return {hidden: body ? body.hidden : null,
                  route: body ? /ROUTE/.test(body.innerText) : false,
                  overflow: over};
        }""")
        check("phone: reasoning expands on click, still no overflow", who_open["hidden"] is False and who_open["route"] and not who_open["overflow"], who_open)
        ppage.click("#log .msg .reasoning-toggle")
        ppage.wait_for_timeout(300)
        who_shut = ppage.evaluate("() => (document.querySelector('#log .msg .reasoning-body') || {}).hidden")
        check("phone: reasoning collapses on second click", who_shut is True)
        ppage.screenshot(path=SHOT % "phone-who")
        # phone answers still work, and the page still fits after they land
        ppage.fill("#ask-input", "What is the capital of France?")
        ppage.click("button[type=submit]")
        ppage.wait_for_timeout(1500)
        pfit2 = ppage.evaluate("""() => ({
          paris: /Paris/.test(document.getElementById('log').innerText),
          pageScroll: document.scrollingElement.scrollHeight,
          vh: window.innerHeight,
        })""")
        check("phone: France -> Paris", pfit2["paris"])
        check("phone: still no page scroll after answers", pfit2["pageScroll"] <= pfit2["vh"] + 1, f"scrollHeight {pfit2['pageScroll']} vs {pfit2['vh']}")
        # "capitol" -> "capital" normalization (Mya03 parity): Ottawa, not Tier 5b
        ppage.fill("#ask-input", "What is the capitol of Canada?")
        ppage.click("button[type=submit]")
        ppage.wait_for_timeout(1500)
        cap = ppage.evaluate("""() => {
          const msgs = [...document.querySelectorAll('#log .msg')];
          const last = msgs[msgs.length - 1];
          const src = last ? last.querySelector('.src') : null;
          return {
            ottawa: last ? /Ottawa/.test(last.innerText) : false,
            questionKept: last ? /capitol of Canada/.test(last.innerText) : false,
            srcText: src ? src.textContent : '',
            notTier5b: src ? !/Tier 5b/.test(src.textContent) : false,
            tier1Lit: !!document.querySelector('#tele-rack .tele-row[data-tier="1"].lit'),
          };
        }""")
        check("phone: capitol of Canada -> Ottawa (not Tier 5b)", cap["ottawa"] and cap["notTier5b"], cap["srcText"])
        check("phone: question shown as asked (capitol kept)", cap["questionKept"])
        check("phone: capitol answer grounded in Tier 1", cap["tier1Lit"], cap["srcText"])
        # resize to a shorter phone window (browser UI eating more height):
        # the JS fit must re-measure and re-size, not sit at one assumed size.
        # Blur the input first: a focused input + a viewport shrink is the
        # keyboard guard's case (16:03 build — it holds the size while the
        # keyboard is open), so a plain window resize must be tested unfocused.
        ppage.evaluate("() => { if (document.activeElement) document.activeElement.blur(); }")
        ppage.set_viewport_size({"width": 412, "height": 700})
        ppage.wait_for_timeout(600)
        fit700 = ppage.evaluate("""() => {
          const chat = document.getElementById('chat-section');
          const tele = document.getElementById('telemetry-section');
          const c = chat.getBoundingClientRect(), t = tele.getBoundingClientRect();
          const f = document.querySelector('footer'), fc = getComputedStyle(f);
          const w = document.querySelector('.wrap'), wc = getComputedStyle(w);
          // Base chrome measured with the spread temporarily off (same
          // measurement fitScreens uses) — the distributed slack must not
          // pollute it. Telemetry bottom margin counts (flex items do not
          // collapse margins).
          const baseChrome = (() => { const wrap2 = document.querySelector('.wrap'); const savedJ = wrap2.style.justifyContent, savedM = wrap2.style.minHeight; wrap2.style.justifyContent = 'flex-start'; wrap2.style.minHeight = 'auto'; void wrap2.offsetHeight; const c2 = document.getElementById('chat-section').getBoundingClientRect(), t2 = document.getElementById('telemetry-section').getBoundingClientRect(); const f2 = document.querySelector('footer'), fc2 = getComputedStyle(f2); const tele2 = document.getElementById('telemetry-section'); const wc2 = getComputedStyle(wrap2); const ch = (c2.top + window.scrollY) + (t2.top - c2.bottom) + parseFloat(getComputedStyle(tele2).marginBottom) + f2.offsetHeight + parseFloat(fc2.marginTop) + parseFloat(fc2.marginBottom) + parseFloat(wc2.paddingBottom); wrap2.style.justifyContent = savedJ; wrap2.style.minHeight = savedM; void wrap2.offsetHeight; return ch; })();
          const availH = window.innerHeight - baseChrome;
          const availW = w.clientWidth - parseFloat(wc.paddingLeft) - parseFloat(wc.paddingRight);
          const tb = document.querySelector('#telemetry-section .tele-body').getBoundingClientRect();
          const h1 = document.querySelector('#chat-section .crt-head h2');
          const h2 = document.querySelector('#telemetry-section .crt-head h2');
          return {
            pageScroll: document.scrollingElement.scrollHeight,
            vh: window.innerHeight,
            chatW: c.width, chatH: c.height, chatRatio: c.width / c.height,
            teleW: t.width, teleH: t.height, teleRatio: t.width / t.height,
            teleBottom: t.bottom, footerBottom: f.getBoundingClientRect().bottom,
            expectedW: Math.max(220, Math.min(availW, (availH / 2) * 4 / 3)),
            inlineW: chat.style.width,
            chrome: Math.round(baseChrome),
            chatTitleOneLine: h1.scrollWidth <= h1.clientWidth + 1 && h1.getBoundingClientRect().height < 30,
            teleTitleOneLine: h2.scrollWidth <= h2.clientWidth + 1 && h2.getBoundingClientRect().height < 30,
            sysRowsClipped: [...document.querySelectorAll('.sys-val')].filter(v => v.getBoundingClientRect().right > tb.right + 1 || v.scrollWidth > v.clientWidth + 1).map(v => v.id),
          };
        }""")
        check("phone700: no page scroll after resize", fit700["pageScroll"] <= fit700["vh"] + 1, f"scrollHeight {fit700['pageScroll']} vs viewport {fit700['vh']}")
        check("phone700: chat screen square 4:3-ish", 1.25 < fit700["chatRatio"] < 1.42, f"{fit700['chatW']:.0f}x{fit700['chatH']:.0f} ratio {fit700['chatRatio']:.3f}")
        check("phone700: telemetry screen square 4:3-ish", 1.25 < fit700["teleRatio"] < 1.42, f"{fit700['teleW']:.0f}x{fit700['teleH']:.0f} ratio {fit700['teleRatio']:.3f}")
        check("phone700: screen width re-measured to new window", abs(fit700["chatW"] - fit700["expectedW"]) <= 2, f"actual {fit700['chatW']:.0f} expected {fit700['expectedW']:.0f} chrome {fit700['chrome']}px")
        check("phone700: screen width set inline by JS (not CSS fallback)", fit700["inlineW"] != "", fit700["inlineW"])
        check("phone700: screens fill window (footer near bottom)", fit700["footerBottom"] >= fit700["vh"] - 24, f"footer bottom {fit700['footerBottom']:.0f} vs {fit700['vh']}")
        check("phone700: titles still one line", fit700["chatTitleOneLine"] and fit700["teleTitleOneLine"])
        check("phone700: telemetry SYSTEM rows still not clipped", not fit700["sysRowsClipped"], fit700["sysRowsClipped"])
        ppage.screenshot(path=SHOT % "phone-700")
        check("phone: no page errors", not perrors, perrors[:3])
        pctx.close()

        # ---- back to chat, no page errors ----
        page.click("#tab-chat")
        page.wait_for_timeout(500)
        check("no page errors", not errors, errors[:3])
        n_pass = sum(1 for v in results.values() if v)
        print(f"---\n{n_pass}/{len(results)} checks pass" + (f"; {len(skips)} skipped (localhost CORS): {', '.join(skips)}" if skips else ""))
        browser.close()
        return 0 if n_pass == len(results) else 1

if __name__ == "__main__":
    sys.exit(main())
