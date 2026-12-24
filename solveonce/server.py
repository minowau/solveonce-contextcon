"""SolveOnce dashboard. Stdlib only, any device.

  python3 app.py                      # this device: http://127.0.0.1:8099
  HOST=0.0.0.0 PORT=8099 python3 app.py   # phone/tablet/laptop on your LAN
  SOLVEONCE_TOKEN=secret HOST=0.0.0.0 python3 app.py  # require Bearer token
"""
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from solveonce import SolveOnce, SolveOnceAgent

APP = SolveOnce()
AGENT = SolveOnceAgent(name="website-agent")
AGENT.brain = APP  # one shared brain/memory for dashboard + widget + API
ROOT = Path(__file__).parent.parent  # repo root in a checkout
_PKG = Path(__file__).parent          # installed package dir

def _asset(*parts):
    """Widget/example/incidents: repo layout first, packaged copy second."""
    for base in (ROOT, _PKG / "assets", _PKG):
        p = base.joinpath(*parts)
        if p.exists(): return p
    return ROOT.joinpath(*parts)
HISTORY = []

PAGE = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><link rel=manifest href=/manifest.json><meta name=theme-color content="#0b1020"><title>SolveOnce — Never Solve It Twice</title>
<style>body{font-family:system-ui;margin:0;background:#0b1020;color:#e8ecf8}main{max-width:920px;margin:auto;padding:32px}@media(max-width:640px){main{padding:16px}h1{font-size:32px}button{width:100%}}
h1{font-size:42px;margin:0}.sub{color:#9fb0d8}textarea{width:100%;height:90px;border-radius:12px;padding:14px;font-size:16px}
button{background:#6c5cff;color:#fff;border:0;padding:13px 22px;border-radius:12px;font-size:16px;cursor:pointer;margin:6px 6px 0 0}
.card{background:#151c36;border:1px solid #2a3560;border-radius:16px;padding:20px;margin-top:18px;white-space:pre-wrap}
.badge{display:inline-block;padding:4px 12px;border-radius:99px;background:#123d2b;color:#5eead4}
.badge.fresh{background:#3d2b12;color:#fbbf24}.stats{display:flex;gap:14px;flex-wrap:wrap}.stat{background:#151c36;border-radius:14px;padding:16px;min-width:150px}
.stat b{font-size:28px;display:block}</style></head><body><main>
<h1>SolveOnce</h1><p class=sub>Never solve it twice. Triage, Resolver and Reviewer agents share one
<b>Meko</b> datapack — the second time an incident appears, the verified fix is reused, not re-derived.
ContextCon Challenge 2 · Tier-1 triage → specialist → human · multilingual · embeddable widget at /widget.js, demo other-website at /embed-demo.</p>
<div class=stats id=stats></div>
<p><textarea id=inc>Checkout API failing: database connection pool exhausted, too many connections waiting</textarea></p>
<button onclick=run()>Handle incident</button>
<button onclick=runHuman()>Propose fix (human approves)</button>
<button onclick=demo()>Run 30-incident synthetic demo</button>
<div id=out></div>
<script>
async function j(u,o){const r=await fetch(u,o);return r.json()}
function show(r){document.getElementById('out').innerHTML=
 `<div class=card><span class="badge ${r.reused_memory?'':'fresh'}">${r.reused_memory?'♻ REUSED FROM MEKO MEMORY':'🆕 SOLVED FRESH + REMEMBERED'}</span>
 <h3>${r.incident_id} · ${r.key} · memory score ${r.memory_score}</h3>
 <b>Root cause:</b> ${r.root_cause}\\n<b>Fix:</b> ${r.fix}\\n<b>Verification:</b> ${r.verification}
 \\n<b>Est. tokens:</b> ${r.est_tokens} · <b>steps:</b> ${r.agent_steps} · <b>${r.latency_ms} ms</b> · source: ${r.memory_source}
 \\n<b>Decision trace:</b> ${r.decision_trace.map(t=>t.agent+':'+t.action).join(' → ')}</div>`}
async function stats(){const s=await j('/api/stats');document.getElementById('stats').innerHTML=
 [['Handled',s.handled],['Reused',s.reused],['Reuse %',s.reuse_pct],['Est. tokens saved',s.tokens_saved],['Meko',s.meko?'connected':'fallback']]
 .map(x=>`<div class=stat><b>${x[1]}</b>${x[0]}</div>`).join('')}
let lastId=null;
async function runHuman(){const r=await j('/api/handle',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({incident:document.getElementById('inc').value,require_human:true})});lastId=r.incident_id;show(r);
 document.getElementById('out').innerHTML+=`<div class=card><b>Human approval:</b> nothing is remembered until you approve.<br><button onclick=approve()>✓ Approve + remember in Meko</button><button onclick=reject()>✗ Reject (learn feedback)</button></div>`;stats()}
async function approve(){show(await j('/api/approve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({incident_id:lastId})}));stats()}
async function reject(){const r=await j('/api/reject',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({incident_id:lastId,reason:'rejected in dashboard'})});document.getElementById('out').innerHTML=`<div class=card>${JSON.stringify(r,null,2)}</div>`;stats()}
async function run(){show(await j('/api/handle',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({incident:document.getElementById('inc').value})}));stats()}
async function demo(){const d=await j('/api/demo',{method:'POST'});show(d.last);stats();
 document.getElementById('out').innerHTML+=`<div class=card>${JSON.stringify(d.metrics,null,2)}</div>`}
stats()</script></main></body></html>"""

class H(BaseHTTPRequestHandler):
    def _cors(self):
        # Embeddable on any website: widget calls cross-origin.
        self.send_header("Access-Control-Allow-Origin", os.getenv("SOLVEONCE_CORS", "*"))
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
    def _json(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self._cors()
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()
    def _authed(self):
        tok = os.getenv("SOLVEONCE_TOKEN")
        return not tok or self.headers.get("Authorization") == f"Bearer {tok}"
    def do_GET(self):
        if self.path == "/widget.js":
            body = _asset("embed/solveonce-widget.js").read_bytes()
            self.send_response(200); self.send_header("Content-Type", "application/javascript")
            self._cors(); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        elif self.path == "/embed-demo":
            body = _asset("embed/example-other-website.html").read_bytes().replace(
                b"http://127.0.0.1:8099",
                ("http://" + self.headers.get("Host", "127.0.0.1:8099")).encode())
            self.send_response(200); self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        elif self.path == "/manifest.json":
            self._json({"name":"SolveOnce","short_name":"SolveOnce","start_url":"/",
                        "display":"standalone","background_color":"#0b1020","theme_color":"#0b1020","icons":[]})
        elif self.path == "/api/meko-coverage":
            self._json(APP.meko.coverage(APP._conv))
        elif self.path == "/api/stats":
            reused = sum(r["reused_memory"] for r in HISTORY)
            self._json({"handled": len(HISTORY), "reused": reused,
                        "reuse_pct": round(100*reused/len(HISTORY), 1) if HISTORY else 0,
                        "tokens_saved": reused * (2400-350), "meko": APP.meko.health()["meko"]})
        elif self.path == "/api/health":
            self._json(APP.meko.health())
        else:
            body = PAGE.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html"); self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        if not self._authed():
            self.send_response(401); self.end_headers(); return
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}") if length else {}
        if self.path == "/api/handle":
            r = APP.handle(payload.get("incident", ""), f"INC-{len(HISTORY)+1:03d}", require_human=bool(payload.get("require_human")))
            HISTORY.append(r); self._json(r)
        elif self.path in ("/api/approve", "/api/reject"):
            iid = payload.get("incident_id", "")
            r = (APP.approve(iid, edited_fix=payload.get("edited_fix") or None)
                 if self.path == "/api/approve" else APP.reject(iid, reason=payload.get("reason", "")))
            if "error" not in r: HISTORY.append(r)
            self._json(r)
        elif self.path == "/api/agent/run":
            # Embeddable agent API: give it a ticket/task, it does it.
            r = AGENT.run(payload.get("task") or payload.get("incident", ""),
                          payload.get("ticket_id") or f"INC-{len(HISTORY)+1:03d}",
                          language=payload.get("language"),
                          channel=payload.get("channel", "api"),
                          execute=payload.get("execute", "auto"),
                          approved=bool(payload.get("approved")),
                          context=payload.get("context"))
            HISTORY.append(r); self._json(r)
        elif self.path == "/api/group":
            self._json(APP.group(payload.get("tickets", [])))
        elif self.path == "/api/human-resolve":
            r = AGENT.human_resolve_and_run(payload.get("incident_id", ""),
                                            payload.get("fix", ""),
                                            payload.get("root_cause", ""),
                                            payload.get("verification", ""),
                                            key=payload.get("key"))
            if "error" not in r: HISTORY.append(r)
            self._json(r)
        elif self.path == "/api/demo":
            incidents = json.loads(_asset("data/incidents.json").read_text())
            results = [APP.handle(i["text"], i["id"]) for i in incidents]
            HISTORY.extend(results)
            reused = sum(r["reused_memory"] for r in results)
            self._json({"last": results[-1], "metrics": {
                "dataset": "synthetic 30 incidents / 10 root causes",
                "reused": reused, "reuse_pct": round(100*reused/len(results), 1),
                "est_tokens": sum(r["est_tokens"] for r in results),
                "est_tokens_baseline": len(results)*2400}})
        else:
            self.send_response(404); self.end_headers()
    def log_message(self, *a): pass

def main():
    host, port = os.getenv("HOST", "127.0.0.1"), int(os.getenv("PORT", "8099"))
    print(f"SolveOnce on http://{host}:{port}  device={APP.meko.device_id}  Meko:", APP.meko.health())
    HTTPServer((host, port), H).serve_forever()

if __name__ == "__main__":
    main()
