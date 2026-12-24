"""Three agents, one Meko datapack. Never solve the same incident twice.

Triage   -> searches Meko before anyone spends tokens solving.
Resolver -> solves only on a memory miss, then writes the verified fix back.
Reviewer -> checks a reused fix still fits the new incident's fingerprint;
            a stale/partial match is escalated, never blindly applied.
"""
from __future__ import annotations
import hashlib, json, re, time
from .meko_client import MekoClient
from . import research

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

_BY_KEY = {key: (cause, fix, verify) for _pat, key, cause, fix, verify in PLAYBOOK}

def solve(incident: str) -> dict:
    """Scored negation-aware classification, not first-match: an adversarial
    mention ("pool healthy, disk full") resolves to the active family."""
    ranked = research.classify_signals(incident)
    if ranked and ranked[0]["score"] >= 1.0:
        # ambiguous: runner-up nearly ties and neither is decisive
        if len(ranked) > 1 and ranked[1]["score"] >= 0.92 * ranked[0]["score"] \
                and ranked[0]["score"] < 2.0:
            pass  # still pick top; reviewer margin gate handles reuse safety
        key = ranked[0]["key"]
        cause, fix, verify = _BY_KEY[key]
        return {"key": key, "root_cause": cause, "fix": fix,
                "verification": verify, "steps": 6,
                "classify": ranked[:3]}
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
        self.pending = {}   # incident_id -> proposed resolution awaiting a human
        self.detectors = []  # SDO detectors compiled from approved resolutions
        self._conv = None

    def handle(self, incident: str, incident_id="INC-?", require_human=False) -> dict:
        """require_human=True: a fresh solve is only *proposed*; nothing is
        written to Meko until approve() — the human learns the system.
        Benchmark/demo use auto-approval, labelled in the trace."""
        t0 = time.time(); trace = []
        if self._conv is None:
            conv = self.meko.start_conversation("SolveOnce incident handling")
            self._conv = conv.get("conversation_id")
            trace.append({"agent":"system","action":"meko.conversation_create","source":conv["source"]})
        # 0. SDO detector layer: zero-token predicates over text/telemetry.
        stm = research.stm_state(incident)
        det_hits = [research.run_detector(d, incident) for d in self.detectors]
        fired = [d for d in det_hits if d["fired"]]
        if fired:
            trace.append({"agent":"detector","action":"sdo.detector-fired",
                          "key":fired[0]["key"],"detector_tokens":0,
                          "params":fired[0]["params"]})
        candidates = research.contrastive_candidates(incident, PLAYBOOK)
        margin = (candidates[0]["score"]-candidates[1]["score"]) if len(candidates)>1 else 1.0
        # 1. Triage: memory first (OpsMem STM state in trace)
        hits = self.meko.search(incident, agent_id="triage-agent")
        buckets = self.meko.context_search_all(incident, self._conv)
        kb_hits = buckets.get("knowledge_base") or []
        trace.append({"agent": "triage", "action": "meko.context_search",
                      "hits": len(hits), "source": self.meko.source,
                      "buckets": {k: len(buckets.get(k) or []) for k in
                                  ("memory", "knowledge_base", "conversation")},
                      "match_quality": buckets.get("match_quality"),
                      "device": getattr(self.meko, "device_id", None)})
        # Promoted memories leave private memory and live in the knowledge
        # bucket, so triage must parse every context_search bucket.
        for bucket in ("knowledge_base", "conversation"):
            for h in buckets.get(bucket) or []:
                if not isinstance(h, dict): continue
                text = h.get("chunk_text") or h.get("memory") or h.get("text") or h.get("content") or ""
                # distance-based score (rerank_score saturates near 1.0)
                score = h.get("score") or (
                    1 - h["distance"] if isinstance(h.get("distance"), (int, float)) else 0)
                if "SOLVEONCE_JSON:" in text:
                    hits.append({"memory": text, "score": min(float(score), 0.99),
                                 "id": h.get("id"), "bucket": bucket})
        # 1b. Second retrieval pass (false-negative rescue): if nothing
        # clears the semantic threshold, re-query Meko with canonical
        # family terms + memory/knowledge MCP search and merge. Zero LLM
        # tokens; only runs on a would-be miss.
        def _parsed(hits_):
            out = []
            for h in hits_:
                parsed = _parse_memory(h.get("memory", "") or h.get("chunk_text", "") or h.get("text", ""))
                if parsed:
                    out.append((parsed, float(h.get("score") or 0), h.get("bucket", "memory")))
            return out
        parsed_hits = _parsed(hits)
        classified_key = candidates[0]["key"] if candidates else None
        if (not parsed_hits or max(sc for _, sc, _ in parsed_hits) < self.threshold
                or (classified_key and max((sc for r, sc, _ in parsed_hits if r["key"] == classified_key), default=0) < self.threshold)):
            eq = research.expanded_query(incident)
            if eq != incident:
                extra = self.meko.search(eq, agent_id="triage-agent", limit=8)
                trace.append({"agent": "triage", "action": "meko.expanded-retrieval",
                              "hits": len(extra), "source": self.meko.source})
                hits = hits + extra
                if self.meko.source == "meko":
                    for fn, name in ((self.meko.memory_search_mcp, "memory_search"),
                                     (self.meko.kb_search, "knowledgebase_search")):
                        r = fn(eq, self._conv)
                        trace.append({"agent": "triage", "action": f"meko.{name}",
                                      "hits": len(r.get("results") or []), "source": r["source"]})
                        for h in r.get("results") or []:
                            if isinstance(h, dict):
                                text = h.get("memory") or h.get("chunk_text") or h.get("text") or ""
                                score = h.get("score") or (1 - h["distance"] if isinstance(h.get("distance"), (int, float)) else 0)
                                if "SOLVEONCE_JSON:" in text:
                                    hits.append({"memory": text, "score": min(float(score), 0.99),
                                                 "bucket": name})
                parsed_hits = _parsed(hits)
        # Dedup by key: keep best score, count bucket consensus (memory +
        # knowledge + conversation agreeing is independent evidence).
        by_key: dict = {}
        for parsed, sc, bucket in parsed_hits:
            k = parsed["key"]
            if k not in by_key:
                by_key[k] = {"record": parsed, "score": sc, "buckets": {bucket}}
            else:
                by_key[k]["buckets"].add(bucket)
                if sc > by_key[k]["score"] or (parsed.get("version", 1) > by_key[k]["record"].get("version", 1) and sc >= by_key[k]["score"] - 0.05):
                    by_key[k].update(record=parsed, score=max(sc, by_key[k]["score"]))
        # 2. Reviewer: rerank ALL candidates by fused confidence, not just
        # the top semantic hit — a correct second hit beats a wrong first.
        current = solve(incident)
        margin = 1.0
        if len(candidates) > 1 and candidates[0]["score"]:
            margin = (candidates[0]["score"] - candidates[1]["score"]) / candidates[0]["score"]
        det_by_key = {d["key"]: d for d in det_hits}
        ranked_cands = []
        for k, c in by_key.items():
            res = research.resonance(stm, c["record"], c["score"])
            det = det_by_key.get(k) or {}
            if not det and c["record"].get("detector"):
                # Detector compiled on another device/session, stored in
                # the Meko record: revive it here (any-device reuse).
                det = research.run_detector(c["record"]["detector"], incident)
            conf = research.reuse_confidence(
                c["score"], res["resonance"], bool(det.get("fired")),
                current["key"] == k, len(c["buckets"]),
                res["usefulness"], bool(det.get("guards_tripped")), margin)
            ranked_cands.append({**c, "key": k, "resonance": res, "conf": conf,
                                 "detector": det})
        ranked_cands.sort(key=lambda c: -c["conf"]["confidence"])
        best = ranked_cands[0]["record"] if ranked_cands else None
        best_score = ranked_cands[0]["score"] if ranked_cands else 0.0
        chosen = None
        for c in ranked_cands:
            legacy = c["score"] >= self.threshold and current["key"] == c["key"]
            fused = (c["conf"]["confidence"] >= max(0.52, self.threshold) and c["score"] >= 0.12
                     and current["key"] == c["key"]  # detector corroborates, never substitutes for key agreement
                     and not c["detector"].get("guards_tripped"))
            if legacy or fused:
                chosen = c; break
        if chosen:
            best, best_score = chosen["record"], chosen["score"]
            res = chosen["resonance"]
            tier = research.recall_tier(res["resonance"], margin)
            det_fired = bool(chosen["detector"].get("fired"))
            # Tiered token model (labelled synthetic): detector+card is
            # cheapest, full record is the struggle-gate price.
            tokens = 120 if (det_fired and tier == "phase-card") else 180 if tier == "phase-card" else 350
            trace.append({"agent": "reviewer", "action": "reuse-approved",
                          "score": best_score, "key": best["key"],
                          "confidence": chosen["conf"], "candidates_considered": len(ranked_cands),
                          "resonance": res["resonance"], "recall_tier": tier,
                          "candidates": candidates})
            self.meko.log_conversation(self._conv, incident,
                f"Reused verified fix ({best['key']}, score {best_score:.3f}, confidence {chosen['conf']['confidence']}): {best['fix']}")
            trace.append({"agent":"system","action":"meko.conversation_add_message"})
            tt = self.meko.track_tokens(self._conv, tokens)
            trace.append({"agent":"system","action":"meko.track_token_usage","source":tt["source"],"tokens":tokens})
            r = self._result(incident_id, incident, best, reused=True,
                             score=best_score, trace=trace, t0=t0, steps=1 if det_fired else 2,
                             tokens=tokens)
            r.update({"status":"reused","resonance":res,"confidence":chosen["conf"],
                      "detector":chosen["detector"] if det_fired else None,
                      "phase_card":best.get("phase_card") or research.phase_card(best),
                      "workflow":best.get("workflow") or research.induce_workflow(best),
                      "recall_tier":tier})
            return r
        if ranked_cands:
            top = ranked_cands[0]
            trace.append({"agent": "reviewer", "action": "reuse-rejected-key-mismatch"
                          if current["key"] != top["key"] else "reuse-rejected-low-confidence",
                          "score": top["score"], "confidence": top["conf"],
                          "failure_lesson": research.lesson(top["record"], "failure", "key mismatch / low confidence")})
        # 3. Resolver: solve once; a human approves before it is remembered
        sol = solve(incident)
        record = {**sol, "incident": incident, "fingerprint": fingerprint(incident),
                  "first_seen_id": incident_id, "version": 1}
        if require_human:
            self.pending[incident_id] = {"record": record, "trace": trace, "t0": t0,
                                         "score": best_score, "status": "pending-human-approval"}
            trace.append({"agent":"human","action":"approval-requested","key":sol["key"]})
            r = self._result(incident_id, incident, record, reused=False,
                             score=best_score, trace=trace, t0=t0, steps=sol["steps"])
            r["status"] = "pending-human-approval"; return r
        if sol["key"] == "unknown":
            # Never poison shared memory with an unresolved escalation.
            trace.append({"agent":"reviewer","action":"escalated-not-remembered"})
            r = self._result(incident_id, incident, record, reused=False,
                             score=best_score, trace=trace, t0=t0, steps=sol["steps"])
            r["status"] = "escalated-not-remembered"; return r
        trace.append({"agent":"human","action":"auto-approved-benchmark-mode"})
        return self._remember(incident_id, record, trace, best_score, t0)

    def _remember(self, incident_id, record, trace, score, t0):
        record = research.enrich(record, record["incident"], trace)
        self.detectors = [d for d in self.detectors if d["key"] != record["key"]] + [record["detector"]]
        trace.append({"agent":"resolver","action":"sdo.detector-compiled+awm.workflow-induced",
                      "key":record["key"],"phase_card_tokens":record["phase_card"]["est_tokens"]})
        sol = record
        signals = ", ".join(research.SIGNALS.get(sol["key"], ([], []))[0][:6])
        text = (f"Incident {incident_id}: {record['incident']}\nSignals: {signals}\nRoot cause: {sol['root_cause']}\n"
                f"Fix: {sol['fix']}\nVerification: {sol['verification']}\n"
                f"SOLVEONCE_JSON:{json.dumps(record)}")
        saved = self.meko.remember(text, agent_id="resolver-agent",
                                   metadata={"kind": "incident-resolution", "key": sol["key"],
                                             "fingerprint": record["fingerprint"],
                                             "device_id": getattr(self.meko,"device_id",None),
                                             "device_kind": getattr(self.meko,"device_kind",None),
                                             "version": record.get("version",1)})
        trace.append({"agent": "resolver", "action": "solved+meko.memory_add",
                      "key": sol["key"], "source": saved["source"]})
        # More Meko surfaces, each labelled by source in the trace:
        res = saved.get("result") or {}
        mid = res.get("id") or (res.get("data") or {}).get("id") or res.get("memory_id")
        if not mid and saved["source"] == "meko":
            # REST memory_add may not echo the id; fetch newest via MCP
            try:
                allm = self.meko._mcp("memory_get_all", {"datapack_id": self.meko.ensure_datapack(),
                                       "conversation_id": self._conv or "x"})
                mems = allm.get("memories", [])
                mid = mems[0]["id"] if mems else None
            except Exception:
                mid = None
        art = self.meko.put_artifact(f"resolution-{record['key']}-v{record.get('version',1)}.json", record, self._conv)
        trace.append({"agent":"resolver","action":"meko.artifact_put","source":art["source"]})
        ahash=(art.get("result") or {}).get("content_hash") or (art.get("result") or {}).get("hash")
        ver=self.meko.get_artifact(ahash, self._conv)
        trace.append({"agent":"reviewer","action":"meko.artifact_get-verify",
                      "source":ver["source"],"verified":ver.get("verified")})
        kb = self.meko.upload_knowledge(f"runbook-{record['key']}.md",
            f"# Runbook: {record['key']}\n\nIncident: {record['incident']}\n\nRoot cause: {sol['root_cause']}\n\nFix: {sol['fix']}\n\nVerification: {sol['verification']}\n\nSOLVEONCE_JSON:{json.dumps(record)}\n", self._conv)
        trace.append({"agent":"resolver","action":"meko.knowledgebase_upload+document_status",
                      "source":kb["source"],"indexed":kb.get("indexed"),
                      "document_state":kb.get("document_state")})
        prom = self.meko.promote([mid], self._conv)
        trace.append({"agent":"human","action":"meko.memory_promote-learning","source":prom["source"],"promoted":prom.get("promoted",0)})
        self.meko.log_conversation(self._conv, record["incident"],
            f"Resolved ({sol['key']}): {sol['fix']} Verified: {sol['verification']}")
        trace.append({"agent":"system","action":"meko.conversation_add_message"})
        tt=self.meko.track_tokens(self._conv, 2400)
        trace.append({"agent":"system","action":"meko.track_token_usage","source":tt["source"]})
        r = self._result(incident_id, record["incident"], record, reused=False,
                         score=score, trace=trace, t0=t0, steps=sol["steps"])
        r["status"] = "remembered"; return r

    def approve(self, incident_id, edited_fix=None, approver="human"):
        """Human approves (optionally edits) a proposed fix -> remembered + promoted."""
        item = self.pending.pop(incident_id, None)
        if not item: return {"error": "no pending proposal", "incident_id": incident_id}
        record = item["record"]
        if edited_fix:
            record = {**record, "fix": edited_fix, "version": record.get("version",1)+1,
                      "edited_by": approver}
        item["trace"].append({"agent":"human","action":"approved"+("-with-edit" if edited_fix else ""),
                              "approver": approver})
        return self._remember(incident_id, record, item["trace"], item["score"], item["t0"])

    def reject(self, incident_id, reason="", approver="human"):
        """Human rejects: nothing remembered; feedback itself is learned."""
        item = self.pending.pop(incident_id, None)
        if not item: return {"error": "no pending proposal", "incident_id": incident_id}
        fb = self.meko.remember(
            f"Human rejected proposed fix for {incident_id} ({item['record']['key']}): {reason}",
            agent_id="human-reviewer", metadata={"kind":"human-feedback","key":item["record"]["key"]})
        return {"incident_id": incident_id, "status": "rejected-not-remembered",
                "reason": reason, "feedback_source": fb["source"],
                "failure_lesson": research.lesson(item["record"], "failure", reason)}

    def _result(self, iid, incident, sol, reused, score, trace, t0, steps, tokens=None):
        # Synthetic token model, labelled as such everywhere it is shown:
        # solving from scratch re-reads logs/runbooks (~2400 tok); reuse
        # sends only the phase card (120-180 tok) or full record (350 tok).
        tokens = tokens if tokens is not None else (350 if reused else 2400)
        return {"incident_id": iid, "incident": incident, "reused_memory": reused,
                "memory_score": round(score, 3), "key": sol["key"],
                "root_cause": sol["root_cause"], "fix": sol["fix"],
                "verification": sol["verification"], "agent_steps": steps,
                "est_tokens": tokens, "latency_ms": round((time.time()-t0)*1000),
                "memory_source": self.meko.source, "decision_trace": trace}
