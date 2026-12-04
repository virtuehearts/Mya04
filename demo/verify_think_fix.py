#!/usr/bin/env python3
"""Full verification for the Mya04 reasoning-loop fix + terminal feel.

Checks (local Playwright, http://127.0.0.1:8903/index.html):
1. Boot: node id MYA04-E07826, SICHI header.
2. "Hello" -> AIML answer "Hey. Brain's warm, what's up?" + think block present.
3. "What is the capital of France?" -> Paris + full trace (ROUTE/RETRIEVE/THINK/MODEL/TOOL CALL/ANSWER).
4. CRT flicker: .crt has the crtFlicker animation (computed style).
5. LED blink: setRackThinking(true) adds .thinking to #layers-rack and the
   MODEL LED gets the ledBlink animation; setRackThinking(false) removes it.
6. Two CRTs visible; 7 rack modules; Tier 1 LED lit after the France query.
7. No page errors.
Chain height is verified separately by curl (relay fetch from the page needs
the egress proxy, which local Chromium cannot use directly).
"""
import sys, json
from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8903/index.html"

CHECKS = """
() => {
  const out = {};
  const txt = document.body.innerText;
  out.nodeId = /node id:\\s*MYA04-E07826/.test(txt);
  out.sichi = /SICHI/.test(txt);
  // CRTs
  const crts = document.querySelectorAll(".crt");
  out.crtCount = crts.length;
  out.crt1 = !!document.querySelector("#chat-section.crt");
  out.crt2 = !!document.querySelector("#views-layers.crt");
  // Flicker animation on .crt
  const cs = crts.length ? getComputedStyle(crts[0]) : null;
  out.flickerAnim = cs ? cs.animationName : "(none)";
  out.flickerOn = cs ? /crtFlicker/.test(cs.animationName) : false;
  // Rack modules
  const mods = document.querySelectorAll("#layers-rack .module");
  out.moduleCount = mods.length;
  out.modelMod = !!document.querySelector('#layers-rack .module[data-tier="model"]');
  // Blink wiring: toggle the class and read the MODEL LED's computed animation.
  setRackThinking(true);
  out.rackThinkingOn = document.getElementById("layers-rack").classList.contains("thinking");
  const led = document.querySelector('#layers-rack .module[data-tier="model"] .led');
  const ledCS = led ? getComputedStyle(led) : null;
  out.modelLedBlinkAnim = ledCS ? ledCS.animationName : "(none)";
  out.modelLedBlinkOn = ledCS ? /ledBlink/.test(ledCS.animationName) : false;
  setRackThinking(false);
  out.rackThinkingOff = !document.getElementById("layers-rack").classList.contains("thinking");
  const ledCS2 = led ? getComputedStyle(led) : null;
  out.modelLedBlinkOff = ledCS2 ? !/ledBlink/.test(ledCS2.animationName) : false;
  return out;
}
"""

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path="/home/hatch/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome",
            args=["--no-sandbox"],
        )
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(1500)

        # Hello (AIML answer).
        page.fill("#ask-input", "Hello")
        page.click("button[type=submit]")
        page.wait_for_timeout(1200)
        hello = page.evaluate("""() => {
          const txt = document.body.innerText;
          return {
            answer: /Hey\\. Brain's warm, what's up\\?/.test(txt),
            thinkBlock: !!document.querySelector(".think-block"),
          };
        }""")

        # France query.
        page.fill("#ask-input", "What is the capital of France?")
        page.click("button[type=submit]")
        page.wait_for_timeout(1500)
        france = page.evaluate("""() => {
          const txt = document.body.innerText;
          const steps = ["ROUTE", "RETRIEVE", "THINK", "MODEL", "TOOL CALL", "ANSWER"];
          return {
            paris: /Paris/.test(txt),
            stepsPresent: steps.filter(s => txt.includes(s)),
            tier1Lit: !!document.querySelector('#layers-rack .module[data-tier="1"].lit'),
            tier1Hit: (document.querySelector('#layers-rack .module[data-tier="1"] [data-hit]') || {}).textContent || "",
          };
        }""")

        checks = page.evaluate(CHECKS)
        # Screenshots.
        page.screenshot(path="/tmp/verify-thinkfix-terminal.png", full_page=False)
        print(json.dumps({"hello": hello, "france": france, "checks": checks}, indent=2))
        print("PAGE ERRORS:", errors if errors else "none")
        # Verdicts.
        ok = []
        ok.append(("boot node id MYA04-E07826", checks["nodeId"]))
        ok.append(("SICHI header", checks["sichi"]))
        ok.append(("two CRTs", checks["crtCount"] >= 2 and checks["crt1"] and checks["crt2"]))
        ok.append(("CRT flicker animation", checks["flickerOn"]))
        ok.append(("7 rack modules", checks["moduleCount"] == 7))
        ok.append(("rack .thinking toggles on", checks["rackThinkingOn"]))
        ok.append(("MODEL LED blinks while thinking", checks["modelLedBlinkOn"]))
        ok.append(("rack .thinking toggles off", checks["rackThinkingOff"]))
        ok.append(("MODEL LED steady after", checks["modelLedBlinkOff"]))
        ok.append(("Hello answer correct", hello["answer"]))
        ok.append(("think block present", hello["thinkBlock"]))
        ok.append(("France -> Paris", france["paris"]))
        ok.append(("full trace 6/6", len(france["stepsPresent"]) == 6))
        ok.append(("Tier 1 LED lit", france["tier1Lit"]))
        ok.append(("no page errors", not errors))
        print("---")
        n_pass = sum(1 for _, v in ok if v)
        for name, v in ok:
            print(("PASS " if v else "FAIL ") + name)
        print(f"{n_pass}/{len(ok)} checks pass")
        browser.close()

if __name__ == "__main__":
    main()
