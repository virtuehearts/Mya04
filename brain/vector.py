#!/usr/bin/env python3
"""Tier 4 vector memory for the SICHI / Mya04 harness — stdlib only.

Embeds the local AIML archive (all patterns + all facts) with the
EmbeddingGemma server on 127.0.0.1:11435 (768 dims) and retrieves
the top-k most similar entries for a query by cosine similarity.

  * No new dependency: json / math / urllib only. numpy is NOT
    used even if installed (checked 2026-11-28: not installed).
  * The index is cached to disk (vector_index.json, next to this
    file) so the harness does not re-embed 2,159 entries on every
    start. Load from cache on start; rebuild with --rebuild.
  * Embedding is batched (32 texts per POST), never one POST per
    entry.

Usage:
  python3 vector.py --rebuild          # build (or rebuild) the cache
  python3 vector.py --check            # show cache stats
  python3 vector.py "some query"       # top-5 vector hits for a query
  python3 vector.py "some query" --top-k 3 --min-score 0.3
"""
import json
import math
import os
import sys
from operator import mul
from urllib import request as urlrequest
from urllib.error import URLError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BRAIN_DIR = os.path.join(BASE_DIR, "brain")
CACHE_PATH = os.path.join(BASE_DIR, "vector_index.json")

EMBED_URL = "http://127.0.0.1:11435/v1/embeddings"
EMBED_MODEL = "embeddinggemma"
EMBED_TIMEOUT = 120
BATCH_SIZE = 32
TOP_K = 5
MIN_SCORE = 0.30
DIMS = 768


