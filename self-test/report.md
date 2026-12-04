# Mya04 self-test — Linode harness

Run: 2026-12-03 05:38 UTC. Harness: Qwen3.5-0.8B (qwen-11438). Patterns: 1364, facts: 1956, vector entries: 3320.
Adapters: base Qwen3.5-0.8B + Fact v6 LoRA (route fact)
Cloud fallback available: openrouter=True nvidia=True

## Score: 26/26 PASS

| ID | Layer | Q | Verdict | Route | Model | Grounding | Answer |
|---|---|---|---|---|---|---|---|
| T0-1 | Tier 0 math | What is 12 * 8? | PASS | handler | Qwen3.5-0.8B | model+calc | 12 * 8 = 96. |
| T0-2 | Tier 0 math | Calculate 15 + 27 | PASS | handler | Qwen3.5-0.8B | model+calc | 15 + 27 = 42. |
| T1-1 | Tier 1 fact | What is the capital of France? | PASS | fact | Qwen3.5-0.8B | model | Paris. |
| T1-2 | Tier 1 fact | What is the capital of Barbados? | PASS | fact | Qwen3.5-0.8B | model | Bridgetown. |
| T1-3 | Tier 1 fact | What is the currency of Japan? | PASS | fact | Qwen3.5-0.8B | model | The currency of Japan is the Japanese yen. |
| T1-4 | Tier 1 fact | What is the capital of Germany? | PASS | fact | Qwen3.5-0.8B | model | Berlin. |
| T2-1 | Tier 2 AIML exact | Hello | PASS | persona | archive-exact | archive-exact | I am Mya, here to help you. |
| T2-2 | Tier 2 AIML / persona | What else can you do? | PASS | persona | archive-exact | archive-exact | I answer from my local archive, use tools when you ask me to do something, speak my answers aloud, and remember what we  |
| T2-3 | Tier 2 AIML / persona | Who are you? | PASS | persona | archive-exact | archive-exact | I am Mya, Jero's local agent — a small model on your own iron. |
| T2-4 | Tier 2 AIML / persona | What is CETI? | PASS | persona | archive-exact | archive-exact | CETI is Jero's local-first agent: a small model on your own iron, with a personal memory store that you own. No cloud, n |
| NM-1 | Near-match | What is the purpose of Gopher protocol? | PASS | fact | Qwen3.5-0.8B | model | Gopher is a protocol designed for distributing, searching, and retrieving documents in Internet Protocol networks. |
| NM-2 | Near-match | What is Gopher? | PASS | fact | Qwen3.5-0.8B | model | Gopher is a protocol for distributing, searching, and retrieving documents on the Internet. |
| FH-1 | False-hit regression | What is your purpose? | PASS | fact | Qwen3.5-0.8B | model | I am Mya04, here to help you. |
| FH-2 | False-hit regression | What is your purpose in life? | PASS | fact | Qwen3.5-0.8B | model | I answer questions through a small base of local knowledge plus a small base of web resources, all on your machine. That |
| FH-3 | False-hit regression | What is the purpose of life? | PASS | fact | Qwen3.5-0.8B | archive-direct (model missed the hit) | Natural questions. |
| FH-4 | False-hit regression (darknet) | What is a darknet? | PASS | fact | Qwen3.5-0.8B | model | A darknet is an overlay network reachable only with specific software or configuration — for example Tor, I2P, or Freene |
| FH-5 | False-hit control (capitol) | What is the capitol of Canada? | PASS | fact | Qwen3.5-0.8B | model | The capital of Canada is Ottawa. It is also the largest city in Canada. |
| T4-1 | Tier 4 vector | Which city is France's capital? | PASS | fact | Qwen3.5-0.8B | model | Paris. |
| T4-2 | Tier 4 vector | What city serves as Japan's capital? | PASS | fact | Qwen3.5-0.8B | model | Tokyo. |
| T5-1 | Tier 5b | What is the capital of Atlantis? | PASS | fact | archive-tier5b | tier5b-ungrounded | I don't know from local knowledge. |
| T5-2 | Tier 5b | Tell me about the Moon | PASS | fact | archive-tier5b | tier5b-ungrounded | I don't know from local knowledge. |
| T5-3 | Tier 5b | What is the airspeed velocity of an unladen swallow? | PASS | fact | archive-tier5b | tier5b-ungrounded | I don't know from local knowledge. |
| FU-1 | Follow-up context setter | What is the capital of France? | PASS | fact | Qwen3.5-0.8B | model | Paris. |
| FU-2 | Follow-up (pronoun) | And its population? | PASS | fact | Qwen3.5-0.8B | model | The population of France is 69081996. |
| H-1 | Handler (tool preview) | Write a file called notes.txt | PASS | handler | Qwen3.5-0.8B | model | I would call `files` with {"action": "write", "path": "notes.txt", "content": "Local first agent on Jero.\n"}. (Preview  |
| H-2 | Handler (time tool) | What time is it? | PASS | handler | Qwen3.5-0.8B | model | 2026-12-03 05:38:44 UTC. |

## Failures / notes


## Per-layer summary

- Tier 0 math: 2/2 PASS
- Tier 1 fact: 4/4 PASS
- Tier 2 AIML exact: 1/1 PASS
- Tier 2 AIML / persona: 3/3 PASS
- Near-match: 2/2 PASS
- False-hit regression: 3/3 PASS
- False-hit regression (darknet): 1/1 PASS
- False-hit control (capitol): 1/1 PASS
- Tier 4 vector: 2/2 PASS
- Tier 5b: 3/3 PASS
- Follow-up context setter: 1/1 PASS
- Follow-up (pronoun): 1/1 PASS
- Handler (tool preview): 1/1 PASS
- Handler (time tool): 1/1 PASS

Raw responses: results_raw.jsonl. Judged: results.jsonl.
