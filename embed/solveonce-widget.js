/* SolveOnce embeddable widget — drop into ANY website, two lines:
 *
 *   <script src="https://YOUR-SOLVEONCE-HOST/widget.js"
 *           data-api="https://YOUR-SOLVEONCE-HOST"
 *           data-title="Support" data-token="OPTIONAL"></script>
 *
 * Renders a floating support button (Shadow DOM, no CSS collisions, no
 * dependencies). The visitor describes the problem in their language;
 * the agent searches shared Meko memory, reuses a verified fix or
 * escalates, and replies in the visitor's language. Every approved fix
 * teaches every other site/agent sharing the datapack.
 */
(function () {
  var script = document.currentScript || {};
  var api = (script.dataset && script.dataset.api) || "";
  var title = (script.dataset && script.dataset.title) || "Support";
  var token = (script.dataset && script.dataset.token) || "";
  var host = document.createElement("div");
  host.id = "solveonce-widget";
  document.body.appendChild(host);
  var root = host.attachShadow({ mode: "open" });
  root.innerHTML =
    "<style>" +
    ".btn{position:fixed;right:20px;bottom:20px;z-index:99999;background:#6c5cff;color:#fff;" +
    "border:0;border-radius:99px;padding:14px 22px;font:600 15px system-ui;cursor:pointer;" +
    "box-shadow:0 8px 30px rgba(0,0,0,.35)}" +
    ".panel{position:fixed;right:20px;bottom:84px;z-index:99999;width:min(380px,92vw);" +
    "background:#0b1020;color:#e8ecf8;border:1px solid #2a3560;border-radius:16px;padding:18px;" +
    "font:15px system-ui;box-shadow:0 16px 50px rgba(0,0,0,.45);display:none}" +
    ".panel.open{display:block}h3{margin:0 0 4px}.sub{color:#9fb0d8;font-size:13px;margin:0 0 12px}" +
    "textarea{width:100%;box-sizing:border-box;height:84px;border-radius:10px;padding:10px;" +
    "font:15px system-ui}button.go{width:100%;margin-top:10px;background:#6c5cff;color:#fff;" +
    "border:0;border-radius:10px;padding:12px;font:600 15px system-ui;cursor:pointer}" +
    ".out{margin-top:12px;background:#151c36;border-radius:10px;padding:12px;white-space:pre-wrap;" +
    "font-size:14px;display:none}.badge{color:#5eead4;font-weight:700}" +
    "</style>" +
    '<button class="btn" id="toggle">💬 ' + title + "</button>" +
    '<div class="panel" id="panel"><h3>' + title + "</h3>" +
    '<p class="sub">Describe the problem in your language. Known issues are fixed instantly from shared memory.</p>' +
    '<textarea id="task" placeholder="e.g. Checkout failing: connection pool exhausted"></textarea>' +
    '<button class="go" id="send">Fix it</button><div class="out" id="out"></div></div>';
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
      body: JSON.stringify({ task: task, channel: "website-widget" })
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
    run: function (task, opts) {
      opts = opts || {};
      var headers = { "Content-Type": "application/json" };
      if (token) headers["Authorization"] = "Bearer " + token;
      return fetch(api + "/api/agent/run", {
        method: "POST", headers: headers,
        body: JSON.stringify(Object.assign({ task: task, channel: "website-sdk" }, opts))
      }).then(function (r) { return r.json(); });
    },
    group: function (tickets) {
      return fetch(api + "/api/group", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tickets: tickets })
      }).then(function (r) { return r.json(); });
    }
  };
})();
