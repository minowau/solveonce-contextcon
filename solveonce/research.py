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
    "db-pool-exhaustion": (["connection pool", "pool exhausted", "too many connections", "pool-wait",
                            "connections saturated", "sessions all checked out", "hikari wait",
                            "waiting for a free session", "database sessions", "pool saturation"],
                           ["disk full", "certificate"]),
    "oom-leak": (["oom", "out of memory", "memory leak", "heap", "oomkilled", "exit 137",
                  "rss climbing", "cgroup limit", "gc thrashing", "evicted memory", "heap pressure"],
                 ["disk", "certificate"]),
    "tls-expiry": (["tls", "certificate", "ssl", "cert expired", "x509", "cert lapsed",
                    "certificate has expired", "handshake failure"],
                   ["connection pool", "disk full"]),
    "dns-stale": (["dns", "nxdomain", "name resolution", "servfail", "host lookup",
                   "cannot find service hostname", "resolver cannot find", "stale record"],
                  ["certificate"]),
    "disk-full": (["disk full", "no space", "inode", "enospc", "filesystem 100",
                   "volume filled", "cannot create files", "writes failing"],
                  ["heap", "oom"]),
    "auth-token": (["401", "unauthorized", "token expired", "bearer expired",
                    "credentials rejected", "jwt validation", "signing token lapsed", "auth failing"],
                   ["429"]),
    "slow-query": (["slow query", "n+1", "full table scan", "query timeout", "seq scan",
                    "unindexed", "hundreds of queries", "orm issuing"],
                   ["connection pool"]),
    "queue-backlog": (["queue", "backlog", "consumer lag", "dead letter", "kafka lag",
                       "messages piling", "dlq", "falling behind producers", "poison messages"],
                      []),
    "bad-deploy": (["deploy", "rollback", "crashloop", "pod restart", "crashloopbackoff",
                    "pods keep restarting", "release unhealthy", "after rollout"],
                   []),
    "rate-limit": (["rate limit", "429", "throttl", "quota exceeded", "retry-after"],
                   ["401"]),
}

# Negation / resolution markers: a signal mentioned as healthy, fixed or
# ruled out must not count toward that family (adversarial near-misses).
_NEG_BEFORE = re.compile(r"\b(no|not|never|without|isn't|isnt|aren't|ruled out|no longer)\b[^,;]{0,24}$")
_NEG_AFTER = re.compile(r"^(?:\s+\w+){0,2}?\s+(healthy|fine|normal|valid|resolves|resolved|empty|fixed|ok|green|succeeded|ready|zero)\b")
_FOCUS = re.compile(r"\b(actual|actually|now|instead|real cause|root cause)\b")
# Non-incident contexts: planning/docs/tests/dashboards mentioning a signal
# are not the incident recurring — reuse must not fire on them.
_NON_INCIDENT = re.compile(r"\b(scheduled|planning|planned|dashboard|docs|documentation|pen test|intentional|requested|freeze announced|next month|how to|tutorial)\b")

def _active(text: str, term: str) -> bool:
    """True if term occurs and is not negated/resolved in its clause."""
    start = 0
    while True:
        i = text.find(term, start)
        if i < 0: return False
        before = text[max(0, i-40):i]
        after = re.split(r"[,;]", text[i+len(term):i+len(term)+28])[0]
        clause_before = re.split(r"[,;]", before)[-1]
        if not _NEG_BEFORE.search(clause_before) and not _NEG_AFTER.search(after):
            return True
        start = i + len(term)

