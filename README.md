<p align="center">
  <img src="docs/artwork/beta16_mya_banner.webp" alt="Mya at the JERO-NODE CORE terminal wall — the CETI family of experiments" width="960">
</p>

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

## Screenshots

Fresh from the live demo (2026-12-16) — archive-first answers with
their sources named:

![Chat on a phone — "Tell me about CETI" answered from the archive, source named](docs/images/mya04-phone-chat.png)

![Chat on desktop — "The capital of Barbados is Bridgetown," source named](docs/images/mya04-desktop-chat.png)

![About on a phone](docs/images/mya04-phone-about.png)

![About on desktop](docs/images/mya04-desktop-about.png)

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

## Proof of work — eval results (honest scores)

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

- **Self-test harness: 26/26 PASS** — run 2026-12-03 (24/26
  genuinely correct; `self-test/report.md`) and re-run 2026-12-16
  after the harness rebuild, again 26/26
  (`self-test/report-2026-12-16.md`). Base Qwen3.5-0.8B + Fact v6 LoRA.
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

## The CETI family of experiments

<p align="center">
  <img src="docs/artwork/ceti-family.webp" alt="Mya before the infinite mirrors at the JERO-NODE CORE — the CETI family" width="720">
</p>

<p align="center"><em>The CETI family — Mya before the infinite mirrors at the JERO-NODE CORE. Artwork produced with a custom model via MGPU.</em></p>

CETI is built by **darknet.ca labs** — the lab behind darknet.ca, running since 2002. The lab's home is **[darknet.ca](https://darknet.ca)** (and **[labs.darknet.ca](https://labs.darknet.ca)**), and CETI lives at **[ceti.darknet.ca](https://ceti.darknet.ca)** — the CETI page, the [donate page](https://ceti.darknet.ca/donate.html), and the [infrastructure page](https://ceti.darknet.ca/infrastructure).

One substrate runs through the whole family: **regula_core** — a secp256k1 node identity (`identity.dat`) and a signed, hash-chained ledger with 64-block checkpoints. The same identity and ledger format carries across every chamber below, so a story sealed in one verifies in another.

- **[ceti-node](https://github.com/virtuehearts/ceti-node)** — the sovereign local-first agent node: Hub, Mya agent, Community chain, discovery network, and the CETI code engineering console.
- **[Jero Terminal](https://github.com/virtuehearts/jero-terminal)** · [play it](https://ceti.darknet.ca/jero-terminal/) — a 14-day-locked terminal story where Mya guides Jero through five endings; every run seals on regula_core.
- **[StoryBlocks](https://github.com/virtuehearts/StoryBlocks)** · [open it](https://ceti.darknet.ca/storyblocks/) — a self-hosted story engine that seals every story block on the same signed ledger, with a branch map of your choices.
- **[ceti-homelab / plantlab](https://github.com/virtuehearts/ceti-homelab)** · [visit the greenhouse](https://ceti.darknet.ca/plantlab/) — Mission CETI: Keeping Jero's Plants Alive — a living greenhouse simulation with a visual-novel custodian and a proof-of-work page.
- **HiveMind // SEAR** — the memory chamber: portable EMU capsules, a local model kept to typed slots, code reconstructed from approved templates and sealed on regula_core. Proven 2026-12-17: 96 checks, byte-identical reconstruction, zero generated source tokens. · [repo](https://github.com/virtuehearts/HiveMind)
- **[Mya04](https://github.com/virtuehearts/Mya04)** (this repo) · [try the demo](https://ceti.darknet.ca/mya04/) — the SICHI browser agent: a 1,364-pattern AIML archive with local Qwen + LoRAs, running entirely in your browser.
- **[Labs](https://labs.darknet.ca)** — the CETI family showcase: the six chambers, the artwork, and a live regula_core terminal demo.
- **[Reiki](https://reiki.darknet.ca)** — a healing-room visual novel where Mya receives a five-chapter session, sealed on regula_core; the real Toronto practice is linked from its footer.
- **[ceti.darknet.ca](https://ceti.darknet.ca)** · [ceti-node page](https://ceti.darknet.ca/ceti-node/) · [donate](https://ceti.darknet.ca/donate.html) — the hub for the whole family, and how to support it (money, hardware, compute, time).

- **Web:** [darknet.ca](https://darknet.ca) · [labs.darknet.ca](https://labs.darknet.ca) · [ceti.darknet.ca](https://ceti.darknet.ca)
- **X:** the original handle is [@darknet_ca](https://x.com/darknet_ca) (since 2008); the new one is [@virtue_hearts](https://x.com/virtue_hearts)
- **Email:** admin@darknet.ca — for joining the team, sponsoring, donating hardware or cloud, beta testing, or anything else

Own the machine, own the data, own the mind. Sovereign AI, from Canada, on your own iron. Welcome to the network.

## License

Code in this repo is MIT (see `LICENSE`). The AliceBot AIML files in
`knowledge-library/alicebot/` are GPL (ALICE A.I. Foundation, 2011) — their
license headers are kept intact and they are not relicensed here; see
`knowledge-library/README.md` for the full note.
