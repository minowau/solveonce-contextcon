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

## Embed it anywhere (the reusable agent)

Give it a ticket/task in any language — it searches shared memory,
reuses a verified fix or escalates, executes through your tools, and
every approved fix teaches every other agent/site.

```html
<!-- any predefined website, ONE line (API derived from script origin) -->
<script src="https://YOUR-HOST/widget.js"></script>
```
Downloadable handler — pip wheel / npm tarball / widget bundle on the
[GitHub release](https://github.com/minowau/solveonce-contextcon/releases),
`pip install git+https://github.com/minowau/solveonce-contextcon`,
`npm install github:minowau/solveonce-contextcon`:
**[docs/handler.md](docs/handler.md)** (config, server env, verify steps).
```python
from solveonce import SolveOnceAgent
agent = SolveOnceAgent(name="support-bot", require_human=True)
agent.register_tool("apply_fix", my_real_fix_function, mutating=True)
agent.run("database connection pool khatm ho gaya")  # Hindi in, fix out
```

Widget + React component + Python SDK + REST API (CORS) + MCP + CLI:
**[docs/handler.md](docs/handler.md)** · [docs/embed.md](docs/embed.md) ·
live other-website demo at `/embed-demo` · cross-agent learning demo
`scripts/demo_embed.py`.

**Proof pakka** ([docs/PROOF.md](docs/PROOF.md), real Meko, asserted):
30 tickets, human-approved first solves, **20/20 repeats reused**,
first→repeat latency **7,585→4,718 ms measured**, avg tokens
2,400→120 and steps 6→1 (labelled model), 6/6 multilingual repeats
reused, human-escalation fix learned, 12 tickets grouped into 7 known
issues. Requirement map: [docs/challenge2-checklist.md](docs/challenge2-checklist.md).

Tier-1 triage auto-resolves known issues → Tier-2 specialist solves
fresh/ambiguous → Tier-3 human takes unknown, and the human fix flows
back into Meko. Every result carries route, customer reply in the
ticket's language, a support-copilot brief and the decision trace.

## Architecture

![SolveOnce architecture](assets/architecture.png)

## Measured result (synthetic dataset, real Meko)

30 synthetic incidents = 10 unique root causes + 20 paraphrased repeats,
run against a local Meko datapack (`solveonce-incidents`):

- **10 solved fresh, 20/20 repeats reused from Meko memory** (66.7% reuse)
- Repeat memory scores **0.66–0.85**; brand-new incidents scored **≤0.32** —
  clean separation at the 0.45 reuse threshold, zero false reuses
- Estimated tokens **72,000 → 26,630 (−63.0%)** and agent steps **180 → 100**
  under a labelled synthetic cost model (fresh solve 2,400 tok / 6 steps;
  reuse 120–350 tok tiered / 1–2 steps). Reuse rate, scores and latency are measured;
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
python3 -m pytest tests -q   # 30 tests incl. research, ablation, embed
python3 scripts/proof.py        # Challenge-2 proof pakka (docs/PROOF.md)
python3 scripts/demo_embed.py   # one agent learns, another reuses
python3 scripts/realworld_test.py  # live fault-injection recovery test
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
- **Human approval loop (learn from people)** — a fresh solve is only
  *proposed*; nothing enters Meko until a human approves (or edits) it in
  the dashboard. Rejection feedback is itself remembered. Benchmark mode
  auto-approves and labels that in the trace.
- **Conversations** — every handling opens/logs a Meko conversation
  (`conversation_create` / `conversation_add_message`), so incident chats
  are searchable context, not lost sessions
- **Knowledge base** — each approved fix is ingested as a runbook document
  (`knowledgebase_upload_document` presigned POST + `knowledgebase_document_status`
  poll until `completed`/indexed; triage parses the knowledge bucket too,
  because promoted memories live there, not in private memory)
- **Artifacts** — the versioned resolution JSON is stored via
  `artifact_put` (v1, v2 on human edit)
- **Learning** — human-approved memories are promoted to shared knowledge
  (`memory_promote`); verified live: knowledge_count 1, shared_knowledge 1
- **Second MCP client proof** — an independent agent_id + conversation
  retrieved a SolveOnce resolution from the same datapack over MCP:
  [`scripts/mcp_second_client.py`](scripts/mcp_second_client.py) →
  [`docs/mcp-proof.json`](docs/mcp-proof.json)
- **Datapack metrics** — `datapack_metrics` wired in the client
- **Final extent** — 23 of the 40 locally-available Meko MCP tools are wired
  (context/memory/knowledge search, memory CRUD+promote, conversations
  create/log/get/list/update, knowledge upload+status, artifact put+get-verify,
  datapack create/search/list/describe/update/metrics); cloud-only
  `track_token_usage` + `selflearning_*` are called and degrade labelled
  locally; only `*_delete*`, `datapack_share*` and `project_*` are deliberately
  unused (destructive / invites / org filing). Live report:
  `python3 -m solveonce --coverage` or `GET /api/meko-coverage`
- Postgres-in-context: Meko exposes no SQL surface in this deployment, so
  no Postgres claim is made; structured state lives in memory metadata +
  artifacts instead.

## Research cornerstone

Built on six recent papers, implemented (not just cited) in
[`solveonce/research.py`](solveonce/research.py) — full map in
[docs/research.md](docs/research.md):

- **SDO** (arXiv:2610.14547) — approved fixes compile **zero-token detectors**
  (signal predicate + negative guards) that fire before any model/search cost
- **OpsMem** (arXiv:2607.11357) — STM diagnostic state × LTM Meko experience,
  reuse gated by **cross-memory resonance**, not raw similarity
- **REM** (arXiv:2610.27377) — store a ~100-token **phase card**, recall the
  full record only behind a struggle gate, **forget** by usefulness decay
- **ReasoningBank** (arXiv:2509.25140) — lessons from successes **and
  failures**; contrastive candidate margin gates recall depth
- **Agent Workflow Memory** (ICML 2025) — parameterized **workflow induction**
  (`{service}` variables, not instance values)
- **G-Memory** (arXiv:2506.07398) — **insight / query / interaction** tiers on
  every memory, shared across the three agents

Real-world check: `python3 scripts/realworld_test.py` injects faults into a
live local service, applies the remembered fix, verifies recovery — round 2
(fresh service): 3/3 reused, detectors 3/3, steps 18 → 6
([docs/realworld-test.json](docs/realworld-test.json); localhost scope,
labelled, not production users).

## Reuse engine (best-in-market safe reuse)

- **Negation-aware scored classification** — "pool healthy, disk full"
  resolves to disk; planning/docs/healthy mentions are not recurrences
- **Multi-candidate rerank** — every Meko hit is scored by fused confidence
  (semantic + OpsMem resonance + SDO detector + key agreement + bucket
  consensus + usefulness − guard veto); a correct second hit beats a wrong
  top hit. Detector corroborates, never substitutes for key agreement
- **False-negative rescue** — a would-be miss triggers a second, canonical-
  signal Meko retrieval (`memory_search` + `knowledgebase_search` + expanded
  `context_search` terms) at zero LLM tokens; memories carry canonical
  `Signals:` heads so paraphrases share vocabulary
- **Tiered reuse tokens** — detector+phase-card 120, phase-card 180, full
  record 350 (labelled synthetic model); hard paraphrase set: 20/20 reused
  at production threshold, 0 false / 0 missed, F1 1.0

## Judging map

| Criterion | Weight | Where it shows |
|---|---:|---|
| Use of Meko | 30% | `context_search`, `memory_add`, conversations, knowledge runbooks, artifacts, `memory_promote` learning, metrics, second-MCP-client proof ([guide](docs/meko-mcp.md), [proof](docs/mcp-proof.json)) |
| Impact | 25% | 20/20 repeats reused; human approve/edit/reject loop; est. tokens −63.0% labelled synthetic model |
| Technical | 20% | Score + key gated reuse, decision traces, labelled fallback, 30 tests + CI |
| Innovation | 15% | Six-paper composition: SDO detectors + OpsMem resonance + REM lifecycle + ReasoningBank failure lessons + AWM workflows + G-Memory tiers ([docs/research.md](docs/research.md)) |
| Presentation | 10% | Dashboard, captioned 96s demo, deck, metrics chart + table |

## Layout

```
app.py                  dashboard + JSON API (stdlib http.server)
solveonce/agents.py     Tier-1 triage / specialist / human + memory contract
solveonce/agent.py      SolveOnceAgent SDK (tools, execution, approval gates)
solveonce/support.py    routing, known-issue grouping, copilot brief
solveonce/i18n.py       multilingual shared memory (hi/es/fr/de/pt)
embed/                  widget.js, React component, other-website example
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

## Any device

Memory lives in the Meko datapack, not the device — phone, tablet, laptop,
server and coding agents sharing one datapack reuse the same verified fixes,
each stamped with its `device_id`. Dashboard is responsive + installable
(PWA), `HOST=0.0.0.0 SOLVEONCE_TOKEN=…` serves your LAN, Docker/compose for
servers, `python3 -m solveonce "…"` CLI for terminal/Termux/CI, MCP for
agents, plain HTTP API for Shortcuts. Full matrix: [docs/any-device.md](docs/any-device.md).

## Vs online agent-memory repos

Mem0 (70.9k★), Cognee (34.2k★), Graphiti/Zep (33.9k★), Supermemory
(32.3k★) and Letta (25.8k★) optimise conversational *recall*
(LoCoMo/LongMemEval, self-reported). SolveOnce optimises *safe reuse*:
same-dataset ablation shows naive similarity reuse false-reuses 15/25
(3/5 adversarial), SolveOnce 20/20 correct with **0 false reuse** at
−63.0% estimated tokens. Full comparison + honesty notes:
[docs/benchmark-vs-repos.md](docs/benchmark-vs-repos.md) ·
`python3 scripts/compare_baselines.py`.
