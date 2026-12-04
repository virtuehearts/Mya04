"""Phase 1: eval cross-check + CETI audit prep for the Fact/QA expansion.

Reads expansion-progress.jsonl (5052 pairs), drops any pair whose norm_q or
content_key matches the held-out eval (researcher-eval-5000.jsonl), using the
SAME norm_q/content_key as gen_driver.py / gen_expansion.py. Then scores every
CETI pair against the facts-bank grounding corpus (same load_bank_facts() as
gen_expansion.py) by content-word overlap and dumps flagged pairs for human
read-through. Writes:
  - eval_drops.jsonl  (dropped pairs + reason)
  - ceti_audit_review.jsonl (every CETI pair with overlap score + best bank entry + flags)
  - phase1_summary.json
Does NOT write the final training file yet.
"""
import json, re, os, collections

BASE = os.path.expanduser("~/workspace/mya04/training/expansion")
EXP = os.path.join(BASE, "expansion-progress.jsonl")
EVAL = os.path.expanduser("~/workspace/mya04/eval/researcher-eval-5000.jsonl")
BANK = os.path.expanduser("~/workspace/mya04/general-domain/facts_bank.json")

STOPWORDS = set("""a an the is are was were be been being what who whom whose when
where why how which that this these those it its of in on at to for with by from
as and or but not no do does did can could will would should may might must
i you he she we they me him her us them my your his her our their mine yours
isnt arent dont doesnt didnt cant couldnt wont wouldnt shouldnt""".split())

def norm_q(q):
    q = (q or "").strip().lower()
    q = re.sub(r"[^a-z0-9 ]+", " ", q)
    return re.sub(r"\s+", " ", q).strip()

def content_key(q):
    words = [w for w in norm_q(q).split() if w not in STOPWORDS and len(w) > 1]
    return tuple(sorted(set(words)))

def content_words(text):
    return set(w for w in norm_q(text).split() if w not in STOPWORDS and len(w) > 1)

def load_bank_facts():
    bank = json.load(open(BANK))
    facts = []
    for topic in ("ceti", "sichi", "darknet", "tts"):
        v = bank.get(topic, {})
        for sk, sv in v.items():
            pats = sv.get("patterns", []) if isinstance(sv, dict) else (sv if isinstance(sv, list) else [])
            for p in pats:
                if ": " in p:
                    q, a = p.split(": ", 1)
                    facts.append((q.strip(), a.strip()))
    return facts

# --- load training pairs ---
pairs = []
with open(EXP) as f:
    for line in f:
        line = line.strip()
        if line:
            pairs.append(json.loads(line))
print(f"loaded {len(pairs)} pairs")
print("per-domain:", dict(collections.Counter(p["domain"] for p in pairs)))

# --- eval cross-check ---
eval_nq, eval_ck = set(), set()
eval_rows = 0
with open(EVAL) as f:
    for line in f:
        line = line.strip()
        if not line:
            continue
        r = json.loads(line)
        eval_rows += 1
        nq = norm_q(r.get("question", ""))
        if nq:
            eval_nq.add(nq)
            eval_ck.add(content_key(nq))
print(f"eval rows: {eval_rows}, eval norm_q: {len(eval_nq)}, eval content_keys: {len(eval_ck)}")

kept, dropped = [], []
for p in pairs:
    nq = norm_q(p["question"])
    ck = content_key(p["question"])
    reason = None
    if nq in eval_nq:
        reason = "eval_norm_q"
    elif ck in eval_ck:
        reason = "eval_content_key"
    if reason:
        dropped.append({**p, "drop_reason": reason})
    else:
        kept.append(p)
print(f"eval cross-check: dropped {len(dropped)} "
      f"({collections.Counter(d['drop_reason'] for d in dropped)}), kept {len(kept)}")
print("dropped per domain:", dict(collections.Counter(d["domain"] for d in dropped)))
with open(os.path.join(BASE, "eval_drops.jsonl"), "w") as f:
    for d in dropped:
        f.write(json.dumps(d) + "\n")

# --- CETI audit prep ---
bank_facts = load_bank_facts()
print(f"bank facts loaded: {len(bank_facts)}")
bank_texts = [(q + " " + a) for q, a in bank_facts]
bank_cw = [content_words(t) for t in bank_texts]

KEYWORDS = ["five tests", "priorities", "signal log", "headscale", "lora retrain"]
ceti = [p for p in kept if p["domain"] == "ceti"]
print(f"CETI pairs after eval drop: {len(ceti)}")
review = []
for p in ceti:
    ans_cw = content_words(p["answer"])
    q_cw = content_words(p["question"])
    # best overlap of the ANSWER against any single bank entry
    best, best_idx = 0.0, -1
    for i, bcw in enumerate(bank_cw):
        if not ans_cw:
            continue
        ov = len(ans_cw & bcw) / len(ans_cw)
        if ov > best:
            best, best_idx = ov, i
    # also overlap of Q+A combined (question may carry the grounding)
    both_cw = ans_cw | q_cw
    best2, best2_idx = 0.0, -1
    for i, bcw in enumerate(bank_cw):
        if not both_cw:
            continue
        ov = len(both_cw & bcw) / len(both_cw)
        if ov > best2:
            best2, best2_idx = ov, i
    text_low = (p["question"] + " " + p["answer"]).lower()
    flags = [k for k in KEYWORDS if k in text_low]
    review.append({
        "question": p["question"], "answer": p["answer"],
        "ans_overlap": round(best, 3), "qa_overlap": round(best2, 3),
        "best_bank": bank_texts[best_idx][:400] if best_idx >= 0 else "",
        "best_bank_qa": bank_texts[best2_idx][:400] if best2_idx >= 0 else "",
        "flags": flags,
    })
review.sort(key=lambda r: (r["ans_overlap"], r["qa_overlap"]))
with open(os.path.join(BASE, "ceti_audit_review.jsonl"), "w") as f:
    for r in review:
        f.write(json.dumps(r) + "\n")
low = [r for r in review if r["ans_overlap"] < 0.5]
flagged = [r for r in review if r["flags"]]
print(f"CETI ans_overlap<0.5: {len(low)}; keyword-flagged: {len(flagged)}")
print("overlap distribution:",
      {t: sum(1 for r in review if r["ans_overlap"] < t) for t in (0.3, 0.5, 0.7, 0.9)})

summary = {
    "total_loaded": len(pairs),
    "per_domain_loaded": dict(collections.Counter(p["domain"] for p in pairs)),
    "eval_rows": eval_rows,
    "eval_dropped": len(dropped),
    "eval_drop_reasons": dict(collections.Counter(d["drop_reason"] for d in dropped)),
    "eval_dropped_per_domain": dict(collections.Counter(d["domain"] for d in dropped)),
    "kept_after_eval": len(kept),
    "kept_per_domain": dict(collections.Counter(p["domain"] for p in kept)),
    "bank_facts": len(bank_facts),
    "ceti_after_eval": len(ceti),
    "ceti_ans_overlap_lt_0.5": len(low),
    "ceti_keyword_flagged": len(flagged),
}
with open(os.path.join(BASE, "phase1_summary.json"), "w") as f:
    json.dump(summary, f, indent=2)
print(json.dumps(summary, indent=2))
