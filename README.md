<div align="center">

# SolveOnce

### Never solve the same incident twice.

A reusable agentic handler that searches shared memory before solving,
reuses only human-verified fixes, and teaches every connected agent
from each approved resolution.

[![Meko context](https://raw.githubusercontent.com/yugabyte/meko/main/assets/badges/meko-context-dark.svg)](https://mekodata.ai)
[![Tests](https://github.com/minowau/solveonce-contextcon/actions/workflows/tests.yml/badge.svg)](https://github.com/minowau/solveonce-contextcon/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**ContextCon: Remember Everything · Challenge 2 — Never Solve It Twice**

[Embed](#embed-in-one-line) · [Proof](#proof) · [How it works](#how-it-works) ·
[Meko](#meko-integration) · [Run locally](#run-locally) · [Documentation](#documentation)

</div>

![SolveOnce dashboard](assets/dashboard-preview.png)

## Embed in one line

Add SolveOnce to any existing website:

```html
<script src="https://YOUR-SOLVEONCE-HOST/widget.js"></script>
```

That is the complete website integration. The widget derives its API
endpoint from the script origin and provides a multilingual support
handler backed by the same shared memory as every other client.

| Surface | Integration |
|---|---|
| Website | One-line JavaScript widget |
| React | [`embed/SolveOnceWidget.jsx`](embed/SolveOnceWidget.jsx) |
| Python | `pip install git+https://github.com/minowau/solveonce-contextcon` |
| JavaScript | `npm install github:minowau/solveonce-contextcon` |
| HTTP | `POST /api/agent/run` |
| Agents | MCP, CLI, Docker, and installable PWA |

Downloadable wheel, npm package, widget bundle, configuration, and
verification steps: **[Handler guide](docs/handler.md)**.

```python
from solveonce import SolveOnceAgent

agent = SolveOnceAgent(name="support-bot", require_human=True)
agent.register_tool("apply_fix", my_real_fix_function, mutating=True)
result = agent.run("database connection pool khatm ho gaya")
```

## Proof

Measured against a real Meko datapack with 30 tickets: 10 first-time
incidents and 20 repeats. Full asserted run: **[docs/PROOF.md](docs/PROOF.md)**.

| Measure | First solve | Repeat | Change |
|---|---:|---:|---:|
| Correct reuse | — | **20 / 20** | **0 false reuse** |
| Latency, measured | 7,585 ms | 4,718 ms | **−37.8%** |
| Tokens, labelled model | 2,400 | 120 | **−95%** |
| Agent steps, labelled model | 6 | 1 | **−83%** |
| Multilingual repeats | — | **6 / 6 reused** | Hindi, Spanish, French, German, Portuguese |

Additional checks:

- An unapproved fix was correctly **not** reused.
- A human-escalation fix was learned and reused at Tier 1.
- 12 tickets grouped into 7 known issues, with 5 duplicates linked.
- A second MCP client retrieved the same resolution from the datapack.
- Live fault injection recovered **3 / 3** repeated faults through reuse.

Token and step figures use a clearly labelled synthetic cost model;
reuse correctness, scores, grouping, and latency were measured.

![Benchmark metrics](assets/metrics-chart.png)

## How it works

```text
Ticket in any language
        │
        ▼
Tier 1 · Triage ── searches Meko memory + knowledge base
        │
        ├── verified match ──► reuse fix ──► execute ──► reply + trace
        │
        └── no safe match ───► Tier 2 specialist
                                      │
                                      └── unknown ──► Tier 3 human
                                                            │
                              human-approved fix ◄──────────┘
                                      │
                                      ▼
                         remembered for every agent
```

1. **Search before solving.** Triage queries memory, knowledge, and
   conversation context before spending model tokens.
2. **Reuse safely.** A fix is reused only when semantic score, incident
   key, signal resonance, detector evidence, and guard checks agree.
3. **Escalate cleanly.** Fresh or ambiguous work goes to a specialist;
   unknown work goes to a human with a copilot brief.
4. **Learn from people.** Only human-approved or human-edited fixes enter
   shared memory. Rejection feedback is retained as a guardrail.
5. **Share everywhere.** The website widget, SDK, API, CLI, and MCP
   clients all read and write the same governed datapack.

Every result includes its route, confidence evidence, customer reply in
the ticket language, support-copilot brief, execution outcome, and a
replayable decision trace.

![SolveOnce architecture](assets/architecture.png)

## Meko integration

Meko is the context layer, not an optional cache. SolveOnce wires
**23 of the 40 locally available Meko MCP tools**, including:

- `context_search`, `memory_search`, and `knowledgebase_search`
- `memory_add` and `memory_promote`
- Conversation creation, logging, retrieval, and updates
- Knowledge-base runbook upload and indexing-status checks
- Versioned resolution artifacts
- Datapack creation, discovery, description, and metrics
- Token-usage and self-learning calls where the deployment supports them

Approved resolutions are stored as structured memory, promoted to shared
knowledge, ingested as runbooks, versioned as artifacts, and linked to
their conversation and decision trace.

If Meko is unavailable, SolveOnce uses a local fallback and labels every
affected result `local-fallback`. A fallback result is never presented
as a Meko result.

Details: **[Meko MCP guide](docs/meko-mcp.md)** ·
**[Second-client proof](docs/mcp-proof.json)**

## Why reuse is safe

Generic agent memory optimises recall. SolveOnce optimises **correct
reuse**: applying the wrong remembered fix is treated as a failure, even
when it saves tokens.

The reuse engine combines:

- Negation-aware incident classification
- Multi-candidate reranking across Meko buckets
- Incident-key agreement and guard vetoes
- Zero-token detectors compiled from approved fixes
- Compact phase cards before full-record recall
- Failure lessons from rejections and mismatches
- Parameterised workflows instead of instance-specific prose
- Usefulness decay so stale fixes lose influence

In the same-dataset ablation, naive similarity reuse produced
**15 false reuses**; SolveOnce reused **20 / 20 correctly with 0 false
reuse**. See **[benchmark comparison](docs/benchmark-vs-repos.md)**.

The implementation draws on SDO, OpsMem, REM, ReasoningBank, Agent
Workflow Memory, and G-Memory. The paper-to-code map is in
**[docs/research.md](docs/research.md)**.

## Challenge 2 coverage

| Requirement | Implementation |
|---|---|
| Search memory and knowledge before work | Tier-1 Meko search on every ticket |
| Learn from every fix | Approved root cause, fix, and verification written back |
| Share across agents | One datapack for widget, SDK, API, CLI, and MCP |
| Learn from people | Human approval, editing, rejection, and escalation loop |
| 30+ tickets with repeats | 10 first solves + 20 repeats |
| Prove repeat improvement | Time, tokens, and steps in [PROOF.md](docs/PROOF.md) |
| Human in the loop | Only approved fixes are saved |
| Known-issue detection | Ticket grouping and duplicate linking |
| Support copilot | Evidence, suggested fix, reply, and trace per result |
| Multilingual memory | Shared fixes across Hindi, Spanish, French, German, and Portuguese |

Complete requirement map:
**[docs/challenge2-checklist.md](docs/challenge2-checklist.md)**.

## Run locally

```sh
# Start Meko
curl -fsSL https://mekodata.ai/install.sh | sh
meko start

# Start SolveOnce
python3 app.py
# Dashboard: http://127.0.0.1:8099
```

Verify the system:

```sh
python3 scripts/proof.py
python3 scripts/demo_embed.py
python3 scripts/realworld_test.py
python3 -m pytest tests -q
```

Configuration uses `MEKO_BASE_URL`, `MEKO_TOKEN`, and `MEKO_DATAPACK`.
Server, authentication, CORS, Docker, and device options are documented
in the **[handler guide](docs/handler.md)** and
**[any-device guide](docs/any-device.md)**.

## Documentation

| Guide | Purpose |
|---|---|
| [Handler](docs/handler.md) | Download, embed, configure, and verify |
| [Embed](docs/embed.md) | Widget, React, SDK, REST, and MCP |
| [Proof](docs/PROOF.md) | Asserted Challenge 2 evidence |
| [Challenge checklist](docs/challenge2-checklist.md) | Requirement-by-requirement map |
| [Research](docs/research.md) | Papers and their implementation |
| [Benchmarks](docs/benchmark-vs-repos.md) | Comparison and ablation |
| [Any device](docs/any-device.md) | Phone, browser, server, CLI, and agents |
| [Presentation](assets/solveonce-presentation.pdf) | Project deck |

## Scope and honesty

The benchmark tickets are synthetic, and the bundled resolver is a
deterministic playbook so results are reproducible. Replace it with any
LLM or tool-using agent without changing the memory contract:

```text
search → reuse safely or escalate → human approval → remember → share
```

That contract is the reusable product.

## License

MIT © Jaswant Prabhas Jupalli
