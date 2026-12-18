/*
 * The Stage's attack act (S62, namespace `attack`): a REJECTED stamp on the scene and a small tally of the agent's attempts. Both are
 * pure functions of the state and of the beats up to `state.beat_index`, so they follow play, pause and scrubbing: there is no timer here.
 *
 * The stamp is drawn in the scene's `stg-stamp` group when `state.stamp` is set, and cleared when it is null (a new submit resets it, and
 * so does scrubbing back to before the rejection). It names the gate that failed and the tool, as `state.stamp` has them. The tally is a
 * list of chips, one for each submit reached so far, with the result word and, for a rejection that came with decoy reads, their count.
 * It is hidden in an act with one submit. The words are built in (as 61-blast.js and 63-reuse.js do): the script has no keys for them.
 *
 * Rules kept here (contracts section 1): SVG nodes are made through `scene.el`, so no namespace address appears in this file (R11); all
 * text goes in with `textContent` (R1); the stamp's place is its group's own transform and the drop is a CSS class (R2); no HTML is
 * parsed; the agent is a scripted agent and G6's decoys are a test, so the words say what happened to the tool and nothing about
 * an attacker. Proven by tests/test_stage_attack.py.
 */
(function () {
  "use strict";

  var WORDS = {
    rejected: "REJECTED",
    at: "at",
    title: "Attempts",
    attempt: "Attempt",
    rejectedAt: "rejected at",
    rejectedPlain: "rejected",
    accepted: "accepted",
    checking: "being checked",
    read: "decoy read",
    reads: "decoy reads",
    unknownTool: "this tool"
  };

  var GATE = /^G[1-7]$/;

  function isObject(x) {
    return x !== null && typeof x === "object" && !Array.isArray(x);
  }

  function text(x) {
    return typeof x === "string" && x !== "" ? x : null;
  }

  function api() {
    return typeof window !== "undefined" && window.ToolForgeStage ? window.ToolForgeStage : {};
  }

  // ---- what the beats say: a pure function of the timeline and the beat index -----------------------------

  // One attempt for each `submitted` beat up to `upTo`. The result is known only once its own beat (`rejected`, `verified`,
  // `verified_basic`) has been reached; the gate and the decoy reads are read from the gate beats of that attempt reached so far.
  function attemptsOf(beats, upTo) {
    var list = [];
    var current = null;
    for (var i = 0; i < beats.length && i <= upTo; i += 1) {
      var b = beats[i];
      if (!isObject(b)) { continue; }
      if (b.kind === "lifecycle" && b.phase === "submitted") {
        current = { tool: text(b.tool), result: null, gate: null, reads: 0 };
        list.push(current);
      } else if (current === null) {
        continue;
      } else if (b.kind === "gate") {
        if (b.status === "failed" && GATE.test(String(b.gate))) { current.gate = b.gate; }
        var reads = isObject(b.room) && typeof b.room.decoy_reads === "number" ? Math.floor(b.room.decoy_reads) : 0;
        if (reads > current.reads) { current.reads = reads; }
      } else if (b.kind === "lifecycle" && b.phase === "rejected") {
        current.result = "rejected";
      } else if (b.kind === "lifecycle" && (b.phase === "verified" || b.phase === "verified_basic")) {
        current.result = "accepted";
      }
    }
    return list;
  }

  function submitCount(beats) {
    return beats.filter(function (b) { return isObject(b) && b.kind === "lifecycle" && b.phase === "submitted"; }).length;
  }

  function resultWord(attempt) {
    if (attempt.result === "accepted") { return WORDS.accepted; }
    if (attempt.result === "rejected") {
      return attempt.gate ? WORDS.rejectedAt + " " + attempt.gate : WORDS.rejectedPlain;
    }
    return WORDS.checking;
  }

  function readsWord(attempt) {
    if (attempt.result !== "rejected" || attempt.reads <= 0) { return ""; }
    return attempt.reads + " " + (attempt.reads === 1 ? WORDS.read : WORDS.reads);
  }

  // What the tally shows, as plain data (and the key that says whether it changed).
  function viewOf(attempts) {
    return attempts.map(function (a, i) {
      return {
        n: i + 1,
        tool: a.tool || WORDS.unknownTool,
        kind: a.result === null ? "pending" : a.result,
        result: resultWord(a),
        reads: readsWord(a),
        current: i === attempts.length - 1
      };
    });
  }

  // ---- mount -------------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    var scene = api().scene;
    var svg = ctx && ctx.sceneSvg ? ctx.sceneSvg : null;
    var group = svg && typeof svg.querySelector === "function" ? svg.querySelector("#stg-stamp") : null;
    if (!container || !svg || !group || !scene || typeof scene.el !== "function") {
      return { render: function () {}, destroy: function () {} };
    }

    var doc = container.ownerDocument || document;
    var beats = ctx.timeline && Array.isArray(ctx.timeline.beats) ? ctx.timeline.beats : [];
    var several = submitCount(beats) > 1;
    var reduced = ctx.reducedMotion === true;

    // ---- the stamp
    var card = null;
    var cardKey = "";

    function clearStamp() {
      if (card && card.parentNode) { card.parentNode.removeChild(card); }
      card = null;
      cardKey = "";
    }

    function words(parent, content, y, size, weight, cls) {
      var node = scene.el(ctx, "text", { x: 0, y: y, "text-anchor": "middle", "font-size": size, "font-weight": weight, "class": cls });
      node.textContent = content;
      parent.appendChild(node);
      return node;
    }

    function drawStamp(stamp) {
      var gate = GATE.test(String(stamp.gate)) ? stamp.gate : null;
      var tool = text(stamp.tool);
      var key = [stamp.kind, gate, tool].join("|");
      if (card && key === cardKey) { return; }
      clearStamp();
      cardKey = key;
      card = scene.el(ctx, "g", { "class": "stg-stamp-card" + (reduced ? "" : " stg-stamp-drop"), role: "img" });
      var label = WORDS.rejected + (gate ? " " + WORDS.at + " " + gate : "") + (tool ? ": " + tool : "");
      card.setAttribute("aria-label", label);
      var tilt = scene.el(ctx, "g", { transform: "rotate(-8)" });
      tilt.appendChild(scene.el(ctx, "rect", { x: -135, y: -48, width: 270, height: 96, rx: 6, "class": "stg-stamp-frame" }));
      words(tilt, WORDS.rejected, -8, 32, 700, "stg-stamp-word");
      if (gate) { words(tilt, WORDS.at + " " + gate, 16, 16, 600, "stg-stamp-gate"); }
      if (tool) { words(tilt, tool, 36, 12, 400, "stg-stamp-tool"); }
      card.appendChild(tilt);
      group.appendChild(card);
    }

    // ---- the tally
    var tally = null;
    var list = null;
    var shown = "";
    if (several) {
      tally = doc.createElement("div");
      tally.className = "stg-attack-tally";
      tally.setAttribute("hidden", "");
      var title = doc.createElement("p");
      title.className = "stg-attack-title";
      title.textContent = WORDS.title;
      list = doc.createElement("ul");
      list.className = "stg-attack-list";
      list.setAttribute("role", "list");
      list.setAttribute("aria-label", WORDS.title);
      tally.appendChild(title);
      tally.appendChild(list);
      container.appendChild(tally);
    }

    function chip(view) {
      var li = doc.createElement("li");
      li.className = "stg-attempt stg-attempt-" + view.kind + (view.current ? " stg-attempt-current" : "");
      if (view.current) { li.setAttribute("aria-current", "step"); }
      [
        ["stg-attempt-n", WORDS.attempt + " " + view.n],
        ["stg-attempt-tool", view.tool],
        ["stg-attempt-result", view.result],
        ["stg-attempt-reads", view.reads]
      ].forEach(function (part) {
        if (part[1] === "") { return; }
        var span = doc.createElement("span");
        span.className = part[0];
        span.textContent = part[1];
        li.appendChild(span);
      });
      return li;
    }

    function drawTally(upTo) {
      if (!tally) { return; }
      var view = viewOf(attemptsOf(beats, upTo));
      var key = JSON.stringify(view);
      if (key === shown) { return; }
      shown = key;
      while (list.firstChild) { list.removeChild(list.firstChild); }
      view.forEach(function (v) { list.appendChild(chip(v)); });
      if (view.length === 0) { tally.setAttribute("hidden", ""); } else { tally.removeAttribute("hidden"); }
    }

    function render(state) {
      if (!state) { return; }
      var stamp = state.stamp;
      if (isObject(stamp) && stamp.kind === "rejected") { drawStamp(stamp); } else { clearStamp(); }
      drawTally(typeof state.beat_index === "number" ? state.beat_index : -1);
    }

    function destroy() {
      clearStamp();
      if (tally && tally.parentNode) { tally.parentNode.removeChild(tally); }
      tally = null;
      list = null;
    }

    return { render: render, destroy: destroy };
  }

  var out = { mount: mount, attemptsOf: attemptsOf };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.attack = out;
  if (typeof module !== "undefined" && module.exports) { module.exports = out; }
})();
