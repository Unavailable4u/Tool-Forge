// The Stage's operator desk (S60): when playback reaches the operator beat the clock holds, a desk card says what the operator is asked,
// and the visitor presses Promote to let it go on. The hold is released only through `ctx.decide`. What is shown comes from the state
// (`state.operator.waiting`) and the beat, never from a copy of whether the visitor pressed. The card says in words that the choice is
// not recorded because this is a replay (H4). Text from the data goes in with `textContent` only (R1). The one stored value is the
// "Pause here" switch, under `toolforge-stage-pause-operator`, read and written inside try/catch (R4). Proven by
// tests/test_stage_operator.py.
(function () {
  "use strict";

  var STORE_KEY = "toolforge-stage-pause-operator";
  var ARRIVAL_MS = 600; // a hold reached by playback is at most this far ahead of the last drawn time; a scrub jumps further

  // Wording the script's `ui` has no key for yet is built in, as in 50-ledger.js. `promote_button`, `promote_hint`, `not_measured` and
  // `panes.operator` are read from `ctx.script.ui` whenever they are there. S12 could move the rest into `ui`.
  var WORDS = {
    pane: "Operator",
    idle: "No decision needed right now",
    asks: "The operator is asked whether this tool may be used.",
    tool: "Tool",
    version: "version",
    network: "Network hosts",
    secrets: "Secrets",
    noBrief:
      "No approval brief was needed: this tool asks for no network and no secrets, so the operator only checks the evidence and decides.",
    needsBrief: "This tool asks for network hosts or secrets, so a person must read an approval brief and grant them first.",
    unknownPermissions: "The recording does not hold the permissions of this tool.",
    reasonLabel: "Reason (optional)",
    chips: ["Permissions match the task", "Evidence looks right", "I need a second look"],
    promote: "Promote",
    hint: "Waiting for the operator. Press Promote to continue. Your choice is not recorded: this is a replay.",
    pause: "Pause here",
    after: "Promoted in the recording: the tool is on the shelf.",
    notMeasured: "not measured"
  };

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function word(value, fallback) {
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  function count(value) {
    return typeof value === "number" && isFinite(value) && value >= 0 ? value : null;
  }

  // The switch is on unless a stored "0" says otherwise; blocked storage means the default (on).
  function readPause() {
    try {
      return window.localStorage.getItem(STORE_KEY) !== "0";
    } catch (error) {
      return true;
    }
  }

  function writePause(on) {
    try {
      window.localStorage.setItem(STORE_KEY, on ? "1" : "0");
    } catch (error) {
      // blocked storage: the switch still works for this visit
    }
  }

  function splitTool(name) {
    var text = typeof name === "string" ? name : "";
    var at = text.lastIndexOf("@");
    return at > 0 ? { name: text.slice(0, at), version: text.slice(at + 1) } : { name: text, version: "" };
  }

  // The undecided operator hold that `t_ms` lies in, as { beat, hold }; null when the operator is not being waited for.
  function waitingBeat(timeline, state) {
    var holds = timeline && Array.isArray(timeline.holds) ? timeline.holds : [];
    var t = state && typeof state.t_ms === "number" ? state.t_ms : -1;
    for (var i = 0; i < holds.length; i += 1) {
      var beat = timeline.byId ? timeline.byId[holds[i].beat_id] : null;
      if (beat && t >= holds[i].at_ms && t < beat.end_ms) { return { beat: beat, hold: holds[i] }; }
    }
    return null;
  }

  // The latest lifecycle record of the same tool before the operator beat that says what the tool asks for.
  function permissionsFor(timeline, beat) {
    var beats = timeline && Array.isArray(timeline.beats) ? timeline.beats : [];
    var found = null;
    for (var i = 0; i < beats.length && beats[i].index < beat.index; i += 1) {
      var b = beats[i];
      if (b.kind === "lifecycle" && b.tool === beat.tool && b.permissions && typeof b.permissions === "object") { found = b.permissions; }
    }
    return found;
  }

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.timeline) { return null; }
    var doc = container.ownerDocument || document;
    var text = ui(ctx);
    var pending = null; // the beat id whose Promote was pressed or auto-decided, until the wait is over
    var wasWaiting = false;
    var lastCardKey = null;
    var chosen = -1;

    function make(tag, cls, content) {
      var el = doc.createElement(tag);
      if (cls) { el.className = cls; }
      if (typeof content === "string") { el.textContent = content; }
      return el;
    }

    var root = make("div", "stg-op");
    var title = make("p", "stg-op-title", word(text.panes && text.panes.operator, WORDS.pane));
    var idle = make("p", "stg-op-idle", WORDS.idle);
    var after = make("p", "stg-op-after", WORDS.after);
    after.hidden = true;

    var card = make("div", "stg-op-card");
    card.setAttribute("role", "group");
    card.setAttribute("aria-label", word(text.promote_button, WORDS.promote) + ": " + word(text.panes && text.panes.operator, WORDS.pane));
    card.hidden = true;
    var asks = make("p", "stg-op-asks", WORDS.asks);
    var toolLine = make("p", "stg-op-tool");
    var perms = make("ul", "stg-op-perms");
    var brief = make("p", "stg-op-brief");
    var reasonLabel = make("p", "stg-op-reason-label", WORDS.reasonLabel);
    var chips = make("div", "stg-op-chips");
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", WORDS.reasonLabel);
    var chipButtons = WORDS.chips.map(function (label, k) {
      var chip = make("button", "stg-op-chip", label);
      chip.setAttribute("type", "button");
      chip.setAttribute("aria-pressed", "false");
      chip.addEventListener("click", function () {
        chosen = chosen === k ? -1 : k; // UI only: nothing else changes
        paintChips();
      });
      chips.appendChild(chip);
      return chip;
    });
    var hint = make("p", "stg-op-hint", word(text.promote_hint, WORDS.hint));
    var promote = make("button", "stg-op-promote", word(text.promote_button, WORDS.promote));
    promote.setAttribute("type", "button");
    card.append(asks, toolLine, perms, brief, reasonLabel, chips, hint, promote);

    var pauseRow = make("label", "stg-op-pause");
    var pauseBox = make("input", "stg-op-pause-box");
    pauseBox.setAttribute("type", "checkbox");
    pauseBox.setAttribute("aria-label", WORDS.pause);
    pauseBox.checked = readPause();
    var pauseText = make("span", "stg-op-pause-text", WORDS.pause);
    pauseRow.append(pauseBox, pauseText);

    root.append(title, idle, after, card, pauseRow);
    container.appendChild(root);

    var latest = null; // the last wait seen by `render`, so a press knows which beat it is for

    function paintChips() {
      chipButtons.forEach(function (chip, k) {
        var on = k === chosen;
        chip.setAttribute("aria-pressed", on ? "true" : "false");
        chip.classList.toggle("is-chosen", on);
      });
    }

    function press() {
      if (!latest || pending === latest.beat.id) { return; }
      pending = latest.beat.id;
      if (typeof ctx.decide === "function") { ctx.decide(latest.beat.id); }
    }

    promote.addEventListener("click", press);
    promote.addEventListener("keydown", function (event) {
      if (event.key === "Enter" || event.key === " " || event.key === "Spacebar") {
        event.preventDefault(); // the click a browser would add must not press twice
        press();
      }
    });
    pauseBox.addEventListener("change", function () {
      writePause(!!pauseBox.checked);
    });

    function fillCard(wait) {
      var beat = wait.beat;
      var parts = splitTool(beat.tool);
      toolLine.textContent = WORDS.tool + ": " + parts.name + (parts.version ? ", " + WORDS.version + " " + parts.version : "");
      perms.replaceChildren();
      var given = permissionsFor(ctx.timeline, beat);
      var hosts = given ? count(given.network_hosts) : null;
      var secrets = given ? count(given.secrets) : null;
      var none = word(text.not_measured, WORDS.notMeasured);
      [[WORDS.network, hosts], [WORDS.secrets, secrets]].forEach(function (row) {
        perms.appendChild(make("li", "stg-op-perm", row[0] + ": " + (row[1] === null ? none : String(row[1]))));
      });
      if (hosts === null || secrets === null) {
        brief.textContent = WORDS.unknownPermissions;
      } else {
        brief.textContent = hosts === 0 && secrets === 0 ? WORDS.noBrief : WORDS.needsBrief;
      }
    }

    function render(state, prev) {
      if (!state || !state.operator) { return; }
      var wait = state.operator.waiting ? waitingBeat(ctx.timeline, state) : null;
      var waiting = !!wait;
      var rising = waiting && !wasWaiting;
      var arrived = rising && prev && typeof prev.t_ms === "number" && state.t_ms >= prev.t_ms && state.t_ms - prev.t_ms < ARRIVAL_MS;
      wasWaiting = waiting;

      if (!waiting) {
        pending = null;
        latest = null;
        lastCardKey = null;
        card.hidden = true;
        card.classList.remove("stg-desk-in");
        idle.hidden = false;
        var beat = ctx.timeline.beats && ctx.timeline.beats[state.beat_index];
        var hold = beat && beat.kind === "operator" ? waitingBeatHold(beat) : null;
        after.hidden = !(hold !== null && state.t_ms >= hold);
        return;
      }

      latest = wait;
      idle.hidden = true;
      after.hidden = true;
      var key = wait.beat.id;
      var fresh = key !== lastCardKey;
      if (fresh) { fillCard(wait); }
      card.hidden = false;
      if (fresh) {
        lastCardKey = key;
        card.classList.remove("stg-desk-in");
        if (!ctx.reducedMotion) { card.classList.add("stg-desk-in"); }
      }
      if (rising && typeof ctx.showPane === "function") { ctx.showPane("operator"); }
      if (rising && typeof ctx.speak === "function") { ctx.speak(word(text.promote_hint, WORDS.hint)); } // spoken once, when the wait begins
      if (arrived && typeof promote.focus === "function") { promote.focus(); }
      if (!pauseBox.checked && pending !== wait.beat.id) {
        pending = wait.beat.id;
        if (typeof ctx.decide === "function") { ctx.decide(wait.beat.id); } // playback does not stop; the beat still shows for its show_ms
      }
    }

    function waitingBeatHold(beat) {
      var holds = ctx.timeline.holds || [];
      for (var i = 0; i < holds.length; i += 1) {
        if (holds[i].beat_id === beat.id) { return holds[i].at_ms; }
      }
      return null;
    }

    function destroy() {
      if (root.parentNode) { root.parentNode.removeChild(root); }
    }

    return { render: render, destroy: destroy };
  }

  var ns = (window.ToolForgeStage = window.ToolForgeStage || {});
  var api = { mount: mount };
  ns.operator = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
