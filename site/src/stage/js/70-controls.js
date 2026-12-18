// The Stage's controls (S70): Play and Pause, Back and Next, a scrubber with a tick for every beat, four speeds, the act tabs, Restart,
// the panel tabs, the phone tabs and the keyboard. It draws no story: it reads the state and calls the clock and `ctx`, so everything it
// does is also done by pressing the same buttons in a test. It sets no timer and reads no time (the clock owns time, motion rule 6) and
// puts text in with `textContent` only (R1). Proven by tests/test_stage_controls.py.
(function () {
  "use strict";

  var SPEEDS = [0.5, 1, 2, 4];
  var PANES = ["ledger", "blast", "code", "operator", "tamper", "session", "reuse"];
  var PHONE_TABS = ["chat", "ledger", "notes"];
  var TAB_MOVES = { ArrowRight: 1, ArrowLeft: -1 };

  // `ctx.setAct` destroys this part and mounts a new one, so the focus rides on a flag that the next `mount` reads (and clears).
  var refocus = null;

  // ---- small helpers ---------------------------------------------------------------------------------------

  function isNumber(x) {
    return typeof x === "number" && isFinite(x);
  }

  function modelApi() {
    var ns = typeof window !== "undefined" ? window.ToolForgeStage : null;
    return ns && ns.model && typeof ns.model.stepTarget === "function" ? ns.model : null;
  }

  function isDecided(decided, id) {
    if (decided && typeof decided.has === "function") { return decided.has(id); }
    return Array.isArray(decided) && decided.indexOf(id) >= 0;
  }

  function fill(template, values) {
    return Object.keys(values).reduce(function (text, key) {
      return text.split("{" + key + "}").join(String(values[key]));
    }, String(template));
  }

  function make(doc, tag, className, text) {
    var el = doc.createElement(tag);
    if (className) { el.className = className; }
    if (typeof text === "string") { el.textContent = text; }
    return el;
  }

  function button(doc, className, text) {
    var el = make(doc, "button", className, text);
    el.setAttribute("type", "button");
    return el;
  }

  // Write only what differs from the last call (text and attributes), so a draw that changes nothing touches nothing.
  function put(el, text) {
    if (el.textContent !== text) { el.textContent = text; }
  }

  function attr(el, name, value) {
    if (el.getAttribute(name) !== value) { el.setAttribute(name, value); }
  }

  function flag(value) {
    return value ? "true" : "false";
  }

  // ---- pure helpers: where Next, Back and the time text go (no DOM) ---------------------------------------------

  function formatTime(ms) {
    var seconds = isNumber(ms) && ms > 0 ? Math.floor(ms / 1000) : 0;
    var rest = seconds % 60;
    return Math.floor(seconds / 60) + ":" + (rest < 10 ? "0" : "") + rest;
  }

  // Next never steps over an operator wait: an undecided hold ahead of the target is where it lands instead, and at a hold it stays put.
  // With reduced motion it goes to the end of the first beat that has not ended, so the whole beat is applied at once.
  function nextTarget(timeline, t_ms, decided, reduced) {
    var model = modelApi();
    var beats = timeline && Array.isArray(timeline.beats) ? timeline.beats : [];
    var at = isNumber(t_ms) ? t_ms : 0;
    if (!model || beats.length === 0) { return at; }
    var target = timeline.duration_ms;
    if (reduced) {
      for (var i = 0; i < beats.length; i += 1) {
        if (beats[i].end_ms > at) {
          target = beats[i].end_ms;
          break;
        }
      }
    } else {
      target = model.stepTarget(timeline, at, 1);
    }
    var holds = Array.isArray(timeline.holds) ? timeline.holds : [];
    for (var h = 0; h < holds.length; h += 1) {
      var hold = holds[h];
      var beat = timeline.byId ? timeline.byId[hold.beat_id] : null;
      if (isDecided(decided, hold.beat_id)) { continue; }
      if (beat && at >= hold.at_ms && at < beat.end_ms) { return at; } // waiting: only Promote moves on
      if (hold.at_ms > at && target >= (beat ? beat.start_ms : hold.at_ms)) { return hold.at_ms; }
    }
    return target;
  }

  // Back is `stepTarget(-1)`; with reduced motion it is the end of the previous beat, or 0.
  function backTarget(timeline, t_ms, reduced) {
    var model = modelApi();
    var beats = timeline && Array.isArray(timeline.beats) ? timeline.beats : [];
    var at = isNumber(t_ms) ? t_ms : 0;
    if (beats.length === 0 || (!reduced && !model)) { return at; }
    if (!reduced) { return model.stepTarget(timeline, at, -1); }
    var target = 0;
    for (var i = 0; i < beats.length && beats[i].end_ms < at; i += 1) { target = beats[i].end_ms; }
    return target;
  }

  // ---- a tab list: roving tabindex, arrows move the focus, Home and End go to the ends --------------------------

  function makeTabs(doc, label, items, onPick) {
    var list = make(doc, "div", "stg-tabs");
    list.setAttribute("role", "tablist");
    list.setAttribute("aria-label", label);
    var tabs = items.map(function (item) {
      var tab = button(doc, "stg-btn stg-tab", item.text);
      tab.setAttribute("role", "tab");
      tab.setAttribute("data-id", item.id);
      tab.addEventListener("click", function () { onPick(item.id); });
      list.appendChild(tab);
      return tab;
    });
    var shown = null;

    function rove(to) {
      tabs.forEach(function (tab) { attr(tab, "tabindex", tab === to ? "0" : "-1"); });
    }

    list.addEventListener("keydown", function (event) {
      var at = tabs.indexOf(event.target);
      if (at < 0 || tabs.length === 0) { return; }
      var to = at;
      if (Object.prototype.hasOwnProperty.call(TAB_MOVES, event.key)) {
        to = (at + TAB_MOVES[event.key] + tabs.length) % tabs.length;
      } else if (event.key === "Home") {
        to = 0;
      } else if (event.key === "End") {
        to = tabs.length - 1;
      } else {
        return;
      }
      event.preventDefault();
      rove(tabs[to]);
      tabs[to].focus();
    });

    return {
      el: list,
      tabs: tabs,
      mark: function (id) {
        if (id === shown) { return; }
        shown = id;
        var chosen = null;
        tabs.forEach(function (tab) {
          var on = tab.getAttribute("data-id") === id;
          attr(tab, "aria-selected", flag(on));
          if (on) { chosen = tab; }
        });
        rove(chosen || tabs[0]);
      }
    };
  }

  // ---- where the keyboard must leave an event alone ------------------------------------------------------------

  function ignored(target, key) {
    if (!target || typeof target.getAttribute !== "function") { return false; }
    var tag = String(target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") { return true; }
    if (target.isContentEditable || target.hasAttribute("contenteditable")) { return true; }
    var role = target.getAttribute("role");
    if (role === "slider" || role === "tab") { return true; }
    if (tag !== "button" && target.getAttribute("tabindex") === "0") { return true; } // a block that scrolls keeps its own keys
    return (key === " " || key === "Enter") && (tag === "button" || tag === "a"); // the control does its own work
  }

  function findFrame(node) {
    for (var up = node; up; up = up.parentNode) {
      if (up.id === "stg-frame") { return up; }
    }
    return null;
  }

  function savedSpeed() {
    try {
      var saved = window.localStorage.getItem("toolforge-stage-speed");
      if (saved === null || saved === undefined) { return null; }
      return SPEEDS.indexOf(Number(saved)) >= 0 ? Number(saved) : 1;
    } catch (error) {
      return null; // blocked: nothing is remembered, and the clock keeps the speed it has
    }
  }

  function saveSpeed(x) {
    try {
      window.localStorage.setItem("toolforge-stage-speed", String(x));
    } catch (error) {
      /* not saved; the choice still applies to this visit */
    }
  }

  // ---- mount -------------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    var model = modelApi();
    if (!container || !ctx || !ctx.clock || !ctx.timeline || !Array.isArray(ctx.timeline.beats) || !model) { return null; }
    var doc = container.ownerDocument || document;
    var clock = ctx.clock;
    var timeline = ctx.timeline;
    var beats = timeline.beats;
    var duration = timeline.duration_ms;
    var reduced = !!ctx.reducedMotion;
    var texts = ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
    var words = texts.controls && typeof texts.controls === "object" ? texts.controls : {};
    var frame = findFrame(container);
    var destroyed = false;
    var dragging = false;
    var wasWaiting = false;
    var offs = [];

    function word(key) {
      return typeof words[key] === "string" ? words[key] : key;
    }

    function current() {
      return model.stateAt(timeline, clock.now(), ctx.decided);
    }

    function showPane(name) {
      if (typeof ctx.showPane === "function") { ctx.showPane(name); }
    }

    // Going back must make the operator wait again: forget every promotion at or after the new time (before the seek draws).
    function goTo(t) {
      if (t < clock.now() && ctx.decided && typeof ctx.decided.delete === "function") {
        timeline.holds.forEach(function (hold) {
          if (hold.at_ms >= t) { ctx.decided.delete(hold.beat_id); }
        });
      }
      clock.seek(t);
    }

    function togglePlay() {
      if (destroyed || reduced) { return; }
      if (current().operator.waiting) {
        showPane("operator"); // Play does not release the hold: it shows what is asked
        return;
      }
      clock.toggle();
    }

    function goNext() {
      if (destroyed) { return; }
      var state = current();
      if (state.operator.waiting) {
        var held = beats[state.beat_index];
        if (held && typeof ctx.decide === "function") { ctx.decide(held.id); } // the same as pressing Promote
        return;
      }
      if (clock.now() < duration) { clock.seek(nextTarget(timeline, clock.now(), ctx.decided, reduced)); }
    }

    function goBack() {
      if (!destroyed && clock.now() > 0) { goTo(backTarget(timeline, clock.now(), reduced)); }
    }

    function pickAct(id) {
      if (typeof ctx.setAct !== "function") { return; }
      refocus = id;
      ctx.setAct(id);
      if (!destroyed) { refocus = null; } // nothing was replaced, so nobody will take the focus
    }

    // ---- the parts, built once ----
    var root = make(doc, "div", "stg-controls");

    var row1 = make(doc, "div", "stg-row");
    var back = button(doc, "stg-btn stg-back", word("back"));
    var play = button(doc, "stg-btn stg-play", word("play"));
    var next = button(doc, "stg-btn stg-next", word("next"));
    var restart = button(doc, "stg-btn stg-restart", word("restart"));
    var hint = make(doc, "span", "stg-reduced-hint", typeof texts.reduced_hint === "string" ? texts.reduced_hint : "");
    hint.hidden = !reduced;
    [back, play, next, restart, hint].forEach(function (el) { row1.appendChild(el); });

    var scrub = make(doc, "div", "stg-scrub");
    var slider = make(doc, "input", "stg-slider");
    slider.setAttribute("type", "range");
    slider.setAttribute("min", "0");
    slider.setAttribute("max", String(duration));
    slider.setAttribute("step", "1");
    slider.setAttribute("aria-label", word("scrubber"));
    slider.value = "0";
    var ticks = make(doc, "ol", "stg-ticks");
    ticks.setAttribute("aria-hidden", "true");
    beats.forEach(function (beat) {
      var tick = make(doc, "li", "stg-tick");
      if (beat.kind === "operator" || beat.pause === "operator") { tick.classList.add("stg-tick-op"); }
      if (beat.kind === "lifecycle" && beat.phase === "rejected") { tick.classList.add("stg-tick-stop"); }
      tick.style.setProperty("--stg-at", String(duration > 0 ? beat.start_ms / duration : 0));
      ticks.appendChild(tick);
    });
    scrub.appendChild(slider);
    scrub.appendChild(ticks);
    var time = make(doc, "span", "stg-time", "");
    time.setAttribute("title", word("stage_time")); // compressed stage time, not real time (H5)
    row1.appendChild(scrub);
    row1.appendChild(time);

    var row2 = make(doc, "div", "stg-row");
    var speeds = make(doc, "div", "stg-speeds");
    speeds.setAttribute("role", "group");
    speeds.setAttribute("aria-label", word("speed"));
    var speedButtons = SPEEDS.map(function (x) {
      var el = button(doc, "stg-btn stg-speed", fill(word("speed_value"), { x: x }));
      el.addEventListener("click", function () {
        clock.setSpeed(x);
        saveSpeed(x);
        sync();
      });
      speeds.appendChild(el);
      return { x: x, el: el };
    });
    row2.appendChild(speeds);

    var actList = typeof ctx.stage === "object" && ctx.stage ? model.acts(ctx.stage) : [];
    var actTabs = makeTabs(
      doc,
      word("acts"),
      actList.map(function (act) {
        return { id: act.id, text: typeof words.act_n === "string" ? fill(words.act_n, { n: act.number, title: act.title }) : String(act.title) };
      }),
      pickAct
    );
    row2.appendChild(actTabs.el);

    var lookIn = frame || doc;
    var paneItems = PANES.filter(function (name) {
      return !!lookIn.querySelector("#stg-pane-" + name);
    }).map(function (name) {
      return { id: name, text: texts.panes && typeof texts.panes[name] === "string" ? texts.panes[name] : name };
    });
    var paneTabs = paneItems.length ? makeTabs(doc, word("panels"), paneItems, showPane) : null;
    if (paneTabs) { row2.appendChild(paneTabs.el); }

    var phone = make(doc, "div", "stg-phone-tabs");
    var phoneButtons = PHONE_TABS.map(function (id) {
      var el = button(doc, "stg-btn stg-phone-tab", texts.tabs && typeof texts.tabs[id] === "string" ? texts.tabs[id] : id);
      el.addEventListener("click", function () {
        if (frame) { attr(frame, "data-tab", id); }
        draw();
      });
      phone.appendChild(el);
      return { id: id, el: el };
    });
    row2.appendChild(phone);

    root.appendChild(row1);
    root.appendChild(row2);
    root.appendChild(make(doc, "p", "stg-keys", word("keys_hint")));
    container.appendChild(root);

    // ---- what follows the clock and the state ----
    function sync() {
      var playing = clock.isPlaying();
      put(play, word(playing ? "pause" : "play"));
      attr(play, "aria-pressed", flag(playing));
      attr(play, "aria-disabled", flag(reduced));
      var speed = clock.getSpeed();
      speedButtons.forEach(function (item) { attr(item.el, "aria-pressed", flag(item.x === speed)); });
    }

    function render(state) {
      if (destroyed || !state || typeof state !== "object") { return; }
      var t = isNumber(state.t_ms) ? state.t_ms : 0;
      var at = isNumber(state.beat_index) ? state.beat_index : -1;
      put(time, formatTime(t) + " / " + formatTime(duration));
      var value = String(Math.round(t));
      if (!dragging && slider.value !== value) { slider.value = value; }
      attr(slider, "aria-valuetext", fill(word("beat_of"), { i: Math.min(beats.length, Math.max(1, at + 1)), n: beats.length }));
      attr(back, "aria-disabled", flag(t <= 0));
      attr(next, "aria-disabled", flag(t >= duration));
      sync();
      actTabs.mark(ctx.actId);
      if (paneTabs) { paneTabs.mark((frame && frame.getAttribute("data-pane")) || "ledger"); }
      var tab = (frame && frame.getAttribute("data-tab")) || "chat";
      phoneButtons.forEach(function (item) { attr(item.el, "aria-pressed", flag(item.id === tab)); });
      var waiting = !!(state.operator && state.operator.waiting);
      var rising = waiting && !wasWaiting;
      wasWaiting = waiting;
      if (rising) { showPane("operator"); } // once, when the wait begins; nothing forces the visitor back afterwards
    }

    function draw() {
      render(current());
    }

    // ---- events ----
    back.addEventListener("click", goBack);
    next.addEventListener("click", goNext);
    play.addEventListener("click", togglePlay);
    restart.addEventListener("click", function () {
      if (typeof ctx.restart === "function") { ctx.restart(); }
    });

    function letGo() {
      dragging = false;
      clock.resume("scrub");
    }
    slider.addEventListener("input", function () { goTo(Number(slider.value)); });
    slider.addEventListener("pointerdown", function () {
      dragging = true;
      clock.suspend("scrub"); // a drag is not fought by playback
    });
    ["pointerup", "pointercancel", "change", "blur"].forEach(function (name) { slider.addEventListener(name, letGo); });

    ["play", "pause", "speed"].forEach(function (name) {
      if (typeof clock.on === "function") { offs.push(clock.on(name, sync)); }
    });

    function onKey(event) {
      if (destroyed || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) { return; }
      var key = event.key;
      if (typeof key !== "string" || ignored(event.target, key)) { return; }
      var handled = true;
      if (key === " ") {
        togglePlay();
      } else if (key === "ArrowRight") {
        goNext();
      } else if (key === "ArrowLeft") {
        goBack();
      } else if (key === "r" || key === "R") {
        if (typeof ctx.restart === "function") { ctx.restart(); } else { handled = false; }
      } else if (key >= "1" && key <= "4" && key.length === 1) {
        var act = actList.filter(function (item) { return Number(item.number) === Number(key); })[0];
        handled = !!act;
        if (act) { pickAct(act.id); }
      } else {
        handled = false;
      }
      if (handled) { event.preventDefault(); }
    }
    if (frame) {
      if (!frame.hasAttribute("tabindex")) { frame.setAttribute("tabindex", "-1"); } // a click on the scene or the chat gives it the keys
      frame.addEventListener("keydown", onKey);
    }

    var speedOnMount = savedSpeed();
    if (speedOnMount !== null) { clock.setSpeed(speedOnMount); }
    actTabs.mark(ctx.actId);
    draw();

    if (refocus !== null) {
      var pickedId = refocus;
      var wanted = actTabs.tabs.filter(function (tab) { return tab.getAttribute("data-id") === pickedId; })[0];
      var picked = actList.filter(function (item) { return item.id === pickedId; })[0];
      refocus = null;
      if (wanted) { wanted.focus(); }
      // The act change is spoken once, by the controls that replace the old ones (S82).
      if (picked && typeof words.act_n === "string" && typeof ctx.speak === "function") {
        ctx.speak(fill(words.act_n, { n: picked.number, title: picked.title }));
      }
    }

    function destroy() {
      if (destroyed) { return; }
      destroyed = true;
      offs.forEach(function (off) {
        if (typeof off === "function") { off(); }
      });
      offs = [];
      if (frame) { frame.removeEventListener("keydown", onKey); }
      if (dragging) { clock.resume("scrub"); }
      dragging = false;
      while (container.firstChild) { container.removeChild(container.firstChild); }
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount, nextTarget: nextTarget, backTarget: backTarget, formatTime: formatTime };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.controls = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
