"""SolveOnce SDK: embeddable agent + shared Meko memory.

    from solveonce import SolveOnceAgent
    agent = SolveOnceAgent(name="support-bot")
    result = agent.run("Checkout failing: connection pool exhausted")
"""
from .agents import SolveOnce, solve, fingerprint
from .agent import SolveOnceAgent
from .meko_client import MekoClient
from .support import group_tickets, copilot_brief
__version__ = "1.1.0"
__all__ = ["__version__", "SolveOnce", "SolveOnceAgent", "MekoClient", "solve",
           "fingerprint", "group_tickets", "copilot_brief"]
