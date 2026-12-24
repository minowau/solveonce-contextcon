"""CLI / SDK entry for any device:
   python3 -m solveonce "ticket text" [--human] [--lang es]
   python3 -m solveonce --group tickets.json | --proof | --coverage | --serve"""
import argparse, json, sys
from .agents import SolveOnce
from .agent import SolveOnceAgent

def main(argv=None):
    ap = argparse.ArgumentParser(prog="solveonce")
    ap.add_argument("incident", nargs="?", help="incident text to handle")
    ap.add_argument("--human", action="store_true", help="propose only; human approves before remembering")
    ap.add_argument("--coverage", action="store_true", help="Meko tool coverage report")
    ap.add_argument("--metrics", action="store_true", help="Meko datapack metrics")
    ap.add_argument("--serve", action="store_true", help="run dashboard+widget API (HOST/PORT env)")
    ap.add_argument("--lang", help="ticket language (hi/es/fr/de/pt/en); auto-detected if omitted")
    ap.add_argument("--group", metavar="FILE", help="known-issue grouping over a JSON ticket list")
    ap.add_argument("--proof", action="store_true", help="run Challenge-2 proof (scripts/proof.py)")
    a = ap.parse_args(argv)
    if a.serve:
        import runpy; runpy.run_path("app.py", run_name="__main__"); return 0
    app = SolveOnce()
    if a.coverage: print(json.dumps(app.meko.coverage(app._conv), indent=2)); return 0
    if a.metrics: print(json.dumps(app.meko.metrics(), indent=2, default=str)); return 0
    if a.proof:
        import runpy; runpy.run_path("scripts/proof.py", run_name="__main__"); return 0
    if a.group:
        tickets = json.loads(open(a.group).read())
        print(json.dumps(app.group(tickets if isinstance(tickets, list) else tickets["tickets"]),
                         indent=2, default=str)); return 0
    if not a.incident: ap.print_help(); return 2
    agent = SolveOnceAgent(name="cli-agent", require_human=a.human); agent.brain = app
    print(json.dumps(agent.run(a.incident, "INC-CLI", language=a.lang), indent=2, default=str))
    return 0

if __name__ == "__main__":
    sys.exit(main())
