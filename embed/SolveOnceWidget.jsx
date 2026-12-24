// React embed — one component, any predefined website:
//   <SolveOnceWidget api="https://your-solveonce-host" />
// Optional props mirror the widget config: title, button, placeholder,
// agent, channel, lang, position ("right"|"left"), color, token.
// Loads the dependency-free widget script once; all state lives server-side
// in the shared Meko datapack, so every site/agent learns from every fix.
import { useEffect } from "react";

export default function SolveOnceWidget({ api, ...config }) {
  useEffect(() => {
    if (document.getElementById("solveonce-widget-script")) return;
    const s = document.createElement("script");
    s.id = "solveonce-widget-script";
    s.src = `${api.replace(/\/$/, "")}/widget.js`;
    s.dataset.api = api;
    for (const [k, v] of Object.entries(config)) {
      if (v !== undefined && v !== null) s.dataset[k] = v;
    }
    document.body.appendChild(s);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api]);
  return null;
}

// Or call the agent directly from any component:
//   const r = await window.SolveOnce.run("disk full on log volume");
//   r.customer_reply, r.route.tier, r.execution.status, r.reused_memory
