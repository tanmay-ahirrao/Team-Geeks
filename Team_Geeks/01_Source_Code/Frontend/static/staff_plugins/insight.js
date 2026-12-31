/* "Ask the data" tab. All output goes through textContent. */
(function () {
  "use strict";
  var SP = window.StaffPlugins;
  if (!SP) return;

  function el(tag, text) {
    var n = document.createElement(tag);
    if (text !== undefined) n.textContent = String(text);
    return n;
  }

  function call(path, options) {
    options.credentials = "same-origin";
    return (SP.fetch || window.fetch)("/api/agents/insight/" + path, options).then(function (r) {
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r.json();
    });
  }

  function render(host) {
    var input = el("input"), button = el("button", "Ask"), menu = el("div"), out = el("div"), latest = 0;
    input.maxLength = 500;
    input.placeholder = "Which taluka is slowest on water complaints?";
    input.style.width = "70%";
    button.type = "button";

    function send(question) {
      var mine = ++latest;
      if (!question.trim()) return;
      out.textContent = "Working…";
      call("ask", { method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ question: question }) })
        .then(function (d) {
          if (mine !== latest) return;
          out.textContent = "";
          var answer = el("pre", d.answer);
          answer.style.whiteSpace = "pre-wrap";
          out.appendChild(answer);
          if (d.source === "model") {
            out.appendChild(el("p", "Data behind this answer:"));
            (d.results || []).forEach(function (r) {
              var list = el("ul");
              (r.rows || []).forEach(function (row) {
                list.appendChild(el("li", r.metric + " · " + row.key + ": " + row.value + " (n=" + row.n + ")"));
              });
              out.appendChild(list);
            });
          }
          if (d.status === "menu") choices(d.questions);
        })
        .catch(function (e) { if (mine === latest) out.textContent = "Unavailable: " + e.message; });
    }

    function choices(questions) {
      menu.textContent = "";
      (questions || []).forEach(function (q) {
        var b = el("button", q.text);
        b.type = "button";
        b.addEventListener("click", function () { send(q.id); });
        menu.appendChild(b);
      });
    }

    button.addEventListener("click", function () { send(input.value); });
    host.appendChild(el("h3", "Ask the data"));
    [input, button, menu, out].forEach(function (n) { host.appendChild(n); });
    call("questions", { method: "GET" }).then(function (d) { choices(d.questions); })
      .catch(function (e) { out.textContent = "Unavailable: " + e.message; });
  }

  SP.register({ id: "insight", label: "Ask the data", icon: "📊", roles: ["admin"], render: render });
})();
