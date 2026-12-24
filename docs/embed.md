# Embed SolveOnce anywhere

One agent component, four ways in. Every surface shares the same Meko
datapack, so a fix approved on one site/agent/language is reused by all.

## 1. Any website — one line (widget)

Download/install routes, full config table and verify steps:
[handler.md](handler.md).

```html
<script src="https://YOUR-SOLVEONCE-HOST/widget.js"></script>
<!-- optional: data-title data-agent data-lang data-position data-color data-token -->
```

Floating support button, Shadow DOM (no CSS collisions), zero
dependencies. Visitors write in their language (en/hi/es/fr/de/pt);
known issues auto-resolve from shared memory, unknown ones escalate.
Try it: run `python3 app.py`, open `http://127.0.0.1:8099/embed-demo`
(a fake shop that only embeds the widget), or host
`embed/example-other-website.html` anywhere.

Programmatic, from the host page:

```js
const r = await window.SolveOnce.run("disk full on log volume");
r.customer_reply; r.route.tier; r.execution.status; r.reused_memory;
const groups = await window.SolveOnce.group(tickets); // known-issue grouping
```

React: `embed/SolveOnceWidget.jsx` —
`<SolveOnceWidget api="https://YOUR-SOLVEONCE-HOST" title="Support" />`

## 2. Python SDK — give it a ticket/task, it does it

```sh
pip install git+https://github.com/minowau/solveonce-contextcon
```

```python
from solveonce import SolveOnceAgent

agent = SolveOnceAgent(name="support-bot", require_human=True)
agent.register_tool("apply_fix", my_real_fix_function, mutating=True)

r = agent.run("database connection pool khatm ho gaya")   # Hindi ticket
r = agent.approve_and_run(r["incident_id"])              # human approves
# Another agent/site/language now reuses it automatically:
widget = SolveOnceAgent(name="website-widget")
widget.run("El pool de conexiones agotado")              # Tier-1, executed
```

Execution safety: verified known-issue reuse auto-executes; a fresh
solve's mutating tool runs only after approval. Default tools are
labelled simulations — register real `diagnose`/`apply_fix`/`verify`
handlers to act in your system. Unknown tasks escalate with a specialist
packet; `human_resolve_and_run(...)` feeds the human fix back into
memory. Cross-agent demo: `python3 scripts/demo_embed.py`.

## 3. REST API

```sh
curl -X POST https://YOUR-SOLVEONCE-HOST/api/agent/run \
  -H 'Content-Type: application/json' \
  -d '{"task":"Checkout failing: connection pool exhausted","channel":"helpdesk"}'
curl -X POST https://YOUR-SOLVEONCE-HOST/api/group \
  -H 'Content-Type: application/json' -d '{"tickets":[{"id":"1","text":"disk full"}]}'
# POST /api/approve · /api/reject · /api/human-resolve · GET /api/stats · /api/health
```

CORS is open for embedding (`SOLVEONCE_CORS` to restrict). Set
`SOLVEONCE_TOKEN` to require `Authorization: Bearer …` on POSTs
(widget: `data-token`). Run the server with
`HOST=0.0.0.0 PORT=8099 python3 app.py` or the included Docker/compose.

## 4. MCP / CLI / any device

The datapack is reachable by any MCP client (`http://127.0.0.1:7777/mcp`
local, `https://mcp.mekodata.ai/mcp` cloud) — coding agents share the
same memory. CLI: `python3 -m solveonce "ticket" [--human] [--lang es]`,
`--group tickets.json`, `--proof`, `--serve`. See
[any-device.md](any-device.md).

## What "does it" means, honestly

Triage searches Meko memory + knowledge base **before** solving;
reuse needs fused confidence + key agreement (zero false reuse in the
benchmark); fresh solves are proposed to a human and only approved
fixes are remembered/promoted; execution runs your registered tools.
The bundled resolver is a deterministic synthetic playbook for
reproducibility — swap `solve()` for any LLM/tool agent, the memory
contract stays. Proof: [PROOF.md](PROOF.md).
