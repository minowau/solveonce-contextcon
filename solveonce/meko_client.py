"""Meko context-layer client.

Primary path: Meko REST API (local `meko start` on 127.0.0.1:7777, or a
Meko Cloud-linked local instance). The same datapack is reachable by any
MCP client at /mcp (local) or https://mcp.mekodata.ai/mcp (cloud).

Env:
  MEKO_BASE_URL   default http://127.0.0.1:7777
  MEKO_TOKEN      client token (`meko token`) or Meko Cloud API key
  MEKO_DATAPACK   datapack name, default solveonce-incidents
  MEKO_DATAPACK_ID  skip lookup if set

If Meko is unreachable the client falls back to a local JSON store so the
demo still runs offline; every result is labelled with its source so a
fallback run is never passed off as a Meko run.
"""
from __future__ import annotations
import base64, hashlib, json, os, re, subprocess, urllib.request, urllib.error
from pathlib import Path

STOP = set("the a an and or to of in on for with is are was were it this that after before when".split())

def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 2}

class MekoClient:
    def __init__(self, base=None, token=None, datapack=None):
        self.base = (base or os.getenv("MEKO_BASE_URL", "http://127.0.0.1:7777")).rstrip("/")
        self.token = token or os.getenv("MEKO_TOKEN") or self._local_token()
        self.datapack_name = datapack or os.getenv("MEKO_DATAPACK", "solveonce-incidents")
        self.datapack_id = os.getenv("MEKO_DATAPACK_ID")
        self.source = "meko"
        self._fallback_file = Path(os.getenv("SOLVEONCE_FALLBACK", ".solveonce-memory.json"))
        self._fallback: list[dict] = []
        if self._fallback_file.exists():
            try: self._fallback = json.loads(self._fallback_file.read_text())
            except Exception: self._fallback = []

    @staticmethod
    def _local_token():
        try:
            out = subprocess.run([str(Path.home()/".local/bin/meko"), "token"],
                                 capture_output=True, text=True, timeout=5)
            tok = out.stdout.strip().splitlines()[-1].strip() if out.stdout.strip() else ""
            return tok if re.fullmatch(r"[0-9a-f]{32,}", tok) else None
        except Exception:
            return None

    def _req(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, method=method,
            data=json.dumps(body).encode() if body is not None else None,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        with urllib.request.urlopen(req, timeout=15) as r:
            return json.loads(r.read() or b"{}")

    def ensure_datapack(self) -> str:
        if self.datapack_id: return self.datapack_id
        data = self._req("GET", "/api/v1/datapacks").get("data", [])
        for d in data:
            if d.get("datapack_name") == self.datapack_name:
                self.datapack_id = d["datapack_id"]; return self.datapack_id
        created = self._req("POST", "/api/v1/datapacks", {"name": self.datapack_name})
        d = created.get("data", created)
        self.datapack_id = d["datapack_id"]; return self.datapack_id

    def search(self, query: str, agent_id="triage-agent", limit=5) -> list[dict]:
        try:
            pid = self.ensure_datapack()
            res = self._req("POST", f"/api/v1/datapacks/{pid}/search",
                            {"query": query, "limit": limit, "agent_id": agent_id})
            self.source = "meko"
            hits = []
            results = res.get("results", res.get("data", {}).get("results", {}))
            if isinstance(results, dict):
                for h in results.get("memory", []) or []:
                    hits.append({"memory": h.get("memory", ""), "score": h.get("score"),
                                 "id": h.get("id"), "metadata": h.get("metadata") or {}})
            return hits
        except Exception:
            self.source = "local-fallback"
            q = _tokens(query); scored = []
            for m in self._fallback:
                t = _tokens(m["memory"])
                # REM: retrieve on the compact phase-card/head, not the raw record
                head = m["memory"].split("SOLVEONCE_JSON:")[0]
                t = _tokens(head)
                score = len(q & t) / max(1, len(q))
                if score > 0.05:
                    scored.append({**m, "score": round(score, 3)})
            return sorted(scored, key=lambda x: -x["score"])[:limit]

    def remember(self, text: str, agent_id="resolver-agent", metadata=None) -> dict:
        try:
            pid = self.ensure_datapack()
            res = self._req("POST", f"/api/v1/datapacks/{pid}/memories",
                            {"text": text, "agent_id": agent_id, "metadata": metadata or {}})
            self.source = "meko"; return {"source": "meko", "result": res}
        except Exception:
            self.source = "local-fallback"
            entry = {"memory": text, "metadata": metadata or {}, "id": f"local-{len(self._fallback)+1}"}
            self._fallback.append(entry)
            self._fallback_file.write_text(json.dumps(self._fallback, indent=2))
            return {"source": "local-fallback", "result": entry}

    def health(self) -> dict:
        try:
            pid = self.ensure_datapack()
            return {"meko": True, "base": self.base, "datapack": self.datapack_name, "datapack_id": pid}
        except Exception as e:
            return {"meko": False, "base": self.base, "datapack": self.datapack_name,
                    "error": str(e), "fallback_memories": len(self._fallback)}


    # --- Meko MCP surfaces: conversations, knowledge, artifacts, learning ---
    def _mcp(self, tool, args):
        body={"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":tool,"arguments":args}}
        req=urllib.request.Request(self.base+"/mcp",data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream",
                     **({"Authorization":f"Bearer {self.token}"} if self.token else {})})
        with urllib.request.urlopen(req,timeout=30) as r: data=json.loads(r.read())
        if "error" in data: raise RuntimeError(str(data["error"])[:300])
        res=data.get("result",{})
        if res.get("isError"): raise RuntimeError(str(res)[:300])
        # unwrap text content JSON when present
        for c in res.get("content",[]) or []:
            if c.get("type")=="text":
                try: return json.loads(c["text"])
                except Exception: return {"text":c["text"]}
        return res.get("structuredContent",res)

    def start_conversation(self, title, agent_id="solveonce:triage"):
        try:
            pid=self.ensure_datapack()
            r=self._mcp("conversation_create",{"datapack_id":pid,"title":title,"agent_id":agent_id})
            cid=r.get("conversation_id") or r.get("id") or (r.get("data") or {}).get("conversation_id")
            return {"source":"meko","conversation_id":cid,"result":r}
        except Exception as e:
            return {"source":"local-fallback","conversation_id":None,"error":str(e)[:200]}

    def log_conversation(self, conversation_id, incident, outcome, agent_id="solveonce:resolver"):
        if not conversation_id: return {"source":"local-fallback"}
        try:
            r=self._mcp("conversation_add_message",{"conversation_id":conversation_id,
                "datapack_id":self.ensure_datapack(),"agent_id":agent_id,
                "input":incident,"output":outcome})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}

    def upload_knowledge(self, filename, text, conversation_id, agent_id="solveonce:resolver"):
        """Ingest a runbook/resolution doc into the Meko knowledge base."""
        if not conversation_id: return {"source":"local-fallback"}
        raw=text.encode()
        try:
            r=self._mcp("knowledgebase_upload_document",{"datapack_id":self.ensure_datapack(),
                "conversation_id":conversation_id,"agent_id":agent_id,"filename":filename,
                "size":len(raw),"content_hash":hashlib.sha256(raw).hexdigest(),
                "content_head_base64":base64.b64encode(raw).decode()})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}

    def put_artifact(self, filename, obj, conversation_id, agent_id="solveonce:resolver"):
        """Store the versioned resolution JSON as a Meko artifact."""
        if not conversation_id: return {"source":"local-fallback"}
        raw=json.dumps(obj,indent=2).encode()
        try:
            r=self._mcp("artifact_put",{"datapack_id":self.ensure_datapack(),
                "conversation_id":conversation_id,"agent_id":agent_id,"filename":filename,
                "content_type":"application/json","content_base64":base64.b64encode(raw).decode()})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}

    def promote(self, memory_ids, conversation_id, agent_id="solveonce:human-reviewer"):
        """Learning loop: human-approved memories are promoted to knowledge."""
        ids=[i for i in (memory_ids or []) if i and not str(i).startswith("local-")]
        if not conversation_id or not ids: return {"source":"local-fallback","promoted":0}
        try:
            r=self._mcp("memory_promote",{"datapack_id":self.ensure_datapack(),
                "conversation_id":conversation_id,"agent_id":agent_id,"memory_ids":ids})
            return {"source":"meko","promoted":len(ids),"result":r}
        except Exception as e: return {"source":"local-fallback","promoted":0,"error":str(e)[:200]}

    def metrics(self):
        try:
            conv=self.start_conversation("SolveOnce metrics")
            r=self._mcp("datapack_metrics",{"datapack_id":self.ensure_datapack(),"days":30,"conversation_id":conv.get("conversation_id")})
            return {"source":"meko","metrics":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}

    def describe(self):
        try:
            return {"source":"meko","datapack":self._req("GET",f"/api/v1/datapacks/{self.ensure_datapack()}").get("data",{})}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
