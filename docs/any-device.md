# SolveOnce on any device

The memory lives in **one Meko datapack**, not on the device. Every device
(phone, tablet, laptop, server, coding agent) that points at the same
datapack reuses the same verified fixes. Each device stamps its
`device_id`/`device_kind` into memory metadata and the decision trace.

| Device | How |
|---|---|
| Laptop/desktop | `python3 app.py` → http://127.0.0.1:8099 (Python 3.10+, stdlib only) |
| Phone/tablet (same Wi-Fi) | `HOST=0.0.0.0 SOLVEONCE_TOKEN=<secret> python3 app.py`, open `http://<laptop-ip>:8099`, Add to Home Screen (PWA manifest, responsive) |
| Any server / NAS / Pi | `docker compose up` (see `docker-compose.yml`) |
| Android (Termux) | `pkg install python && python3 app.py` or CLI below |
| Terminal / scripts / CI | `python3 -m solveonce "connection pool exhausted"` · `--human` · `--coverage` · `--metrics` |
| Coding agents (Claude Code, Cursor, Codex, …) | Connect the same datapack over MCP: local `http://127.0.0.1:7777/mcp`, cloud `https://mcp.mekodata.ai/mcp` — see [meko-mcp.md](meko-mcp.md) |
| iOS Shortcuts / any HTTP client | `POST /api/handle {"incident": "..."}` with `Authorization: Bearer $SOLVEONCE_TOKEN` |

## Sharing across devices (the point)

1. Local Meko on one machine: other devices use that machine's LAN IP as
   `MEKO_BASE_URL`, or
2. Meko Cloud: `meko cloud-link` / cloud-sync the datapack, then every
   device sets `MEKO_BASE_URL` + `MEKO_TOKEN` (API key) — same datapack,
   same memory, everywhere. Tokens stay in env/secret stores, never in git.

Offline on a device? SolveOnce falls back to a local JSON store and labels
results `local-fallback`; it never pretends that is shared Meko memory.
