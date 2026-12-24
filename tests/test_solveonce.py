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
    assert second["decision_trace"][0]["agent"] == "triage"

def test_unrelated_incident_not_reused():
    app = offline()
    app.handle("TLS certificate expired, SSL handshake failing", "INC-1")
    other = app.handle("Disk full, no space left on log volume", "INC-2")
    assert other["reused_memory"] is False
    assert other["key"] == "disk-full"
