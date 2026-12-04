#!/usr/bin/env python3
"""Mya04 self-test client — runs ON the Linode box.

Reads questions.jsonl, POSTs each question to the local harness
API (http://127.0.0.1:8902/chat), and writes results_raw.jsonl
(one JSON object per question: the question + the raw harness
response + timing + HTTP status). Stdlib only.

Usage (on the box):
    python3 client.py questions.jsonl results_raw.jsonl

A short delay between requests keeps us well under the harness
rate limit (30 req / 10 min) and gives the model room to answer.
"""
import json
import sys
import time
import urllib.request
import urllib.error

API_URL = "http://127.0.0.1:8902/chat"
DELAY_S = 3.0
TIMEOUT_S = 180


def post_question(message):
    body = json.dumps({"message": message}).encode("utf-8")
    req = urllib.request.Request(
        API_URL, data=body,
        headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return resp.status, data, time.time() - t0, None
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read().decode("utf-8"))
        except Exception:
            data = {"error": "http %d" % e.code}
        return e.code, data, time.time() - t0, "http_error"
    except Exception as e:
        return 0, {"error": repr(e)}, time.time() - t0, "exception"


def main():
    qpath = sys.argv[1] if len(sys.argv) > 1 else "questions.jsonl"
    opath = sys.argv[2] if len(sys.argv) > 2 else "results_raw.jsonl"
    with open(qpath, "r", encoding="utf-8") as f:
        questions = [json.loads(line) for line in f if line.strip()]
    print("client: %d questions, delay %.1fs, timeout %ds"
          % (len(questions), DELAY_S, TIMEOUT_S), flush=True)
    with open(opath, "w", encoding="utf-8") as out:
        for i, q in enumerate(questions):
            status, data, elapsed, err = post_question(q["q"])
            rec = {
                "id": q["id"],
                "q": q["q"],
                "layer": q.get("layer", ""),
                "http_status": status,
                "elapsed_s": round(elapsed, 1),
                "error": err,
                "response": data,
            }
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            route = (data.get("route") if isinstance(data, dict)
                     else "?")
            model = (data.get("model") if isinstance(data, dict)
                     else "?")
            print("client: [%d/%d] %s route=%s model=%s %.1fs"
                  % (i + 1, len(questions), q["id"], route, model,
                     elapsed), flush=True)
            if i < len(questions) - 1:
                time.sleep(DELAY_S)
    print("client: DONE, wrote %s" % opath, flush=True)


if __name__ == "__main__":
    main()
