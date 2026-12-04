#!/usr/bin/env python3
"""Mya04 reference brain/router — stdlib only, deterministic, no model.

Loads the AIML archive under ~/workspace/mya04/brain/ (patterns +
<fact> entries, same parsing approach as the Mya03
gen_lora_data.py: ElementTree, <srai> followed, <random> expanded)
and exposes:

  route(query) -> "fact" | "handler" | "persona"   (router rules v1)
  retrieve(query) -> [{kind, subject, text, source_file}, ...]

Router rules v1: a query asking the agent to DO something (verbs
build/write/create/run/check/search/fetch/calculate/make/edit/
delete/move/list files) -> handler. A fact question about the
archive (what/who/when/where/capital/currency, or matching an AIML
pattern/fact subject) -> fact. Chat/guide (who are you, what is
CETI, why run locally) -> persona. Default: fact first (archive
first), persona as guide fallback.
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

BRAIN_DIR = Path(__file__).resolve().parent
KNOWN_TOOLS = ("shell", "files", "fetch", "browse", "memory",
               "build", "calc", "time", "node", "download")

HANDLER_VERBS = ("build", "write", "create", "run", "check", "search",
                 "fetch", "calculate", "make", "edit", "delete", "move",
                 "list", "compute", "download", "upload", "rename",
                 "copy", "save")
PERSONA_PHRASES = (
    "who are you", "what is your name", "what is ceti", "what is cet1",
    "why run ai locally", "why run locally", "why run it locally",
    "why run ai local", "what can you do", "what else can you do",
    "what else can you do for me", "what else do you do",
    "tell me about yourself",
    "what is darknet.ca", "what is regula core", "what is regula_core",
    "how do i run my own node", "what is this demo", "what is the demo",
    "who is mya", "what is mya", "what is a lora", "how big is the model",
    "is this model censored", "why is the demo called", "what is the memory graph",
    "what is the loebner prize", "who was alice", "what are transformers",
    "what is a bbs", "what was fidonet", "why build a bbs",
)
GREETINGS = ("hello", "hi", "hey", "good morning", "good afternoon",
             "good evening", "how are you", "thank you", "thanks",
             "goodbye", "bye", "good night")
FACT_OPENERS = ("what", "who", "when", "where", "which", "whose",
                "how many", "how much", "how old", "is there", "are there")
PREDICATE_WORDS = ("capital", "currency", "population", "region",
                   "language", "languages", "iso", "code", "title", "website")


def _norm(text):
    return re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).strip()


def _words(text):
    return set(_norm(text).split())


def _dice(a, b):
    if not a or not b:
        return 0.0
    return 2.0 * len(a & b) / (len(a) + len(b))


def _clean(text):
    text = re.sub(r"\(Passage [0-9, ]+\)", "", text or "")
    return re.sub(r"\s+", " ", text).strip()


class Brain:
    """The loaded AIML archive: patterns + facts, with source files."""

    def __init__(self, brain_dir=BRAIN_DIR):
        self.dir = Path(brain_dir)
        self.patterns = {}   # UPPER pattern -> (text, source_file)
        self.facts = []      # (subject, predicate, object, source_file)
        self._load()

    def _load(self):
        cats = []
        for path in sorted(self.dir.rglob("*.aiml")):
            try:
                root = ET.parse(path).getroot()
            except ET.ParseError:
                continue
            rel = str(path.relative_to(self.dir))
            for cat in root.iter("category"):
                pat = cat.findtext("pattern")
                tmpl = cat.find("template")
                if pat and tmpl is not None:
                    cats.append((pat.strip().upper(), tmpl, rel))
            for fact in root.iter("fact"):
                s, p, o = (fact.get("subject"), fact.get("predicate"),
                           fact.get("object"))
                if s and p and o:
                    self.facts.append((s, p, o, rel))
        # Two passes so <srai> targets resolve regardless of file order.
        for pat, tmpl, rel in cats:
            if tmpl.find("srai") is not None:
                continue
            self.patterns[pat] = (self._template(tmpl), rel)
        for pat, tmpl, rel in cats:
            if tmpl.find("srai") is None:
                continue
            text = self._template(tmpl)
            if text:
                self.patterns[pat] = (text, rel)

    def _template(self, tmpl):
        srai = tmpl.find("srai")
        if srai is not None and srai.text:
            hit = self.patterns.get(srai.text.strip().upper())
            return hit[0] if hit else None
        rand = tmpl.find("random")
        if rand is not None:
            opts = [_clean("".join(li.itertext()))
                    for li in rand.findall("li")]
            return opts[0] if opts else None
        return _clean("".join(tmpl.itertext()))

    def __len__(self):
        return len(self.patterns)


_BRAIN = None


def get_brain(brain_dir=BRAIN_DIR):
    global _BRAIN
    if _BRAIN is None or str(_BRAIN.dir) != str(Path(brain_dir)):
        _BRAIN = Brain(brain_dir)
    return _BRAIN


def route(query, brain=None):
    """Router rules v1. Persona phrases first, then action verbs/math,
    then fact questions / archive matches, else fact-first default
    for questions and persona as the guide fallback."""
    q = _norm(query)
    if not q:
        return "persona"
    if q in GREETINGS or any(q.startswith(g + " ") for g in GREETINGS):
        return "persona"
    if any(_norm(p) in q for p in PERSONA_PHRASES):
        return "persona"
    first = q.split()[0]
    if first in HANDLER_VERBS or any(
            re.search(r"\b%s\b" % v, q) for v in HANDLER_VERBS):
        return "handler"
    # Tier 0 math (un-bypassable): _norm() strips + - * / %, so a
    # symbolic operator can never match on the normalized string.
    # Check operators on the RAW (lowercased) query instead, so a
    # bare "12 * 8" (or "12 + 5", "100 / 4", "7 % 3") routes to
    # handler and is Python-computed.
    qraw = query.lower()
    if re.search(r"\d\s*[\+\-\*/%]\s*\d", qraw):
        return "handler"
    if re.search(r"\b(calculate|compute|what is|whats)\b.*\d", q) and \
            re.search(r"\d\s*(%|percent|\+|-|\*|/|x|of)\s*\d|\d+\s*%", qraw):
        return "handler"
    if "what time" in q or "what day is" in q or "current time" in q:
        return "handler"
    if q.startswith(FACT_OPENERS) or any(w in q for w in PREDICATE_WORDS):
        return "fact"
    brain = brain or get_brain()
    if retrieve(query, brain):
        return "fact"
    if query.strip().endswith("?"):
        return "fact"
    return "persona"


def retrieve(query, brain=None, top_n=5):
    """Best local matches: exact pattern, then Dice overlap on
    patterns, then fact subjects named in the query (predicate
    keywords boost the matching predicate)."""
    brain = brain or get_brain()
    qwords = _words(query)
    qnorm = _norm(query)
    scored = []
    for pat, (text, src) in brain.patterns.items():
        pwords = _words(pat)
        score = _dice(qwords, pwords)
        if _norm(pat) == qnorm:
            score = 1.0
        elif pwords and pwords <= qwords:
            score = max(score, 0.9)
        if score > 0.3:
            scored.append((score, {"kind": "pattern", "subject": pat,
                                   "text": text, "source_file": src}))
    for subj, pred, obj, src in brain.facts:
        swords = _words(subj)
        if not swords or not swords <= qwords:
            continue
        score = 0.7
        if pred in qnorm or (pred.rstrip("s") in qnorm):
            score = 0.95
        text = {"capital": "%s is the capital of %s." % (obj, subj),
                "currency": "%s uses the %s." % (subj, obj),
                "currency_code": "The currency code of %s is %s." % (subj, obj),
                "region": "%s is in %s." % (subj, pred and obj),
                "population": "The population of %s is %s." % (subj, obj),
                "languages": "%s is spoken in %s." % (obj, subj),
                }.get(pred, "%s %s %s." % (subj, pred, obj))
        scored.append((score, {"kind": "fact", "subject": subj,
                               "text": text, "source_file": src}))
    scored.sort(key=lambda s: -s[0])
    return [item for _, item in scored[:top_n]]


def main(argv):
    brain = get_brain()
    print("brain: %d patterns, %d facts, %d files"
          % (len(brain.patterns), len(brain.facts),
             len(list(brain.dir.rglob('*.aiml')))))
    for query in argv[1:] or ["What is the capital of France?"]:
        print("Q: %s\n  route: %s" % (query, route(query, brain)))
        for hit in retrieve(query, brain):
            print("  - [%s] %s: %s (%s)" % (hit["kind"], hit["subject"],
                                            hit["text"], hit["source_file"]))


if __name__ == "__main__":
    main(sys.argv)