def embed_texts(texts, batch_size=BATCH_SIZE):
    """Embed a list of texts via the EmbeddingGemma server, in
    batches. Returns a list of embedding vectors (lists of float),
    in the same order as the input. Raises on failure."""
    out = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        body = json.dumps({"input": batch,
                           "model": EMBED_MODEL}).encode("utf-8")
        req = urlrequest.Request(EMBED_URL, data=body,
                                 headers={"Content-Type": "application/json"})
        try:
            with urlrequest.urlopen(req, timeout=EMBED_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except URLError as e:
            raise RuntimeError("embedding server unreachable (%s): %s"
                               % (EMBED_URL, e))
        vecs = [d["embedding"] for d in data["data"]]
        if len(vecs) != len(batch):
            raise RuntimeError("embedding server returned %d vectors "
                               "for %d texts" % (len(vecs), len(batch)))
        out.extend(vecs)
    return out


def fact_text(subj, pred, obj):
    """Render a (subject, predicate, object) fact as a sentence —
    the same rendering router.retrieve() uses, so vector hits and
    Dice hits describe the same fact the same way."""
    return {
        "capital": "%s is the capital of %s." % (obj, subj),
        "currency": "%s uses the %s." % (subj, obj),
        "currency_code": "The currency code of %s is %s." % (subj, obj),
        "region": "%s is in %s." % (subj, obj),
        "population": "The population of %s is %s." % (subj, obj),
        "languages": "%s is spoken in %s." % (obj, subj),
    }.get(pred, "%s %s %s." % (subj, pred, obj))


def build_entries(brain):
    """All archive entries as retrievable items: every AIML pattern
    (template text) and every fact (rendered sentence). Each entry
    carries kind / subject / text / source_file, matching the shape
    router.retrieve() returns (plus a score at query time)."""
    entries = []
    for pat, (text, src) in sorted(brain.patterns.items()):
        if text:
            entries.append({"kind": "pattern", "subject": pat,
                            "text": text, "source_file": src})
    for subj, pred, obj, src in brain.facts:
        entries.append({"kind": "fact", "subject": subj,
                        "text": fact_text(subj, pred, obj),
                        "source_file": src})
    return entries


def build_index(brain_dir=BRAIN_DIR, cache_path=CACHE_PATH,
                batch_size=BATCH_SIZE):
    """Embed every archive entry and write the cache. Returns the
    VectorIndex. Prints progress (one line per 10 batches)."""
    sys.path.insert(0, os.path.abspath(brain_dir))
    import router
    brain = router.get_brain(brain_dir)
    entries = build_entries(brain)
    print("vector: %d patterns + %d facts = %d entries"
          % (len(brain.patterns), len(brain.facts), len(entries)),
          flush=True)
    texts = [e["text"] for e in entries]
    vecs = []
    for i in range(0, len(texts), batch_size):
        vecs.extend(embed_texts(texts[i:i + batch_size], batch_size))
        if (i // batch_size) % 10 == 0:
            print("vector: embedded %d/%d" % (len(vecs), len(texts)),
                  flush=True)
    print("vector: embedded %d/%d" % (len(vecs), len(texts)), flush=True)
    for e, v in zip(entries, vecs):
        if len(v) != DIMS:
            raise RuntimeError("bad embedding dims: %d" % len(v))
        # 4 decimals: halves the cache file, cosine is unaffected
        # at the precision this layer needs.
        e["embedding"] = [round(x, 4) for x in v]
    payload = {"version": 1, "dims": DIMS, "entries": entries}
    tmp = cache_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(payload, f, separators=(",", ":"))
    os.replace(tmp, cache_path)
    print("vector: cache written: %s (%d bytes)"
          % (cache_path, os.path.getsize(cache_path)), flush=True)
    return VectorIndex(entries)


def _cosine(a, b, na, nb):
    if na == 0.0 or nb == 0.0:
        return 0.0
    return sum(map(mul, a, b)) / (na * nb)


class VectorIndex:
    """A loaded vector index: entries + precomputed norms, with a
    top-k cosine search. stdlib only."""

    def __init__(self, entries):
        self.entries = entries
        self.norms = [math.sqrt(sum(map(mul, e["embedding"],
                                        e["embedding"])))
                      for e in entries]

    @classmethod
    def load(cls, cache_path=CACHE_PATH):
        """Load the disk cache. Returns None when the cache is
        missing or unusable (caller runs without vector, or
        rebuilds)."""
        try:
            with open(cache_path) as f:
                payload = json.load(f)
        except (FileNotFoundError, OSError, ValueError):
            return None
        entries = payload.get("entries") or []
        if payload.get("dims") != DIMS or not entries:
            return None
        if any(len(e.get("embedding") or []) != DIMS for e in entries):
            return None
        return cls(entries)

    def __len__(self):
        return len(self.entries)

    def search(self, query, top_k=TOP_K, min_score=MIN_SCORE):
        """Top-k most similar entries for a query. Each hit is
        {kind, subject, text, source_file, score} (cosine)."""
        if not query or not query.strip():
            return []
        (qvec,) = embed_texts([query])
        qn = math.sqrt(sum(map(mul, qvec, qvec)))
        scored = []
        for e, n in zip(self.entries, self.norms):
            s = _cosine(qvec, e["embedding"], qn, n)
            if s >= min_score:
                scored.append((s, e))
        scored.sort(key=lambda t: -t[0])
        return [{"kind": e["kind"], "subject": e["subject"],
                 "text": e["text"], "source_file": e["source_file"],
                 "score": round(s, 4)}
                for s, e in scored[:top_k]]


_INDEX = None


def get_index(cache_path=CACHE_PATH):
    """Lazy singleton: the cached index, or None when no cache."""
    global _INDEX
    if _INDEX is None:
        _INDEX = VectorIndex.load(cache_path)
    return _INDEX


def search(query, top_k=TOP_K, min_score=MIN_SCORE,
           cache_path=CACHE_PATH):
    """Top-k vector hits for a query, [] when the index is down."""
    index = get_index(cache_path)
    if index is None:
        return []
    try:
        return index.search(query, top_k=top_k, min_score=min_score)
    except Exception as e:
        print("vector: search failed: %r" % e, flush=True)
        return []


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Tier 4 vector memory")
    ap.add_argument("query", nargs="?", default=None)
    ap.add_argument("--rebuild", action="store_true",
                    help="rebuild the disk cache from the archive")
    ap.add_argument("--check", action="store_true",
                    help="show cache stats and exit")
    ap.add_argument("--top-k", type=int, default=TOP_K)
    ap.add_argument("--min-score", type=float, default=MIN_SCORE)
    ap.add_argument("--brain-dir", default=BRAIN_DIR)
    ap.add_argument("--cache", default=CACHE_PATH)
    args = ap.parse_args(argv)
    if args.rebuild:
        index = build_index(args.brain_dir, args.cache)
        print("vector: index ready: %d entries" % len(index))
        return 0
    if args.check:
        index = VectorIndex.load(args.cache)
        if index is None:
            print("vector: no usable cache at %s" % args.cache)
            return 1
        kinds = {}
        for e in index.entries:
            kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
        print("vector: %d entries (%s), dims %d, cache %d bytes"
              % (len(index), kinds, DIMS,
                 os.path.getsize(args.cache)))
        return 0
    if args.query:
        hits = search(args.query, top_k=args.top_k,
                      min_score=args.min_score, cache_path=args.cache)
        print("vector: %d hits for %r" % (len(hits), args.query))
        for i, h in enumerate(hits, 1):
            print("  %d. [%.4f] [%s] %s: %s (%s)"
                  % (i, h["score"], h["kind"], h["subject"],
                     h["text"][:160], h["source_file"]))
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
