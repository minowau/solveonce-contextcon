# SolveOnce handler — download it, drop it into any website

SolveOnce is a **downloadable, reusable agentic handler**: one component you
add to any predefined website (or app, bot, helpdesk) and it handles
support/incident tickets against **one shared Meko memory**. A fix verified
once — on any site, by any agent, in any language — is reused everywhere
else. Unknown issues escalate; only human-approved fixes are remembered.

## 1. One-line embed (any website)

Run/host the SolveOnce server once (below), then paste **one line** into
any page — WordPress, Shopify theme, plain HTML, anything:

```html
<script src="https://YOUR-SOLVEONCE-HOST/widget.js"></script>
```

That is the whole integration: the API base is derived from the script's
own origin. You get a floating support button (Shadow DOM, zero
dependencies, no CSS collisions); visitors write in en/hi/es/fr/de/pt and
get a reply in their language, with known issues auto-resolved from shared
memory. Programmatic use from the host page:

```js
const r = await window.SolveOnce.run("disk full on log volume");
r.customer_reply; r.route.tier; r.execution.status; r.reused_memory;
const groups = await window.SolveOnce.group(tickets); // known-issue grouping
```

### Widget config (optional)

As `data-*` attributes on the script tag, or `window.SolveOnceConfig`
set before it:

| Option | Default | Meaning |
|---|---|---|
| `data-api` | script origin | API base URL (set when the widget file is hosted apart from the API) |
| `data-title` | `Support` | Panel heading |
| `data-button` | `💬 <title>` | Button label |
| `data-placeholder` | example ticket | Textarea placeholder |
| `data-agent` | — | Agent name sent with each ticket |
| `data-channel` | `website-widget` | Channel sent with each ticket |
| `data-lang` | detect | Force reply language: `en/hi/es/fr/de/pt` |
| `data-position` | `right` | `right` or `left` |
| `data-color` | `#6c5cff` | Accent colour |
| `data-token` | — | Bearer token, if the server sets `SOLVEONCE_TOKEN` |

```html
<script src="https://YOUR-SOLVEONCE-HOST/widget.js"
        data-title="Help" data-agent="shop-frontend"
        data-position="left" data-color="#0a7"></script>
```

React: `embed/SolveOnceWidget.jsx` —
`<SolveOnceWidget api="https://YOUR-SOLVEONCE-HOST" title="Help" />`
(props mirror the table above).

## 2. Download / install

Everything is on the GitHub release
<https://github.com/minowau/solveonce-contextcon/releases> — no registry
account needed:

```sh
# Python SDK + server (wheel from the release, or straight from git)
pip install https://github.com/minowau/solveonce-contextcon/releases/download/v1.1.0-handler/solveonce-1.1.0-py3-none-any.whl
pip install git+https://github.com/minowau/solveonce-contextcon

# JS handler package (tarball from the release, or straight from git)
npm install https://github.com/minowau/solveonce-contextcon/releases/download/v1.1.0-handler/solveonce-handler-1.1.0.tgz
npm install github:minowau/solveonce-contextcon

# Just the widget file + example page (bundle zip on the release):
#   solveonce-handler-bundle-1.1.0.zip  → widget.js, React component,
#   example-other-website.html, this guide
```

Not published to PyPI/npm — the release assets and git installs above are
the supported routes (same package metadata, so `pip`/`npm` tooling works
as usual).

## 3. Run the handler server

```sh
pip install git+https://github.com/minowau/solveonce-contextcon
HOST=0.0.0.0 PORT=8099 python3 -m solveonce --serve   # or: docker compose up
```

Serves the dashboard, `/widget.js`, `/embed-demo` (a fake shop embedding
the handler) and the REST API (`POST /api/agent/run`, `/api/group`,
`/api/approve`, `/api/reject`, `/api/human-resolve`, `GET /api/stats`,
`/api/health`), CORS-open for cross-origin embedding.

### Server config (environment)

| Variable | Default | Meaning |
|---|---|---|
| `HOST` / `PORT` | `127.0.0.1` / `8099` | Bind address (`0.0.0.0` for LAN/other sites) |
| `SOLVEONCE_TOKEN` | — | Require `Authorization: Bearer …` on POSTs (widget: `data-token`) |
| `SOLVEONCE_CORS` | `*` | Allowed CORS origin for embedding |
| `MEKO_BASE_URL` | `http://127.0.0.1:7777` | Local Meko or Meko Cloud endpoint |
| `MEKO_TOKEN` | local token | Meko client token / cloud API key |
| `MEKO_DATAPACK` | `solveonce-incidents` | Shared datapack every site/agent learns into |
| `SOLVEONCE_DEVICE_ID` / `SOLVEONCE_DEVICE_KIND` | hostname / OS | Stamped into memory metadata + traces |

Without a reachable Meko the handler still runs on a **labelled
local-fallback** memory file — it never silently pretends.

## 4. Python SDK (backend / bot / CLI)

```python
from solveonce import SolveOnceAgent

agent = SolveOnceAgent(name="support-bot", require_human=True)
agent.register_tool("apply_fix", my_real_fix_function, mutating=True)

r = agent.run("database connection pool khatm ho gaya")   # Hindi ticket
r = agent.approve_and_run(r["incident_id"])              # human approves
# Another agent/site/language now reuses it automatically:
SolveOnceAgent(name="website-widget").run("El pool de conexiones agotado")
```

Verified known-issue reuse auto-executes your tool; a fresh solve's
mutating tool runs only after approval. Default tools are labelled
simulations — register real `diagnose`/`apply_fix`/`verify` handlers.
CLI: `solveonce "ticket" [--human] [--lang es]`, `--group`, `--serve`.
MCP: any MCP client on the same datapack shares the memory
([meko-mcp.md](meko-mcp.md)).

## Verify your install (2 minutes)

```sh
python3 -c "import solveonce; print(solveonce.__version__)"
HOST=0.0.0.0 PORT=8099 python3 -m solveonce --serve &
curl -s localhost:8099/api/health
curl -s -X POST localhost:8099/api/agent/run -H 'Content-Type: application/json' \
  -d '{"task":"Checkout failing: connection pool exhausted","channel":"my-site"}'
# then open http://127.0.0.1:8099/embed-demo and click Support
```

Proof it works (30 tickets, 20/20 repeats reused, 0 false reuse,
multilingual, human-approval loop): [PROOF.md](PROOF.md) ·
requirement map: [challenge2-checklist.md](challenge2-checklist.md).
