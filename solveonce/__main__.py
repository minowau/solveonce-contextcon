"""CLI for any device: python3 -m solveonce "incident text" [--human]
   python3 -m solveonce --coverage | --metrics | --serve"""
import argparse, json, sys
from .agents import SolveOnce

def main(argv=None):
    ap = argparse.ArgumentParser(prog="solveonce")
    ap.add_argument("incident", nargs="?", help="incident text to handle")
    ap.add_argument("--human", action="store_true", help="propose only; human approves before remembering")
    ap.add_argument("--coverage", action="store_true", help="Meko tool coverage report")
    ap.add_argument("--metrics", action="store_true", help="Meko datapack metrics")
    ap.add_argument("--serve", action="store_true", help="run dashboard (HOST/PORT env)")
    a = ap.parse_args(argv)
    if a.serve:
        import runpy; runpy.run_path("app.py", run_name="__main__"); return 0
    app = SolveOnce()
    if a.coverage: print(json.dumps(app.meko.coverage(app._conv), indent=2)); return 0
    if a.metrics: print(json.dumps(app.meko.metrics(), indent=2, default=str)); return 0
    if not a.incident: ap.print_help(); return 2
    print(json.dumps(app.handle(a.incident, "INC-CLI", require_human=a.human), indent=2, default=str))
    return 0

if __name__ == "__main__":
    sys.exit(main())
