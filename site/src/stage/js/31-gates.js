// The Stage's gate strip (S31): seven small stations, one for each verification gate, drawn from `state.gates` and nothing else.
// A gate shows its state three ways at once (a glyph, a word and an outline class, R7) and, once it has finished, how long it really
// took beside how long the stage shows it (H5). A gate that was skipped says so and never gets a tick (H3). Text from the data goes in
// with `textContent` only (R1). Proven by tests/test_stage_gates.py.
(function () {
  "use strict";

  // The names are the table in docs/verification.md.
  var GATES = [
    { id: "G1", name: "Static check" },
    { id: "G2", name: "Build" },
    { id: "G3", name: "Self-tests" },
    { id: "G4", name: "Schema fuzz" },
    { id: "G5", name: "Challenger" },
    { id: "G6", name: "Containment" },
    { id: "G7", name: "Approval" }
  ];
  var STATES = ["pending", "working", "passed", "failed", "skipped"];
  var WORDS = { pending: "waiting", working: "working", passed: "passed", failed: "failed", skipped: "skipped" };
  var NOT_REACHED = "not reached";
  var NOT_RUN = "not run";
  var STRIP_LABEL = "Verification gates";
  var TOOK_SHOWN = "took {real} s, shown in {shown} s";
  var NOT_MEASURED = "not measured";

  // Drawn on a 32 by 32 grid around the centre. Used only when the scene has given us an SVG namespace.
  var ICONS = {
    pending: "M-8 0 h1 M0 0 h1 M8 0 h1",
    working: "M-10 0 a10 10 0 1 1 10 10",
    passed: "M-11 1 l7 7 l15 -16",
    failed: "M-9 -9 l18 18 M9 -9 l-18 18",
    skipped: "M-10 -7 l8 7 l-8 7 M3 -7 l8 7 l-8 7"
  };
  var MARKS = { pending: "·", working: "○", passed: "✓", failed: "✗", skipped: "–" };

  function own(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function isNumber(x) {
    return typeof x === "number" && isFinite(x);
  }

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function uiText(ctx, key, fallback) {
    var value = ui(ctx)[key];
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  function seconds(ms) {
    return (ms / 1000).toFixed(1);
  }

  function fill(template, real, shown) {
    return template.split("{real}").join(real).split("{shown}").join(shown);
  }

  // The line under the word. Only a finished gate has a time, and a time that was not recorded is said to be missing, never 0.
  function timeLine(state, info, ctx) {
    if (state === "skipped") { return NOT_RUN; }
    if (state !== "passed" && state !== "failed") { return ""; }
    if (!isNumber(info.duration_ms)) { return uiText(ctx, "not_measured", NOT_MEASURED); }
    if (!isNumber(info.shown_ms)) { return "took " + seconds(info.duration_ms) + " s"; }
    return fill(uiText(ctx, "took_shown", TOOK_SHOWN), seconds(info.duration_ms), seconds(info.shown_ms));
  }

  // The reason a gate did not run: the script's own sentence for that gate when it has one, else what the recording said.
  function reasonLine(id, state, info, ctx) {
    if (state !== "skipped") { return ""; }
    var scripted = ui(ctx)["skipped_reason_" + id];
    if (typeof scripted === "string" && scripted !== "") { return scripted; }
    return typeof info.text === "string" ? info.text : "";
  }

  function span(doc, className) {
    var el = doc.createElement("span");
    el.className = className;
    return el;
  }

  function mount(container, ctx) {
    if (!container || !ctx) { return null; }
    var doc = container.ownerDocument || document;
    var svgNs = ctx.sceneSvg && typeof ctx.sceneSvg.namespaceURI === "string" ? ctx.sceneSvg.namespaceURI : null;

    var root = doc.createElement("div");
    root.className = "stg-gates";
    root.setAttribute("role", "group");
    root.setAttribute("aria-label", STRIP_LABEL);
    var list = doc.createElement("ol");
    list.className = "stg-gates-list";
    root.appendChild(list);

    var cells = GATES.map(function (gate) {
      var item = doc.createElement("li");
      item.className = "stg-gate";
      item.setAttribute("data-gate", gate.id);
      var head = span(doc, "stg-gate-head");
      var id = span(doc, "stg-gate-id");
      id.textContent = gate.id;
      var name = span(doc, "stg-gate-name");
      name.textContent = gate.name;
      head.appendChild(id);
      head.appendChild(doc.createTextNode(" "));
      head.appendChild(name);
      var glyph = span(doc, "stg-gate-glyph");
      glyph.setAttribute("aria-hidden", "true");
      var path = null;
      if (svgNs) {
        var svg = doc.createElementNS(svgNs, "svg");
        svg.setAttribute("class", "stg-gate-svg");
        svg.setAttribute("viewBox", "-16 -16 32 32");
        svg.setAttribute("focusable", "false");
        path = doc.createElementNS(svgNs, "path");
        svg.appendChild(path);
        glyph.appendChild(svg);
      }
      var word = span(doc, "stg-gate-word");
      var time = span(doc, "stg-gate-time");
      var reason = span(doc, "stg-gate-reason");
      time.hidden = true;
      reason.hidden = true;
      [head, glyph, word, time, reason].forEach(function (part) { item.appendChild(part); });
      list.appendChild(item);
      return {
        id: gate.id, item: item, glyph: glyph, path: path, word: word, time: time, reason: reason,
        key: null, state: null, wordText: null, timeText: null, reasonText: null, label: null
      };
    });
    container.appendChild(root);

    function paint(cell, view) {
      var key = [view.state, view.word, view.time, view.reason].join("\u0001");
      if (key === cell.key) { return; } // nothing about this cell changed: leave it alone
      cell.key = key;
      if (view.state !== cell.state) {
        STATES.forEach(function (name) {
          if (name !== view.state) { cell.item.classList.remove("is-" + name); }
        });
        cell.item.classList.add("is-" + view.state);
        cell.item.setAttribute("data-state", view.state);
        if (cell.path) { cell.path.setAttribute("d", ICONS[view.state]); } else { cell.glyph.textContent = MARKS[view.state]; }
        cell.state = view.state;
      }
      if (view.word !== cell.wordText) {
        cell.word.textContent = view.word;
        cell.wordText = view.word;
      }
      if (view.time !== cell.timeText) {
        cell.time.textContent = view.time;
        cell.time.hidden = view.time === "";
        cell.timeText = view.time;
      }
      if (view.reason !== cell.reasonText) {
        cell.reason.textContent = view.reason;
        cell.reason.hidden = view.reason === "";
        cell.reasonText = view.reason;
      }
      var label = "Gate " + cell.id + ": " + view.word;
      if (label !== cell.label) {
        cell.item.setAttribute("aria-label", label);
        cell.label = label;
      }
    }

    function render(state) {
      if (!root.parentNode || !state || !state.gates || typeof state.gates !== "object") { return; }
      var failedAt = -1; // a gate that failed stops the ones after it from looking as if they are still to come
      cells.forEach(function (cell, at) {
        var info = own(state.gates, cell.id) && state.gates[cell.id] ? state.gates[cell.id] : {};
        var name = own(WORDS, info.state) ? info.state : "pending";
        var blocked = name === "pending" && failedAt >= 0;
        if (name === "failed" && failedAt < 0) { failedAt = at; }
        paint(cell, {
          state: name,
          word: blocked ? NOT_REACHED : WORDS[name],
          time: timeLine(name, info, ctx),
          reason: reasonLine(cell.id, name, info, ctx)
        });
      });
    }

    function destroy() {
      root.remove();
      cells = [];
    }

    render({ gates: {} });
    return { render: render, destroy: destroy };
  }

  var api = { mount: mount };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.gates = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
