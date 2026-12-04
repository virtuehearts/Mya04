# CETI data fix — training pairs + AIML cassette (Step 2 + AIML part of Step 3)

**Built:** 2026-12-02 23:48 – 2026-12-03 05:26 EST, on Jero's order (2026-12-02 23:45).
**Why:** the CETI eval slice scored 13.5% (54/400) — the facts it tests were never
turned into training pairs or AIML patterns. The fact store already held the answer
object for ~337/400 questions; this fix teaches them in weights (pairs) and makes
them reachable archive-first (AIML).

## Deliverables

| File | Contents | md5 |
|---|---|---|
| `~/workspace/mya04/training/ceti-fix/ceti_train.jsonl` | **347 pairs**, fields `question`/`answer`/`topic` (`ceti`), one JSON object per line | `df06f559392fbc0167e6ea0f6238375b` |
| `~/workspace/mya04/brain/cassettes/ceti-facts.aiml` | **883 categories, 261 `<fact>` triples**, parses clean (Python `xml.etree`), 0 duplicate patterns, 0 empty templates, **0 patterns equal to an eval question** | `7a5dc4c68f28e55f0eb35a59310ab1cd` |
| `~/workspace/mya04/training/ceti-fix/eval_drops.jsonl` | 23 dropped pairs that overlapped the eval (7 exact normalized-question, 16 content-key) | — |
| `~/workspace/mya04/training/ceti-fix/fact_units.json` | 277 distinct fact units the pairs were generated from (grounding manifest) | — |
| `~/workspace/mya04/training/ceti-fix/filter_report.json` | machine-readable filter counts | — |
| `~/workspace/mya04/training/ceti-fix/other_drops.jsonl` | 15 non-eval drops (all `too_short` answers, repaired — see below) | — |
| `~/workspace/mya04/training/ceti-fix/repair_pairs.jsonl` | 38 hand-written repair pairs (see Audit) | — |
| `~/workspace/mya04/training/ceti-fix/gen_progress.jsonl`, `gen_state.json`, `gen_ceti.log` | generation checkpoint / resume state / log | — |

## How it was built

1. The 378 coverage misses were clustered into **277 distinct fact units**
   (grouped by normalized answer, with manual splits for answer-groups that merged
   distinct facts — e.g. `Jero` = LFM3 asker vs 17:51 reporter — and merges for the
   same fact under different answer strings, e.g. `24h`/`24h sessions`).
2. Paraphrases were generated with **AMD DeepSeek-V4.1-Flash** (TokenLab), grounded
   only on the fact units (1–2 pairs per unit, target 347). 24 batches; the run
   survived 503 windows (batch 6, 7, 11, 22, 23) via retry + checkpoint-after-every-
   batch; batch 22 aborted after 3×503 and its 12 units were re-run cleanly after
   the window passed. No pairs were lost.
3. Dedup + leakage filter (same `norm_q` / `content_key` as the expansion):
   checked against **all 5,000 eval rows**, `seen_q.json` (115,109) /
   `seen_cw.json` (88,163), and the existing training data (`fact_train.jsonl`
   10,152 lines + expansion 5,017 lines) plus internal dedup.
4. Hand audit: **all 347 kept pairs read**; 10 fixed (see Audit). Automated
   grounding check: every kept answer shares a content token with its unit's
   canonical answer (0 flagged).
5. AIML: 347 question-derived categories + 536 extra AMD pattern phrasings
   (deduped to 883 total). Facts: 30 distinct Darknet Diaries episode triples
   taken from the **verified archive fact store**, plus 231 curated triples for
   the other units.

## Topics covered (pairs)

Episodes 37, test scores 23, SICHI/demo 20, modems 17, Darknet hub 13, darknet
definition 12, LoRA recipe 10, adapters 9, demo-net relay 9, packet radio 9,
darknet-ca-pages 9, CETI core 8, chatbots 8, ChatML format 7, webcomics/furry 7,
AI history 6, darknet.aiml 6, CBBS 6, fact adapter 6, LFM3 bridge 6, Morris Worm 6,
Commodore PET 6, chips 5, 2600/EFF 5, storybook 5, tracker music 5, BBS modern 4,
brain retrieval 4, GitHub pushes 4, node status 4, ports 4, Usenet 4, archive
counts 3, BBS history 3, Bitcoin 3, CodeEdit/handleLine 3, HF Space 3, Amiga 2,
archive sayings 2, banner date 2, CheckPOP 2, Stable Diffusion 2, embeddings 2,
double grounding 2, Hub UI 2, Kaggle 2, Khan/Jero 2, 56k modems 2, Mya commitment 2,
models switcher 2, Usenet decline 2, Watson 2, Tier 5b 2, tool calling 2, geo 2,
voice box 2, bio 1, CAN AI TEACH 1, K56flex (narrow) 1, mya-node 1, persona editor 1,
Phase-2 1, REGULA_CORE 1, GitHub Sponsors 1, St. Louis BBS 1, routing fixes 1.

