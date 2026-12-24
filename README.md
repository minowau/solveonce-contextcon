# SolveOnce — Never Solve It Twice

[![Meko context](https://raw.githubusercontent.com/yugabyte/meko/main/assets/badges/meko-context-dark.svg)](https://mekodata.ai)
[![tests](https://github.com/minowau/solveonce-contextcon/actions/workflows/tests.yml/badge.svg)](https://github.com/minowau/solveonce-contextcon/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](app.py)

![SolveOnce dashboard preview](assets/dashboard-preview.png)

▶️ [96-second captioned demo](assets/solveonce-demo.mp4) · [Captions (.srt)](assets/solveonce-demo.srt) · [Presentation](assets/solveonce-presentation.pdf) · [Per-incident metrics](docs/metrics-table.md)

**ContextCon: Remember Everything** (Yugabyte / HackerEarth) · **Challenge 2: Never Solve It Twice**

Support and on-call agents keep re-deriving the same fix for the same incident.
SolveOnce gives three agents **one shared Meko datapack** so a verified
resolution is solved once and reused forever:

| Agent | Job |
|---|---|
| **Triage** | Searches Meko (`context_search`) before anyone spends tokens solving |
| **Reviewer** | Approves reuse only on a confident score *and* a matching incident key — stale matches are rejected, never blindly applied |
| **Resolver** | Solves only on a memory miss, then writes root cause + fix + verification back to Meko (`memory_add`) with a decision trace |

Every handling returns a decision trace: who searched, what scored, who
approved reuse or solved fresh. That is the audit story judges can replay.

## Architecture

![SolveOnce architecture](assets/architecture.png)

## Measured result (synthetic dataset, real Meko)

30 synthetic incidents = 10 unique root causes + 20 paraphrased repeats,
run against a local Meko datapack (`solveonce-incidents`):

- **10 solved fresh, 20/20 repeats reused from Meko memory** (66.7% reuse)
- Repeat memory scores **0.66–0.85**; brand-new incidents scored **≤0.32** —
  clean separation at the 0.45 reuse threshold, zero false reuses
- Estimated tokens **72,000 → 31,000 (−56.9%)** and agent steps **180 → 100**
  under a labelled synthetic cost model (fresh solve 2,400 tok / 6 steps;
  reuse 350 tok / 2 steps). Reuse rate, scores and latency are measured;
  token/step figures are the model, stated as such.
- Full per-incident results: [`assets/metrics.json`](assets/metrics.json) · [readable table](docs/metrics-table.md)

![Metrics chart](assets/metrics-chart.png)

## Run it

```sh
# 1. Meko (context layer) — local, or link Meko Cloud
curl -fsSL https://mekodata.ai/install.sh | sh
meko start

# 2. SolveOnce (Python 3.10+, stdlib only)
python3 app.py            # dashboard: http://127.0.0.1:8099
python3 scripts/benchmark.py
python3 -m pytest tests -q   # 9 tests: reuse, threshold, key-mismatch, fallback labelling, trace
```

Config via env: `MEKO_BASE_URL` (default `http://127.0.0.1:7777`),
`MEKO_TOKEN` (default: `meko token`), `MEKO_DATAPACK`
(default `solveonce-incidents`, auto-created).

The same datapack is reachable by any MCP client at
`http://127.0.0.1:7777/mcp` locally, or `https://mcp.mekodata.ai/mcp` on
Meko Cloud — so a coding agent, a support bot and this dashboard literally
share one memory. If Meko is unreachable the app falls back to a local JSON
store and **labels every result `local-fallback`**; a fallback run is never
presented as a Meko run.

## How Meko is used (30% of judging)

- **Datapack as governed shared memory** — one datapack per incident domain
- **`context_search` before solving** — relevance-scored retrieval decides reuse
- **`memory_add` with metadata** — key, fingerprint, first-seen incident id
- **Decision traces** — each agent's search/approve/solve step is recorded
  and returned with the answer; Meko's call log keeps the server-side trace
- **Score-gated reuse** — threshold + key match, so memory helps without
  hallucinating applicability

## Judging map

| Criterion | Weight | Where it shows |
|---|---:|---|
| Use of Meko | 30% | `context_search` before solving, `memory_add` with metadata, one governed datapack, MCP sharing ([guide](docs/meko-mcp.md)) |
| Impact | 25% | 20/20 repeats reused; est. tokens −56.9% under labelled synthetic model |
| Technical | 20% | Score + key gated reuse, decision traces, labelled fallback, 9 tests + CI |
| Innovation | 15% | Three agents, one memory; reviewer rejects stale/key-mismatched reuse |
| Presentation | 10% | Dashboard, captioned 96s demo, deck, metrics chart + table |

## Layout

```
app.py                  dashboard + JSON API (stdlib http.server)
solveonce/agents.py     Triage / Reviewer / Resolver + synthetic playbook
solveonce/meko_client.py  Meko REST client (+ labelled offline fallback)
data/incidents.json     synthetic benchmark set (30 incidents)
scripts/benchmark.py    reproducible benchmark -> assets/metrics.json
tests/                  reuse, non-reuse and playbook tests
assets/                 metrics, presentation PDF, demo video
docs/                   architecture + HackerEarth submission draft
```

The resolver is a deterministic synthetic playbook so the benchmark is
reproducible; swap `solve()` for any LLM/tool agent — the memory contract
(search → reuse-or-solve → remember) is the product.

MIT © Jaswant Prabhas Jupalli
