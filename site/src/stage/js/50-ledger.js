// The Stage's ledger pane (S50a): the recorded events listed as the stage moves, newest first, each with its real time since the
// act began (never the shortened stage time, H5), its plain label and the tool. A decoy read and a gate result also get a mark and a
// word, so nothing depends on colour (R7). It reads `state.ledger.events` (global indexes into `ctx.stage.events`) and keeps no story of
// its own. Text from the data goes in with `textContent` only (R1). Proven by tests/test_stage_ledger.py.
(function () {
  "use strict";

  var MAX_ROWS = 60;
  var NEW_ROWS_THAT_SLIDE = 3; // a seek that adds many rows at once just shows them

  var EXPLAIN =
    "The ledger is the recorded list of everything that happened in this run, in order. " +
    "Each line is one event, with the real time since the act began, not the shortened stage time.";

  var MARKS = {
    "forge.gate.passed": { glyph: "✓", word: "passed", cls: "stg-ledger-passed" },
    "forge.gate.failed": { glyph: "✗", word: "failed", cls: "stg-ledger-failed" },
    "forge.gate.skipped": { glyph: "–", word: "skipped", cls: "stg-ledger-skipped" },
    "canary.read": { glyph: "▲", word: "decoy read", cls: "stg-ledger-decoy" }
  };

  function own(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function timeText(event, ctx) {
    var t = event.t_ms;
    if (typeof t === "number" && isFinite(t) && t >= 0) { return "+" + (t / 1000).toFixed(1) + " s"; }
    return ui(ctx).not_measured || "not measured";
  }

  function span(doc, className, text) {
    var el = doc.createElement("span");
    el.className = className;
    el.textContent = text;
    return el;
  }

  function makeRow(doc, event, ctx) {
    var row = doc.createElement("li");
    row.className = "stg-ledger-row";
    row.setAttribute("data-i", String(event.i));
    row.appendChild(span(doc, "stg-ledger-time", timeText(event, ctx)));
    var mark = own(MARKS, event.type) ? MARKS[event.type] : null;
    if (mark) {
      var glyph = span(doc, "stg-ledger-mark " + mark.cls, mark.glyph);
      glyph.setAttribute("aria-hidden", "true");
      row.appendChild(glyph);
    }
    row.appendChild(span(doc, "stg-ledger-label", String(event.label == null ? "" : event.label)));
    if (event.gate) { row.appendChild(span(doc, "stg-ledger-gate", String(event.gate))); }
    if (event.tool) { row.appendChild(span(doc, "stg-ledger-tool", String(event.tool))); }
    if (mark) { row.appendChild(span(doc, "stg-ledger-word " + mark.cls, mark.word)); }
    if (event.type === "canary.read") { row.classList.add("is-alarm"); }
    return row;
  }

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.stage || !Array.isArray(ctx.stage.events)) { return null; }
    var doc = container.ownerDocument || document;
    var byIndex = {};
    var total = 0;
    var actId = ctx.actId || (ctx.timeline && ctx.timeline.act_id) || null;
    ctx.stage.events.forEach(function (event) {
      byIndex[event.i] = event;
      if (actId === null || event.act === actId) { total += 1; }
    });

    var root = doc.createElement("div");
    root.className = "stg-ledger";
    var head = doc.createElement("p");
    head.className = "stg-ledger-count";
    var note = doc.createElement("p");
    note.className = "stg-ledger-note";
    note.textContent = EXPLAIN;
    var log = doc.createElement("div");
    log.className = "stg-ledger-log";
    log.setAttribute("role", "log");
    log.setAttribute("aria-live", "off");
    log.setAttribute("aria-label", (ui(ctx).panes && ui(ctx).panes.ledger) || "Ledger");
    var list = doc.createElement("ol");
    list.className = "stg-ledger-list";
    var more = doc.createElement("p");
    more.className = "stg-ledger-more";
    more.hidden = true;
    log.appendChild(list);
    log.appendChild(more);
    root.appendChild(head);
    root.appendChild(note);

    var hasTamper = typeof window !== "undefined" && window.ToolForgeStage && window.ToolForgeStage.tamper;
    if (typeof ctx.showPane === "function" && hasTamper) {
      var go = doc.createElement("button");
      go.type = "button";
      go.className = "stg-ledger-tamper";
      go.textContent = (ui(ctx).panes && ui(ctx).panes.tamper) || "Tamper lab";
      go.addEventListener("click", function () { ctx.showPane("tamper"); });
      note.appendChild(doc.createTextNode(" "));
      note.appendChild(go);
    }
    root.appendChild(log);
    container.appendChild(root);

    var rows = {}; // global index -> its <li>
    var lastHead = null;
    var lastMore = null;
    var started = false;

    function setText(el, last, text) {
      if (text !== last) { el.textContent = text; }
      return text;
    }

    function render(state) {
      if (!root.parentNode || !state || !state.ledger) { return; }
      var all = Array.isArray(state.ledger.events) ? state.ledger.events : [];
      var shown = all.slice(Math.max(0, all.length - MAX_ROWS));
      var wanted = {};
      shown.forEach(function (i) { wanted[i] = true; });
      Object.keys(rows).forEach(function (key) {
        if (!wanted[key]) {
          rows[key].remove();
          delete rows[key];
        }
      });
      var fresh = shown.filter(function (i) { return !own(rows, i) && own(byIndex, i); });
      var slide = started && !ctx.reducedMotion && fresh.length <= NEW_ROWS_THAT_SLIDE;
      var order = shown.filter(function (i) { return own(byIndex, i); }).reverse(); // newest first
      order.forEach(function (i, at) {
        var row = rows[i];
        if (!row) {
          row = rows[i] = makeRow(doc, byIndex[i], ctx);
          if (slide) { row.classList.add("stg-line-in"); }
        }
        if (list.childNodes[at] !== row) { list.insertBefore(row, list.childNodes[at] || null); }
      });
      started = true;

      var count = typeof state.ledger.count === "number" ? state.ledger.count : all.length;
      lastHead = setText(head, lastHead, count + (count === 1 ? " event" : " events") + " so far, of " + total + " in this act");
      var hidden = all.length - shown.length;
      more.hidden = hidden <= 0;
      lastMore = setText(more, lastMore, hidden > 0 ? "Showing the latest " + MAX_ROWS + ". " + hidden + " older events are not listed." : "");
    }

    function destroy() {
      root.remove();
      rows = {};
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.ledger = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
