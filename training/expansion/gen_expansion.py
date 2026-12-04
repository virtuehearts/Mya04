#!/usr/bin/env python3
"""Expand Fact training data (~5,000 pairs) + AIML, via AMD DeepSeek-V4.1-Flash.
Dedup against shared seen sets (seen_q / seen_cw) + internal dedup.
Checkpoints after EVERY batch to expansion-progress.jsonl.
Rate limit: >=8s between API calls (shared 20 req/min cap).
Switched 2026-12-02 from V4-Flash: V4-Flash 503s deterministically at a ~60s
wall even at 15 pairs/call; V4.1-Flash did 20 pairs in 33.3s with no failure.
"""
import json, os, re, sys, time, random, traceback
sys.path.insert(0, os.path.expanduser("~/workspace"))
import amd_api

BASE = os.path.expanduser("~/workspace/mya04/training/expansion")
PROGRESS = os.path.join(BASE, "expansion-progress.jsonl")
STATE = os.path.join(BASE, "expansion-state.json")
LOG = os.path.join(BASE, "gen_expansion.log")
BANK = os.path.expanduser("~/workspace/mya04/general-domain/facts_bank.json")
SEEN_Q = os.path.expanduser("~/workspace/mya04/eval/seen_q.json")
SEEN_CW = os.path.expanduser("~/workspace/mya04/eval/seen_cw.json")
FACT_TRAIN = os.path.expanduser("~/workspace/mya04/training/fact_train.jsonl")

MODEL = "DeepSeek-V4.1-Flash"
MIN_INTERVAL = 8.0
MAX_TOKENS = 3700
REQ_PER_CALL = 25
MAX_CALLS_PER_DOMAIN = 70

TARGETS = {
    "science": 800, "history": 800, "geography": 750, "literature": 700,
    "technology": 800, "everyday": 700, "ceti": 450,
}

SUBTOPICS = {
    "science": ["physics", "chemistry", "biology", "astronomy", "earth science",
        "medicine and the human body", "mathematics", "ecology", "genetics",
        "energy", "climate science", "geology", "neuroscience", "materials science",
        "oceanography", "evolution", "the scientific method", "famous scientists"],
    "history": ["ancient civilizations", "ancient Rome", "ancient Egypt", "medieval Europe",
        "the Renaissance", "the World Wars", "revolutions", "great empires",
        "age of exploration", "the Cold War", "the Industrial Revolution", "the space race",
        "civil rights movements", "monarchs and dynasties", "archaeology", "trade routes",
        "ancient Greece", "colonial history"],
    "geography": ["countries and capitals", "rivers", "mountains", "deserts", "oceans and seas",
        "islands", "climate zones", "famous landmarks", "borders", "major cities",
        "lakes", "volcanoes", "forests", "time zones", "maps and cartography",
        "peninsulas and straits", "waterfalls"],
    "literature": ["classic novels", "poetry", "playwrights and drama", "famous authors",
        "literary movements", "famous books and their authors", "short stories",
        "epic poems", "science fiction literature", "fantasy literature",
        "Nobel laureates in literature", "childrens literature", "mythology in literature",
        "essays and nonfiction", "Shakespeare"],
    "technology": ["computers and hardware", "the internet", "programming languages",
        "artificial intelligence", "robotics", "smartphones", "cybersecurity",
        "data and databases", "cloud computing", "software", "computer networks",
        "space technology", "biotechnology", "transport technology", "video games",
        "operating systems", "encryption"],
    "everyday": ["cooking and food", "health and the body", "household tips",
        "money and finance basics", "weather", "sports", "animals", "plants and gardening",
        "driving and transport", "first aid", "cleaning", "time and calendars",
        "measurements and units", "everyday science", "music and instruments",
        "clothing and textiles"],
    "ceti": ["what is CETI", "CETI local-first design", "CETI five tests",
        "CETI brain tiers", "CETI node network", "CETI regula_core",
        "CETI Community chain", "CETI BLOCK 4 anchor", "CETI persona",
        "CETI all-layers-reason", "CETI vs cloud AI", "CETI Hub",
        "CETI identity and signing", "CETI memory and vector store",
        "CETI history", "what is SICHI", "SICHI engine", "Mya04 demo",
        "SICHI six tabs", "SICHI Tier 0 math", "SICHI Tier 1 facts",
        "SICHI Tier 2 AIML", "SICHI Tier 5b", "SICHI LoRA adapters",
        "SICHI WebGPU", "SICHI voice and Speak", "what is darknet.ca",
        "darknet.ca history", "what is a darknet", "darknet vs deep web",
        "Tor and onion routing", "BBS history", "what is a BBS",
        "running a BBS", "modems and dial-up", "demoscene", "hacker culture",
        "Fidonet", "Usenet", "darknet.ca services", "ceti.darknet.ca",
        "Mya03 demo", "what is TTS", "how TTS works", "PocketTTS",
        "Mya-03 voice", "voice cloning", "TTS bridge", "in-browser TTS"],
}

