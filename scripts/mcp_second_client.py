"""Second, independent MCP client proof: a different agent_id + its own
conversation searches the SAME solveonce-incidents datapack over MCP and
retrieves a resolution SolveOnce stored. Writes docs/mcp-proof.json."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from solveonce.meko_client import MekoClient

def main():
    c = MekoClient()
    pid = c.ensure_datapack()
    conv = c._mcp("conversation_create", {"datapack_id": pid, "agent_id": "second-client:proof",
                                          "title": "Second MCP client proof"})
    cid = conv.get("conversation_id") or conv.get("id")
    hits = c._mcp("context_search", {"datapack_id": pid, "conversation_id": cid,
                                     "agent_id": "second-client:proof",
                                     "query": "database connection pool exhausted too many connections", "limit": 3})
    text = json.dumps(hits)
    proof = {"second_client_agent_id": "second-client:proof", "datapack": c.datapack_name,
             "conversation_created": bool(cid), "found_resolution": "db-pool-exhaustion" in text or "connection pool" in text.lower(),
             "raw_excerpt": text[:1200]}
    Path("docs/mcp-proof.json").write_text(json.dumps(proof, indent=2))
    print(json.dumps({k: proof[k] for k in proof if k != "raw_excerpt"}, indent=2))

if __name__ == "__main__":
    main()