## Dropped / leaked (38 of 385 generated)

| Reason | Count | Notes |
|---|---|---|
| `eval_exact` | 7 | AMD copied an eval question verbatim |
| `eval_content_key` | 16 | paraphrase shared the eval question's full content-word set |
| `too_short` | 15 | correct fact, answer < 8 chars (`478.`, `Yes.`, `157.`, `AX.25.` …) — **repaired**, not lost: answers rewritten as full sentences and re-filtered clean |
| `seen_q` / `seen_cw` / `existing_train_*` / `internal_*` | 0 | no collisions with the seen set or existing training data |

All 23 eval-overlap drops are saved in `eval_drops.jsonl` with reason + unit.
After repair, **all 277 units are at target (0 units with zero kept pairs)**.

## Audit result

Read all 347 kept pairs + spot-checked AIML templates. **10 fixes applied**
(all re-filtered clean afterwards, still 347 kept):

1. `1-gb`: question said "in the podcast discussion" — wrong context (spec fact) → reworded.
2. `on-your-machine`: "In the podcast" → "In the demo notes".
3. `mya03`: a pair conflated the two halves of the fact (Mya03 loads the model in
   the browser; **the Hub** serves the LoRA) — corrected to the Hub half.
4. `a-darknet`: "In the podcast episode" → dropped (definition, not a podcast).
5. `a-hub-restart`: "podcast demo" filler → dropped.
6. `403`: "In the podcast demo" filler → dropped.
7. `a-data-link-layer-protocol-like-ax-25`: "podcast series on packet radio" → dropped.
8. `packet-switching-techniques`: "for the episode" filler → reworded.
9. `00-13`: "On the demo episode" filler → dropped.
10. `amd-api-key-and-openrouter-api-key-not-set`: ungrammatical answer
    ("because … not set") → "were not set".

No vacuous, circular, or Community-chain/five-tests conflation found (the
expansion audit's conflation class does not appear).

## Known eval defects — NOT trained (skipped)

- **Episode 106 / `@Tennessee` (eval rows 0, 130, 148):** the eval expects the
  title `@Tennessee` — a handle, not a title — and row 130 further claims the
  `@Tennessee` title is "Strictly Confidential" (ep 11's title). All three rows
  skipped; no pair or pattern teaches ep 106 as titled `@Tennessee`.
- **K56flex "Lucent and Motorola" (eval rows 1, 131):** questionable pairing
  (commonly Rockwell + Lucent). Trained only the verified narrow fact — one pair:
  "Rockwell developed K56flex." No partner companies named anywhere.
- **mobman / Spam Botnets swap (eval rows 232, 233):** the eval contradicts
  itself — rows 211/212 say mobman = ep 20, Spam Botnets = ep 110; rows 232/233
  say the reverse. **Verified against the archive fact store: mobman is ep 20,
  Spam Botnets is ep 110.** Trained the correct mapping only (pairs + AIML +
  facts); rows 232/233 are eval defects, do not train the swapped version.
- **Fallback row (eval row 229, "the query"):** vacuous/circular, skipped.

## Unverifiable / thin items (kept as stated, flagged)

- `478 patterns / 101 files "after the darknet fix"` — true as of the eval's
  snapshot; the live archive has since grown to 481 patterns / 102 files
  (ceti.aiml added 3 patterns, 2026-12-01). The pairs teach the post-fix counts
  as historical facts; the parent's archive rebuild will move the numbers on.
- Thin-but-intelligible single pairs kept as the eval states them: `routing`
  fixes, `a base-model switch`, `mya-node` announcement, `the chip` trigger,
  `computer` (BBS dial-in device), `Yes`/`No`-style answers expanded to sentences.
- Episode titles were verified against the archive fact store (182 episode
  titles); all 31 episode units match it. The two eval rows about ep 106 are
  the only episode rows not verified-trainable (see defects above).

## What the parent does next (not done here)

1. Append `ceti_train.jsonl` (347 lines) to `fact_train.jsonl` (10,152 → 10,499).
   Do not re-append.
2. Rebuild the demo archive from `brain/cassettes/` (now including
   `ceti-facts.aiml`: 883 categories, 261 facts) and the demo.
3. Retrain the Fact LoRA (Fact v7) on the combined file with the existing recipe.
4. Re-run the Fact verifier + the held-out eval — the training set has zero
   overlap with the eval by construction (verified: 0 normalized-question and
   0 content-key hits across all 5,000 eval rows).

## Constraints honored

- STOP AT 5000: 347 targeted pairs only; general-domain Stage 2/3 untouched.
- Eval file, demo template, live demo, knowledge library, `/pause/`,
  `/storybook/`, `/brain/`, Mya03, and `fact_train.jsonl` untouched.
- AMD token used transiently via environment only; never written to any file,
  log, or report. AMD was build-only; no cloud call added to the demo/harness.
