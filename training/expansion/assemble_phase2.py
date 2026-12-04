"""Phase 2: final assembly of the Fact/QA training expansion.

Inputs: expansion-progress.jsonl, eval_drops.jsonl (phase 1), CETI audit drops.
Outputs:
  - fact_train_expansion.jsonl (ChatML, same system prompt + format as fact_train.jsonl)
  - aiml/<domain>.aiml (one per domain, valid AIML 1.0 XML)
  - copies into ~/workspace/mya04/knowledge-library/generated/
  - phase2_summary.json
Verifies: seen-set 0 overlap, XML parse + category counts, ChatML format match.
"""
import json, re, os, collections, shutil
import xml.etree.ElementTree as ET

BASE = os.path.expanduser("~/workspace/mya04/training/expansion")
EXP = os.path.join(BASE, "expansion-progress.jsonl")
EVAL_DROPS = os.path.join(BASE, "eval_drops.jsonl")
FACT_TRAIN = os.path.expanduser("~/workspace/mya04/training/fact_train.jsonl")
SEEN_Q = os.path.expanduser("~/workspace/mya04/eval/seen_q.json")
SEEN_CW = os.path.expanduser("~/workspace/mya04/eval/seen_cw.json")
AIML_DIR = os.path.join(BASE, "aiml")
LIB_GEN = os.path.expanduser("~/workspace/mya04/knowledge-library/generated")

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

def aiml_pattern(q):
    q = (q or "").upper()
    q = re.sub(r"[^A-Z0-9 ]+", " ", q)
    return re.sub(r"\s+", " ", q).strip()

def system_prompt():
    with open(FACT_TRAIN) as f:
        first = json.loads(f.readline())
    t = first["text"]
    m = re.search(r"<\|im_start\|>system\n(.*?)<\|im_end\|>", t, re.S)
    return m.group(1), first["text"]

# --- CETI audit drops (read-through verdicts, 2026-12-02) ---
CETI_DROPS = {
    "What is SICHI in the Mya04 demo?": "vacuous/circular answer; no bank definition of SICHI",
    "What is the SICHI engine in the Mya04 demo?": "vacuous/circular answer; 'engine' not grounded in bank",
    "What does the CETI Community chain refer to?": "circular answer; wrongly groups Community chain under the five tests",
}

# --- load pairs, apply eval drops + CETI drops ---
pairs = [json.loads(l) for l in open(EXP) if l.strip()]
eval_dropped = {json.loads(l)["question"] for l in open(EVAL_DROPS) if l.strip()}
# eval drops keyed by (question, domain) to be safe; questions are unique here
eval_drop_set = set()
for l in open(EVAL_DROPS):
    if l.strip():
        d = json.loads(l)
        eval_drop_set.add((d["question"], d["domain"]))

kept, n_eval_drop, n_ceti_drop = [], 0, 0
ceti_drop_detail = []
for p in pairs:
    if (p["question"], p["domain"]) in eval_drop_set:
        n_eval_drop += 1
        continue
    if p["domain"] == "ceti" and p["question"] in CETI_DROPS:
        n_ceti_drop += 1
        ceti_drop_detail.append({"question": p["question"], "answer": p["answer"],
                                 "reason": CETI_DROPS[p["question"]]})
        continue
    kept.append(p)
print(f"loaded {len(pairs)}; eval drops {n_eval_drop}; CETI audit drops {n_ceti_drop}; kept {len(kept)}")
print("kept per domain:", dict(collections.Counter(p["domain"] for p in kept)))
assert n_eval_drop == 32, f"expected 32 eval drops, got {n_eval_drop}"
assert n_ceti_drop == 3, f"expected 3 CETI drops, got {n_ceti_drop}"

# --- seen-set verification (must be 0) ---
seen_q = set(json.load(open(SEEN_Q)))
seen_cw_raw = json.load(open(SEEN_CW))
# seen_cw.json stores content keys as joined strings? inspect element type
sample = next(iter(seen_cw_raw)) if seen_cw_raw else ""
print(f"seen_q: {len(seen_q)} entries; seen_cw: {len(seen_cw_raw)} entries; sample cw element: {sample!r}")
seen_cw = set()
for e in seen_cw_raw:
    if isinstance(e, list):
        seen_cw.add(tuple(e))
    elif isinstance(e, str):
        seen_cw.add(tuple(sorted(set(e.split()))))
    else:
        seen_cw.add(e)
