"""Demo: one agent learns, another agent (another site/language) reuses.

Agent A = internal support bot. Agent B = website widget agent.
They share one Meko datapack (or the labelled offline fallback).
A solves a Hindi ticket, a human approves, B gets the same issue in
Spanish and auto-executes the verified fix at Tier-1.

  python3 scripts/demo_embed.py            # real Meko, fresh datapack
  python3 scripts/demo_embed.py --offline  # labelled fallback
"""
import argparse, json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).parents[1]; sys.path.insert(0, str(ROOT))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    if a.offline:
        os.environ["MEKO_BASE_URL"] = "http://127.0.0.1:9"
        os.environ["SOLVEONCE_FALLBACK"] = "/tmp/solveonce-demo-fallback.json"
        Path("/tmp/solveonce-demo-fallback.json").unlink(missing_ok=True)
    else:
        os.environ.setdefault("MEKO_DATAPACK", f"solveonce-demo-{int(time.time())}")
    from solveonce import SolveOnceAgent
    from solveonce.meko_client import MekoClient

    shared = MekoClient()  # one datapack = one shared memory
    bot = SolveOnceAgent(name="support-bot", meko=shared, require_human=True)
    widget = SolveOnceAgent(name="website-widget", meko=shared)
    executed = []
    widget.register_tool("apply_fix",
                         lambda ctx: executed.append(ctx["key"]) or
                         {"applied": ctx["fix"], "by": "website-widget"},
                         mutating=True)

    print("1) support-bot gets a Hindi ticket, proposes a fix (human gate):")
    r1 = bot.run("database connection pool khatm ho gaya, checkout fail hai", "DEMO-1")
    print("  ", r1["language"], r1["key"], r1["status"], r1["execution"]["status"])
    r2 = bot.approve_and_run("DEMO-1")
    print("2) human approves -> remembered in Meko + promoted:", r2["status"],
          "| source:", r2["memory_source"])

    print("3) website-widget (different agent/site) gets it in Spanish:")
    r3 = widget.run("El pool de conexiones agotado en checkout, demasiadas conexiones",
                    "DEMO-2", channel="website-widget")
    print("  ", r3["language"], r3["key"], "reused:", r3["reused_memory"],
          "| route: Tier", r3["route"]["tier"], r3["route"]["agent"],
          "| execution:", r3["execution"]["status"], "| tool ran:", executed)
    print("   reply:", r3["customer_reply"])
    ok = r3["reused_memory"] and r3["execution"]["status"] == "completed" and executed
    print("DEMO", "PASSED" if ok else "FAILED",
          json.dumps({"source": r3["memory_source"]}))
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
