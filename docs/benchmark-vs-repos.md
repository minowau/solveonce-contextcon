# SolveOnce vs online agent-memory repos

Checked 2026-12-25 via GitHub API (stars) + published benchmarks.
**Honesty first:** the big repos measure *conversational recall*
(LoCoMo / LongMemEval, LLM-judged, self-reported and mutually disputed —
the Mem0↔Zep correction moved Zep 84% → 58.44% on LoCoMo). SolveOnce
measures *incident-fix reuse correctness*. Different task, so no fake
head-to-head score; instead: capability comparison + same-dataset ablation
(`scripts/compare_baselines.py` → `benchmark-ablation.json`).

| Repo | Stars | What it is | Memory model | Incident reuse gate? | Human approval? | Zero-token detector? |
|---|---:|---|---|---|---|---|
| [mem0ai/mem0](https://github.com/mem0ai/mem0) | 70,934 | Memory layer SDK + hosted platform | fact extraction, vector+BM25+entity | No — recall for chat | No | No |
| [topoteretes/cognee](https://github.com/topoteretes/cognee) | 34,164 | AI memory engine | knowledge graph + vector, ECL pipeline | No | No | No |
| [getzep/graphiti](https://github.com/getzep/graphiti) | 33,884 | Temporal knowledge graph (Zep) | bi-temporal fact edges, invalidation | Partial — fact validity windows | No | No |
| [supermemoryai/supermemory](https://github.com/supermemoryai/supermemory) | 32,314 | Memory/context engine + app | fact extraction + profiles + graph | No | No | No |
| [letta-ai/letta](https://github.com/letta-ai/letta) | 25,819 | Stateful agent platform | self-editing memory blocks / git MemFS | No — agent rewrites own memory | No | No |
| MCP reference memory server | 93,149 (whole servers repo) | Reference MCP server | JSONL knowledge graph | No | No | No |
| **SolveOnce (this repo)** | — | Incident-resolution reuse on Meko | Meko datapack: memory + knowledge + conversations + artifacts | **Yes: score + key + resonance** | **Yes: approve/edit/reject before remembering** | **Yes: SDO detectors** |

Published recall numbers (self-reported, not comparable to reuse):
Mem0 LoCoMo 92.5 / LongMemEval 94.4 (platform); Cognee BEAM 0.79@100K;
Letta flat-file agent 74% LoCoMo; Zep corrected 58.44–75.14% LoCoMo
(disputed). None of these measure "did the agent re-apply the *right* fix,
and refuse the wrong one?"

## Same-dataset ablation (measured here, local fallback retrieval)

30 synthetic incidents (10 causes, 20 repeats), token model labelled:

| System | Reused | Correct | **False reuse** | Est. tokens | Saving |
|---|---:|---:|---:|---:|---:|
| No memory | 0 | 0 | 0 | 72,000 | 0% |
| Naive similarity (recall-only, like generic memory layers) | 25 | 10 | **15** | 20,750 | 71.2% |
| **SolveOnce (fused confidence + rerank + human gate)** | **20** | **20** | **0** | 26,630 | 63.0% |

Adversarial near-misses (similar words, different cause): SolveOnce 0/5
false reuse. Hard set (production 0.45 threshold, primed with 10):
20 paraphrased repeats (synonyms/abbreviations) — SolveOnce 20/20 correct,
0 false, 0 missed, 2,400 est. tokens vs naive 7,000 (flat 350/reuse);
10 negation adversarial — 10/10 correct, 0 false; 10 novel non-recurrences
(planning/docs/healthy mentions) — SolveOnce 10/10 correctly not reused,
naive false-reuses 10/10. Precision/recall/F1 = 1.0 on all three hard sets
(synthetic, labelled).

**The innovation in one line:** generic memory optimises *recall* and
therefore confidently re-applies wrong fixes (15/25 here); SolveOnce
optimises *safe reuse* — detector → three-bucket Meko search → resonance +
key gate → human approval → promote — trading a little token saving for
zero false reuse. That is the difference between a memory layer and an
incident system you can trust on-call.

**Best impact:** every repeat incident on any device/agent becomes a
1–2-step, ~120–180-token phase-card reuse of a human-verified fix instead of a 6-step,
~2,400-token re-derivation — and the fix, runbook, artifact, conversation
and decision trace all live in one governed Meko datapack the whole team
shares. Fewer repeat pages, faster MTTR, audit trail for every reuse.
