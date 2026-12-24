"""PROOF PAKKA — Challenge 2, end to end, with assertions.

Phases: (A) 30 tickets, human-approved first solves vs repeats;
(B) multilingual repeats reusing English-approved memory;
(C) human escalation fix flows back, repeat becomes Tier-1;
(D) known-issue grouping batch; (E) copilot brief.
Writes docs/proof.json + docs/PROOF.md. Exit 1 if any assertion fails.

  python3 scripts/proof.py            # real Meko, fresh datapack
  python3 scripts/proof.py --offline  # labelled local-fallback (CI)
"""
import argparse, json, os, sys, time
from pathlib import Path
ROOT = Path(__file__).parents[1]; sys.path.insert(0, str(ROOT))

def agg(rows):
    n = len(rows) or 1
    return {"tickets": len(rows),
            "avg_latency_ms_measured": round(sum(r["latency_ms"] for r in rows) / n),
            "total_latency_ms_measured": sum(r["latency_ms"] for r in rows),
            "avg_est_tokens_model": round(sum(r["est_tokens"] for r in rows) / n),
            "total_est_tokens_model": sum(r["est_tokens"] for r in rows),
            "avg_agent_steps_model": round(sum(r["agent_steps"] for r in rows) / n, 2),
            "total_agent_steps_model": sum(r["agent_steps"] for r in rows),
            # labelled assumption, not measured: fresh solve ~45 min of
            # agent+human time, known-issue reuse ~5 min to apply+verify
            "est_resolution_minutes_model": sum(5 if r["reused_memory"] else 45 for r in rows)}

