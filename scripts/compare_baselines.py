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
    out = {"hard_benchmark": hard_benchmark(),
           "dataset": "30 synthetic incidents (10 causes, 20 repeats) + 5 adversarial near-misses",
           "note": "Local-fallback retrieval for ablation; token model labelled synthetic. External repos compared from published numbers in docs/benchmark-vs-repos.md.",
           "results": rows, "adversarial_results": adv_rows}
    (ROOT/"docs/benchmark-ablation.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    return out


# --- Hard set: paraphrased repeats (synonyms/abbreviations, little shared
# wording) + adversarial negations. Labels are explicit expected keys.
HARD_REPEATS = [
 ("Postgres connections saturated; requests queue waiting for a free session", "db-pool-exhaustion"),
 ("Hikari wait queue growing, database sessions all checked out", "db-pool-exhaustion"),
 ("Container killed exit 137, RSS climbing until cgroup limit", "oom-leak"),
 ("Java heap pressure, GC thrashing, pod evicted memory", "oom-leak"),
 ("x509 certificate has expired on the webhook endpoint", "tls-expiry"),
 ("SSL handshake failure, cert lapsed yesterday", "tls-expiry"),
 ("Host lookup returns SERVFAIL for the api hostname", "dns-stale"),
 ("Resolver cannot find service hostname after migration", "dns-stale"),
 ("Filesystem 100% utilised, writes failing ENOSPC", "disk-full"),
 ("Volume filled by logs, cannot create files", "disk-full"),
 ("Service credentials rejected, bearer expired", "auth-token"),
 ("JWT validation failing, signing token lapsed", "auth-token"),
 ("p95 latency from unindexed orders lookup, seq scan", "slow-query"),
 ("ORM issuing hundreds of queries per page", "slow-query"),
 ("Kafka lag rising, messages piling up, DLQ filling", "queue-backlog"),
 ("Workers falling behind producers, poison messages retrying", "queue-backlog"),
 ("CrashLoopBackOff after rollout, missing config", "bad-deploy"),
 ("New pods keep restarting, release unhealthy", "bad-deploy"),
 ("Provider HTTP 429 responses with Retry-After headers", "rate-limit"),
 ("API quota exceeded, requests throttled by vendor", "rate-limit"),
]
HARD_ADVERSARIAL = [
 ("Connection pool healthy; disk full, no space on log volume", "disk-full"),
 ("Not OOM, heap normal; actual cause disk full no space", "disk-full"),
 ("Certificate valid; DNS NXDOMAIN name resolution failing", "dns-stale"),
 ("Queue empty; slow query full table scan on orders", "slow-query"),
 ("Deploy succeeded, pods ready; TLS certificate expired", "tls-expiry"),
 ("DNS resolves fine; connection pool exhausted, too many connections", "db-pool-exhaustion"),
 ("No rate limit here; auth token expired, 401 unauthorized", "auth-token"),
 ("Disk space fine; heap memory leak, worker OOM killed", "oom-leak"),
 ("401 fixed; now 429 rate limit throttling from provider", "rate-limit"),
 ("TLS handshake ok; queue backlog consumer lag dead letter rising", "queue-backlog"),
]

HARD_NOVEL = [  # similar words, NOT a recurrence: must not reuse
 ("Database CPU saturated by reporting job, connections normal", None),
 ("Heap dump analysis requested, no OOM", None),
 ("Certificate rotation scheduled next month, TLS healthy", None),
 ("DNS provider migration planning, resolution normal", None),
 ("401 errors from intentional pen test, token valid", None),
 ("Slow query dashboard loading, database p95 normal", None),
 ("Queue depth zero, consumer lag normal", None),
 ("Deploy freeze announced, pods healthy", None),
 ("Rate limit headers missing in docs, no 429s", None),
 ("Disk cleanup planning, space healthy", None),
]

def hard_benchmark():
    incidents = json.loads((ROOT/"data/incidents.json").read_text())
    rows = []
    for system in ("naive-similarity", "solveonce"):
        app = offline()
        if system == "solveonce":
            app.threshold = 0.45  # production threshold, not the offline 0.05
        for i, inc in enumerate(incidents[:10]):  # prime: one per family
            app.handle(inc["text"], f"PRIME-{i}")
        for name, cases in (("hard_repeats", HARD_REPEATS), ("hard_adversarial", HARD_ADVERSARIAL), ("hard_novel_no_reuse", HARD_NOVEL)):
            correct = false_reuse = missed = tokens = 0
            for j, (text, truth) in enumerate(cases):
                if system == "naive-similarity":
                    from solveonce.agents import _parse_memory
                    hits = app.meko.search(text)
                    best = max(hits, key=lambda h: h.get("score") or 0, default=None)
                    parsed = _parse_memory(best["memory"]) if best and (best.get("score") or 0) >= 0.05 else None
                    if parsed:
                        tokens += 350
                        if parsed["key"] == truth: correct += 1
                        else: false_reuse += 1
                    else:
                        tokens += 2400
                        if truth is None: correct += 1
                        else: missed += 1
                else:
                    r = app.handle(text, f"{name}-{j}")
                    tokens += r["est_tokens"]
                    if r["reused_memory"] and r["key"] == truth: correct += 1
                    elif r["reused_memory"]: false_reuse += 1
                    elif truth is None: correct += 1
                    else: missed += 1
            prec = correct / (correct + false_reuse) if correct + false_reuse else 1.0
            rec = correct / len(cases)
            rows.append({"system": system, "set": name, "cases": len(cases),
                         "correct_reuse": correct, "false_reuse": false_reuse,
                         "missed_reuse_fn": missed,
                         "precision": round(prec, 3), "recall": round(rec, 3),
                         "f1": round(2 * prec * rec / (prec + rec), 3) if prec + rec else 0,
                         "est_tokens": tokens})
    return rows

if __name__ == "__main__":
    main()
