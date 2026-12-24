import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solveonce import SolveOnce, solve
from solveonce.meko_client import MekoClient

def offline(tmp_path=None):
    c = MekoClient(base="http://127.0.0.1:9", token="x")
    c._fallback = []
    return SolveOnce(meko=c, threshold=0.05)

def test_playbook_match():
    assert solve("connection pool exhausted")["key"] == "db-pool-exhaustion"
    assert solve("something entirely new")["key"] == "unknown"

def test_second_time_reuses_memory():
    app = offline()
    first = app.handle("Checkout failing: connection pool exhausted, too many connections", "INC-1")
    second = app.handle("Again connection pool exhausted under peak traffic", "INC-2")
    assert first["reused_memory"] is False
    assert second["reused_memory"] is True
    assert second["est_tokens"] < first["est_tokens"]
    assert any(t["agent"]=="triage" for t in second["decision_trace"])

def test_unrelated_incident_not_reused():
    app = offline()
    app.handle("TLS certificate expired, SSL handshake failing", "INC-1")
    other = app.handle("Disk full, no space left on log volume", "INC-2")
    assert other["reused_memory"] is False
    assert other["key"] == "disk-full"

def test_threshold_blocks_weak_match():
    app = offline(); app.threshold = 0.99
    app.handle("connection pool exhausted", "INC-1")
    again = app.handle("connection pool exhausted again", "INC-2")
    assert again["reused_memory"] is False

def test_key_mismatch_rejected():
    import json
    app = offline(); app.threshold = 0.01
    stored = {"key": "disk-full", "root_cause": "x", "fix": "y", "verification": "z"}
    app.meko._fallback = [{"memory": "connection pool exhausted SOLVEONCE_JSON:" + json.dumps(stored), "metadata": {}, "id": "local-1"}]
    r = app.handle("connection pool exhausted too many connections", "INC-2")
    assert r["reused_memory"] is False and r["key"] == "db-pool-exhaustion"
    assert any(t["action"] == "reuse-rejected-key-mismatch" for t in r["decision_trace"])

def test_fallback_is_labelled():
    app = offline()
    r = app.handle("TLS certificate expired", "INC-1")
    assert r["memory_source"] == "local-fallback"
    assert any(t.get("source")=="local-fallback" for t in r["decision_trace"])

def test_unknown_escalates():
    r = offline().handle("quantum flux capacitor humming", "INC-9")
    assert r["key"] == "unknown" and r["reused_memory"] is False
    assert r["agent_steps"] == 8

def test_trace_and_tokens_on_reuse():
    app = offline()
    app.handle("queue backlog consumer lag dead letter", "INC-1")
    r = app.handle("queue backlog consumer lag again", "INC-2")
    assert r["reused_memory"] is True
    assert r["est_tokens"] == 350 and r["agent_steps"] == 2
    assert [t["agent"] for t in r["decision_trace"] if t["agent"] in ("triage","reviewer")] == ["triage", "reviewer"]

def test_fingerprint_stable():
    from solveonce.agents import fingerprint
    assert fingerprint("Pool Exhausted!") == fingerprint("exhausted pool")


def test_human_approval_gate():
    app = offline()
    r = app.handle("connection pool exhausted, too many connections", "INC-H1", require_human=True)
    assert r["status"] == "pending-human-approval"
    # not remembered yet: a repeat must not reuse
    r2 = app.handle("connection pool exhausted again", "INC-H2", require_human=True)
    assert r2["reused_memory"] is False
    approved = app.approve("INC-H1")
    assert approved["status"] == "remembered"
    r3 = app.handle("connection pool exhausted under peak", "INC-H3")
    assert r3["reused_memory"] is True

def test_human_reject_and_edit():
    app = offline()
    app.handle("TLS certificate expired", "INC-H4", require_human=True)
    rej = app.reject("INC-H4", reason="wrong runbook")
    assert rej["status"] == "rejected-not-remembered"
    app.handle("disk full no space left", "INC-H5", require_human=True)
    ed = app.approve("INC-H5", edited_fix="Rotate logs daily; alert at 70%.")
    assert ed["fix"].startswith("Rotate logs")
    assert app.approve("INC-nope").get("error")

def test_naive_vs_gated_false_reuse():
    # The innovation claim: similarity alone false-reuses; the key gate doesn't.
    import subprocess, json as _json
    out = subprocess.run(["python3", "scripts/compare_baselines.py"],
                         capture_output=True, text=True)
    data = _json.loads(out.stdout)
    rows = {r["system"]: r for r in data["results"]}
    assert rows["solveonce"]["false_reuse"] == 0
    assert rows["solveonce"]["correct_reuse"] == 20
    assert rows["naive-similarity"]["false_reuse"] > 0
    adv = {r["system"]: r for r in data["adversarial_results"]}
    assert adv["solveonce"]["false_reuse"] == 0

def test_meko_coverage_contract():
    from solveonce.meko_client import MekoClient
    # every non-destructive surface is wired; deletes/shares deliberately not
    assert "context_search" in MekoClient.USED_TOOLS
    assert "knowledgebase_document_status" in MekoClient.USED_TOOLS
    assert "artifact_get" in MekoClient.USED_TOOLS
    assert not any("delete" in t or "share" in t for t in MekoClient.USED_TOOLS)
    c = MekoClient(base="http://127.0.0.1:9", token="x")
    cov = c.coverage()
    assert cov["source"] == "local-fallback"  # labelled, never faked

def test_device_identity_stamped():
    app = offline()
    assert app.meko.device_id  # any device gets an identity for trace/metadata
