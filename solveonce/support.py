"""Support-system layer on top of the memory contract.

Tier-1 triage (memory-first) -> specialist agent (fresh/ambiguous) ->
human escalation (unknown/rejected), known-issue grouping of ticket
batches, and a copilot brief for the human agent. Pure functions over
handle() results, so any channel (dashboard, CLI, HTTP, MCP client,
helpdesk webhook) gets the same routing and grouping.
"""
from __future__ import annotations
import hashlib, re
from . import i18n, research

def fingerprint(text: str) -> str:
    words = sorted(set(re.findall(r"[a-z0-9]+", text.lower())))
    return hashlib.sha256(" ".join(words).encode()).hexdigest()[:12]

SPECIALIST_CHECKS = {
    "db-pool-exhaustion": ["pool active/waiting threads", "leaked-connection stack traces", "peak concurrency vs pool size"],
    "oom-leak": ["heap dump top retainers", "RSS trend vs deploy time", "cache bounds + payload sizes"],
    "tls-expiry": ["cert expiry per endpoint", "renewal job last success", "alert coverage 30/14/7d"],
    "dns-stale": ["dig from 3 regions", "record TTL + last change", "resolver cache state"],
    "disk-full": ["df + inode by mount", "largest dirs (du)", "rotation config + last run"],
    "auth-token": ["token expiry + rotation owner", "401 rate by service", "refresh-path logs"],
    "slow-query": ["EXPLAIN plan", "index coverage filter+sort", "N+1 call sites"],
    "queue-backlog": ["consumer lag by partition", "poison-message DLQ sample", "producer vs consumer rate"],
    "bad-deploy": ["config diff vs last good release", "crashloop exit reason", "rollback readiness"],
    "rate-limit": ["429 rate + Retry-After honoured?", "retry policy + jitter", "hot-response cache hit rate"],
}
GENERIC_CHECKS = ["error logs + timeline", "recent deploys/config changes",
                  "blast radius (users/services)", "reproduction steps"]

def route(status: str, key: str, margin: float = 1.0) -> dict:
    """Tier-1 auto-resolves known issues; specialist takes fresh/ambiguous;
    humans take unknown — and their fix flows back into memory."""
    if status == "reused":
        return {"tier": 1, "agent": "tier1-triage", "action": "auto-resolve-known-issue",
                "reason": "verified fix reused from Meko memory"}
    if key == "unknown" or "escalat" in status:
        return {"tier": 3, "agent": "human-specialist", "action": "human-escalation",
                "reason": "no confident memory or playbook match; human fix will be remembered"}
    if margin < 0.25:
        return {"tier": 2, "agent": "specialist-agent", "action": "specialist-diagnosis",
                "reason": "ambiguous signals; specialist confirms before remembering"}
    return {"tier": 2, "agent": "specialist-agent", "action": "solve-once-then-remember",
            "reason": "memory miss; specialist solves, human approves, Meko remembers"}

def specialist_packet(incident: str, key: str, candidates: list | None = None) -> dict:
    return {"incident": incident, "suspected_key": key,
            "competing_candidates": candidates or [],
            "checks_to_run": SPECIALIST_CHECKS.get(key, GENERIC_CHECKS),
            "collect_from_requester": ["exact error text", "when it started", "who/what is affected"],
            "handoff_rule": "Attach this packet + decision trace; requester never repeats context."}

def group_tickets(tickets: list[dict]) -> dict:
    """Known-issue detector: group a ticket batch by root-cause family
    (multilingual-normalised), so 40 tickets about one outage become one
    known issue with 39 duplicates linked, not 40 separate solves."""
    groups: dict[str, dict] = {}
    for t in tickets:
        text = t.get("text") or t.get("incident") or ""
        norm = i18n.normalize(text, t.get("language"))
        ranked = research.classify_signals(norm["canonical"])
        key = ranked[0]["key"] if ranked and ranked[0]["score"] >= 1.0 else \
            "unknown-" + fingerprint(norm["canonical"])
        g = groups.setdefault(key, {"known_issue": key, "ticket_ids": [],
                                    "languages": set(), "representative": text,
                                    "signals": ranked[0]["matched"] if ranked else []})
        g["ticket_ids"].append(t.get("id") or f"T-{len(g['ticket_ids'])+1}")
        g["languages"].add(norm["language"])
    out = []
    for g in groups.values():
        n = len(g["ticket_ids"])
        out.append({**g, "languages": sorted(g["languages"]), "count": n,
                    "duplicates_linked": n - 1,
                    # labelled model: each duplicate avoided = one fresh solve
                    "est_tokens_avoided": (n - 1) * (2400 - 180),
                    "action": "link duplicates to known issue; solve once" if n > 1
                              else "single ticket; normal triage"})
    out.sort(key=lambda g: -g["count"])
    return {"tickets": len(tickets), "known_issues": len(out),
            "duplicates_linked": sum(g["duplicates_linked"] for g in out),
            "est_tokens_avoided_model": sum(g["est_tokens_avoided"] for g in out),
            "groups": out}

def copilot_brief(result: dict) -> dict:
    """Support copilot: what the human agent sees before replying."""
    status = result.get("status", "reused" if result.get("reused_memory") else "fresh")
    return {
        "summary": f"{result['incident_id']} · {result['key']} · {status} · "
                   f"memory score {result.get('memory_score')} · source {result.get('memory_source')}",
        "suggested_reply": result.get("customer_reply") or i18n.customer_reply(
            result.get("language", "en"), status, result["key"], result["fix"],
            result.get("root_cause", ""), result.get("verification", "")),
        "internal_note": f"Root cause: {result.get('root_cause')} Fix: {result.get('fix')} "
                         f"Verify: {result.get('verification')}",
        "next_action": (result.get("route") or {}).get("action", "review"),
        "guardrail": "Do not apply if signals/key do not match this ticket; "
                     "reject instead — rejection feedback is learned too.",
        "evidence": [f"{t['agent']}:{t['action']}" for t in result.get("decision_trace", [])],
    }
