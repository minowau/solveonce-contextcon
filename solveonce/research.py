"""Research-grounded memory mechanisms — the cornerstone of SolveOnce.

Each mechanism is a direct, credited adaptation of a recent paper; see
docs/research.md for citations and what was changed for incident reuse.

1. SDO (Li et al., arXiv:2610.14547, 2026) — a resolved incident is distilled
   into a *playbook* plus a deterministic *detector* over telemetry/text.
   Steady-state detection costs zero LLM tokens; the model is invoked only
   when a detector fires or memory misses.
2. OpsMem (Sun et al., arXiv:2607.11357, 2026) — dual memory: short-term
   diagnostic state (STM) vs long-term operational experience (LTM), coupled
   by *cross-memory resonance* instead of raw similarity alone.
3. REM (Chen et al., arXiv:2610.27377, 2026) — memory lifecycle governance:
   what to store (compact phase-structured card), when to recall (card first,
   full record only behind a struggle gate), what to forget (decay/eviction).
4. ReasoningBank (Ouyang et al., arXiv:2509.25140, ICLR 2026) — distill
   generalizable strategies from BOTH successes and failures; contrastive
   candidate scoring (MaTTS-lite) before committing to a reuse.
5. Agent Workflow Memory (Wang et al., ICML 2025) — induce a parameterized
   workflow (variables, not instance values) from a resolved trajectory.
6. G-Memory (Zhang et al., arXiv:2506.07398, NeurIPS 2025) — three tiers:
   insight (generalizable rule) / query (this incident) / interaction (trace).
"""
from __future__ import annotations
import math, re, time

# Signal vocabulary per incident family: the detector's predicate terms and
# the negative guards that must NOT be present for the playbook to apply.
SIGNALS = {
    "db-pool-exhaustion": (["connection pool", "pool exhausted", "too many connections", "pool-wait"],
                           ["disk full", "certificate"]),
    "oom-leak": (["oom", "out of memory", "memory leak", "heap"],
                 ["disk", "certificate"]),
    "tls-expiry": (["tls", "certificate", "ssl", "cert expired"],
                   ["connection pool", "disk full"]),
    "dns-stale": (["dns", "nxdomain", "name resolution"], ["certificate"]),
    "disk-full": (["disk full", "no space", "inode"], ["heap", "oom"]),
    "auth-token": (["401", "unauthorized", "token expired"], ["429"]),
    "slow-query": (["slow query", "n+1", "full table scan", "query timeout"], ["connection pool"]),
    "queue-backlog": (["queue", "backlog", "consumer lag", "dead letter"], []),
    "bad-deploy": (["deploy", "rollback", "crashloop", "pod restart"], []),
    "rate-limit": (["rate limit", "429", "throttl"], ["401"]),
}

# --- 1. SDO: playbook + detector -------------------------------------------
def compile_detector(record: dict) -> dict:
    """Distill an approved resolution into a zero-token detector predicate."""
    must, guards = SIGNALS.get(record["key"], ([record["key"]], []))
    return {"key": record["key"], "must_any": must, "negative_guards": guards,
            "playbook": record["fix"], "verification": record["verification"],
            "compiled_from": record.get("first_seen_id"), "version": record.get("version", 1)}

def run_detector(detector: dict, incident: str, telemetry: dict | None = None) -> dict:
    """Deterministic predicate over incident text + telemetry. No LLM, 0 tokens."""
    text = incident.lower()
    matched = [t for t in detector["must_any"] if t in text]
    tripped_guards = [g for g in detector["negative_guards"] if g in text]
    tele_hits = []
    for k, v in (telemetry or {}).items():
        if detector["key"].split("-")[0] in k and isinstance(v, (int, float)) and v >= 0.8:
            tele_hits.append(k)
    fired = bool(matched or tele_hits) and not tripped_guards
    # AWM-style parameter binding: extract instance values for workflow vars.
    svc = re.search(r"\b([a-z][a-z0-9-]*-(?:api|svc|service|worker|db))\b", text)
    nums = re.findall(r"\b\d+(?:\.\d+)?\s*(?:%|ms|s|gb|mb)?\b", text)
    return {"key": detector["key"], "fired": fired, "matched": matched,
            "telemetry_hits": tele_hits, "guards_tripped": tripped_guards,
            "params": {"service": svc.group(1) if svc else "{service}", "values": nums[:3]},
            "detector_tokens": 0}

# --- 2. OpsMem: STM / LTM resonance -----------------------------------------
def stm_state(incident: str, telemetry: dict | None = None) -> dict:
    """Short-term memory: the current diagnostic state, structured."""
    text = incident.lower()
    signals = sorted({t for terms, _ in SIGNALS.values() for t in terms if t in text})
    severity = "critical" if re.search(r"down|outage|failing|crash|exhausted", text) else \
               "degraded" if re.search(r"slow|lag|backlog|timeout", text) else "unknown"
    return {"signals": signals, "severity": severity, "telemetry": telemetry or {}}

