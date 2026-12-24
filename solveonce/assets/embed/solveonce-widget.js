/* SolveOnce agentic handler — drop into ANY predefined website, ONE line:
 *
 *   <script src="https://YOUR-SOLVEONCE-HOST/widget.js"></script>
 *
 * The API base is derived from the script's own origin, so that single
 * line is the whole integration. Optional config via data-* attributes
 * or window.SolveOnceConfig set before the script:
 *   data-api / data-title / data-button / data-placeholder / data-agent /
 *   data-channel / data-lang (en/hi/es/fr/de/pt) / data-position
 *   (right|left) / data-color / data-token
 * Programmatic: window.SolveOnce.run("ticket…"), .group(tickets), .config
 *
 * Renders a floating support button (Shadow DOM, no CSS collisions, no
 * dependencies). The visitor describes the problem in their language;
 * the agent searches shared Meko memory, reuses a verified fix or
 * escalates, and replies in the visitor's language. Every approved fix
 * teaches every other site/agent sharing the datapack.
 */
(function () {
  if (window.SolveOnce) return; // one handler per page
  var script = document.currentScript || {};
  var ds = script.dataset || {};
  var cfg = Object.assign({}, window.SolveOnceConfig || {});
  ["api","title","button","placeholder","agent","channel","lang",
   "position","color","token"].forEach(function (k) { if (ds[k]) cfg[k] = ds[k]; });
  if (!cfg.api && script.src) cfg.api = new URL(script.src).origin;
  var api = (cfg.api || "").replace(/\/$/, "");
  var title = cfg.title || "Support";
  var token = cfg.token || "";
  var side = (cfg.position === "left" ? "left" : "right") + ":20px";
  var color = cfg.color || "#6c5cff";
  var host = document.createElement("div");
  host.id = "solveonce-widget";
  document.body.appendChild(host);
  var root = host.attachShadow({ mode: "open" });
  root.innerHTML =
    "<style>" +
    ".btn{position:fixed;" + side + ";bottom:20px;z-index:99999;background:" + color + ";color:#fff;" +
    "border:0;border-radius:99px;padding:14px 22px;font:600 15px system-ui;cursor:pointer;" +
    "box-shadow:0 8px 30px rgba(0,0,0,.35)}" +
    ".panel{position:fixed;" + side + ";bottom:84px;z-index:99999;width:min(380px,92vw);" +
    "background:#0b1020;color:#e8ecf8;border:1px solid #2a3560;border-radius:16px;padding:18px;" +
    "font:15px system-ui;box-shadow:0 16px 50px rgba(0,0,0,.45);display:none}" +
    ".panel.open{display:block}h3{margin:0 0 4px}.sub{color:#9fb0d8;font-size:13px;margin:0 0 12px}" +
    "textarea{width:100%;box-sizing:border-box;height:84px;border-radius:10px;padding:10px;" +
    "font:15px system-ui}button.go{width:100%;margin-top:10px;color:#fff;" +
    "border:0;border-radius:10px;padding:12px;font:600 15px system-ui;cursor:pointer;background:" + color + "}" +
    ".out{margin-top:12px;background:#151c36;border-radius:10px;padding:12px;white-space:pre-wrap;" +
    "font-size:14px;display:none}.badge{color:#5eead4;font-weight:700}" +
    "</style>" +
    '<button class="btn" id="toggle"></button>' +
    '<div class="panel" id="panel"><h3></h3>' +
    '<p class="sub">Describe the problem in your language. Known issues are fixed instantly from shared memory.</p>' +
    '<textarea id="task"></textarea>' +
    '<button class="go" id="send">Fix it</button><div class="out" id="out"></div></div>';
  root.getElementById("toggle").textContent = cfg.button || ("💬 " + title);
  root.querySelector("h3").textContent = title;
  root.getElementById("task").placeholder = cfg.placeholder ||
    "e.g. Checkout failing: connection pool exhausted";
  var panel = root.getElementById("panel");
  var out = root.getElementById("out");
  root.getElementById("toggle").onclick = function () { panel.classList.toggle("open"); };
  root.getElementById("send").onclick = function () {
    var task = root.getElementById("task").value.trim();
    if (!task) return;
    out.style.display = "block"; out.textContent = "Searching shared memory…";
    var headers = { "Content-Type": "application/json" };
    if (token) headers["Authorization"] = "Bearer " + token;
    fetch(api + "/api/agent/run", {
      method: "POST", headers: headers,
      body: JSON.stringify({ task: task, channel: cfg.channel || "website-widget",
        agent: cfg.agent, language: cfg.lang })
    }).then(function (r) { return r.json(); }).then(function (r) {
      var badge = r.reused_memory ? "♻ Known issue — verified fix reused"
        : r.status === "escalated-not-remembered" ? "🧑‍🔧 Escalated to a specialist"
        : "🆕 Solved + remembered for next time";
      out.innerHTML = '<span class="badge">' + badge + "</span>\n" +
        (r.customer_reply || r.fix || "") +
        "\n\n" + r.key + " · Tier " + (r.route && r.route.tier) +
        " · execution: " + (r.execution && r.execution.status);
    }).catch(function (e) { out.textContent = "Could not reach support agent: " + e; });
  };
  // Programmatic API for the host page: window.SolveOnce.run("ticket...")
  window.SolveOnce = {
    config: cfg,
    run: function (task, opts) {
      opts = opts || {};
      var headers = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = "Bearer " + token;
      return fetch(api + "/api/agent/run", {
        method: "POST", headers: headers,
        body: JSON.stringify(Object.assign({ task: task, channel: cfg.channel || "website-sdk",
        agent: cfg.agent, language: cfg.lang }, opts))
      }).then(function (r) { return r.json(); });
    },
    group: function (tickets) {
      var headers = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = "Bearer " + token;
      return fetch(api + "/api/group", {
        method: "POST", headers: headers,
        body: JSON.stringify({ tickets: tickets })
      }).then(function (r) { return r.json(); });
    }
  };
})();