q_hits = [p for p in kept if norm_q(p["question"]) in seen_q]
cw_hits = [p for p in kept if content_key(p["question"]) in seen_cw]
print(f"seen-set verification: norm_q hits={len(q_hits)}, content_key hits={len(cw_hits)}")
assert not q_hits and not cw_hits, "SEEN OVERLAP FOUND"

# --- ChatML training file ---
sys_prompt, first_ref = system_prompt()
def chatml(q, a):
    return ("<|im_start|>system\n" + sys_prompt + "<|im_end|>\n"
            "<|im_start|>user\n" + q + "<|im_end|>\n"
            "<|im_start|>assistant\n" + a + "<|im_end|>")
# format check: rebuild first fact_train line's template shape and compare structure
ref_q = "Which country has the ISO alpha-3 code NIC?"
ref_a = "Nicaragua."
assert chatml(ref_q, ref_a) == first_ref, "ChatML format does not match fact_train.jsonl"
print("ChatML format verified byte-identical in structure to fact_train.jsonl")

out_path = os.path.join(BASE, "fact_train_expansion.jsonl")
with open(out_path, "w") as f:
    for p in kept:
        f.write(json.dumps({"text": chatml(p["question"], p["answer"])}) + "\n")
print(f"wrote {out_path} ({len(kept)} lines)")

# --- AIML files ---
os.makedirs(AIML_DIR, exist_ok=True)
by_domain = collections.defaultdict(list)
for p in kept:
    by_domain[p["domain"]].append(p)

aiml_counts = {}
for domain in sorted(by_domain):
    rows = by_domain[domain]
    seen_pat = set()
    cats = []
    dup = 0
    for p in rows:
        pat = aiml_pattern(p["question"])
        if not pat:
            dup += 1
            continue
        if pat in seen_pat:
            dup += 1
            continue
        seen_pat.add(pat)
        cats.append((pat, p["answer"]))
    root = ET.Element("aiml", {"version": "1.0"})
    cmt = ET.Comment(
        f" Generated training AIML — Mya04 Fact/QA expansion, domain {domain}. "
        f"{len(cats)} categories. Generated 2026-12-02 by DeepSeek-V4.1-Flash via AMD TokenLab; "
        f"cross-checked against the held-out eval (no overlap) and the seen set. "
        f"NOT part of the AliceBot set; not loaded by the live demo.")
    root.append(cmt)
    for pat, ans in cats:
        cat = ET.SubElement(root, "category")
        pe = ET.SubElement(cat, "pattern")
        pe.text = pat
        te = ET.SubElement(cat, "template")
        te.text = ans
    tree = ET.ElementTree(root)
    ET.indent(tree, space="  ")
    path = os.path.join(AIML_DIR, f"{domain}.aiml")
    with open(path, "wb") as f:
        f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
        tree.write(f, encoding="utf-8", xml_declaration=False)
    # parse-verify
    parsed = ET.parse(path)
    n_cat = len(parsed.getroot().findall("category"))
    assert n_cat == len(cats), f"{domain}: parsed {n_cat} != built {len(cats)}"
    aiml_counts[domain] = n_cat
    print(f"aiml {domain}: {n_cat} categories, {dup} pattern dups skipped -> {path}")
assert sum(aiml_counts.values()) == len(kept), "AIML total != kept total"

# --- copy into knowledge library ---
os.makedirs(LIB_GEN, exist_ok=True)
for domain in sorted(aiml_counts):
    shutil.copy2(os.path.join(AIML_DIR, f"{domain}.aiml"),
                 os.path.join(LIB_GEN, f"{domain}.aiml"))
print(f"copied {len(aiml_counts)} AIML files to {LIB_GEN}")

summary = {
    "total_loaded": len(pairs),
    "eval_dropped": n_eval_drop,
    "ceti_audit_dropped": n_ceti_drop,
    "ceti_drop_detail": ceti_drop_detail,
    "final_total": len(kept),
    "final_per_domain": dict(collections.Counter(p["domain"] for p in kept)),
    "seen_q_hits": len(q_hits),
    "seen_cw_hits": len(cw_hits),
    "aiml_categories": aiml_counts,
    "aiml_total": sum(aiml_counts.values()),
}
with open(os.path.join(BASE, "phase2_summary.json"), "w") as f:
    json.dump(summary, f, indent=2)
print(json.dumps(summary, indent=2))
