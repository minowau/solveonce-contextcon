"""Three agents, one Meko datapack. Never solve the same incident twice.

Triage   -> searches Meko before anyone spends tokens solving.
Resolver -> solves only on a memory miss, then writes the verified fix back.
Reviewer -> checks a reused fix still fits the new incident's fingerprint;
            a stale/partial match is escalated, never blindly applied.
"""
from __future__ import annotations
import hashlib, json, re, time
from .meko_client import MekoClient

# Deterministic synthetic resolver: stands in for an LLM/tool-using agent so
# the benchmark is reproducible. Swap `solve()` for any model; the memory
# contract (search -> reuse-or-solve -> remember) stays identical.
PLAYBOOK = [
    (r"connection pool|pool exhausted|too many connections", "db-pool-exhaustion",
     "Pool size below peak concurrency; leaked connections from unclosed cursors.",
     "Raise pool to 2x peak concurrency, close cursors in finally, add pool-wait timeout + alert at 80%.",
     "Load test at peak concurrency: zero pool-wait timeouts for 30 min."),
    (r"oom|out of memory|memory leak|heap", "oom-leak",
     "Unbounded in-memory cache grows until the container is OOM-killed.",
     "Bound the cache (LRU, 10k entries), stream large payloads, set memory limit alert at 75%.",
     "Soak test 2h: heap plateaus, no OOM kill."),
    (r"tls|certificate|ssl|cert expired", "tls-expiry",
     "Certificate expired because renewal job silently failed.",
     "Renew cert, automate renewal with 30/14/7-day expiry alerts, pin renewal to CI check.",
     "TLS handshake succeeds; expiry monitor green."),
    (r"dns|nxdomain|name resolution", "dns-stale",
     "Stale DNS record after service migration; old IP still cached.",
     "Update record to new endpoint, lower TTL to 60s during migration, flush resolver caches.",
     "dig returns new IP from three regions."),
    (r"disk full|no space|inode", "disk-full",
     "Log rotation disabled; debug logs filled the volume.",
     "Enable rotation (daily, keep 7), compress, alert at 80% disk, purge old debug logs.",
     "Disk below 60%; rotation verified next cycle."),
    (r"401|unauthorized|token expired|auth.*fail", "auth-token",
     "Service token expired; rotation was manual and missed.",
     "Rotate token, move to short-lived tokens with automatic refresh, alert 7 days pre-expiry.",
     "Authenticated calls succeed; refresh observed in logs."),
    (r"slow query|n\+1|full table scan|query.*timeout", "slow-query",
     "Missing index forces full table scan as the table grows.",
     "Add composite index on filter+sort columns, batch N+1 lookups, add query-time alert.",
     "p95 query time back under 200ms."),
    (r"queue|backlog|consumer lag|dead letter", "queue-backlog",
     "Consumer slower than producer after payload size grew; retries amplify load.",
     "Scale consumers, add backpressure + jittered retries, dead-letter poison messages.",
     "Lag drains to zero; DLQ rate normal."),
    (r"deploy|rollback|crashloop|pod.*restart", "bad-deploy",
     "New release crash-loops on a missing env var in one environment.",
     "Roll back, add startup config validation, gate deploys on config diff check.",
     "Pods ready; error rate at baseline."),
    (r"rate limit|429|throttl", "rate-limit",
     "Client retries without backoff and trips the provider rate limit.",
     "Exponential backoff with jitter, respect Retry-After, cache hot responses.",
     "429 rate near zero over 1h."),
]

def fingerprint(text: str) -> str:
    words = sorted(set(re.findall(r"[a-z0-9]+", text.lower())))
    return hashlib.sha256(" ".join(words).encode()).hexdigest()[:12]

def solve(incident: str) -> dict:
    for pattern, key, cause, fix, verify in PLAYBOOK:
        if re.search(pattern, incident.lower()):
            return {"key": key, "root_cause": cause, "fix": fix, "verification": verify, "steps": 6}
    return {"key": "unknown", "root_cause": "No playbook match; needs human investigation.",
            "fix": "Escalate with logs + timeline attached.", "verification": "Human confirms.", "steps": 8}

def _parse_memory(text: str) -> dict | None:
    m = re.search(r"SOLVEONCE_JSON:(\{.*\})", text, re.S)
    if not m: return None
    try: return json.loads(m.group(1))
    except Exception: return None

class SolveOnce:
    def __init__(self, meko: MekoClient | None = None, threshold=0.45):
        self.meko = meko or MekoClient()
        self.threshold = threshold

    def handle(self, incident: str, incident_id="INC-?") -> dict:
        t0 = time.time(); trace = []
        # 1. Triage: memory first
        hits = self.meko.search(incident, agent_id="triage-agent")
        trace.append({"agent": "triage", "action": "meko.context_search",
                      "hits": len(hits), "source": self.meko.source})
        best, best_score = None, 0.0
        for h in hits:
            parsed = _parse_memory(h.get("memory", ""))
            if parsed and (h.get("score") or 0) >= best_score:
                best, best_score = parsed, h.get("score") or 0
        # 2. Reviewer: reuse only a confident, still-applicable match
        if best and best_score >= self.threshold:
            current = solve(incident)
            if current["key"] == best["key"]:
                trace.append({"agent": "reviewer", "action": "reuse-approved",
                              "score": best_score, "key": best["key"]})
                return self._result(incident_id, incident, best, reused=True,
                                    score=best_score, trace=trace, t0=t0, steps=2)
            trace.append({"agent": "reviewer", "action": "reuse-rejected-key-mismatch",
                          "score": best_score})
        # 3. Resolver: solve once, remember forever
        sol = solve(incident)
        record = {**sol, "incident": incident, "fingerprint": fingerprint(incident),
                  "first_seen_id": incident_id}
        text = (f"Incident {incident_id}: {incident}\nRoot cause: {sol['root_cause']}\n"
                f"Fix: {sol['fix']}\nVerification: {sol['verification']}\n"
                f"SOLVEONCE_JSON:{json.dumps(record)}")
        saved = self.meko.remember(text, agent_id="resolver-agent",
                                   metadata={"kind": "incident-resolution", "key": sol["key"],
                                             "fingerprint": record["fingerprint"]})
        trace.append({"agent": "resolver", "action": "solved+meko.memory_add",
                      "key": sol["key"], "source": saved["source"]})
        return self._result(incident_id, incident, record, reused=False,
                            score=best_score, trace=trace, t0=t0, steps=sol["steps"])

    def _result(self, iid, incident, sol, reused, score, trace, t0, steps):
        # Synthetic token model, labelled as such everywhere it is shown:
        # solving from scratch re-reads logs/runbooks (~2400 tok); reuse
        # sends only the retrieved resolution (~350 tok).
        tokens = 350 if reused else 2400
        return {"incident_id": iid, "incident": incident, "reused_memory": reused,
                "memory_score": round(score, 3), "key": sol["key"],
                "root_cause": sol["root_cause"], "fix": sol["fix"],
                "verification": sol["verification"], "agent_steps": steps,
                "est_tokens": tokens, "latency_ms": round((time.time()-t0)*1000),
                "memory_source": self.meko.source, "decision_trace": trace}
