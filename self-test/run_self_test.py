#!/usr/bin/env python3
"""Mya04 self-test runner — runs LOCALLY.

Uploads questions.jsonl + client.py to the Linode box, runs the
client there (it POSTs each question to the harness API
127.0.0.1:8902), downloads results_raw.jsonl, judges each
question, and writes results.jsonl + report.md in this directory.

Usage:
    python3 run_self_test.py

Re-runnable: a single command re-runs the whole suite against
Linode and regenerates the report. Stdlib only.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
BOX = "root@192.53.120.92"
KEY = "/home/hatch/.ssh/linode-mya"
REMOTE_DIR = "/tmp/self-test"
SSH_BASE = ["env", "-u", "http_proxy", "-u", "https_proxy",
            "-u", "HTTP_PROXY", "-u", "HTTPS_PROXY",
            "-u", "ALL_PROXY", "-u", "all_proxy",
            "ssh", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new",
            BOX]
SCP_BASE = ["env", "-u", "http_proxy", "-u", "https_proxy",
            "-u", "HTTP_PROXY", "-u", "HTTPS_PROXY",
            "-u", "ALL_PROXY", "-u", "all_proxy",
            "scp", "-i", KEY, "-o", "StrictHostKeyChecking=accept-new"]


def sh(cmd, timeout=600):
    """Run a command, return (rc, stdout, stderr)."""
    r = subprocess.run(cmd, capture_output=True, text=True,
                       timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def judge(q, rec):
    """Return (verdict, reasons, detail) for one question."""
    reasons = []
    resp = rec.get("response") or {}
    if rec.get("http_status") != 200:
        return "FAIL", ["http_status=%s" % rec.get("http_status")], {}
    if not isinstance(resp, dict) or "answer" not in resp:
        return "FAIL", ["no answer in response"], {}
    answer = resp.get("answer") or ""
    low = answer.lower()
    route = resp.get("route")
    grounding = resp.get("grounding")
    vector = resp.get("vector") or []
    retrieved = resp.get("retrieved") or []
    tool_calls = resp.get("tool_calls") or []

    if q.get("route") and route != q["route"]:
        reasons.append("route=%s (expected %s)" % (route, q["route"]))
    for s in q.get("expect_contains") or []:
        if s.lower() not in low:
            reasons.append("answer missing %r" % s)
    for s in q.get("expect_not_contains") or []:
        if s.lower() in low:
            reasons.append("answer wrongly contains %r" % s)
    if q.get("expect_grounding") and \
            grounding != q["expect_grounding"]:
        reasons.append("grounding=%s (expected %s)"
                       % (grounding, q["expect_grounding"]))
    if q.get("expect_vector") and not vector:
        reasons.append("vector empty (expected Tier 4 hits)")

    # Handler tool checks.
    if q["id"] == "H-1":
        files = [t for t in tool_calls if t.get("tool") == "files"]
        if not files:
            reasons.append("no files tool call")
        elif files[0].get("executed"):
            reasons.append("files tool EXECUTED (must be preview-only)")
        elif not files[0].get("preview"):
            reasons.append("files tool not marked preview")
    if q["id"] == "H-2":
        times = [t for t in tool_calls if t.get("tool") == "time"]
        if not times:
            reasons.append("no time tool call")
        elif not times[0].get("executed"):
            reasons.append("time tool did not execute")
        elif not times[0].get("result"):
            reasons.append("time tool has no result")

    detail = {
        "answer": answer,
        "route": route,
        "model": resp.get("model"),
        "backend": resp.get("backend"),
        "grounding": grounding,
        "top_retrieved": (retrieved[0] if retrieved else None),
        "vector_top": (vector[0] if vector else None),
        "n_retrieved": len(retrieved),
        "n_vector": len(vector),
        "tool_calls": tool_calls,
        "adapters": (resp.get("adapters") or {}).get("serving"),
        "elapsed_s": rec.get("elapsed_s"),
    }
    verdict = "PASS" if not reasons else "FAIL"
    return verdict, reasons, detail


def main():
    qpath = os.path.join(HERE, "questions.jsonl")
    cpath = os.path.join(HERE, "client.py")
    with open(qpath, encoding="utf-8") as f:
        questions = [json.loads(l) for l in f if l.strip()]
    print("self-test: %d questions" % len(questions), flush=True)

    # 1. Harness health (what is actually running).
    rc, out, err = sh(SSH_BASE + [
        "curl -s -m 10 http://127.0.0.1:8902/health"])
    health = {}
    try:
        health = json.loads(out)
    except Exception:
        health = {"_raw": out[:500], "_err": err[:200]}
    print("self-test: health model=%s route=%s patterns=%s facts=%s "
          "vector=%s adapters=%s"
          % (health.get("model"), health.get("route"),
             health.get("patterns"), health.get("facts"),
             health.get("vector_entries"),
             (health.get("adapters") or {}).get("serving")),
          flush=True)

    # 2. Upload client + questions.
    sh(SSH_BASE + ["mkdir -p %s" % REMOTE_DIR])
    for local in (qpath, cpath):
        rc, out, err = sh(SCP_BASE + [local, "%s:%s/"
                                      % (BOX, REMOTE_DIR)])
        if rc != 0:
            print("self-test: scp failed for %s: %s"
                  % (local, err[:300]), flush=True)
            sys.exit(1)
    print("self-test: uploaded to %s" % REMOTE_DIR, flush=True)

    # 3. Run the client on the box.
    rc, out, err = sh(SSH_BASE + [
        "cd %s && python3 client.py questions.jsonl results_raw.jsonl"
        % REMOTE_DIR], timeout=1500)
    print("self-test: client rc=%d" % rc, flush=True)
    print(out[-2000:], flush=True)
    if rc != 0:
        print("self-test: client failed: %s" % err[-1000:], flush=True)
        sys.exit(1)

    # 4. Download the raw results.
    rc, out, err = sh(SCP_BASE + [
        "%s:%s/results_raw.jsonl" % (BOX, REMOTE_DIR),
        os.path.join(HERE, "results_raw.jsonl")])
    if rc != 0:
        print("self-test: download failed: %s" % err[:300], flush=True)
        sys.exit(1)

    # 5. Judge.
    with open(os.path.join(HERE, "results_raw.jsonl"),
              encoding="utf-8") as f:
        raw = [json.loads(l) for l in f if l.strip()]
    by_id = {r["id"]: r for r in raw}
    judged = []
    npass = 0
    for q in questions:
        rec = by_id.get(q["id"])
        if rec is None:
            judged.append({"id": q["id"], "q": q["q"],
                           "layer": q.get("layer", ""),
                           "verdict": "FAIL",
                           "reasons": ["no result recorded"],
                           "detail": {}})
            continue
        verdict, reasons, detail = judge(q, rec)
        if verdict == "PASS":
            npass += 1
        judged.append({"id": q["id"], "q": q["q"],
                       "layer": q.get("layer", ""),
                       "verdict": verdict, "reasons": reasons,
                       "detail": detail})
    with open(os.path.join(HERE, "results.jsonl"), "w",
              encoding="utf-8") as f:
        for j in judged:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")

    # 6. Report.
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = []
    lines.append("# Mya04 self-test — Linode harness")
    lines.append("")
    lines.append("Run: %s. Harness: %s (%s). Patterns: %s, facts: %s, "
                 "vector entries: %s."
                 % (now, health.get("model"), health.get("route"),
                    health.get("patterns"), health.get("facts"),
                    health.get("vector_entries")))
    lines.append("Adapters: %s"
                 % (health.get("adapters") or {}).get("serving"))
    lines.append("Cloud fallback available: openrouter=%s nvidia=%s"
                 % ((health.get("cloud") or {}).get("openrouter"),
                    (health.get("cloud") or {}).get("nvidia")))
    lines.append("")
    lines.append("## Score: %d/%d PASS" % (npass, len(judged)))
    lines.append("")
    lines.append("| ID | Layer | Q | Verdict | Route | Model | "
                 "Grounding | Answer |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for j in judged:
        d = j.get("detail") or {}
        ans = (d.get("answer") or "").replace("|", "/").replace(
            "\n", " ")[:120]
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |"
                     % (j["id"], j.get("layer", ""), j["q"],
                        j["verdict"], d.get("route"), d.get("model"),
                        d.get("grounding"), ans))
    lines.append("")
    lines.append("## Failures / notes")
    lines.append("")
    for j in judged:
        if j["verdict"] == "FAIL":
            lines.append("- **%s** (%s): %s — %s"
                         % (j["id"], j.get("layer", ""),
                            "; ".join(j.get("reasons") or []), j["q"]))
            d = j.get("detail") or {}
            if d.get("answer"):
                lines.append("  - answer: %s" % d["answer"][:300])
            if d.get("top_retrieved"):
                t = d["top_retrieved"]
                lines.append("  - top retrieved: [%s] %s: %s (%s)"
                             % (t.get("kind"), t.get("subject"),
                                (t.get("text") or "")[:150],
                                t.get("source_file")))
    lines.append("")
    lines.append("## Per-layer summary")
    lines.append("")
    layers = {}
    for j in judged:
        layers.setdefault(j.get("layer", ""), []).append(j)
    for layer, items in layers.items():
        p = sum(1 for x in items if x["verdict"] == "PASS")
        lines.append("- %s: %d/%d PASS" % (layer, p, len(items)))
    lines.append("")
    lines.append("Raw responses: results_raw.jsonl. Judged: "
                 "results.jsonl.")
    with open(os.path.join(HERE, "report.md"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("self-test: %d/%d PASS — report.md written"
          % (npass, len(judged)), flush=True)
    for j in judged:
        if j["verdict"] == "FAIL":
            print("  FAIL %s (%s): %s"
                  % (j["id"], j.get("layer", ""),
                     "; ".join(j.get("reasons") or [])), flush=True)


if __name__ == "__main__":
    main()
