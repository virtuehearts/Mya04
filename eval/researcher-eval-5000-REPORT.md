# Researcher Eval 5000 — Mya04 held-out benchmark

**File:** `researcher-eval-5000.jsonl` (5,000 lines, one JSON object per line:
`{"question": ..., "answer": ..., "domain": ...}`)

**Built:** 2026-12-02 (03:54–07:27 UTC) · **Status: VERIFIED — 0 overlap with any training data**

This is a HELD-OUT evaluation set: for testing the Mya04 brain only, never
training data. It must never be merged into the general-domain bank, the Fact
training data, or any LoRA training run.

## Per-domain counts (total 5,000)

| Domain | Count |
|---|---|
| science | 700 |
| history | 600 |
| geography | 600 |
| math | 500 |
| literature | 500 |
| technology | 600 |
| everyday_facts | 600 |
| reasoning | 500 |
| ceti_project | 400 |
| **Total** | **5,000** |

Answers are concise (mean 1.73 words, max 11 words): a short fact, name,
number, or yes/no — built for exact/contains scoring. Mean question length
13.08 words.

## Generation

- **Math (500) and reasoning (500): generated programmatically, exact.**
  Math: arithmetic, percentages, unit conversions, squares/roots, simple
  algebra, averages, area/perimeter, powers, GCD — all computed in Python,
  answers exact. Reasoning: arithmetic/geometric/square number sequences with
  multi-digit terms and syllogisms with invented category names — all
  deterministic, one definite answer.
- **Other 4,000: AMD API, model DeepSeek-V4.1-Flash**, 25 pairs/call,
  temperature 0.95, ≥7.5 s between calls (shared 20 req/min cap).
  172 successful generation calls.
- **ceti_project (400): grounded ONLY in real project facts** from
  `~/workspace/mya04/general-domain/facts_bank.json` (CETI, darknet.ca,
  SICHI, Mya04, PocketTTS/Mya-03) — 10 sampled facts per call, prompt
  forbids inventing dates, names, numbers, or capabilities.
- General-knowledge domains were generated from the model's own knowledge,
  with a prompt rule requiring one objectively verifiable factual answer,
  a distinguishing detail in every question, and no invented facts.

### Model saga (why V4.1-Flash, not the specified V4-Flash)

The specified model could not be used — AMD was degraded all night:

- **DeepSeek-V4-Flash: 503s deterministically at a ~60 s wall** on every
  substantive generation call (a 20-token probe works; 25–100-pair calls
  503 after ~61 s). Same outage that stopped general-domain Stage 2.
- **Gemma-4-31B-IT: worked briefly, then 503'd 7× consecutively**
  (04:22–04:31, zero accepted). Qwen3.8-27B also 503s.
- **MiniCPM5-2B: 7× faster but FABRICATED answers** — invented Nobel
  winners for 2026–2032, invented song titles, vague "a few dollars"
  answers. All 91 of its entries were deleted from the file.
- **DeepSeek-V4.1-Flash: verified working** (25 pairs in ~22 s, correct
  and well-phrased) and used for all 4,000 AMD-generated questions.
  Intermittent 503s still occurred (59 failed calls in the log, all
  retried); the generator retries after 30 s.

## Dedup (held-out guarantee)

Same normalization as `general-domain/gen_driver.py` and
`eval/build_seen.py`:

- `norm_q`: lowercase, non-alphanumerics → space, collapse whitespace.
- `content_key`: sorted tuple of non-stopword content words (len > 1).

A candidate is **rejected** if its `norm_q` is in `seen_q` OR its
`content_key` is in `seen_cw`, or if it duplicates an already-accepted eval
question by the same check. At least 2 content words required.

Seen set (built 2026-12-02, `seen_q.json` / `seen_cw.json`):

- 115,109 normalized questions, 88,163 content-word keys, covering:
  Fact training data (5,135), general-domain bank (23,908 incl. the 5,000
  file and 18,908 progress), AliceBot AIML patterns (99,341), demo archive
  patterns (478).

### Rejection counts (cumulative, all generation runs)

| Rule | Rejected |
|---|---|
| `norm_q` in seen set | 39 |
| `content_key` in seen set | 7 |
| internal duplicate `norm_q` | 664 * |
| internal duplicate `content_key` | 16 |
| too few content words (< 2) | 38 |
| invalid (empty/missing field) | 6 |
| bad answer (vague / >12 words / meta-language / personal-pronoun question) | 28 |

\* 636 of the 664 internal-`norm_q` rejections are an artifact, not real
candidates: on every resume the programmatic reasoning generator re-ran
with the same seed and re-proposed the sequences/syllogisms already
accepted, which were then (correctly) rejected as internal duplicates.
Genuine AMD-candidate rejections ≈ 162. The low seen-set collision counts
(39 + 7) reflect the prompt rule requiring a distinguishing detail in
every question.

### Final verification (re-run over the finished file)

Run with `verify_eval.py`. Result **PASS**:

