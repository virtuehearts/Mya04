# Mya04

**darknets.ca labs Agent with trained AIML engine.**

Mya04 is the SICHI engine behind [CETI](https://ceti.darknet.ca/): a local-first
agent that runs entirely on your own hardware. No cloud API calls at runtime —
the base model ([Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B)) runs in
the browser on WebGPU, with four task-specific LoRA adapters loaded on demand,
and every question is answered from local knowledge first.

- **Live demo:** https://ceti.darknet.ca/mya04/
- **Project home:** https://ceti.darknet.ca/
- **CETI node page (new):** https://ceti.darknet.ca/ceti-node/
- **Blog post (new):** https://ceti.darknet.ca/blog/mya04/
- **Hugging Face Space:** https://huggingface.co/spaces/virtuehearts/mya04-sichi
  (a second Space is being published alongside this repo)

## What it is

Mya04 answers in layers, cheapest first — **all-layers-reason**:

1. **Tier 0 — math, computed in Python**, never by the model.
2. **Tier 1 — facts** from a local fact store (1,956 facts).
3. **Tier 2 — AIML exact match** against a trained archive: **1,364 patterns /
   103 files**. When the archive answers exactly, the model call is skipped.
4. **Tier 3 — lexicon** (WordNet / Moby).
5. **Tier 4 — vector memory** over the local store.
6. **Tier 5b — grounded "I don't know"**: when local knowledge has no answer,
   the model may answer from its own knowledge, labelled
   `local-model-ungrounded` and never written into vector memory.

The four LoRA adapters are relays, not the brain: **Fact**, **Handler**
(tool calls), **Persona**, and **CodeEdit**. Weights live on Hugging Face
(adapter-only, no merged models):

- Fact: https://huggingface.co/virtuehearts/ceti-mya04-fact-lora
- Handler: https://huggingface.co/virtuehearts/ceti-mya04-handler-lora
- Persona: https://huggingface.co/virtuehearts/ceti-mya04-persona-lora
- CodeEdit: https://huggingface.co/virtuehearts/ceti-mya04-codeedit-lora

Per-response voice uses in-browser PocketTTS (Mya-03 voice). Session state
(chat, sources, reasoning, active tab) persists locally for 50 turns.

## Repo layout

| Path | Contents |
|---|---|
| `demo/` | Reproducible demo source: `index.template.html`, `build_merged.py`, and the `verify_*.py` scripts |
| `brain/` | The AIML archive: `cassettes/` (36 AIML files), compiled `archive.json` (1,364 patterns, 1,956 facts), `router.py`, `vector.py` |
| `training/` | `fact_train.jsonl` (10,499 lines), `expansion/` (5,017-line expansion + AIML), `ceti-fix/` (the CETI data fix) |
| `eval/` | Held-out 5,000-question eval set + full report — **never train on this** |
| `knowledge-library/` | AliceBot (66 files, 99,524 categories, GPL) + 7 generated AIML files (5,017 categories) |
| `self-test/` | Linode self-test harness, questions, results, report |
| `kaggle/` | LoRA training notebooks (`.ipynb` only — no adapter outputs) |
| `docs/images/` | Screenshots of the live demo (phone + desktop, chat + about) |

No model weights are in this repo — no GGUF, `.safetensors`, `.bin`, `.pt`,
or `.onnx` files, no `kaggle/output/`, no `models/`. See `.gitignore`.

## Eval results (honest scores)

Read these carefully: the 33.7% below is the **bare Fact v6 adapter alone**,
scored without the archive. The live system answers from the archive first,
so the system's score on the same questions is higher — but that system-level
number has not been measured, and we do not claim it here.

### Held-out 5,000-question eval — Fact v6, bare LoRA

**33.7% overall (1,685 / 5,000).** Eval set verified clean: zero overlap with
any training data, ~93% spot-check accuracy (see `eval/researcher-eval-5000-REPORT.md`).

| Domain | Score |
|---|---|
| Math | 59.2% |
| Reasoning | 54.6% |
| Science | 46.3% |
| Geography | 31.2% |
| Technology | 30.7% |
| Everyday | 26.0% |
| History | 21.0% |
| Literature | 17.0% |
| CETI | 13.5% |

The CETI slice is the adapter's weakest because CETI facts live in the
archive, not in the adapter — which is exactly what the CETI data fix below
addresses at the system level.

### The CETI data fix

Archive-first CETI coverage went from **5.5% (22/400) → 91% (364/400)** by
putting the CETI facts into the archive the system checks before the model.
Archive now: **1,364 patterns / 103 files, 1,956 facts**. Details in
`training/ceti-fix/REPORT.md`.

A Fact v7 retrain is queued on Kaggle to fold the fix into the adapter. **No
v7 score is claimed here — it has not run yet.**

### Other checks

- **Linode self-test: 26/26 PASS** (24/26 genuinely correct; see
  `self-test/report.md`). Run 2026-12-03, base Qwen3.5-0.8B + Fact v6 LoRA.
- **Fact 20-test: v6 19/20** (v5 was 20/20 — phrasing drift, not knowledge loss).
- **Handler v7: 20/20** (tool-only and full).

### What is NOT claimed

- No Fact v7 scores (not run yet).
- The 33.7% is the bare adapter's score, not the system's.
- The demo has **not** had a live phone pass yet — phone fit still needs
  verification on a real phone.

## Reproduce the demo

```bash
python3 demo/build_merged.py
```

This injects `brain/archive.json` into `demo/index.template.html` and writes
the single self-contained `index.html` (the same file served at
https://ceti.darknet.ca/mya04/). It asserts 1,364 patterns and 1,956 facts.
The `demo/verify_*.py` scripts are the checks run against the demo during
development (fit, session persistence, Tier 5b, LoRA load/unload, and more).

To retrain a LoRA, open the matching notebook in `kaggle/` on Kaggle
(adapter-only outputs; see the notebooks for the exact datasets in
`training/`).

## License

Code in this repo is MIT (see `LICENSE`). The AliceBot AIML files in
`knowledge-library/alicebot/` are GPL (ALICE A.I. Foundation, 2011) — their
license headers are kept intact and they are not relicensed here; see
`knowledge-library/README.md` for the full note.
