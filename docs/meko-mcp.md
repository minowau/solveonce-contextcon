# Share the same Meko memory over MCP

SolveOnce writes resolutions to the `solveonce-incidents` datapack through
Meko's REST API. Any MCP-capable agent can read/write that same datapack, so
memory is shared across tools instead of trapped in one app.

## Local Meko

1. Start Meko locally and confirm the datapack exists (`solveonce-incidents`,
   auto-created by SolveOnce on first run).
2. Point your MCP client at the local endpoint:

   ```json
   {
     "mcpServers": {
       "meko": { "url": "http://127.0.0.1:7777/mcp" }
     }
   }
   ```

3. In that second client, search the datapack for a known incident, e.g.
   "connection pool exhausted". You should retrieve the resolution SolveOnce
   stored, including root cause, fix and verification.
4. Add a new resolution from the second client, then handle a paraphrase of
   that incident in SolveOnce: Triage should find it via `context_search`
   and the Reviewer should gate reuse on score + key match.

## Meko Cloud

Use `https://mcp.mekodata.ai/mcp` with your Meko Cloud credentials in place
of the local URL, and set `MEKO_BASE_URL` / `MEKO_TOKEN` for SolveOnce to the
matching cloud-linked instance. Keep tokens in environment variables or your
client's secret store — never commit them.

## Honesty note

If Meko is unreachable, SolveOnce falls back to a local JSON store and labels
results `local-fallback`. A fallback result is not shared memory and is never
presented as a Meko result.
