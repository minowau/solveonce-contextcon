"""Synthetic benchmark: 30 incidents, 10 unique root causes, 20 repeats.

Baseline = agent with no shared memory (re-solves every incident).
SolveOnce = triage searches Meko first; repeats reuse the verified fix.
Token/step numbers are a labelled synthetic model; reuse rate, memory
scores and latency are measured from the actual run.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solveonce import SolveOnce

def main():
    incidents = json.loads((Path(__file__).parents[1] / "data/incidents.json").read_text())
    app = SolveOnce()
    print("Meko health:", app.meko.health())
    results = [app.handle(i["text"], i["id"]) for i in incidents]
    reused = [r for r in results if r["reused_memory"]]
    baseline_tokens = len(results) * 2400
    tokens = sum(r["est_tokens"] for r in results)
    baseline_steps = sum(6 for _ in results)
    steps = sum(r["agent_steps"] for r in results)
    metrics = {
        "dataset": "synthetic: 30 incidents, 10 unique root causes, 20 paraphrased repeats",
        "memory_source": results[0]["memory_source"],
        "incidents": len(results), "solved_fresh": len(results) - len(reused),
        "reused_from_memory": len(reused),
        "reuse_rate_pct": round(100 * len(reused) / len(results), 1),
        "est_tokens_baseline_no_memory": baseline_tokens,
        "est_tokens_solveonce": tokens,
        "est_token_saving_pct": round(100 * (1 - tokens / baseline_tokens), 1),
        "agent_steps_baseline": baseline_steps, "agent_steps_solveonce": steps,
        "avg_latency_ms": round(sum(r["latency_ms"] for r in results) / len(results)),
        "note": "Token/step figures are a synthetic cost model; reuse/scores/latency measured.",
    }
    out = Path(__file__).parents[1] / "assets"
    out.mkdir(exist_ok=True)
    (out / "metrics.json").write_text(json.dumps({"metrics": metrics, "results": results}, indent=2))
    print(json.dumps(metrics, indent=2))
    for r in results:
        print(r["incident_id"], "REUSED" if r["reused_memory"] else "SOLVED",
              r["key"], "score", r["memory_score"], r["latency_ms"], "ms")
    return metrics

if __name__ == "__main__":
    main()
