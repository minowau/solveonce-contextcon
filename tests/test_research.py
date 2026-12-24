import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solveonce import SolveOnce, research
from solveonce.meko_client import MekoClient

def offline():
    c = MekoClient(base="http://127.0.0.1:9", token="x"); c._fallback = []
    return SolveOnce(meko=c, threshold=0.05)

REC = {"key": "db-pool-exhaustion", "root_cause": "pool too small",
       "fix": "raise pool", "verification": "load test", "first_seen_id": "INC-1"}

def test_sdo_detector_zero_token_and_guards():
    d = research.compile_detector(REC)
    hit = research.run_detector(d, "checkout-api connection pool exhausted 98%")
    assert hit["fired"] and hit["detector_tokens"] == 0
    assert hit["params"]["service"] == "checkout-api"
    assert not research.run_detector(d, "connection pool fine but disk full")["fired"]

def test_opsmem_resonance_beats_raw_similarity():
    stm = research.stm_state("connection pool exhausted, too many connections")
    good = research.resonance(stm, REC, 0.5)
    bad = research.resonance(stm, {**REC, "key": "tls-expiry"}, 0.5)
    assert good["resonance"] > bad["resonance"] and good["signal_overlap"] > 0

def test_rem_card_recall_and_forgetting():
    card = research.phase_card(REC)
    assert card["est_tokens"] < 200 and "guardrail" in card
    assert research.recall_tier(0.9, 0.5) == "phase-card"
    assert "struggle" in research.recall_tier(0.5, 0.01)
    assert research.should_forget({"age_days": 365, "uses": 0, "failures": 2})
    assert not research.should_forget({"age_days": 1, "uses": 3, "failures": 0})

def test_reasoningbank_failure_lesson_and_contrast():
    assert "Do NOT reuse" in research.lesson(REC, "failure", "wrong env")["content"]
    from solveonce.agents import PLAYBOOK
    c = research.contrastive_candidates("connection pool exhausted, too many connections, some throttling", PLAYBOOK)
    assert c and c[0]["key"] == "db-pool-exhaustion"

def test_awm_workflow_and_gmemory_tiers():
    w = research.induce_workflow(REC)
    assert w["variables"] == ["service"] and len(w["steps"]) == 5
    t = research.tiers(REC, "pool exhausted", [{"agent": "triage", "action": "search"}])
    assert set(t) == {"insight", "query", "interaction"}

def test_end_to_end_detector_resonance_card():
    app = offline()
    app.handle("Checkout failing: connection pool exhausted, too many connections", "INC-1")
    r = app.handle("checkout-api again: connection pool exhausted under peak", "INC-2")
    assert r["reused_memory"] and r["detector"]["fired"]
    assert r["resonance"]["resonance"] > 0.5 and r["phase_card"]["est_tokens"] < 200
    assert any(t["action"] == "sdo.detector-fired" for t in r["decision_trace"])
