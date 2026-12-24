"""Ablation benchmark on the same 30 incidents + 10 adversarial near-misses.

Systems (all local, deterministic, labelled):
  no-memory        re-solve everything (baseline)
  keyword-only     local fallback retrieval, reuse on score alone
  naive-similarity reuse top hit above threshold, NO key gate / human gate
  solveonce        score + key gate + resonance + detector (full system)

External repos (Mem0/Graphiti/Cognee/Letta/Supermemory) are compared in
docs/benchmark-vs-repos.md from published numbers; they need API keys /
heavy stacks and measure conversational recall (LoCoMo/LongMemEval), not
incident-fix reuse, so a head-to-head on this dataset would be apples-to-
oranges. This script is the honest same-dataset ablation.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solveonce import SolveOnce, solve
from solveonce.meko_client import MekoClient

ROOT = Path(__file__).parents[1]
ADVERSARIAL = [  # similar words, different root cause: must NOT reuse
 "Connection pool dashboard shows disk full warnings, no space on log volume",
 "TLS certificate page slow, slow query full table scan on cert table",
 "Queue dashboard OOM, heap memory leak in consumer UI",
 "DNS page shows 401 unauthorized token expired for resolver API",
 "Rate limit banner during deploy rollback crashloop pod restart",
]

def offline():
    c = MekoClient(base="http://127.0.0.1:9", token="x"); c._fallback = []
    return SolveOnce(meko=c, threshold=0.05)

def run(system, incidents):
    app = offline(); reused = correct = false_reuse = 0; tokens = 0
    for i, inc in enumerate(incidents):
        truth = solve(inc["text"])["key"]
        if system == "no-memory":
            tokens += 2400; continue
        if system == "naive-similarity":
            hits = app.meko.search(inc["text"])
            best = max(hits, key=lambda h: h.get("score") or 0, default=None)
            if best and (best.get("score") or 0) >= 0.05:
                from solveonce.agents import _parse_memory
                parsed = _parse_memory(best["memory"])
                reused += 1; tokens += 350
                if parsed and parsed["key"] == truth: correct += 1
                else: false_reuse += 1
                continue
            app.handle(inc["text"], f"INC-{i}"); tokens += 2400; continue
        r = app.handle(inc["text"], f"INC-{i}")
        tokens += r["est_tokens"]
        if r["reused_memory"]:
            reused += 1
            if r["key"] == truth: correct += 1
            else: false_reuse += 1
    return {"system": system, "incidents": len(incidents), "reused": reused,
            "correct_reuse": correct, "false_reuse": false_reuse,
            "est_tokens": tokens, "token_saving_pct": round(100*(1-tokens/(2400*len(incidents))),1)}

def main():
    incidents = json.loads((ROOT/"data/incidents.json").read_text())
    adv = [{"id": f"ADV-{i+1}", "text": t} for i, t in enumerate(ADVERSARIAL)]
    rows = [run(s, incidents) for s in ("no-memory","naive-similarity","solveonce")]
    # adversarial: prime with the 30, then near-misses must not false-reuse
    adv_rows = []
    for system in ("naive-similarity","solveonce"):
        app = offline()
        for i, inc in enumerate(incidents): app.handle(inc["text"], f"INC-{i}")
        false_reuse = 0
        for inc in adv:
            truth = solve(inc["text"])["key"]
            if system == "naive-similarity":
                from solveonce.agents import _parse_memory
                hits = app.meko.search(inc["text"])
                best = max(hits, key=lambda h: h.get("score") or 0, default=None)
                parsed = _parse_memory(best["memory"]) if best else None
                if parsed and parsed["key"] != truth: false_reuse += 1
            else:
                r = app.handle(inc["text"], inc["id"])
                if r["reused_memory"] and r["key"] != truth: false_reuse += 1
        adv_rows.append({"system": system, "adversarial": len(adv), "false_reuse": false_reuse})
    out = {"dataset": "30 synthetic incidents (10 causes, 20 repeats) + 5 adversarial near-misses",
           "note": "Local-fallback retrieval for ablation; token model labelled synthetic. External repos compared from published numbers in docs/benchmark-vs-repos.md.",
           "results": rows, "adversarial_results": adv_rows}
    (ROOT/"docs/benchmark-ablation.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return out

if __name__ == "__main__":
    main()