def resonance(stm: dict, record: dict, semantic_score: float) -> dict:
    """Cross-memory resonance: STM state activating LTM experience.
    Raw embedding similarity is only one term — signal overlap with the
    current diagnostic state, key agreement and proven usefulness count too,
    which is what stops a merely-similar-but-wrong memory from being reused."""
    terms, _ = SIGNALS.get(record["key"], ([], []))
    overlap = (len(set(stm["signals"]) & set(terms)) / len(terms)) if terms else 0.0
    usefulness = decay_score(record.get("age_days", 0), record.get("uses", 0),
                             record.get("failures", 0))
    score = 0.45 * semantic_score + 0.30 * overlap + 0.10 * usefulness + \
            (0.15 if overlap > 0 else 0.0)
    return {"resonance": round(min(score, 1.0), 3), "semantic": round(semantic_score, 3),
            "signal_overlap": round(overlap, 3), "usefulness": round(usefulness, 3)}

# --- 3. REM: store / recall / forget ----------------------------------------
def phase_card(record: dict) -> dict:
    """What to store: a compact phase-structured card (~100x smaller than a
    raw trajectory), injected first; the full record is struggle-gated."""
    card = {"detect": SIGNALS.get(record["key"], ([record["key"]], []))[0][:3],
            "diagnose": record["root_cause"], "fix": record["fix"],
            "verify": record["verification"],
            "guardrail": f"Do not apply if: {', '.join(SIGNALS.get(record['key'], ([], []))[1]) or 'key mismatch'}"}
    card["est_tokens"] = max(1, len(str(card)) // 4)
    return card

def recall_tier(res: float, margin: float) -> str:
    """When to recall: card only when resonance is decisive; full record
    behind the struggle gate when the agent is in the uncertain zone."""
    return "phase-card" if res >= 0.6 and margin >= 0.15 else "full-record(struggle-gate)"

def decay_score(age_days: float, uses: int, failures: int) -> float:
    """What to forget: usefulness decays with age, is reinforced by verified
    reuse, and is penalised by failures/rejections (REM eviction input)."""
    base = math.exp(-age_days / 90.0)
    return round(max(0.0, min(1.0, base * (0.6 + 0.1 * min(uses, 4)) - 0.25 * failures)), 3)

def should_forget(record: dict) -> bool:
    return decay_score(record.get("age_days", 0), record.get("uses", 0),
                       record.get("failures", 0)) < 0.15

# --- 4. ReasoningBank: success + failure lessons, contrastive candidates ----
def lesson(record: dict, outcome: str, detail: str = "") -> dict:
    """Distilled strategy from a success OR a failure — failures become
    guardrails, not discarded logs."""
    if outcome == "success":
        content = f"When {record['key']} signals appear, first check: {record['root_cause']} Fix: {record['fix']}"
    else:
        content = f"Do NOT reuse the {record['key']} fix here: {detail or 'rejected/mismatched'}."
    return {"title": f"{record['key']} ({outcome})", "description": record["root_cause"],
            "content": content, "outcome": outcome}

def contrastive_candidates(incident: str, playbook) -> list:
    """MaTTS-lite: score competing interpretations contrastively; the margin
    between best and runner-up gates how much memory we recall (REM)."""
    text = incident.lower(); scored = []
    for pattern, key, *_ in playbook:
        hits = len(re.findall(pattern, text))
        terms, guards = SIGNALS.get(key, ([], []))
        score = hits + 0.5 * sum(t in text for t in terms) - sum(g in text for g in guards)
        if score > 0: scored.append({"key": key, "score": round(score, 2)})
    return sorted(scored, key=lambda c: -c["score"])[:3]

# --- 5. AWM: parameterized workflow induction --------------------------------
def induce_workflow(record: dict) -> dict:
    """Reusable routine with variables replacing instance values."""
    return {"goal": f"Resolve {record['key']} on {{service}}",
            "steps": [
                {"state": "detector fired for {service}", "action": "confirm signals + guards"},
                {"state": "root cause candidate", "action": record["root_cause"]},
                {"state": "applying fix", "action": record["fix"]},
                {"state": "verifying", "action": record["verification"]},
                {"state": "verified", "action": "memory_add + promote; else record failure lesson"}],
            "variables": ["service"]}

# --- 6. G-Memory: insight / query / interaction tiers ------------------------
def tiers(record: dict, incident: str, trace: list) -> dict:
    return {"insight": f"{record['key']}: {record['root_cause']} -> {record['fix']}",
            "query": incident,
            "interaction": [f"{t['agent']}:{t['action']}" for t in trace]}

def enrich(record: dict, incident: str, trace: list) -> dict:
    """Attach every research mechanism to a record before it is remembered."""
    return {**record, "detector": compile_detector(record),
            "workflow": induce_workflow(record), "phase_card": phase_card(record),
            "lesson": lesson(record, "success"), "tiers": tiers(record, incident, trace),
            "remembered_at": int(time.time()), "uses": record.get("uses", 0),
            "failures": record.get("failures", 0)}
