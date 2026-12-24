# Challenge 2 checklist — requirement → evidence

| Requirement | Where | Evidence |
|---|---|---|
| Agents check memory + knowledge base before a new ticket | Tier-1 Triage `context_search` (memory+KB+conversation buckets) before any solve; trace asserts order | `searched_before_solving` on every result; proof check ✅ |
| Learn from every fix; outcomes stored + shared across agents | `memory_add` + runbook KB upload + versioned artifact + `memory_promote`; one datapack for all agents/sites/devices | `scripts/demo_embed.py`: support-bot learns, website-widget reuses |
| Learn from people; human escalation fixes flow back | Unknown → Tier-3 human + specialist packet → `human_resolve` remembers/promotes → repeat Tier-1 | proof phase C ✅ |
| Human-in-loop: only approved fixes saved | `require_human` proposal gate; pending probe asserted not reused; reject feedback learned | proof check ✅ |
| Prove it: first vs repeat time/tokens/steps | [PROOF.md](PROOF.md) measured run on real Meko | latency 7,585→4,718 ms measured; tokens 2,400→120 avg, steps 6→1 (labelled model) |
| Meko: context_search, memory_add, KB, conversations, learnings, traces | All wired + labelled in decision trace; 23/40 tools, coverage API | README "How Meko is used"; `GET /api/meko-coverage` |
| Synthetic 30+ tickets with repeats | `data/incidents.json` (30) + `data/tickets.json` (multilingual/escalation/grouping) | proof: 10 first, 20/20 repeats reused |
| Tier-1 triage + specialist escalation | `route`: Tier-1 known-issue auto-resolve, Tier-2 specialist solve, Tier-3 human | `solveonce/support.py` |
| Known-issue detector grouping similar tickets | `group_tickets` / `POST /api/group`, multilingual | 12 tickets → 7 known issues, 5 duplicates linked |
| Support copilot for human agents | `copilot` brief on every result: summary, suggested reply, internal note, guardrail, evidence | proof phase E ✅ |
| Multilingual shared memory | hi/es/fr/de/pt normalised to canonical signals; reply in ticket language | proof phase B: 6/6 reused |
| Anyone/anything can use it (wedge-proof) | Widget (2 lines, any site), React component, Python SDK (`pip install`), REST API + CORS, MCP, CLI, Docker, PWA | [embed.md](embed.md) |

Honesty: dataset synthetic; tokens/steps/resolution-minutes are a
labelled model, reuse/routing/latency measured; resolver is a
deterministic playbook stand-in for an LLM agent; offline runs are
labelled `local-fallback`, never presented as Meko.
