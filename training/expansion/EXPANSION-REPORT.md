# Fact/QA Training Expansion — Report

**Generated:** 2026-12-02, ~04:27–11:21 UTC (~7 hours, incl. two VM-reboot restarts)
**Generator:** `~/workspace/mya04/training/expansion/gen_expansion.py`
**Generation model:** DeepSeek-V4.1-Flash via AMD TokenLab (`api.tokenlab.amd.com`),
25 pairs/call, 8 s minimum interval, 3 retries per batch on 5xx.
**Assembled:** 2026-12-02 ~11:24 UTC by the monitor coordinator.

## Final counts

| Domain | Target | Generated | Eval-dropped | CETI-audit-dropped | **Shipped** |
|---|---|---|---|---|---|
| science | 800 | 817 | 6 | — | **811** |
| history | 800 | 812 | 2 | — | **810** |
| geography | 750 | 752 | 3 | — | **749** |
| literature | 700 | 703 | 2 | — | **701** |
| technology | 800 | 805 | 7 | — | **798** |
| everyday | 700 | 713 | 8 | — | **705** |
| ceti | 450 | 450 | 4 | 3 | **443** |
| **Total** | **5,000** | **5,052** | **32** | **3** | **5,017** |

## Deliverables

- **ChatML training file:** `~/workspace/mya04/training/expansion/fact_train_expansion.jsonl`
  — 5,017 lines, 4,107,078 bytes, md5 `dc0c8f578932c494ced0e05475a74abe`.
  Same system prompt (verbatim) and same `<|im_start|>` ChatML format as
  `fact_train.jsonl`; format verified byte-identical in structure against the
  first line of `fact_train.jsonl`. **Not** appended to `fact_train.jsonl` —
  that append + retrain is the later Fact v6 step.
- **AIML files:** `~/workspace/mya04/training/expansion/aiml/<domain>.aiml`
  — one per domain, AIML 1.0, `<pattern>QUESTION IN CAPS</pattern>` +
  `<template>answer</template>`. All 7 files parse cleanly (Python `xml.etree`);
  category counts equal the per-domain shipped pair counts exactly
  (443–811 per file, 5,017 total); 0 duplicate patterns.
- **Library copies:** `~/workspace/mya04/knowledge-library/generated/*.aiml`
  — byte-identical to the expansion originals. Library `README.md` (generated
  section) and `INDEX.json` (`generated` manifest) updated.

## Dedup rejections during generation

From `expansion-state.json` (final). The generator deduped every candidate
against the seen set and against its own internal set, per batch:

| Reason | Count |
|---|---|
| seen_q (question already in seen set) | 192 |
| seen_cw (content key already in seen set) | 108 |
| internal_q (duplicate question within this run) | 1,481 |
| internal_cw (duplicate content key within this run) | 241 |
| pattern_dup (duplicate AIML pattern) | 0 |
| few_content_words (< 2 content words) | 142 |
| too_short (question or answer < 8 chars) | 13 |
| bad_format | 0 |
| ceti_ungrounded | 0 (no post-generation grounding gate ran — see CETI audit) |

## Eval cross-check (mandatory, eval wins)

Held-out eval: `~/workspace/mya04/eval/researcher-eval-5000.jsonl` (5,000 rows;
domains math 500, reasoning 500, science 700, history 600, geography 600,
literature 500, technology 600, everyday_facts 600, ceti_project 400).

- Method: same `norm_q` / `content_key` normalization as
  `~/workspace/mya04/general-domain/gen_driver.py` (lowercase, strip
  non-alphanumerics, stopword removal, sorted content-word tuple).
- **Dropped 32 pairs:** 22 exact normalized-question matches, 10 content-key
  matches. Per domain: science 6, history 2, geography 3, literature 2,
  technology 7, everyday 8, ceti 4. Dropped pairs saved to `eval_drops.jsonl`.
- The eval is held out: no shipped training pair matches any eval entry on
  either key.

## Seen-set verification

Final 5,017 pairs re-checked against `~/workspace/mya04/eval/seen_q.json`
(115,109 entries) and `seen_cw.json` (88,163 entries):

- **Normalized-question hits: 0. Content-key hits: 0.**

## CETI audit

The CETI slice (450 generated → 446 after eval drop) was audited against the
facts bank `~/workspace/mya04/general-domain/facts_bank.json` — the same 317
grounding facts the generator fed the model (`load_bank_facts()`: topics ceti,
sichi, darknet, tts). Method: content-word overlap of each answer against the
best-matching bank entry, plus a full read-through of all 7 pairs with
answer-overlap < 0.5, all 12 pairs whose answers mention "five tests",
"priorities", "signal log", "Headscale", or "LoRA retrain", and a scan of the
22 pairs in the 0.5–0.7 overlap band (39 pairs read in total).

**Dropped 3, fixed 0:**

