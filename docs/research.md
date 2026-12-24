# Research cornerstone

SolveOnce is not "RAG over old tickets". Its memory lifecycle is built from
six recent papers, each adapted to incident reuse and implemented in
[`solveonce/research.py`](../solveonce/research.py) with tests in
[`tests/test_research.py`](../tests/test_research.py).

| Paper | Core idea | What SolveOnce implements | Where |
|---|---|---|---|
| **SDO** — Li et al., *A Self-Defining Operator for Distributed Applications*, arXiv:2610.14547 (2026). [link](https://arxiv.org/abs/2610.14547?context=cs.AI) | Distill a resolved incident into a playbook + a deterministic detector over telemetry; invoke the LLM only when a detector fires (−52% recurring resolution time). | Every human-approved resolution compiles a zero-token detector (signal predicate + negative guards + parameter binding for `{service}`/values). Detectors run before memory search; trace records `sdo.detector-fired`, `detector_tokens: 0`. | `compile_detector`, `run_detector` |
| **OpsMem** — Sun et al., *Dual-Memory Reasoning with Cross-Memory Resonance for Failure Diagnosis*, arXiv:2607.11357 (2026, ISSRE industry). [link](https://arxiv.org/abs/2607.11357) | Short-term diagnostic state + long-term operational experience, coupled by cross-memory resonance (+46.88% Match on real Huawei failures). | STM = structured current state (signals, severity, telemetry); LTM = Meko datapack. Reuse is gated by resonance = 0.45·semantic + 0.30·signal-overlap + 0.15·key-agreement + 0.10·usefulness — not similarity alone, so a similar-but-wrong memory cannot win. | `stm_state`, `resonance` |
| **REM** — Chen et al., *What to Store, When to Recall, What to Forget in Experience Memory*, arXiv:2610.27377 (2026). [link](https://searcharxiv.org/abs/2610.27377) | Lifecycle governance beats retrieval fidelity: phase-structured compact store, struggle-gated recall of the costly record, eviction. | Store = phase card (detect/diagnose/fix/verify/guardrail, ~100 tokens). Recall = card when resonance is decisive, full record only behind the struggle gate (uncertain margin). Forget = usefulness decay by age/uses/failures with an eviction threshold. Fallback retrieval scores the card/head, not the raw record. | `phase_card`, `recall_tier`, `decay_score`, `should_forget` |
| **ReasoningBank** — Ouyang et al., *Scaling Agent Self-Evolving with Reasoning Memory*, arXiv:2509.25140 (ICLR 2026). [link](https://arxiv.org/html/2509.25140v1) | Distill generalizable strategies from successes **and failures**; memory-aware test-time scaling (MaTTS) via contrastive experience. | Success lessons and failure lessons (human rejection, key-mismatch) are both distilled as title/description/content guardrails. Contrastive candidate scoring ranks competing incident interpretations; the margin gates recall depth. | `lesson`, `contrastive_candidates` |
| **Agent Workflow Memory** — Wang et al., ICML 2025. [link](https://proceedings.mlr.press/v267/wang25bx.html) | Induce commonly reused routines (workflows) from trajectories and selectively provide them (+24.6%/+51.1% relative success). | Each resolution induces a parameterized workflow — goal + state/action steps with `{service}` variables instead of instance values — stored with the memory and returned on reuse. | `induce_workflow` |
| **G-Memory** — Zhang et al., *Tracing Hierarchical Memory for Multi-Agent Systems*, arXiv:2506.07398 (NeurIPS 2025). [link](https://arxiv.org/abs/2506.07398) | Three-tier graph: insight / query / interaction; bi-directional traversal retrieves generalizable insight and fine-grained trajectory. | Every remembered resolution carries all three tiers: insight (general rule), query (the incident), interaction (agent decision trace) — so Triage/Reviewer/Resolver share organizational memory, not chat logs. | `tiers`, `enrich` |

## How they compose (the innovation)

```
incident ─▶ SDO detectors (0 tokens) ─▶ STM state ─▶ Meko context_search (LTM)
         ─▶ OpsMem resonance + ReasoningBank contrastive margin
         ─▶ Reviewer: reuse phase-card (REM) │ struggle-gate full record │ solve fresh
         ─▶ human approve/edit/reject ─▶ enrich: detector + workflow + card
            + success/failure lesson + 3 tiers ─▶ Meko memory_add/artifact/
            knowledge/promote ─▶ decay governs forgetting
```

No single paper does governed, human-approved, cross-agent incident memory
on a shared context layer (Meko) with detector compilation and resonance
gating — that composition, plus the audit trace, is SolveOnce's contribution.

## Real-world test

[`scripts/realworld_test.py`](../scripts/realworld_test.py) injects real
faults (pool exhaustion, unbounded cache, expired token) into a live local
service instance, applies the remembered fix to that service, and verifies
recovery; round 2 repeats the faults on a fresh service. Latest run
([`realworld-test.json`](realworld-test.json)): all 6 recovered, round 2
3/3 reused, detectors fired 3/3, resonance 0.84–0.90, agent steps 18 → 6.
Honest scope: localhost service, not production users; memory source is
labelled in the output (local-fallback in CI, Meko when running).
