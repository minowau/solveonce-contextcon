"""SolveOnce dashboard / handler server (repo entry point).

  python3 app.py                      # http://127.0.0.1:8099
  HOST=0.0.0.0 PORT=8099 python3 app.py
Pip-installed equivalent: python3 -m solveonce --serve
"""
from solveonce.server import main, APP, AGENT, H  # noqa: F401

if __name__ == "__main__":
    main()
