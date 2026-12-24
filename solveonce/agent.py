"""SolveOnceAgent — the reusable, embeddable agent component.

Give it a ticket/task in any supported language; it searches shared Meko
memory first, reuses a human-verified fix when one exists (Tier-1),
otherwise solves once and — after human approval — remembers it, so the
*next* agent (another website, bot, device or language) reuses it.

    from solveonce import SolveOnceAgent
    agent = SolveOnceAgent(name="support-bot")
    agent.register_tool("apply_fix", my_real_fix_function, mutating=True)
    result = agent.run("Checkout failing: connection pool exhausted")
    # result["status"], result["customer_reply"], result["execution"], ...

Execution safety: known-issue reuse auto-executes; a fresh solve only
executes its mutating tool when approved (execute="approved") or when the
caller explicitly passes approved=True. Register real tools to make the
agent *do* the fix in your system; defaults are labelled simulations.
"""
from __future__ import annotations
import time
from .agents import SolveOnce

class SolveOnceAgent:
    def __init__(self, name="solveonce-agent", meko=None, threshold=0.45,
                 require_human=False):
        self.name = name
        self.brain = SolveOnce(meko=meko, threshold=threshold)
        self.require_human = require_human
        self.tools = {}
        self.register_tool("diagnose", lambda ctx: {
            "root_cause": ctx["root_cause"], "key": ctx["key"]}, mutating=False)
        self.register_tool("apply_fix", lambda ctx: {
            "applied": ctx["fix"], "simulated": True,
            "note": "default tool: register your real apply_fix to execute in your system"},
            mutating=True)
        self.register_tool("verify", lambda ctx: {
            "verification": ctx["verification"], "simulated": True}, mutating=False)

    # -- tools ------------------------------------------------------------
    def register_tool(self, name, handler, mutating=False, description=""):
        self.tools[name] = {"handler": handler, "mutating": mutating,
                            "description": description}
        return self

    # -- main entry: give it a ticket/task, it does it --------------------
    def run(self, task, ticket_id=None, language=None, channel="sdk",
            execute="auto", approved=False, context=None):
        ticket_id = ticket_id or f"TKT-{int(time.time())}"
        result = self.brain.handle(task, ticket_id,
                                   require_human=self.require_human,
                                   language=language, channel=channel)
        result["agent"] = self.name
        result["execution"] = self._execute(result, execute, approved, context)
        return result

    def approve_and_run(self, ticket_id, edited_fix=None, execute="approved",
                        context=None):
        result = self.brain.approve(ticket_id, edited_fix=edited_fix,
                                    approver=self.name)
        if "error" in result:
            return result
        result["agent"] = self.name
        result["execution"] = self._execute(result, execute, True, context)
        return result

    def human_resolve_and_run(self, ticket_id, fix, root_cause="",
                              verification="", key=None, context=None):
        result = self.brain.human_resolve(ticket_id, fix, root_cause,
                                          verification, key=key,
                                          approver=self.name)
        if "error" in result:
            return result
        result["agent"] = self.name
        result["execution"] = self._execute(result, "approved", True, context)
        return result

    def group(self, tickets):
        return self.brain.group(tickets)

    # -- execution ----------------------------------------------------------
    def _execute(self, result, execute, approved, context):
        if execute == "never":
            return {"status": "not-executed", "reason": "execute=never"}
        if result.get("status") == "pending-human-approval":
            return {"status": "awaiting-human-approval",
                    "reason": "only approved fixes are remembered and executed"}
        if result.get("status") == "escalated-not-remembered":
            return {"status": "awaiting-human-specialist",
                    "packet": result.get("specialist_packet")}
        # Fresh solves need explicit approval to run mutating tools;
        # verified known-issue reuse is the auto-execute path.
        may_mutate = approved or execute == "approved" or result.get("reused_memory")
        ctx = {**result, "context": context or {}, "agent": self.name}
        steps = []
        for name in ("diagnose", "apply_fix", "verify"):
            tool = self.tools.get(name)
            if not tool:
                continue
            if tool["mutating"] and not may_mutate:
                steps.append({"tool": name, "status": "skipped-needs-approval"})
                continue
            try:
                out = tool["handler"](ctx)
                steps.append({"tool": name, "status": "done", "output": out})
            except Exception as e:  # tool failure is reported, never hidden
                steps.append({"tool": name, "status": "failed", "error": str(e)})
                return {"status": "failed", "steps": steps}
        done = all(s["status"] == "done" for s in steps)
        return {"status": "completed" if done else "partially-executed",
                "reused_verified_fix": bool(result.get("reused_memory")),
                "steps": steps}
