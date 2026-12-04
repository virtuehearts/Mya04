# Mya04 Knowledge Library

A general-knowledge AIML library for the Mya04 project: the original ALICE AIML set
(AliceBot) plus a directory for newly generated training AIML. This is a **reference
library** — it is not loaded by the live demo and it does not modify the demo archive.

## Source

- **Repository:** https://github.com/drwallace/aiml-en-us-foundation-alice
- **Author:** Richard Wallace / ALICE A.I. Foundation
- **Set:** `aiml-en-us-foundation-alice` — the canonical original ALICE AIML set, 2011
- **Local copy of the source:** `~/workspace/mya04/alicebot/repo/`
- **Contents:** 66 `.aiml` files, **99,524 categories**, ~13 MB

## License — GPL

The AliceBot files are licensed under the **GNU General Public License (GPL)**.
Every file carries this header (verbatim):

> Free software (c) 2011 ALICE A.I. Foundation. This program is open source code
> released under the terms of the GNU General Public License as published by the
> Free Software Foundation.

What that means, plainly:

- The files may be used, copied and redistributed under the GPL's terms.
- They are **not** relicensed here. The license headers are kept intact and the
  files are copied as-is — no edits, no header stripping.
- If this library (or a derivative of it) is shipped inside a product, the GPL
  applies to that derivative: the corresponding source must be made available
  under the GPL, and the GPL notice must travel with it.
- As a **local reference library** — read, studied, and used to inform training-data
  design on this machine — this use is fine. Any future decision to ship AliceBot
  content in a product needs a GPL review first.

## Structure

```
knowledge-library/
├── README.md          # this index
├── INDEX.json         # machine-readable manifest (same per-file table)
├── alicebot/          # the 66 original AliceBot .aiml files, copied as-is
└── generated/         # NEW training AIML files (populated 2026-12-02 by the training
                       # expansion — 7 files, 5,017 categories; see "Generated training AIML" below)
```

## Generated training AIML (2026-12-02)

Populated by the Fact/QA training expansion — the same generation pipeline as
`fact_train.jsonl`, not derived from AliceBot. 7 files, **5,017 categories**.
Source pairs: `~/workspace/mya04/training/expansion/expansion-progress.jsonl`
(5,052 generated); the ChatML training file is
`~/workspace/mya04/training/expansion/fact_train_expansion.jsonl` (5,017 lines).

| File | Categories | Covers |
|---|---|---|
| science.aiml | 811 | General science Q&A |
| history.aiml | 810 | History Q&A |
| geography.aiml | 749 | Geography Q&A |
| literature.aiml | 701 | Literature Q&A |
| technology.aiml | 798 | Technology Q&A |
| everyday.aiml | 705 | Everyday facts Q&A |
| ceti.aiml | 443 | CETI / SICHI / darknet.ca project Q&A, audited against the facts bank |
| **Total** | **5,017** | |

Checks applied before these files landed here (see
`~/workspace/mya04/training/expansion/EXPANSION-REPORT.md`):

- **Eval cross-check:** 32 generated pairs dropped for overlapping the held-out
  eval `~/workspace/mya04/eval/researcher-eval-5000.jsonl` (22 exact normalized
  question, 10 content-key). The eval wins — it is held out.
- **Seen-set verification:** final 5,017 pairs have **0 overlap** with
  `~/workspace/mya04/eval/seen_q.json` (115,109 entries) and `seen_cw.json`
  (88,163 entries), on both normalized question and content key.
- **CETI audit:** every CETI pair scored against the facts bank
  (`~/workspace/mya04/general-domain/facts_bank.json`, 317 grounding facts);
  3 pairs dropped (vacuous/circular answers, one wrongly grouping the Community
  chain under the five tests). The five-tests / ranked-priorities conflation
  found in an earlier probe does **not** appear in the shipped CETI slice.
- **XML verification:** all 7 files parse cleanly (Python `xml.etree`); category
  counts equal the per-domain pair counts exactly; the library copies are
  byte-identical to the expansion originals.

These files are new work from the training pipeline (not AliceBot, not GPL).
Like the rest of this library, they are a reference — not loaded by the live
demo and not a replacement for the demo archive or the Fact LoRA training data.

## Domain breakdown

| Class | Files | Categories | What it is |
|---|---|---|---|
| KNOWLEDGE | 20 | 5,750 | General knowledge: facts about the world (geography, history, science, literature, AI, computers, food, movies, music, religion, sports, biography, politics, money, psychology) |
| PERSONALITY | 18 | 5,512 | Bot identity and conversation: the bot itself, greetings, emotion, humour, gossip, stories, user profile |
| MACHINERY | 25 | 84,774 | Pattern-matching infrastructure, not knowledge: reductions, MindPixel statement sets (mp0–mp6), fallbacks, context handling, update files |
| OTHER | 3 | 3,488 | Does not fit the three classes: mixed catch-all, novelty replies, or an empty file |
| **Total** | **66** | **99,524** | |