- 5,000 rows, per-domain counts exactly as specified above
- 0 bad-format rows (every entry has a non-empty question, a concise
  answer ≤ 12 words, and a valid domain)
- 0 internal duplicates (norm_q and content_key)
- **0 overlap with `seen_q` and 0 overlap with `seen_cw`**

## Spot-check accuracy (answer correctness)

**Main sample: 167/180 judged CORRECT = 92.8%** (Gemma-4-31B-IT judge,
stratified random sample of 200; 20 went unjudged because two judge calls
hit AMD 503s and were skipped — the estimate is over the 180 judged).

Per-domain (judged):

| Domain | Correct |
|---|---|
| science | 22/25 = 88.0% |
| history | 21/24 = 87.5% |
| geography | 21/23 = 91.3% |
| math | 18/19 = 94.7% |
| literature | 16/17 = 94.1% |
| technology | 20/20 = 100% |
| everyday_facts | 18/20 = 90.0% |
| reasoning | 17/17 = 100% |
| ceti_project | 14/15 = 93.3% |

**No domain is below 85%.** Weakest: history (87.5%) and science (88.0%).

### What the judge's "WRONG" verdicts actually were

Manual review of all 13 WRONG verdicts: several were **judge errors**
(e.g. average of 55/26/69 = 50 marked wrong; the 1926 Balfour Declaration
confused with the 1917 one; Yungas and the 2-year car-seat rule marked
wrong though correct). Genuine defects found were fixed — see below.

### Repair pass (after the spot-check)

A full-file scan found a systematic **V4.1-Flash tokenization glitch**:
occasional stray CJK fragments and mangled tokens in generated text
(e.g. `186Pu3`, `192A6`, `name的第一个`, `4 to Pokémon 5 months`,
`Clause  quem 8`). All occurrences were found by pattern scan:

- **18 rows fixed in place** (glitch fragment replaced with the intended
  text, e.g. `186Pu3` → `1863`, `201缔约国3` → `2013`; two wrong answers
  corrected: MLB trophy `World Series` → `Commissioner's Trophy`;
  moon-orbit circularization `Tidal locking` → `Tidal circularization`).
- **6 rows dropped** as unrecoverable or wrong: a truncated question
  ("In which satirical novel by TA?" / "Pass"), two meta-leakage questions
  (model's self-correction written into the question), the emperor-penguin
  colony (answer wrong/ambiguous), the "host range" virus term (wrong),
  the Viking king "the Good" 995–1000 (wrong epithet).
- **6 replacements generated** with the same model + dedup. One further
  fix after re-judging: a "first Unix in C" claim reworded to drop "first"
  (ambiguous).
- **Targeted re-judge of the 29 repaired/replacement rows: 25/29 CORRECT.**
  Of the 4 WRONG, 3 were judge errors on inspection (Kotlin's lead
  designer Andrey Breslav; the 1926 Balfour Declaration; A Doll's House
  1879 followed by Ghosts 1881 — the judge's own reason confirmed the
  answer) and 1 was the Unix wording above, fixed.
- Final `verify_eval.py` re-run after all repairs: **PASS, 0 overlap**.

Caveat: the spot-check is a sample, and the judge is itself an AMD model —
a small number of imperfect items may remain (in particular a few
history/science items where the judge and the generator disagreed). The
92.8% estimate should be read as "about 93%, weakest in history/science",
not as a guarantee on every row.

## How to score it

Each line: `{"question": ..., "answer": ..., "domain": ...}`.

Suggested scoring (per question):

1. Get the model's answer (free-form or short-answer prompt).
2. Normalize both expected and model answer the same way as the dedup
   (`norm_q` normalization: lowercase, non-alphanumerics → space,
   collapse whitespace).
3. **Exact match** on the normalized strings, OR **contains match** if the
   normalized expected answer appears as a substring of the normalized
   model answer (use contains for numeric/date answers with units, exact
   for yes/no).
4. Score per domain and overall; report accuracy per domain — the
   per-domain counts are fixed, so domain accuracies are comparable.

Notes for scorers:

- Math and reasoning answers are exact by construction (programmatic).
- Yes/no answers: score exact only ("yes"/"no").
- ceti_project answers are grounded in the facts bank as of 2026-12-02;
  if project facts change, re-check that slice before re-using it.
- Do NOT train on this file. Any future training run must re-run the
  dedup check in `verify_eval.py` against the seen set first.

## Reproduce / extend

- Generator: `eval_gen.py` (checkpoints to the .jsonl + `eval_gen_state.json`
  after every batch; resume by re-running).
- Verifier: `verify_eval.py` — format + internal dedup + seen-set overlap.
- Judge: `judge_eval.py` (Gemma-4-31B-IT, stratified ~200 sample,
  checkpoints to `eval_judge.jsonl`); `judge_repairs.py` (targeted re-judge
  of repaired rows).
- Build log: `eval_gen.log`. Judge log: `eval_judge_run.log`.
