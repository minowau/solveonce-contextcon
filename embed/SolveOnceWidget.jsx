// React embed: <SolveOnceWidget api="https://your-solveonce-host" title="Support" />
// Loads the dependency-free widget script once; all state lives server-side
// in the shared Meko datapack, so every site/agent learns from every fix.
import { useEffect } from "react";

export default function SolveOnceWidget({ api, title = "Support", token }) {
  useEffect(() => {
    if (document.getElementById("solveonce-widget-script")) return;
    const s = document.createElement("script");
    s.id = "solveonce-widget-script";
    s.src = `${api}/widget.js`;
    s.dataset.api = api;
    s.dataset.title = title;
    if (token) s.dataset.token = token;
    document.body.appendChild(s);
  }, [api, title, token]);
  return null;
}

// Or call the agent directly from any component:
//   const r = await window.SolveOnce.run("disk full on log volume");
//   r.customer_reply, r.route.tier, r.execution.status, r.reused_memory
