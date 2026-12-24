import json, sys, threading, urllib.request
from http.server import HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from solveonce import SolveOnceAgent, group_tickets
from solveonce.i18n import normalize, customer_reply
from tests.test_solveonce import offline

def agent(name="a", require_human=False):
    brain = offline(); brain.threshold = 0.45
    ag = SolveOnceAgent(name=name, require_human=require_human)
    ag.brain = brain
    return ag

def test_multilingual_normalize_and_reply():
    for text, lang in [("database connection pool khatm ho gaya", "hi"),
                       ("El pool de conexiones agotado", "es"),
                       ("Pool de connexions épuisé", "fr"),
                       ("le pool de connexions est épuisé", "fr"),
                       ("le pool de connexions est epuise", "fr"),
                       ("Verbindungspool erschöpft", "de"),
                       ("Pool de conexões esgotado", "pt")]:
        n = normalize(text)
        assert n["language"] == lang and "connection pool exhausted" in n["canonical"]
    assert "conocido" in customer_reply("es", "reused", "k", "fix", verify="ok")

def test_agent_learns_other_agent_reuses_and_executes():
    bot = agent("support-bot", require_human=True)
    widget = agent("website-widget")
    widget.brain.meko = bot.brain.meko  # shared memory, like one datapack
    widget.brain.meko._fallback = bot.brain.meko._fallback
    ran = []
    widget.register_tool("apply_fix", lambda ctx: ran.append(ctx["key"]) or {"ok": True},
                         mutating=True)
    r1 = bot.run("database connection pool khatm ho gaya, checkout fail", "T-1")
    assert r1["status"] == "pending-human-approval"
    assert r1["execution"]["status"] == "awaiting-human-approval"
    assert bot.approve_and_run("T-1")["status"] == "remembered"
    r2 = widget.run("El pool de conexiones agotado en checkout", "T-2",
                    channel="website-widget")
    assert r2["reused_memory"] and r2["route"]["tier"] == 1
    assert r2["execution"]["status"] == "completed" and ran == ["db-pool-exhaustion"]
    assert r2["language"] == "es" and r2["searched_before_solving"]
    assert r2["copilot"]["suggested_reply"]

def test_fresh_mutating_tool_needs_approval():
    ag = agent()
    r = ag.run("TLS certificate expired, SSL handshake failing", "T-3")
    assert r["execution"]["status"] == "partially-executed"
    assert any(s["status"] == "skipped-needs-approval" for s in r["execution"]["steps"])
    ag2 = agent(); ag2.brain.meko._fallback = ag.brain.meko._fallback
    r2 = ag2.run("SSL cert expired again, TLS errors", "T-4")
    assert r2["reused_memory"] and r2["execution"]["status"] == "completed"

def test_human_escalation_flows_back():
    ag = agent()
    r = ag.run("quantum flux capacitor humming loudly", "T-5")
    assert r["route"]["tier"] == 3 and r["specialist_packet"]["checks_to_run"]
    assert ag.approve_and_run("T-5").get("error")  # needs a real human fix
    done = ag.human_resolve_and_run("T-5", "Replace flux capacitor.",
                                    "Worn capacitor.", "Humming gone.")
    assert done["status"] == "remembered"
    again = ag.run("quantum flux capacitor humming again", "T-6")
    assert again["reused_memory"] and again["route"]["tier"] == 1

def test_grouping_known_issues_multilingual():
    g = group_tickets([
        {"id": "1", "text": "disk full no space"},
        {"id": "2", "text": "disco lleno en servidor"},
        {"id": "3", "text": "TLS certificate expired"}])
    assert g["known_issues"] == 2 and g["duplicates_linked"] == 1
    assert g["groups"][0]["languages"] == ["en", "es"]

def test_widget_and_api_served_for_embedding():
    import app as appmod
    srv = HTTPServer(("127.0.0.1", 0), appmod.H)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        widget = urllib.request.urlopen(f"http://127.0.0.1:{port}/widget.js").read().decode()
        assert "SolveOnce" in widget and "/api/agent/run" in widget
        demo = urllib.request.urlopen(f"http://127.0.0.1:{port}/embed-demo").read().decode()
        assert "Acme Shop" in demo and "widget.js" in demo
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/agent/run",
            data=json.dumps({"task": "disk full, no space left"}).encode(),
            headers={"Content-Type": "application/json", "Origin": "https://other.example"})
        resp = urllib.request.urlopen(req)
        assert resp.headers.get("Access-Control-Allow-Origin")
        body = json.loads(resp.read())
        assert body["key"] == "disk-full" and body["execution"] and body["copilot"]
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/group",
            data=json.dumps({"tickets": [{"id": "1", "text": "disk full"},
                                          {"id": "2", "text": "disco lleno"}]}).encode(),
            headers={"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(req).read())["duplicates_linked"] == 1
    finally:
        srv.shutdown()
