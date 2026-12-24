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
import base64, hashlib, json, os, platform, re, subprocess, time, urllib.request, urllib.error, uuid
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
        self.device_id = os.getenv("SOLVEONCE_DEVICE_ID") or platform.node() or "unknown-device"
        self.device_kind = os.getenv("SOLVEONCE_DEVICE_KIND") or platform.system().lower() or "unknown"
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
            # BM25-flavoured IDF over memory heads + character-trigram fuzzy
            # matching for typos ("exausted"). Concept/synonym expansion is
            # done by the caller via expanded_query(); heads carry canonical
            # Signals: lines so paraphrases share vocabulary with memory.
            import math
            heads = [m["memory"].split("SOLVEONCE_JSON:")[0] for m in self._fallback]
            doc_tokens = [_tokens(h) for h in heads]
            df: dict = {}
            for t in doc_tokens:
                for w in t: df[w] = df.get(w, 0) + 1
            n = max(1, len(doc_tokens))
            def idf(w): return math.log(1 + (n - df.get(w, 0) + 0.5) / (df.get(w, 0) + 0.5)) + 0.1
            def tri(w): return {w[i:i+3] for i in range(len(w) - 2)} if len(w) > 3 else {w}
            q = _tokens(query); scored = []
            q_weight = sum(idf(w) for w in q) or 1.0
            for m, t in zip(self._fallback, doc_tokens):
                exact = sum(idf(w) for w in q & t)
                fuzzy = 0.0
                for w in q - t:
                    if len(w) > 4:
                        best = max((len(tri(w) & tri(d)) / max(1, len(tri(w) | tri(d)))
                                    for d in t if abs(len(d) - len(w)) <= 2), default=0)
                        if best >= 0.45: fuzzy += 0.6 * idf(w) * best
                # IDF cosine: long expanded queries must not dilute a
                # short exact head below the retrieval floor.
                doc_weight = sum(idf(w) for w in t) or 1.0
                cosine = (exact + fuzzy) / (q_weight * doc_weight) ** 0.5
                coverage = (exact + fuzzy) / q_weight
                coverage *= 0.7 + 0.3 * (len(q & t) / max(1, len(q)))
                score = max(coverage, min(0.99, cosine * 1.6))
                if score > 0.05:
                    scored.append({**m, "score": round(min(score, 0.99), 3)})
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
                "content_head_base64":base64.b64encode(raw[:3072]).decode()})
            # The tool only issues a presigned URL; the file must be POSTed
            # (multipart, fields first) or nothing is ever indexed.
            if r.get("url") and not r.get("already_uploaded"):
                boundary=uuid.uuid4().hex; parts=[]
                for k,v in (r.get("fields") or {}).items():
                    parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
                parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\nContent-Type: text/markdown\r\n\r\n".encode()+raw+f"\r\n--{boundary}--\r\n".encode())
                req=urllib.request.Request(r["url"],data=b"".join(parts),
                    headers={"Content-Type":f"multipart/form-data; boundary={boundary}"},method="POST")
                with urllib.request.urlopen(req,timeout=30) as resp: r["upload_status"]=resp.status
            status=self.kb_document_status(r.get("key"),conversation_id) if r.get("key") else {}
            return {"source":"meko","result":r,"document_state":status.get("state"),
                    "indexed":status.get("state")=="completed" or bool(r.get("already_uploaded"))}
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

    # --- Full Meko surface (final extent): every non-destructive tool ---
    USED_TOOLS = ["context_search","memory_search","knowledgebase_search",
      "memory_add","memory_get_all","memory_get_by_id","memory_update","memory_promote",
      "conversation_create","conversation_add_message","conversation_get","conversation_list","conversation_update",
      "knowledgebase_upload_document","knowledgebase_document_status",
      "artifact_put","artifact_get","datapack_create","datapack_search","datapack_list",
      "datapack_describe","datapack_update","datapack_metrics",
      "track_token_usage","selflearning_status","selflearning_shortfalls","selflearning_verify"]
    # Deliberately unused: *_delete* / datapack_share* (destructive or invites
    # people) and project_* (org filing, not incident memory). Cloud-only
    # tools (track_token_usage, selflearning_*) degrade gracefully locally.
    def tools_list(self):
        body={"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
        req=urllib.request.Request(self.base+"/mcp",data=json.dumps(body).encode(),
            headers={"Content-Type":"application/json","Accept":"application/json, text/event-stream",
                     **({"Authorization":f"Bearer {self.token}"} if self.token else {})})
        with urllib.request.urlopen(req,timeout=15) as r: data=json.loads(r.read())
        return [t["name"] for t in data.get("result",{}).get("tools",[])]
    def coverage(self, conversation_id=None):
        try: avail=self.tools_list()
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200],"used":self.USED_TOOLS}
        return {"source":"meko","available_tools":avail,"available_count":len(avail),
                "used_by_solveonce":[t for t in self.USED_TOOLS if t in avail],
                "cloud_only_pending":[t for t in self.USED_TOOLS if t not in avail],
                "deliberately_unused":[t for t in avail if "delete" in t or "share" in t or t.startswith("project_")]}
    def context_search_all(self, query, conversation_id, agent_id="solveonce:triage", limit=5):
        """One call, three buckets: memory + knowledge_base + conversation."""
        try:
            r=self._mcp("context_search",{"query":query,"conversation_id":conversation_id,
                "agent_id":agent_id,"datapack_id":self.ensure_datapack(),"limit":limit})
            res=r.get("results",{}) if isinstance(r,dict) else {}
            return {"source":"meko","memory":res.get("memory") or [],
                    "knowledge_base":res.get("knowledge_base") or [],
                    "conversation":res.get("conversation") or [],
                    "match_quality":r.get("match_quality"),"agent_hint":r.get("agent_hint")}
        except Exception as e:
            return {"source":"local-fallback","memory":[],"knowledge_base":[],"conversation":[],"error":str(e)[:200]}
    def memory_search_mcp(self, query, conversation_id, agent_id="solveonce:triage", limit=5):
        try:
            r=self._mcp("memory_search",{"query":query,"conversation_id":conversation_id,
                "agent_id":agent_id,"datapack_id":self.ensure_datapack(),"limit":limit})
            return {"source":"meko","results":r.get("results",[])}
        except Exception as e: return {"source":"local-fallback","results":[],"error":str(e)[:200]}
    def kb_search(self, query, conversation_id, agent_id="solveonce:triage", limit=3):
        try:
            r=self._mcp("knowledgebase_search",{"query":query,"conversation_id":conversation_id,
                "agent_id":agent_id,"datapack_id":self.ensure_datapack(),"limit":limit})
            return {"source":"meko","results":r.get("results",[]),"count":r.get("count",0)}
        except Exception as e: return {"source":"local-fallback","results":[],"count":0,"error":str(e)[:200]}
    def kb_document_status(self, document_key, conversation_id):
        if not document_key: return {"source":"local-fallback","state":None}
        for _ in range(6):
            try:
                r=self._mcp("knowledgebase_document_status",{"document_key":document_key,
                    "conversation_id":conversation_id,"datapack_id":self.ensure_datapack()})
                if r.get("state") in ("completed","failed","abandoned","oversized"):
                    return {"source":"meko",**r}
            except Exception as e: return {"source":"local-fallback","state":None,"error":str(e)[:200]}
            time.sleep(0.5)
        return {"source":"meko","state":"indexing"}
    def get_artifact(self, content_hash, conversation_id, agent_id="solveonce:reviewer"):
        if not content_hash: return {"source":"local-fallback","verified":False}
        try:
            r=self._mcp("artifact_get",{"content_hash":content_hash,"conversation_id":conversation_id,
                "datapack_id":self.ensure_datapack(),"agent_id":agent_id})
            raw=base64.b64decode(r.get("content_base64","")) if r.get("content_base64") else b""
            return {"source":"meko","verified":hashlib.sha256(raw).hexdigest()==content_hash if raw else bool(r),
                    "bytes":len(raw)}
        except Exception as e: return {"source":"local-fallback","verified":False,"error":str(e)[:200]}
    def conversation_replay(self, conversation_id, agent_id="solveonce:triage"):
        try:
            r=self._mcp("conversation_get",{"conversation_id":conversation_id,"agent_id":agent_id,
                "include_messages":True,"limit":20,"datapack_id":self.ensure_datapack()})
            msgs=r.get("messages") or (r.get("conversation") or {}).get("messages") or []
            return {"source":"meko","messages":len(msgs)}
        except Exception as e: return {"source":"local-fallback","messages":0,"error":str(e)[:200]}
    def conversation_list(self, conversation_id, limit=5):
        try:
            r=self._mcp("conversation_list",{"datapack_id":self.ensure_datapack(),
                "conversation_id":conversation_id,"agent_id":"solveonce:triage","limit":limit})
            return {"source":"meko","conversations":len(r.get("conversations",[])),"has_more":r.get("has_more")}
        except Exception as e: return {"source":"local-fallback","conversations":0,"error":str(e)[:200]}
    def conversation_update(self, conversation_id, title, agent_id="solveonce:triage"):
        try:
            r=self._mcp("conversation_update",{"conversation_id":conversation_id,"agent_id":agent_id,
                "title":title,"datapack_id":self.ensure_datapack()})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
    def memory_get_all_pages(self, conversation_id, promoted=False):
        out=[]; page=1
        try:
            while page<=20:
                r=self._mcp("memory_get_all",{"datapack_id":self.ensure_datapack(),
                    "conversation_id":conversation_id,"agent_id":"solveonce:triage",
                    "promoted":promoted,"page":page,"page_size":100})
                mems=r.get("memories",[]); out.extend(mems)
                if page>=int(r.get("total_pages") or 1): break
                page+=1
            return {"source":"meko","memories":out,"count":len(out)}
        except Exception as e: return {"source":"local-fallback","memories":[],"count":0,"error":str(e)[:200]}
    def memory_get_by_id(self, memory_id, conversation_id):
        try:
            r=self._mcp("memory_get_by_id",{"memory_id":memory_id,"conversation_id":conversation_id,
                "agent_id":"solveonce:reviewer","datapack_id":self.ensure_datapack()})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
    def memory_update(self, memory_id, text, conversation_id, agent_id="resolver-agent"):
        try:
            r=self._mcp("memory_update",{"memory_id":memory_id,"text":text,
                "conversation_id":conversation_id,"agent_id":agent_id,"datapack_id":self.ensure_datapack()})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
    def datapack_describe_mcp(self, conversation_id):
        try:
            r=self._mcp("datapack_describe",{"datapack_id":self.ensure_datapack(),
                "include_status":True,"conversation_id":conversation_id})
            return {"source":"meko","datapack":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
    def datapack_update_desc(self, conversation_id):
        try:
            r=self._mcp("datapack_update",{"datapack_id":self.ensure_datapack(),
                "description":"SolveOnce incident memory: human-approved verified fixes, runbooks, artifacts and decision traces shared by Triage/Reviewer/Resolver on any device.",
                "conversation_id":conversation_id})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
    def track_tokens(self, conversation_id, total_tokens, name="solveonce-handling"):
        """Meko Cloud tool; local deployments lack it -> labelled skip."""
        try:
            r=self._mcp("track_token_usage",{"conversation_id":conversation_id,"name":name,
                "input_tokens":total_tokens,"output_tokens":0,"total_tokens":total_tokens,
                "model":"synthetic-cost-model","datapack_id":self.ensure_datapack()})
            return {"source":"meko","result":r}
        except Exception as e: return {"source":"cloud-only-unavailable","error":str(e)[:160]}
    def selflearning(self, conversation_id):
        """Cloud self-learning loop: weak-search to-dos; graceful locally."""
        out={}
        for tool in ("selflearning_status","selflearning_shortfalls"):
            try: out[tool]={"source":"meko","result":self._mcp(tool,{"datapack_id":self.ensure_datapack(),"conversation_id":conversation_id,"last":"14d"})}
            except Exception as e: out[tool]={"source":"cloud-only-unavailable","error":str(e)[:160]}
        return out

    def describe(self):
        try:
            return {"source":"meko","datapack":self._req("GET",f"/api/v1/datapacks/{self.ensure_datapack()}").get("data",{})}
        except Exception as e: return {"source":"local-fallback","error":str(e)[:200]}