1. "What is SICHI in the Mya04 demo?" — vacuous/circular answer; the bank
   contains no definition of SICHI ("SICHI is a key concept in the SICHI/Mya04
   demo, alongside the CETI five tests and the CETI Community chain").
2. "What is the SICHI engine in the Mya04 demo?" — vacuous/circular answer;
   "engine" is not grounded in the bank.
3. "What does the CETI Community chain refer to?" — circular answer that
   wrongly groups the Community chain under the five tests (the exact
   conflation class flagged in the probe).

**Kept, verified grounded:**

- All 5 pairs mentioning the ranked priorities / signal log / Headscale /
  LoRA retrain keep them **separate** from the five tests and match the bank's
  proposal sentence verbatim ("sealed signal log first, then Headscale
  transport, then Fact/Handler LoRA retrain"). **The probe conflation — the
  five tests being the ranked-priorities list — does not appear in any shipped
  CETI pair.**
- The four-parts pairs match the bank verbatim (Part II = CETI Five Tests
  expanded + living agent).
- LoRA-adapter pairs match the bank's adapter-manager material (fact adapter
  resident by default / most-used, other three rotate under LRU; router sends
  fact questions to the fact adapter).
- The handler-score pair (4/10 AMD stand-in, real Handler v4 10/10) matches
  the bank's first-full-run sentence verbatim.
- The ceti.darknet.ca pair's core claim (the CETI project's domain, home of
  the demo) is bank-grounded; the remaining low-overlap CETI pairs were all
  read and are consistent with bank material (local archive / tools / speak /
  remember, PocketTTS bridge, Qwen3.5-0.8B + four LoRA relays + AIML archive,
  BLOCK 4 anchor = first-day page on the VPS).

**Shipped CETI slice: 443 pairs.**

## Generation run notes

- Rate: ~6–18 pairs/min, slowed by frequent AMD HTTP 503 windows (158 log
  lines mention 503) and one 429 capacity error; the 3-attempt retry loop
  absorbed them — no batch was lost to 503s.
- **Two VM reboots killed the generator mid-run** (~05:22 UTC and ~09:30 UTC;
  a third reboot hit at ~11:22 UTC, after the 11:21:50 ALL DONE). It was
  restarted from the checkpoint each time (PIDs 1690, then 1369) with the same
  command and AMD key via environment only; no pairs were lost (checkpoint
  after every batch; resume totals matched: 1,008 then 3,828).
- Monitoring: 15–20 min poll cycle; totals recorded each check
  (384 → 573 → 842 → 1,008 → 1,374 → 1,579 → 1,868 → 2,066 → 2,260 → 2,535 →
  2,773 → 2,951 → 3,160 → 3,397 → 3,611 → 3,797 → 3,828 → 4,062 → 4,191 →
  4,359 → 4,557 → 4,850 → 5,052).

## Format notes

- ChatML: `{"text": "<|im_start|>system\n{sys}<|im_end|>\n<|im_start|>user\n{Q}<|im_end|>\n<|im_start|>assistant\n{A}<|im_end|>"}` — identical
  shape to `fact_train.jsonl`. System prompt is the Khan persona prompt from
  `fact_train.jsonl` line 1, extracted programmatically, not retyped.
- AIML: `<?xml version="1.0" encoding="UTF-8"?>`, `<aiml version="1.0">`,
  patterns are `aiml_pattern()` (uppercase, non-`[A-Z0-9 ]` → space,
  whitespace-collapsed) — the same function the generator used for its
  internal dedup, so patterns are unique per file by construction (verified:
  0 dups). Templates carry the answer text verbatim (XML-escaped).

## Readiness for Fact v6 (append + retrain)

**Ready.** `fact_train_expansion.jsonl` (5,017 lines) is the append candidate:

1. Append it to `fact_train.jsonl` (5,135 lines → 10,152 lines). Do not
   re-append — the file is a standalone snapshot; appending twice would
   duplicate all 5,017 pairs.
2. Retrain the Fact LoRA on the combined file with the existing v5 recipe.
3. Re-run the Fact verifier (v5 scored 20/20) and the held-out eval
   (`researcher-eval-5000.jsonl`, 5,000 rows) — the training set has zero
   overlap with it by construction, so the eval stays honest.

Caveats:

- The CETI slice is bank-audited, but the six general domains were **not**
  individually fact-checked — they passed the generator's dedup + seen-set
  filters only. Spot-check general-domain answers before treating v6 as
  ground truth on any specific topic.
- The generator's `ceti_ungrounded` gate never fired (0) because no
  post-generation grounding check ran in the loop; the audit above is what
  covered that gap, for the CETI slice only.
- `fact_train.jsonl` was **not** modified by this work (still 5,135 lines).
  The live demo / demo archive (`~/workspace/mya04/brain/`) was not touched.