STOPWORDS = set("""a an the is are was were be been being what who whom whose when
where why how which that this these those it its of in on at to for with by from
as and or but not no do does did can could will would should may might must
i you he she we they me him her us them my your his her our their mine yours
isnt arent dont doesnt didnt cant couldnt wont wouldnt shouldnt""".split())

def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG, "a") as f:
        f.write(line + "\n")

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
    return m.group(1)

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

def extract_pairs(text):
    """Parse model JSON output robustly."""
    if not text:
        return []
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
    except Exception:
        m = re.search(r"\{.*\}", s, re.S)
        if not m:
            return []
        try:
            obj = json.loads(m.group(0))
        except Exception:
            return []
    if isinstance(obj, dict):
        pairs = obj.get("pairs") or obj.get("data") or obj.get("questions") or []
    elif isinstance(obj, list):
        pairs = obj
    else:
        pairs = []
    out = []
    for p in pairs:
        if isinstance(p, dict):
            q = (p.get("question") or p.get("q") or "").strip()
            a = (p.get("answer") or p.get("a") or "").strip()
            if q and a:
                out.append((q, a))
    return out

def main():
    random.seed(20261201)
    seen_q = set(json.load(open(SEEN_Q)))
    seen_cw = set(tuple(s.split()) for s in json.load(open(SEEN_CW)))
    log(f"loaded seen_q={len(seen_q)} seen_cw={len(seen_cw)}")
    sysp = system_prompt()
    log(f"system prompt len={len(sysp)} chars; starts: {sysp[:60]!r}")

    # resume state
    counts = {d: 0 for d in TARGETS}
    rej = {"seen_q": 0, "seen_cw": 0, "internal_q": 0, "internal_cw": 0,
           "pattern_dup": 0, "few_content_words": 0, "too_short": 0,
           "bad_format": 0, "ceti_ungrounded": 0}
    internal_q, internal_cw, internal_pat = set(), set(), set()
    if os.path.exists(PROGRESS):
        with open(PROGRESS) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                q, a, d = r.get("question", ""), r.get("answer", ""), r.get("domain")
                if d not in counts or not q:
                    continue
                nq = norm_q(q)
                internal_q.add(nq); internal_cw.add(content_key(q))
                internal_pat.add(aiml_pattern(q))
                counts[d] += 1
        log(f"resumed: counts={counts} total={sum(counts.values())}")
    if os.path.exists(STATE):
        try:
            old = json.load(open(STATE))
            rej.update(old.get("rejections", {}))
        except Exception:
            pass

    bank_facts = load_bank_facts()
    log(f"bank facts loaded: {len(bank_facts)}")
    last_call = 0.0
    prog_f = open(PROGRESS, "a")

    def save_state():
        with open(STATE, "w") as f:
            json.dump({"counts": counts, "total": sum(counts.values()),
                       "rejections": rej,
                       "model": MODEL}, f, indent=2)

    def call_model(prompt):
        nonlocal last_call
        wait = MIN_INTERVAL - (time.time() - last_call)
        if wait > 0:
            time.sleep(wait)
        last_call = time.time()
        return amd_api.chat(prompt, model=MODEL, max_tokens=MAX_TOKENS,
                            temperature=0.9, json_object=True)

    def gen_prompt(domain, focus):
        base = (
            f"Generate {REQ_PER_CALL} diverse, factual question-and-answer pairs "
            f"about {domain} (focus subtopics: {', '.join(focus)}). "
            "Each question must be a single clear factual question a person might ask. "
            "Each answer must be a concise factual answer of 1-3 sentences, plain and direct, "
            "no meta-language (never start with 'As an AI' or similar), no hedging. "
            "Vary the questions widely within the subtopics; do not repeat the same fact twice "
            "with different wording. Do not ask about current events after 2026. "
            "Return ONLY a JSON object: {\"pairs\": [{\"question\": \"...\", \"answer\": \"...\"}, ...]}."
        )
        return base

    def ceti_prompt(focus_facts, focus):
        facts_txt = "\n".join(f"- {q}: {a}" for q, a in focus_facts)
        return (
            "You are writing training Q&A pairs about the CETI project, the SICHI/Mya04 demo, "
            "darknet.ca, BBS history, and PocketTTS voice cloning. "
            "Base EVERY pair ONLY on the facts below. Do not invent project facts, dates, names, "
            "or numbers that are not in these facts. You may rephrase the questions in your own "
            "words, but each answer must be fully supported by the fact it comes from.\n"
            f"Focus subtopics: {', '.join(focus)}.\n"
            "Facts:\n" + facts_txt + "\n"
            f"Generate {REQ_PER_CALL} diverse pairs. Each answer 1-3 sentences, plain and direct, "
            "no meta-language. Do not repeat the same fact twice with different wording. "
            "Return ONLY a JSON object: {\"pairs\": [{\"question\": \"...\", \"answer\": \"...\"}, ...]}."
        )

    for domain, target in TARGETS.items():
        calls = 0
        subs = SUBTOPICS[domain]
        random.shuffle(subs)
        sub_idx = 0
        while counts[domain] < target and calls < MAX_CALLS_PER_DOMAIN:
            focus = [subs[(sub_idx + i) % len(subs)] for i in range(3)]
            sub_idx += 3
            # Retry transient 5xx (AMD has flaky 503 windows) with escalating
            # waits; a failed attempt does NOT consume the call budget.
            raw, pairs = None, []
            for attempt in range(3):
                try:
                    if domain == "ceti":
                        facts = random.sample(bank_facts, min(18, len(bank_facts)))
                        prompt = ceti_prompt(facts, focus)
                    else:
                        prompt = gen_prompt(domain, focus)
                    raw = call_model(prompt)
                    pairs = extract_pairs(raw)
                    if not pairs:
                        raise RuntimeError("empty parse from model output")
                    break
                except Exception as e:
                    log(f"[{domain}] attempt {attempt+1}/3 FAILED: {e}")
                    traceback.print_exc()
                    if attempt < 2:
                        time.sleep(20 * (attempt + 1) + 25 * attempt)  # 20, 65s
            if not pairs:
                log(f"[{domain}] batch aborted after retries; moving on")
                calls += 1
                continue
            calls += 1
            added = 0
            for q, a in pairs:
                if len(q) < 8 or len(a) < 8:
                    rej["too_short"] += 1; continue
                nq = norm_q(q)
                ck = content_key(q)
                if len(ck) < 2:
                    rej["few_content_words"] += 1; continue
                if nq in seen_q:
                    rej["seen_q"] += 1; continue
                if ck in seen_cw:
                    rej["seen_cw"] += 1; continue
                if nq in internal_q:
                    rej["internal_q"] += 1; continue
                if ck in internal_cw:
                    rej["internal_cw"] += 1; continue
                pat = aiml_pattern(q)
                if not pat or pat in internal_pat:
                    rej["pattern_dup"] += 1; continue
                internal_q.add(nq); internal_cw.add(ck); internal_pat.add(pat)
                prog_f.write(json.dumps({"question": q, "answer": a,
                                         "domain": domain}) + "\n")
                counts[domain] += 1
                added += 1
            prog_f.flush()
            save_state()
            log(f"[{domain}] call {calls}: got {len(pairs)}, added {added}, "
                f"total {counts[domain]}/{target}")
        log(f"[{domain}] DONE: {counts[domain]}/{target} after {calls} calls")

    prog_f.close()
    save_state()
    log(f"ALL DONE: total={sum(counts.values())} counts={counts} rej={rej}")

if __name__ == "__main__":
    main()
