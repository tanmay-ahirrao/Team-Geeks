/* T9: cases waiting on a silent citizen that need a person. Shows nothing when the list is empty or the flag is off.
   All data is set with textContent. */
(function () {
  "use strict";
  var box = null;
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; }
  async function load() {
    var pane = document.getElementById("mainPane");
    if (!pane || typeof ME === "undefined" || !ME) return;   // signed out: a 401 here would log out again
    var items = [];
    try { items = (await api("/silent-cases")).items || []; } catch (e) { /* off, signed out or unreachable */ }
    if (box) box.remove();
    box = null;
    if (!items.length) return;
    box = el("div", "alert alert-warning");
    box.appendChild(el("strong", "", "No reply from the citizen: " + items.length + " case(s) need a person"));
    var list = el("ul", "mb-0");
    items.forEach(function (i) {
      list.appendChild(el("li", "", i.reference_no + ": waiting " + i.hours + " h for " +
        (i.waiting_for === "answer" ? "an answer" : "confirmation that it is fixed") + (i.urgent ? " (urgent)" : "")));
    });
    box.appendChild(list);
    pane.parentNode.insertBefore(box, pane);
  }
  setTimeout(load, 3000);
  setInterval(load, 60000);
})();
