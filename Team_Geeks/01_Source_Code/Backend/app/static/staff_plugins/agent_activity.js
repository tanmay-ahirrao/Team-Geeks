/* Track J: Agent Activity. All data is rendered with textContent, never as HTML.
   Optional window.AGENT_ACTIVITY_CONFIG:
     runsUrl        GET -> RunRecord[] or {runs, pending_events, fixture}. No default: Appendix A names no endpoint.
     fetch          (url) -> Promise<Response>, to add the page's auth headers
     undo           (run, action) -> Promise. Without it Undo is shown disabled.
     openApprovals  () -> switches to the Approvals tab
     roles          roles passed to StaffPlugins.register */
(function () {
  "use strict";
  var CSS = ".aa{background:#fff;color:#1b1f24;font:15px/1.45 system-ui,sans-serif;padding:12px;box-sizing:border-box;max-width:100%;overflow-wrap:anywhere}" +
    ".aa *{box-sizing:border-box;min-width:0}.aa h2,.aa h3{margin:0 0 8px;font-size:18px}" +
    ".aa button,.aa select,.aa input{font:inherit;color:#1b1f24;background:#fff;border:1px solid #57606a;border-radius:6px;padding:8px 10px;max-width:100%}" +
    ".aa button{color:#0a4f99;cursor:pointer}.aa button:disabled{color:#4b535c;background:#eef0f2;cursor:not-allowed}" +
    ".aa :focus-visible{outline:3px solid #0a4f99;outline-offset:2px}" +
    ".aa .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}.aa label{display:flex;flex-direction:column;font-size:13px;flex:1 1 140px}" +
    ".aa .count{flex:1 1 100px;border:1px solid #d0d7de;border-radius:8px;padding:8px}.aa .count b{display:block;font-size:22px}" +
    ".aa ul{list-style:none;margin:10px 0;padding:0}.aa li{border:1px solid #d0d7de;border-radius:8px;padding:10px;margin-bottom:8px}" +
    ".aa .tag{border:1px solid #57606a;border-radius:10px;padding:0 8px;font-size:12px}" +
    ".aa .note{background:#fff4ce;color:#3d2e00;border-radius:6px;padding:8px;margin:8px 0}" +
    ".aa .err{background:#ffe9e7;color:#82071e;border-radius:6px;padding:8px;margin:8px 0}" +
    ".aa section{border:2px solid #0a4f99;border-radius:8px;padding:10px;margin:10px 0}";

  function cfg() { return window.AGENT_ACTIVITY_CONFIG || {}; }

  function h(tag, attrs) {
    var el = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") el.textContent = String(attrs[k]);
      else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), attrs[k]);
      else el.setAttribute(k, attrs[k]);
    });
    for (var i = 2; i < arguments.length; i++) if (arguments[i]) el.appendChild(arguments[i]);
    return el;
  }

  function root(el) {
    el.textContent = "";
    var box = h("div", { "class": "aa" }, h("style", { text: CSS }));
    el.appendChild(box);
    return box;
  }

  function load() {
    var url = cfg().runsUrl;
    if (!url) return Promise.reject(new Error("Not wired: no runs endpoint is configured."));
    var get = cfg().fetch || function (u) { return window.fetch(u, { credentials: "same-origin" }); };
    return get(url).then(function (res) {
      if (!res.ok) throw new Error("Could not load agent runs (HTTP " + res.status + ").");
      return res.json();
    }).then(function (body) {
      var data = Array.isArray(body) ? { runs: body } : body;
      if (!data || !Array.isArray(data.runs)) throw new Error("Unexpected response shape.");
      data.runs = data.runs.filter(function (r) { return r && typeof r === "object"; });
      return data;
    });
  }

  function failed(run) { return run.outcome === "retry" || run.outcome === "failed"; }

  function fallbackRate(runs) {
    var real = runs.filter(function (r) { return !r.scripted && (r.mode === "live" || r.mode === "fixed"); });
    if (!real.length) return "—";
    var fixed = real.filter(function (r) { return r.mode === "fixed"; }).length;
    return Math.round(100 * fixed / real.length) + "%";
  }

  function modeLabel(run, data) {
    var who = run.stand_in ? "STAND-IN · " : "";
    if (run.scripted) return who + "SCRIPTED";
    return who + (data.fixture ? "sample: " : "") + (run.mode || "unknown");
  }

  function actionItem(run, action) {
    var li = h("li", {},
      h("div", {}, h("strong", { text: action.tool || "?" }), h("span", { text: (typeof action.level === "number" ? " · level L" + action.level : "") + " · " + action.outcome })),
      h("div", { text: action.why || "No reason recorded." }));
    var status = h("span", { role: "status" });
    if (action.level === 1 && action.undo && action.outcome === "ok") {
      var undo = cfg().undo;
      var btn = h("button", { type: "button", text: "Undo", "aria-label": "Undo " + action.tool });
      if (!undo) { btn.disabled = true; status.textContent = " Undo is not wired yet."; }
      else btn.addEventListener("click", function () {
        btn.disabled = true;
        status.textContent = " Undoing…";
        Promise.resolve().then(function () { return undo(run, action); }).then(
          function () { status.textContent = " Undone."; },
          function () { btn.disabled = false; status.textContent = " Undo failed."; });
      });
      li.appendChild(h("div", { "class": "row" }, btn, status));
    }
    if (action.level === 2 && action.outcome === "queued") {
      var open = cfg().openApprovals;
      if (open) li.appendChild(h("button", { type: "button", text: "Open in Approvals", onclick: open }));
      else li.appendChild(h("div", { text: "Waiting for approval: open the Approvals tab." }));
    }
    return li;
  }

  function timeline(data, ref) {
    var runs = data.runs.filter(function (r) { return r.reference_no === ref; })
      .sort(function (a, b) { return String(a.started_at).localeCompare(String(b.started_at)); });
    if (!runs.length) return h("p", { text: "No agent has worked on this case." });
    var list = h("ul");
    runs.forEach(function (run) {
      var actions = h("ul");
      (run.actions || []).forEach(function (a) { actions.appendChild(actionItem(run, a)); });
      list.appendChild(h("li", {},
        h("div", {}, h("strong", { text: run.agent }), h("span", { text: " · " + ((run.event || {}).type || "") + " · " + run.outcome + " " }),
          h("span", { "class": "tag", text: modeLabel(run, data) })),
        h("div", { text: run.started_at || "" }),
        (run.actions || []).length ? actions : h("div", { text: "No action taken." })));
    });
    return list;
  }

  function sampleNote(data) {
    if (data.fixture) return h("div", { "class": "note", text: "Sample data from a fixture. These are not real runs." });
    if (data.runs.some(function (r) { return r.scripted; }))
      return h("div", { "class": "note", text: "Runs marked SCRIPTED used a scripted model, not a live one." });
    return null;
  }

  function caseWidget(ref, el) {
    var box = root(el);
    box.appendChild(h("h3", { text: "What the agents did on this case" }));
    var status = h("p", { role: "status", text: "Loading…" });
    box.appendChild(status);
    return load().then(function (data) {
      status.remove();
      var note = sampleNote(data);
      if (note) box.appendChild(note);
      box.appendChild(timeline(data, ref));
    }, function (err) { status.className = "err"; status.textContent = err.message; });
  }

  function render(el) {
    var box = root(el);
    box.appendChild(h("h2", { text: "Agent Activity" }));
    var body = h("div");
    box.appendChild(h("button", { type: "button", text: "Refresh", onclick: refresh }));
    box.appendChild(body);

    function refresh() {
      body.textContent = "";
      body.appendChild(h("p", { role: "status", text: "Loading agent runs…" }));
      return load().then(show, function (err) {
        body.textContent = "";
        body.appendChild(h("div", { "class": "err", role: "alert", text: err.message }));
      });
    }

    function show(data) {
      body.textContent = "";
      var note = sampleNote(data);
      if (note) body.appendChild(note);
      var pending = typeof data.pending_events === "number" ? data.pending_events : "—";
      var counts = h("div", { "class": "row" });
      [["Pending events", pending], ["Failed runs", data.runs.filter(failed).length], ["Fallback rate", fallbackRate(data.runs)]]
        .forEach(function (c) { counts.appendChild(h("div", { "class": "count" }, h("span", { text: c[0] }), h("b", { text: c[1] }))); });
      body.appendChild(counts);
      var agent = h("select", {}, h("option", { value: "", text: "All agents" }));
      data.runs.map(function (r) { return String(r.agent); })
        .filter(function (v, i, all) { return all.indexOf(v) === i; }).sort()
        .forEach(function (name) { agent.appendChild(h("option", { value: name, text: name })); });
      var ref = h("input", { type: "search", placeholder: "Reference number" });
      body.appendChild(h("div", { "class": "row" },
        h("label", {}, h("span", { text: "Agent" }), agent), h("label", {}, h("span", { text: "Case" }), ref)));
      var drawer = h("div");
      var list = h("ul", { "aria-label": "Recent agent runs" });
      body.appendChild(drawer);
      body.appendChild(list);

      function openCase(value, opener) {
        drawer.textContent = "";
        function close() { drawer.textContent = ""; opener.focus(); }
        var closeBtn = h("button", { type: "button", text: "Close", onclick: close });
        drawer.appendChild(h("section", { "aria-label": "What the agents did on this case", onkeydown: function (e) { if (e.key === "Escape") close(); } },
          h("h3", { text: "What the agents did on " + value }), closeBtn, timeline(data, value)));
        closeBtn.focus();
      }

      function draw() {
        list.textContent = "";
        var q = ref.value.trim().toLowerCase();
        var rows = data.runs.filter(function (r) {
          return (!agent.value || String(r.agent) === agent.value) && (!q || String(r.reference_no || "").toLowerCase().indexOf(q) >= 0);
        }).sort(function (a, b) { return String(b.started_at).localeCompare(String(a.started_at)); });
        if (!rows.length) list.appendChild(h("li", { text: data.runs.length ? "No runs match these filters." : "No agent runs yet." }));
        rows.forEach(function (run) {
          var duration = run.scripted || typeof run.duration_ms !== "number" ? "—" : run.duration_ms + " ms";
          var li = h("li", {},
            h("div", {}, h("strong", { text: run.agent }), h("span", { text: " · " + ((run.event || {}).type || "") + " " }),
              h("span", { "class": "tag", text: modeLabel(run, data) })),
            h("div", { text: "Outcome: " + run.outcome + " · Steps: " + run.steps + " · Duration: " + duration }));
          if (run.reference_no) li.appendChild(h("button", { type: "button", text: run.reference_no,
            "aria-label": "Show case " + run.reference_no, onclick: function (e) { openCase(run.reference_no, e.currentTarget); } }));
          list.appendChild(li);
        });
      }
      agent.addEventListener("change", draw);
      ref.addEventListener("input", draw);
      draw();
    }
    return refresh();
  }

  window.AgentActivity = { render: render, caseWidget: caseWidget };
  if (window.StaffPlugins && window.StaffPlugins.register) {
    window.StaffPlugins.register({ id: "agent_activity", label: "Agent Activity", icon: "🤖",
      roles: cfg().roles || ["junior", "admin"], render: render });
  }
})();
