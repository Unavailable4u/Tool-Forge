// The Stage's session filmstrip (S64): one frame for each step of a session, with the size of its saved state, and, after a rewind, the
// step that was thrown away as a faded "discarded" ghost with a curved arrow back to the step the session returned to. The frames are
// worked out from the session beats up to the current one only, so scrubbing back brings a discarded step back to normal. Every number
// comes from the recorded facts; one that is missing says "not measured" (H3). The state itself is never shown: the recording keeps
// only sizes. Text from the data goes in with `textContent` only (R1). Proven by tests/test_stage_session.py.
(function () {
  "use strict";

  var MAX_FRAMES = 12; // the strip never draws more than this many frames (the software act has 6)

  // Wording the script's `ui` has no key for yet is built in, as in 50-ledger.js. `not_measured`, `panes.session` and the wording of
  // `session.rewound` (`ctx.script.keys`) are read from `ctx.script` whenever they are there. S12 could move the rest into `ui`.
  var WORDS = {
    pane: "Session",
    hint: "No session to show here. Only a tool that keeps its state between calls opens one.",
    rewindFallback: "The agent goes back to an earlier step. The room returns to how it was then.",
    numbers: "State is the size of what the tool saved after the step. Snapshot is the size of the sandbox snapshot taken then.",
    region: "Session filmstrip",
    opened: "Session opened",
    closed: "Session closed",
    step: "Step",
    state: "State",
    snapshot: "Snapshot",
    took: "Took",
    discarded: "discarded",
    discardedBy: "discarded by the rewind",
    rewound: "Rewound",
    back: "back to step",
    from: "from step",
    steps: "steps",
    bytes: "bytes",
    notMeasured: "not measured"
  };

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function word(value, fallback) {
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  function num(value) {
    return typeof value === "number" && isFinite(value) && value >= 0 ? value : null;
  }

  // The sentence the script has for a rewind, without its markers.
  function rewindSentence(ctx) {
    var keys = ctx && ctx.script && ctx.script.keys && typeof ctx.script.keys === "object" ? ctx.script.keys : {};
    var entry = keys["session.rewound"];
    var mode = ctx && ctx.mode === "technical" ? "technical" : "simple";
    var raw = entry && typeof entry[mode] === "string" ? entry[mode] : "";
    var clean = raw.replace(/\[\[([^\]]+)\]\]/g, "$1").replace(/`/g, "").replace(/\{[^}]*\}/g, "").replace(/\s+/g, " ").trim();
    return clean || WORDS.rewindFallback;
  }

  function factsOf(ctx, beat) {
    if (beat.facts && typeof beat.facts === "object") { return beat.facts; }
    var events = ctx.stage && Array.isArray(ctx.stage.events) ? ctx.stage.events : [];
    var found = Array.isArray(beat.events) && beat.events.length ? events[beat.events[0]] : null;
    return found && found.facts && typeof found.facts === "object" ? found.facts : {};
  }

  function duration(ms) {
    if (num(ms) === null) { return null; }
    return ms < 1000 ? Math.round(ms) + " ms" : (ms / 1000).toFixed(1) + " s";
  }

  // The frames up to and including the beat at `index`, in order. A step the session went back past is a ghost.
  function framesAt(ctx, index) {
    var beats = ctx.timeline && Array.isArray(ctx.timeline.beats) ? ctx.timeline.beats : [];
    var frames = [];
    for (var i = 0; i < beats.length && beats[i].index <= index; i += 1) {
      var b = beats[i];
      if (b.kind !== "session") { continue; }
      var facts = factsOf(ctx, b);
      if (b.phase === "opened") {
        frames.push({ key: b.id, kind: "opened" });
      } else if (b.phase === "step") {
        frames.push({
          key: b.id,
          kind: "step",
          step: num(b.step) !== null ? b.step : num(facts.step),
          state: num(facts.state_bytes),
          snapshot: num(facts.snapshot_bytes),
          took: num(facts.duration_ms),
          ghost: false
        });
      } else if (b.phase === "rewound") {
        var to = num(b.to_step) !== null ? b.to_step : num(facts.to_step);
        var from = num(b.from_step) !== null ? b.from_step : num(facts.from_step);
        if (to !== null) {
          frames.forEach(function (f) {
            if (f.kind === "step" && f.step !== null && f.step > to) { f.ghost = true; }
          });
        }
        frames.push({ key: b.id, kind: "rewound", from: from, to: to });
      } else if (b.phase === "closed") {
        frames.push({ key: b.id, kind: "closed", steps: num(facts.steps) });
      }
    }
    return frames;
  }

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.timeline) { return null; }
    var doc = container.ownerDocument || document;
    var text = ui(ctx);
    var none = word(text.not_measured, WORDS.notMeasured);
    var cache = {};
    var drawn = false;
    var lastKey = null;

    function make(tag, cls, content) {
      var el = doc.createElement(tag);
      if (cls) { el.className = cls; }
      if (typeof content === "string") { el.textContent = content; }
      return el;
    }

    var root = make("div", "stg-sess");
    var title = make("p", "stg-sess-title", word(text.panes && text.panes.session, WORDS.pane));
    var hint = make("p", "stg-sess-hint", WORDS.hint);
    var body = make("div", "stg-sess-body");
    body.hidden = true;
    var what = make("p", "stg-sess-what");
    var numbers = make("p", "stg-sess-numbers", WORDS.numbers);
    var scroll = make("div", "stg-sess-scroll");
    scroll.setAttribute("role", "region");
    scroll.setAttribute("aria-label", WORDS.region);
    var strip = make("ol", "stg-sess-strip");
    scroll.appendChild(strip);
    body.append(what, numbers, scroll);
    root.append(title, hint, body);
    container.appendChild(root);

    function bytes(value) {
      return value === null ? none : value + " " + WORDS.bytes;
    }

    // Fill (or refill) the card of one frame. Returns the plain label that a screen reader gets.
    function paint(li, f) {
      li.replaceChildren();
      var label;
      if (f.kind === "opened") {
        li.appendChild(make("p", "stg-sess-name", WORDS.opened));
        label = WORDS.opened;
      } else if (f.kind === "closed") {
        li.appendChild(make("p", "stg-sess-name", WORDS.closed));
        var steps = f.steps === null ? none : f.steps + " " + WORDS.steps;
        li.appendChild(make("p", "stg-sess-fact", steps));
        label = WORDS.closed + ", " + steps;
      } else if (f.kind === "rewound") {
        li.appendChild(make("span", "stg-sess-arc"));
        li.firstChild.setAttribute("aria-hidden", "true");
        var from = f.from === null ? none : String(f.from);
        var to = f.to === null ? none : String(f.to);
        var line = WORDS.rewound + ": " + WORDS.from + " " + from + " " + WORDS.back + " " + to;
        li.appendChild(make("p", "stg-sess-name", line));
        label = line;
      } else {
        var n = f.step === null ? none : String(f.step);
        li.appendChild(make("p", "stg-sess-name", WORDS.step + " " + n));
        li.appendChild(make("p", "stg-sess-fact", WORDS.state + ": " + bytes(f.state)));
        li.appendChild(make("p", "stg-sess-fact", WORDS.snapshot + ": " + bytes(f.snapshot)));
        var took = duration(f.took);
        li.appendChild(make("p", "stg-sess-fact", WORDS.took + ": " + (took === null ? none : took)));
        label = WORDS.step + " " + n + ", " + WORDS.state.toLowerCase() + " " + bytes(f.state) + ", " + WORDS.snapshot.toLowerCase() + " " + bytes(f.snapshot);
        if (f.ghost) {
          li.appendChild(make("p", "stg-sess-ghostword", WORDS.discarded));
          label += ", " + WORDS.discardedBy;
        }
      }
      li.setAttribute("aria-label", label);
    }

    function render(state) {
      if (!state) { return; }
      var index = typeof state.beat_index === "number" ? state.beat_index : -1;
      // The wording follows the mode, so a change of mode draws again even when the beat is the same.
      var key = index + ":" + (ctx.mode === "technical" ? "technical" : "simple");
      if (key === lastKey && drawn) { return; }
      lastKey = key;
      var frames = framesAt(ctx, index);
      if (frames.length > MAX_FRAMES) { frames = frames.slice(frames.length - MAX_FRAMES); } // a runaway guard: the software act has 6
      hint.hidden = frames.length > 0;
      body.hidden = frames.length === 0;
      if (frames.length) { what.textContent = rewindSentence(ctx); }

      var wanted = {};
      var added = 0;
      frames.forEach(function (f, place) {
        wanted[f.key] = true;
        var entry = cache[f.key];
        var signature = JSON.stringify(f);
        if (!entry) {
          var li = make("li", "stg-sess-frame stg-sess-" + f.kind);
          li.setAttribute("tabindex", "0");
          entry = cache[f.key] = { li: li, signature: null };
          if (drawn) { added += 1; }
          entry.fresh = true;
        }
        if (entry.signature !== signature) {
          paint(entry.li, f);
          entry.signature = signature;
        }
        entry.li.classList.toggle("is-ghost", f.kind === "step" && f.ghost);
        // Keyed order: a frame already in its place is left alone, so focus stays on it.
        var here = strip.children[place] || null;
        if (here !== entry.li) { strip.insertBefore(entry.li, here); }
      });
      Object.keys(cache).forEach(function (key) {
        if (!wanted[key]) {
          if (cache[key].li.parentNode) { cache[key].li.parentNode.removeChild(cache[key].li); }
          delete cache[key];
        }
      });
      // A frame that arrives while playing slides in; a draw that brings many (a seek) or the first draw does not animate.
      Object.keys(cache).forEach(function (key) {
        var entry = cache[key];
        if (entry.fresh) {
          entry.fresh = false;
          if (drawn && added <= 3 && !ctx.reducedMotion) { entry.li.classList.add("stg-line-in"); }
        }
      });
      if (drawn && added > 0 && typeof scroll.scrollWidth === "number") { scroll.scrollLeft = scroll.scrollWidth; }
      drawn = true;
    }

    function destroy() {
      if (root.parentNode) { root.parentNode.removeChild(root); }
    }

    return { render: render, destroy: destroy };
  }

  var ns = (window.ToolForgeStage = window.ToolForgeStage || {});
  var api = { mount: mount };
  ns.session = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