def classify_signals(incident: str) -> list[dict]:
    """Scored, negation-aware family classification (not first-match).

    Specific multi-word signals outweigh generic ones; signals in a focus
    clause ("actual cause is...", "now...") outweigh background mentions.
    Returns [{key, score, matched}] sorted desc, score normalised 0..1-ish.
    """
    text = incident.lower()
    clauses = re.split(r"[,;]", text)
    out = []
    for key, (terms, guards) in SIGNALS.items():
        score, matched = 0.0, []
        for t in terms:
            if _active(text, t):
                w = 1.0 + 0.35 * (len(t.split()) - 1) + (0.5 if any(ch.isdigit() for ch in t) else 0)
                # focus-clause boost
                if any(t in c and _FOCUS.search(c) for c in clauses):
                    w *= 1.8
                score += w; matched.append(t)
        for g in guards:
            if _active(text, g):
                score -= 0.6
        if matched and score > 0:
            out.append({"key": key, "score": round(score, 3), "matched": matched})
    if _NON_INCIDENT.search(text):
        for c in out: c["score"] = round(c["score"] * 0.5, 3)
        out = [c for c in out if c["score"] >= 1.0]
    out.sort(key=lambda c: -c["score"])
    if out:
        top = out[0]["score"]
        for c in out:
            c["confidence"] = round(c["score"] / (top + 1.0), 3)
    return out

def expanded_query(incident: str) -> str:
    """Canonical-signal query for a second Meko retrieval pass: paraphrases
    that miss stored wording still hit the family's canonical terms."""
    ranked = classify_signals(incident)
    terms = []
    for c in ranked[:2]:
        terms += SIGNALS[c["key"]][0]
    return (incident + " " + " ".join(terms)).strip()

def reuse_confidence(semantic: float, resonance_score: float, detector_fired: bool,
                     key_agrees: bool, bucket_consensus: int, usefulness: float,
                     guard_tripped: bool, margin: float) -> dict:
    """Fused reuse confidence. Detector + key agreement can rescue a weak
    semantic score (false-negative reduction); a tripped guard or a close
    competing family vetoes reuse (false-positive protection)."""
    conf = (0.34 * min(semantic, 1.0) + 0.26 * resonance_score
            + (0.16 if detector_fired else 0.0)
            + (0.12 if key_agrees else 0.0)
            + 0.04 * min(bucket_consensus, 2)
            + 0.04 * usefulness
            + (0.04 if margin >= 0.5 else 0.0)
            - (0.30 if guard_tripped else 0.0))
    return {"confidence": round(max(0.0, min(conf, 1.0)), 3),
            "semantic": round(semantic, 3), "resonance": resonance_score,
            "detector": detector_fired, "key_agrees": key_agrees,
            "buckets": bucket_consensus, "guard_tripped": guard_tripped}

# --- 1. SDO: playbook + detector -------------------------------------------
def compile_detector(record: dict) -> dict:
    """Distill an approved resolution into a zero-token detector predicate."""
    must, guards = SIGNALS.get(record["key"], (record.get("detector_terms") or [record["key"]], []))
    return {"key": record["key"], "must_any": must, "negative_guards": guards,
            "playbook": record["fix"], "verification": record["verification"],
            "compiled_from": record.get("first_seen_id"), "version": record.get("version", 1)}

def run_detector(detector: dict, incident: str, telemetry: dict | None = None) -> dict:
    """Deterministic predicate over incident text + telemetry. No LLM, 0 tokens."""
    text = incident.lower()
    matched = [t for t in detector["must_any"] if _active(text, t)]
    tripped_guards = [g for g in detector["negative_guards"] if _active(text, g)]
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
    signals = sorted({t for terms, _ in SIGNALS.values() for t in terms if _active(text, t)})
    severity = "critical" if re.search(r"down|outage|failing|crash|exhausted", text) else \
               "degraded" if re.search(r"slow|lag|backlog|timeout", text) else "unknown"
    return {"signals": signals, "severity": severity, "telemetry": telemetry or {}}

def resonance(stm: dict, record: dict, semantic_score: float) -> dict:
    """Cross-memory resonance: STM state activating LTM experience.
    Raw embedding similarity is only one term — signal overlap with the
    current diagnostic state, key agreement and proven usefulness count too,
    which is what stops a merely-similar-but-wrong memory from being reused."""
    terms, _ = SIGNALS.get(record["key"], ([], []))
    overlap = min(1.0, len(set(stm["signals"]) & set(terms)) / 3.0) if terms else 0.0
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
    """MaTTS-lite: scored competing interpretations (negation-aware);
    the margin between best and runner-up gates recall depth (REM)."""
    ranked = classify_signals(incident)
    return [{"key": c["key"], "score": c["score"], "matched": c["matched"]}
            for c in ranked[:3]]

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