Notes on the classification:

- **mp0–mp6 are classed MACHINERY**, not KNOWLEDGE. They are the MindPixel
  commonsense corpus — tens of thousands of declarative statements ('PLUTO IS A
  PLANET', 'EARTH IS ROUND') answered Affirmative/Negative. They *contain* factual
  claims, but structurally they are a statement-verification test set, and several
  entries are deliberately false ('EARTH IS THE CENTER OF THE UNIVERSE',
  'ENGINES ARE MADE OF WOOD'). Do not treat mp0–mp6 as a fact source without
  verification; several answers are wrong by design or by age (Pluto).
- **default.aiml** (4,901 categories) is the fallback/catch-all layer, not knowledge.
- **atomic.aiml** (3,379) is classed OTHER: it is the original 'atomic' core set —
  standalone categories spanning chit-chat, opinion and one-liners with no single domain.
- **inquiry.aiml** is classed PERSONALITY: it drives the bot asking the user profile
  questions ('AGE INQUIRY'), via internal srai calls rather than direct user input.

## Per-file table

| File | Categories | Class | Covers |
|---|---|---|---|
| ai.aiml | 218 | KNOWLEDGE | Artificial intelligence and AIML itself: what AI is, who created AIML, Turing test, chatbots |
| alice.aiml | 206 | PERSONALITY | The bot as ALICE: replies addressed to ALICE by name, ALICE's identity and self-reference |
| astrology.aiml | 13 | KNOWLEDGE | Zodiac signs: what each sign is and means |
| atomic.aiml | 3,379 | OTHER | Mixed general-conversation catch-all: the original 'atomic' standalone categories (chit-chat, opinions, one-liners); no single domain |
| badanswer.aiml | 38 | MACHINERY | Feedback handling: 'bad answer' / 'wrong' corrections, including topic-scoped variants |
| biography.aiml | 549 | KNOWLEDGE | Biographies: 'Who is ...?' for historical figures, authors, scientists, artists, celebrities |
| bot.aiml | 2,951 | PERSONALITY | The bot's own traits and behaviour: 'you are lazy/mad/thinking', bot opinions and comebacks |
| bot_profile.aiml | 43 | PERSONALITY | Bot profile predicates: botmaster, interests, location, bot's name/number |
| client.aiml | 1,103 | PERSONALITY | User profile collection: age + gender patterns ('47 F *', '24 M *') used to set client predicates |
| client_profile.aiml | 135 | PERSONALITY | User profile Q&A: 'my birthday / birthplace / boyfriend / daughter' and other personal details |
| computers.aiml | 138 | KNOWLEDGE | Computers and the internet: the user's computer, hardware, software, being inside a computer |
| continuation.aiml | 2 | MACHINERY | Continuation handling: multi-sentence input split across turns |
| date.aiml | 36 | KNOWLEDGE | Calendar facts: current year, month, day, date questions |
| default.aiml | 4,901 | MACHINERY | Fallback catch-alls: wildcard default responses for unmatched input ('WHAT DO YOUR *', 'THE * IS *') |
| drugs.aiml | 36 | PERSONALITY | Drugs and alcohol: conversational replies about being drunk, stoned, smoking; plus 'what is addiction' (FLAGGED) |
| emotion.aiml | 118 | PERSONALITY | Emotions: replies to 'you are arrogant/jealous/never sad' and other emotional attributions |
| food.aiml | 23 | KNOWLEDGE | Food and drink: what foods are, plus the bot's 'power source' / electricity jokes |
| geography.aiml | 843 | KNOWLEDGE | Geography: countries, states, cities, landmarks, 'what animal is sacred in India' |
| gossip.aiml | 1 | PERSONALITY | Gossip: one large random list of (fictionalised) things other users supposedly said about the bot |
| history.aiml | 10 | KNOWLEDGE | History: American Civil War, 'what is history' (small file, 10 categories) |
| humor.aiml | 44 | PERSONALITY | Humour: jokes and 'what is humour' |
| imponderables.aiml | 1 | PERSONALITY | Imponderables: one large random list of unanswerable questions ('Do fish ever sneeze?') |
| inquiry.aiml | 63 | PERSONALITY | Profile inquiry driver: internal 'AGE INQUIRY / BIRTHDAY INQUIRY' patterns the bot uses to ask the user about themselves |
| interjection.aiml | 1 | PERSONALITY | Interjections: one large random list of filler replies ('OK.', 'Hmm.', 'Wow!') |
| iu.aiml | 2 | MACHINERY | Input-understanding hook: 'YOU *' / 'I *' patterns that push user statements onto the gossip/topic stack |
| knowledge.aiml | 2,037 | KNOWLEDGE | General knowledge Q&A: 'what is melodrama', moon landing, doomsday, mixed trivia and definitions |
| literature.aiml | 35 | KNOWLEDGE | Literature: authors and books ('who wrote Vineland', the Illuminatus! trilogy) |
| loebner10.aiml | 2 | MACHINERY | Loebner Prize 2010 contest harness: NORESP (blank input) and CONNECT (session setup) |
| money.aiml | 33 | KNOWLEDGE | Money and economics: dollars, stock market, interest rates, getting paid |
| movies.aiml | 61 | KNOWLEDGE | Movies: HAL, Yoda, Blade Runner, Dr. Zhivago and other film references |
| mp0.aiml | 7,690 | MACHINERY | MindPixel commonsense corpus, part 0: declarative statements answered Affirmative/Negative ('PLUTO IS A PLANET', 'EARTH IS ROUND') |
| mp1.aiml | 7,519 | MACHINERY | MindPixel commonsense corpus, part 1: declarative statements answered Affirmative/Negative |
| mp2.aiml | 7,466 | MACHINERY | MindPixel commonsense corpus, part 2: declarative statements answered Affirmative/Negative |
| mp3.aiml | 7,455 | MACHINERY | MindPixel commonsense corpus, part 3: declarative statements answered Affirmative/Negative |
| mp4.aiml | 6,748 | MACHINERY | MindPixel commonsense corpus, part 4: declarative statements answered Affirmative/Negative |
| mp5.aiml | 7,188 | MACHINERY | MindPixel commonsense corpus, part 5: declarative statements answered Affirmative/Negative |
| mp6.aiml | 4,077 | MACHINERY | MindPixel commonsense corpus, part 6: declarative statements answered Affirmative/Negative (includes deliberately false statements) |
| music.aiml | 17 | KNOWLEDGE | Music: Beethoven, favourite songs/albums, 'can you play music' |
| numbers.aiml | 109 | OTHER | Bare-number replies: novelty responses to numbers typed alone ('94' -> 'XCIV in Roman numerals') |
| personality.aiml | 66 | PERSONALITY | Personality types: 'what is my personality type/style', likes and dislikes |
| phone.aiml | 0 | OTHER | Empty file: GPL header only, zero categories (placeholder in the original set) |
| pickup.aiml | 2 | PERSONALITY | Pickup lines: random pickup line generator |
| politics.aiml | 24 | KNOWLEDGE | Politics: government, capitalism, communism, Greenpeace |
| primeminister.aiml | 26 | KNOWLEDGE | UK politics, circa 2011: David Cameron, Downing Street, the prime minister (dated) |
| primitive-math.aiml | 27 | MACHINERY | AIML-implemented arithmetic: successor functions and AIMLEQUAL/LEARNEQUAL helpers |
| psychology.aiml | 663 | KNOWLEDGE | Psychology: human behaviour, emotions and mental life (conversational Q&A; see also pyschology.aiml) |
| pyschology.aiml | 663 | KNOWLEDGE | Psychology (misspelled duplicate): byte-identical content to psychology.aiml except the header year (2012 vs 2011) |
| reduction.names.aiml | 5,531 | MACHINERY | Name reductions: 'I AM HAL/JACK/DANI...' mapped to a single handler |
| reduction0.safe.aiml | 5,947 | MACHINERY | Reductions, set 0: input normalisation / rephrasing via srai (the 'safe' reduction set) |
| reduction1.safe.aiml | 5,292 | MACHINERY | Reductions, set 1: input normalisation / rephrasing via srai |
| reduction2.safe.aiml | 3,992 | MACHINERY | Reductions, set 2: input normalisation / rephrasing via srai |
| reduction3.safe.aiml | 4,058 | MACHINERY | Reductions, set 3: input normalisation / rephrasing via srai |
| reduction4.safe.aiml | 4,023 | MACHINERY | Reductions, set 4: input normalisation / rephrasing via srai |
| reductions-update.aiml | 19 | MACHINERY | Reduction updates: additional rephrasing/normalisation rules |
| religion.aiml | 312 | KNOWLEDGE | Religion: God, Christianity, being a god, religious belief |
| salutations.aiml | 117 | PERSONALITY | Greetings and farewells: hello, goodbye, 'hasta la vista' |
| science.aiml | 25 | KNOWLEDGE | Science: thermodynamics, chemistry, wavelengths, carcinogens (small file, 25 categories) |
| sex.aiml | 140 | PERSONALITY | Sex and relationships: conversational replies to sexual propositions and questions (FLAGGED) |
| sports.aiml | 24 | KNOWLEDGE | Sports: baseball, soccer, basketball, skateboarding ('riding fakie') |
| stack.aiml | 6 | MACHINERY | Topic stack: SHOW STACK / POP and random-topic stack operations |
| stories.aiml | 30 | PERSONALITY | Stories: the 'four cultures' / 'one cultures' numbered story sets |
| that.aiml | 1,350 | MACHINERY | Context replies: responses keyed on the bot's previous utterance (<that> context, mostly names) |
| update1.aiml | 1,389 | MACHINERY | General update file: miscellaneous added categories (Three Laws, 'I am on my way', assorted chit-chat) |
| update_mccormick.aiml | 51 | MACHINERY | Update file (McCormick): miscellaneous added categories, incl. bot-identity questions ('what species are you') |
| wallace.aiml | 455 | PERSONALITY | Richard Wallace: 'who is Richard Wallace', 'do you like Dr Wallace', the botmaster |
| xfind.aiml | 1 | MACHINERY | XFIND: single-category hook for external search/find integration |

## Verification

- **XML well-formedness: all 66 files parse cleanly** (Python `xml.etree`, full parse of
  every file, 2026-12-01). No file failed to parse.
- **Category count: 99,524.** That counts every `<category>` element, including the
  34 nested inside `<topic>` blocks (in ai.aiml, alice.aiml, badanswer.aiml,
  primitive-math.aiml and update1.aiml). Counting only top-level categories gives
  99,490 — the 34-topic difference is the whole gap.
- **phone.aiml has 0 categories** — it is a GPL header only, no content. Kept as-is;
  it is part of the original set.
- **pyschology.aiml is a near-duplicate of psychology.aiml** — identical content; the
  only difference is the header (copyright 2012 vs 2011, last-modified 10/5/2012 vs
  10/5/2011). Both are kept as-is; the duplication is the original set's, not ours.
- **Several files are dated 2011.** Facts that have changed since then (e.g. the UK
  prime minister in primeminister.aiml — David Cameron; Pluto's planet status in the
  mp files) are stale. Treat the set as a 2011 snapshot, not current fact.

## Flagged files

Kept as-is (not deleted, not edited) — flagged here so any downstream use is a
deliberate choice:

- **sex.aiml** (140 categories, PERSONALITY) — sexual content: replies to sexual
  propositions and questions ('LET US HAVE SEX', 'YOU ARE HORNY', 'HAVE YOU EVER
  BEEN KISSED'). Conversational/deflective in tone, not explicit, but adult-themed.
- **drugs.aiml** (36 categories, PERSONALITY) — drugs and alcohol: 'HAVE YOU BEEN
  DRUNK / SMOKING / STONED', 'WHAT IS ADDICTION'. Conversational replies; includes
  one definitional entry ('WHAT IS ADDICTION').

Recommendation: exclude both files from any training set aimed at general audiences
or from any demo-facing bundle, unless Jero explicitly approves their inclusion.

## Relation to the demo archive

The live Mya04 demo archive lives at `~/workspace/mya04/brain/` — **478 patterns /
101 files** of CETI cassettes plus `seed.aiml`. It is **separate** from this library
and is **not modified by this work**. Nothing in `alicebot/` is loaded by the demo
runtime, which uses only the local Qwen model on WebGPU with the LoRAs (no cloud API
calls). The AliceBot set is a reference and training-design resource; the demo
archive remains the authoritative served content.

## Relation to the Fact LoRA training data

The Fact LoRA training data is `~/workspace/mya04/training/fact_train.jsonl`
(5,135 lines). The generated AIML in `generated/` is derived from the **same
generation pipeline** as that training data — it is **not** derived from
AliceBot. AliceBot and the generated files are two independent sources that
happen to live in the same library; do not confuse their provenance. The AliceBot
files remain GPL-licensed originals; the generated files are new work from the
training pipeline. The matching ChatML expansion file,
`~/workspace/mya04/training/expansion/fact_train_expansion.jsonl` (5,017 lines,
same system prompt and format as `fact_train.jsonl`), is the Fact v6 append
candidate — it has **not** been appended to `fact_train.jsonl`; that is a
separate later step (append + retrain).

## What this library is not

- Not a fact database: entries are 2011-vintage, some are deliberately false (mp
  files), and conversational replies are persona, not fact.
- Not loaded by any runtime: no demo, harness, or live service reads this directory.
- Not a replacement for the demo archive (`~/workspace/mya04/brain/`) or the Fact
  LoRA training data (`~/workspace/mya04/training/fact_train.jsonl`).

