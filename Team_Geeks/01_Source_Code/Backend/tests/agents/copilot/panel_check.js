// Minimal DOM stub: any use of innerHTML throws; server strings must land only in text/value.
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const made = [];
class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.style = {}; this.on = {}; this._t = ""; made.push(this); }
  appendChild(c) { this.children.push(c); return c; }
  addEventListener(n, f) { this.on[n] = f; }
  set textContent(v) { this._t = v; this.children = []; }
  get textContent() { return this._t; }
  set innerHTML(v) { throw new Error("innerHTML used"); }
}
const XSS = '<img src=x onerror=alert(1)>';
global.document = { createElement: (t) => new Node(t) };
const replies = { summary: { summary: XSS, model_note: XSS }, "draft-reply": { draft: XSS },
  "next-steps": { steps: [{ text: XSS, evidence: [XSS] }] } };
global.window = { StaffPlugins: {}, fetch: (url) => Promise.resolve({
  ok: true, json: () => Promise.resolve(replies[url.split("/").pop()]) }) };
eval(fs.readFileSync(path.join(__dirname, "../../../app/static/staff_plugins/copilot.js"), "utf8"));
(async () => {
  window.StaffPlugins.caseWidget("GRV-1", new Node("div"));
  const buttons = made.filter((n) => n.tag === "button");
  assert.strictEqual(buttons.length, 3);
  for (const b of buttons) {
    b.on.click();
    await new Promise((r) => setTimeout(r, 10));
  }
  assert.ok(made.some((n) => n.tag === "li" && n.textContent.includes(XSS)));
  assert.ok(made.every((n) => ["section","h4","button","div","p","textarea","ul","li"].includes(n.tag)));
})().catch((e) => { console.error(e); process.exit(1); });
