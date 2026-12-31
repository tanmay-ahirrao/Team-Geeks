/* Track E panel. All output goes through textContent, so server text is never parsed as HTML. */
(function () {
  "use strict";
  var SP = window.StaffPlugins;
  if (!SP) return;

  function el(tag, text) {
    var n = document.createElement(tag);
    if (text !== undefined) n.textContent = String(text);
    return n;
  }

  function show(out, action, d) {
    out.textContent = "";
    if (action === "summary") {
      out.appendChild(el("p", d.summary));
      if (d.model_note) out.appendChild(el("p", "AI note (check it): " + d.model_note));
    } else if (action === "draft-reply") {
      var box = el("textarea");
      box.value = String(d.draft);
      box.rows = 10;
      box.style.width = "100%";
      out.appendChild(el("p", "Draft only. Edit before use; nothing is sent from here."));
      out.appendChild(box);
    } else {
      var list = el("ul");
      (d.steps || []).forEach(function (s) {
        list.appendChild(el("li", s.text + " (evidence: " + (s.evidence || []).join(", ") + ")"));
      });
      out.appendChild((d.steps || []).length ? list : el("p", "No suggestions."));
    }
  }

  function mount(ref, host) {
    var panel = el("section"), out = el("div"), latest = 0;
    panel.appendChild(el("h4", "Officer Copilot"));
    [["summary", "Summary"], ["draft-reply", "Draft reply"], ["next-steps", "Next steps"]]
      .forEach(function (a) {
        var b = el("button", a[1]);
        b.type = "button";
        b.addEventListener("click", function () {
          var mine = ++latest;
          out.textContent = "Working…";
          (SP.fetch || window.fetch)("/api/agents/copilot/" + encodeURIComponent(ref) + "/" + a[0],
            { method: "POST", credentials: "same-origin" })
            .then(function (r) {
              if (!r.ok) throw new Error("HTTP " + r.status);
              return r.json();
            })
            .then(function (d) { if (mine === latest) show(out, a[0], d); })
            .catch(function (e) { if (mine === latest) out.textContent = "Unavailable: " + e.message; });
        });
        panel.appendChild(b);
      });
    panel.appendChild(out);
    host.appendChild(panel);
  }

  var previous = SP.caseWidget;
  SP.caseWidget = function (ref, host) {
    if (previous) previous(ref, host);
    mount(ref, host);
  };
})();
