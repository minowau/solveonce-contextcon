# HackerEarth submission draft — ContextCon (DO NOT submit until Prabhas approves)

- **Project name:** SolveOnce — Never Solve It Twice
- **Challenge:** 2 · Never Solve It Twice
- **Tagline:** Three agents, one Meko memory: solve an incident once, reuse the verified fix forever.
- **Repo:** https://github.com/minowau/solveonce-contextcon (public)
- **Demo video:** assets/solveonce-demo.mp4 (<5 min) — upload/host link to add at submit time
- **Presentation:** assets/solveonce-presentation.pdf

## Description
On-call and support agents re-derive the same fix for the same incident,
burning tokens and time. SolveOnce puts Triage, Reviewer and Resolver agents
on one shared Meko datapack. Triage searches Meko before solving; the
Reviewer approves reuse only on a confident relevance score plus a matching
incident key; the Resolver solves only on a miss and writes root cause, fix
and verification back to Meko with a decision trace.

## Measured (synthetic data, real Meko)
30 incidents (10 unique, 20 paraphrased repeats): 10 solved fresh, 20/20
repeats reused. Repeat scores 0.66–0.85 vs ≤0.32 for new incidents.
Estimated tokens −63.0% (72k→26.6k) under a labelled synthetic cost model.
Proof pakka (docs/PROOF.md, real Meko): first→repeat latency 7,585→4,718 ms
measured, avg tokens 2,400→120 / steps 6→1 model, 6/6 multilingual repeats,
human-escalation learning, known-issue grouping, copilot brief.

## Tech
Embeddable agent component: website widget (2 lines), React, Python SDK,
REST API, MCP, CLI. Tier-1 triage/specialist/human routing, multilingual
shared memory, known-issue grouping, support copilot. Meko REST+MCP
(context_search, memory_add, KB, conversations, artifacts, promote).
Deterministic synthetic resolver for reproducibility (swap in any LLM).