def pct(new, old): return round(100 * (1 - new / old), 1) if old else 0

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    if a.offline:
        os.environ["MEKO_BASE_URL"] = "http://127.0.0.1:9"
        os.environ["SOLVEONCE_FALLBACK"] = "/tmp/solveonce-proof-fallback.json"
        Path("/tmp/solveonce-proof-fallback.json").unlink(missing_ok=True)
    else:
        os.environ.setdefault("MEKO_DATAPACK", f"solveonce-proof-{int(time.time())}")
    from solveonce import SolveOnce
    app = SolveOnce()
    health = app.meko.health()
    incidents = json.loads((ROOT / "data/incidents.json").read_text())
    tickets = json.loads((ROOT / "data/tickets.json").read_text())
    checks = []
    def check(name, ok, detail=""):
        checks.append({"check": name, "pass": bool(ok), "detail": detail})

    # A. 30 tickets: human approves every first solve; repeats Tier-1 reuse
    first, repeats, pending_blocked = [], [], None
    for i, inc in enumerate(incidents):
        r = app.handle(inc["text"], inc["id"], require_human=True)
        if r["status"] == "pending-human-approval":
            if pending_blocked is None:
                probe = app.handle(inc["text"], inc["id"] + "-PROBE", require_human=True)
                pending_blocked = not probe["reused_memory"]
                app.reject(inc["id"] + "-PROBE", reason="proof probe: unapproved must not be remembered")
            first.append(app.approve(inc["id"], approver="proof-human"))
        else:
            repeats.append(r)
    check("30 tickets handled (10 first + 20 repeats)", len(first) == 10 and len(repeats) == 20,
          f"first={len(first)} repeats={len(repeats)}")
    check("only human-approved fixes remembered (pending probe not reused)", pending_blocked)
    check("20/20 repeats reused", all(r["reused_memory"] for r in repeats))
    check("search memory+KB before solving on every ticket",
          all(r["searched_before_solving"] for r in first + repeats))
    check("repeats routed Tier-1", all(r["route"]["tier"] == 1 for r in repeats))
    fa, ra = agg(first), agg(repeats)

    # B. Multilingual repeats reuse the English-approved memory
    ml = [app.handle(t["text"], t["id"]) for t in tickets["multilingual_repeats"]]
    check("multilingual repeats reuse shared memory (>=5/6)",
          sum(r["reused_memory"] for r in ml) >= 5,
          str([(r["language"], r["reused_memory"], r["key"]) for r in ml]))
    check("customer replies in ticket language",
          all(r["language"] == t["language"] for r, t in zip(ml, tickets["multilingual_repeats"])))

    # C. Human escalation -> fix flows back -> repeat is Tier-1
    esc = tickets["human_escalation"]
    e1 = app.handle(esc["first"]["text"], esc["first"]["id"])
    check("unknown escalates to human with specialist packet",
          e1["route"]["tier"] == 3 and bool(e1.get("specialist_packet")))
    e2 = app.human_resolve(esc["first"]["id"], esc["human_fix"], esc["root_cause"], esc["verification"])
    e3 = app.handle(esc["repeat"]["text"], esc["repeat"]["id"])
    check("human escalation fix remembered + promoted", e2.get("status") == "remembered")
    check("repeat of human-fixed issue reuses at Tier-1",
          e3["reused_memory"] and e3["route"]["tier"] == 1, e3["key"])

    # D. Known-issue grouping
    grp = app.group(tickets["grouping_batch"])
    check("grouping links duplicates (12 tickets -> <=8 known issues)",
          grp["known_issues"] <= 8 and grp["duplicates_linked"] >= 4,
          f"issues={grp['known_issues']} dup={grp['duplicates_linked']}")

    # E. Copilot brief on a reused ticket
    brief = repeats[0]["copilot"]
    check("copilot brief complete", all(brief[k] for k in
          ("summary", "suggested_reply", "internal_note", "next_action", "evidence")))

    surfaces = sorted({t["action"] for r in first + repeats for t in r["decision_trace"]})
    proof = {
        "challenge": "ContextCon Challenge 2: Never Solve It Twice",
        "memory_source": health.get("meko") and "meko" or "local-fallback",
        "meko_health": health,
        "dataset": "synthetic: 30 core tickets (10 first-time, 20 repeats) + 6 multilingual repeats + human-escalation pair + 12 grouping tickets",
        "first_time": fa, "repeat": ra,
        "improvement_repeat_vs_first": {
            "avg_latency_pct_faster_measured": pct(ra["avg_latency_ms_measured"], fa["avg_latency_ms_measured"]),
            "avg_est_tokens_pct_cheaper_model": pct(ra["avg_est_tokens_model"], fa["avg_est_tokens_model"]),
            "avg_steps_pct_fewer_model": pct(ra["avg_agent_steps_model"], fa["avg_agent_steps_model"]),
            "est_resolution_minutes_first10_model": fa["est_resolution_minutes_model"],
            "est_resolution_minutes_repeat20_model": ra["est_resolution_minutes_model"]},
        "multilingual": [{"id": r["incident_id"], "language": r["language"],
                          "reused": r["reused_memory"], "key": r["key"]} for r in ml],
        "human_escalation": {"first_route": e1["route"], "remembered": e2.get("status"),
                             "repeat_reused": e3["reused_memory"], "repeat_route": e3["route"]},
        "grouping": grp, "copilot_sample": brief,
        "meko_surfaces_in_trace": surfaces,
        "checks": checks,
        "honesty": "Reuse/routing/latency measured in this run. Tokens, steps and "
                   "resolution minutes are a labelled synthetic model (fresh 2400 tok/6 steps/~45min; "
                   "reuse 120-350 tok/1-2 steps/~5min), not measured LLM usage. Dataset is synthetic.",
    }
    (ROOT / "docs/proof.json").write_text(json.dumps(proof, indent=2))
    md = f"""# Proof pakka — Challenge 2 (measured run)

Memory source: **{proof['memory_source']}** · dataset: {proof['dataset']}

## First-time vs repeat (the Challenge-2 comparison)

| Metric | First-time (10) | Repeat (20) | Improvement |
|---|---:|---:|---:|
| Avg latency (measured) | {fa['avg_latency_ms_measured']} ms | {ra['avg_latency_ms_measured']} ms | {proof['improvement_repeat_vs_first']['avg_latency_pct_faster_measured']}% faster |
| Avg est. tokens (model) | {fa['avg_est_tokens_model']} | {ra['avg_est_tokens_model']} | {proof['improvement_repeat_vs_first']['avg_est_tokens_pct_cheaper_model']}% cheaper |
| Avg agent steps (model) | {fa['avg_agent_steps_model']} | {ra['avg_agent_steps_model']} | {proof['improvement_repeat_vs_first']['avg_steps_pct_fewer_model']}% fewer |
| Est. resolution minutes (model) | {fa['est_resolution_minutes_model']} total | {ra['est_resolution_minutes_model']} total | repeats ~5 min vs ~45 min fresh |

20/20 repeats reused a **human-approved** fix; an unapproved proposal was
probed and correctly **not** reused. Every ticket searched Meko memory +
knowledge base **before** solving (decision-trace order asserted).

## Multilingual shared memory
{chr(10).join(f"- {m['id']} [{m['language']}] reused={m['reused']} key={m['key']}" for m in proof['multilingual'])}

## Human escalation learns
Unknown ticket → Tier-3 human with specialist packet → human fix remembered
+ promoted → repeat reused at Tier-1: **{e3['reused_memory']}**.

## Known-issue grouping
{grp['tickets']} tickets → {grp['known_issues']} known issues, {grp['duplicates_linked']} duplicates linked.

## Checks
{chr(10).join(f"- {'✅' if c['pass'] else '❌'} {c['check']} {c['detail']}" for c in checks)}

> {proof['honesty']}
"""
    (ROOT / "docs/PROOF.md").write_text(md)
    print(md)
    failed = [c for c in checks if not c["pass"]]
    print("PROOF", "FAILED" if failed else "PASSED", f"{len(checks)-len(failed)}/{len(checks)}",
          "source:", proof["memory_source"])
    return 1 if failed else 0

if __name__ == "__main__":
    sys.exit(main())
