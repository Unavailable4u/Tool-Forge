// The Stage's reuse pane (S63): act 1 (a new tool is made and checked) next to act 2 (the same kind of task, the tool is found on the
// shelf), on steps, gates and real wall time. Every number comes from the act data (`result.steps`, `result.wall_ms`, the gate beats);
// a value the data does not hold says "not measured" and gets no bar (H3). The bars show only once the visitor has reached the
// reuse act's result; before that, in any act, one line of hint. The note that this is one recording and not a benchmark is always
// shown (H1, H6). Estimated token counts are left out on purpose. Text from the data goes in with `textContent` only (R1). Proven by
// tests/test_stage_reuse.py.
(function () {
  "use strict";

  var FORGE = "forge";
  var REUSE = "reuse";

  // Wording the script's `ui` has no key for yet is built in, as in 50-ledger.js. `not_a_benchmark`, `not_measured`, `controls.act_n`
  // and `panes.reuse` are read from `ctx.script.ui` whenever they are there.
  var WORDS = {
    hint: "Open act 2 to compare",
    intro: "Act 1 makes a new tool and checks it. Act 2 is the same kind of task, and this time the tool is found on the shelf.",
    steps: "Steps",
    gates: "Gates",
    wall: "Real wall time, whole act",
    notBenchmark:
      "This compares two acts of one recording, made on one machine with a scripted agent. It is not a benchmark, and the numbers will differ on another run.",
    notMeasured: "not measured",
    onShelf: "a tool on the shelf is not checked again",
    pane: "Reuse"
  };

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function word(ctx, value, fallback) {
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  function numberOrNull(value) {
    return typeof value === "number" && isFinite(value) && value >= 0 ? value : null;
  }

  function actById(acts, id) {
    for (var i = 0; i < acts.length; i += 1) {
      if (acts[i] && acts[i].id === id) { return acts[i]; }
    }
    return null;
  }

  function actName(ctx, act) {
    var template = word(ctx, ui(ctx).controls && ui(ctx).controls.act_n, "Act {n}: {title}");
    var title = typeof act.title === "string" ? act.title : "";
    if (typeof act.number !== "number") { return title; }
    return template.replace("{n}", String(act.number)).replace("{title}", title);
  }

  // The gate beats of an act, as the data holds them (a tool on the shelf is not checked again, so the reuse act has none).
  function gateBeats(act) {
    if (!Array.isArray(act.beats)) { return null; }
    var counted = { total: 0, skipped: 0 };
    act.beats.forEach(function (beat) {
      if (beat && beat.kind === "gate") {
        counted.total += 1;
        if (beat.status === "skipped") { counted.skipped += 1; }
      }
    });
    return counted;
  }

  function figures(act) {
    var result = act.result && typeof act.result === "object" ? act.result : {};
    var gates = gateBeats(act);
    return {
      steps: numberOrNull(result.steps),
      gates: gates ? gates.total : null,
      skipped: gates ? gates.skipped : 0,
      wall: numberOrNull(result.wall_ms)
    };
  }

  function plural(n, one, many) {
    return n + " " + (n === 1 ? one : many);
  }

  // The words printed at the end of a bar. A gate that did not run is said to be skipped, never counted as run (H2).
  var ROWS = [
    {
      key: "steps",
      title: function () { return WORDS.steps; },
      value: function (f) { return f.steps; },
      text: function (f) { return plural(f.steps, "step", "steps"); }
    },
    {
      key: "gates",
      title: function () { return WORDS.gates; },
      value: function (f) { return f.gates; },
      text: function (f, act) {
        var text = plural(f.gates, "gate", "gates");
        if (f.skipped > 0) { text += ", " + f.skipped + " skipped"; }
        if (f.gates === 0 && act.id === REUSE) { text += ": " + WORDS.onShelf; }
        return text;
      }
    },
    {
      key: "wall",
      title: function () { return WORDS.wall; },
      value: function (f) { return f.wall; },
      text: function (f) { return (f.wall / 1000).toFixed(1) + " s"; }
    }
  ];

  function element(doc, tag, className, text) {
    var el = doc.createElement(tag);
    el.className = className;
    if (text !== undefined) { el.textContent = text; }
    return el;
  }

  function makeLine(doc, ctx, row, act, f, scale) {
    var line = element(doc, "div", "stg-reuse-line");
    line.setAttribute("data-act", act.id);
    line.appendChild(element(doc, "span", "stg-reuse-act", actName(ctx, act)));
    var value = row.value(f);
    var track = element(doc, "span", "stg-reuse-track");
    track.setAttribute("aria-hidden", "true"); // the value beside it says the same in words and numbers (R7)
    var text;
    if (value === null) {
      track.classList.add("stg-reuse-missing");
      text = word(ctx, ui(ctx).not_measured, WORDS.notMeasured);
    } else {
      var bar = element(doc, "span", "stg-reuse-bar");
      bar.style.setProperty("--stg-bar", (scale > 0 ? value / scale : 0).toFixed(4));
      if (!ctx.reducedMotion) { bar.classList.add("stg-bar-grow"); }
      track.appendChild(bar);
      text = row.text(f, act);
    }
    line.appendChild(track);
    line.appendChild(element(doc, "span", "stg-reuse-value", text));
    return line;
  }

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.stage || !Array.isArray(ctx.stage.acts)) { return null; }
    var forge = actById(ctx.stage.acts, FORGE);
    var reuse = actById(ctx.stage.acts, REUSE);
    if (!forge || !reuse) { return null; }
    var doc = container.ownerDocument || document;
    var actId = ctx.actId || (ctx.timeline && ctx.timeline.act_id) || null;

    var root = element(doc, "div", "stg-reuse");
    var hint = element(doc, "p", "stg-reuse-hint", WORDS.hint);
    var bars = element(doc, "div", "stg-reuse-bars");
    bars.setAttribute("role", "group");
    bars.setAttribute("aria-label", word(ctx, ui(ctx).panes && ui(ctx).panes.reuse, WORDS.pane));
    bars.hidden = true;
    bars.appendChild(element(doc, "p", "stg-reuse-intro", WORDS.intro));

    var first = figures(forge);
    var second = figures(reuse);
    ROWS.forEach(function (row) {
      var present = [row.value(first), row.value(second)].filter(function (v) { return v !== null; });
      var scale = present.length ? Math.max.apply(null, present) : 0; // two bars per row, scaled to the larger value
      var box = element(doc, "div", "stg-reuse-row");
      box.setAttribute("data-row", row.key);
      box.appendChild(element(doc, "p", "stg-reuse-title", row.title()));
      box.appendChild(makeLine(doc, ctx, row, forge, first, scale));
      box.appendChild(makeLine(doc, ctx, row, reuse, second, scale));
      bars.appendChild(box);
    });

    var note = element(doc, "p", "stg-reuse-note", word(ctx, ui(ctx).not_a_benchmark, WORDS.notBenchmark));
    root.appendChild(hint);
    root.appendChild(bars);
    root.appendChild(note);
    container.appendChild(root);

    function render(state) {
      if (!root.parentNode || !state) { return; }
      // The result of the reuse act is reached when its verdict is set; in any other act there is only the hint.
      var reached = actId === REUSE && typeof state.verdict === "string" && state.verdict !== "";
      hint.hidden = reached;
      bars.hidden = !reached;
    }

    function destroy() {
      root.remove();
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.reuse = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
