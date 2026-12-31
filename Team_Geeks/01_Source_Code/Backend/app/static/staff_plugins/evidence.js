/* Similar past cases for the open case. Everything goes through textContent, so server text is never parsed as HTML. */
(function () {
  "use strict";

  function el(tag, text, cls) {
    var n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  }

  function show(out, d) {
    out.textContent = "";
    if (d.status === "not_available") {
      out.appendChild(el("div", "Not available for confidential cases."));
      return;
    }
    if (d.mode === "keyword_only") out.appendChild(el("div", "Keyword match only: meaning-based search is not on.", "text-warning-emphasis"));
    if (d.status === "no_close_precedent") {
      out.appendChild(el("div", "No close precedent found. Decide from the complaint itself."));
      return;
    }
    d.summary.forEach(function (p) {
      out.appendChild(el("div", "AI summary (check it): " + p.text + " [" + p.ids.join(", ") + "]", "mb-1"));
    });
    var list = el("ul", null, "ps-3 mb-1");
    d.precedents.forEach(function (p) {
      var li = el("li", null, "mb-2");
      li.appendChild(el("strong", p.id + " · " + p.subcategory + " · " + p.taluka));
      li.appendChild(el("div", p.action_taken || "No action recorded"));
      li.appendChild(el("div", (p.days_to_resolve === null ? "Duration unknown" : p.days_to_resolve + " days") +
        " · " + (p.citizen_feedback || "No feedback") + " · " + p.similar_cases + " matching record(s)", "text-muted"));
      li.appendChild(el("div", "Why shown: " + p.why.join("; "), "text-muted"));
      list.appendChild(li);
    });
    out.appendChild(list);
    out.appendChild(el("div", d.note, "fst-italic"));
  }

  function caseView(ref, host) {
    var box = el("div", null, "border rounded-3 p-2 mb-3 small"), out = el("div");
    var button = el("button", "Similar past cases", "btn btn-sm btn-outline-success");
    button.type = "button";
    button.addEventListener("click", function () {
      button.disabled = true;
      out.textContent = "Searching…";
      window.api("/grievances/" + encodeURIComponent(ref) + "/evidence")
        .then(function (d) { show(out, d); })
        .catch(function (e) { out.textContent = e.status === 404 ? "Evidence search is switched off." : "Unavailable: " + e.message; })
        .then(function () { button.disabled = false; });
    });
    box.appendChild(button);
    box.appendChild(out);
    host.appendChild(box);
  }

  window.EvidenceUI = { caseView: caseView };
})();
