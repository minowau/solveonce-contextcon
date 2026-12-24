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
import json, os, re, subprocess, urllib.request, urllib.error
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
                score = len(q & t) / max(1, len(q | t))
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
