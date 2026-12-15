// The Stage's narration panel (S71): says in words what the stage is doing, one beat at a time. It chooses, fills and shows the
// author's text from `stage_script.json` (Simple or Technical), turns glossary terms into buttons, shows the real time of a beat next
// to the time it is shown for (H5), links a document when the page gives a base address, and announces each beat once through
// `ctx.speak`. Text from any data file goes in as text nodes only (R1). It keeps no story of its own: it reads the state and `ctx`.
// Proven by tests/test_stage_narration.py.
(function () {
  "use strict";

  var MARKUP = /\[\[([a-z_]+)(?:\|([^\]]+))?\]\]|`([^`]+)`/g; // the tour's grammar (site/src/tour.js)
  var SLOT = /\{([a-z_]+)\}/g;
  var SLOT_NAMES = ["tool", "gate", "n"];
  var DOC_PATH = /^[A-Za-z0-9_][A-Za-z0-9_.\/-]*$/;
  var BASE_OK = /^https?:/i;

  // ---- small helpers ---------------------------------------------------------------------------------------

  function isObject(x) {
    return x !== null && typeof x === "object" && !Array.isArray(x);
  }

  function own(object, key) {
    return object !== null && typeof object === "object" && Object.prototype.hasOwnProperty.call(object, key);
  }

  function isNumber(x) {
    return typeof x === "number" && isFinite(x);
  }

  function words(x) {
    return typeof x === "string" && x !== "" ? x : null;
  }

  function ui(ctx) {
    return ctx && ctx.script && isObject(ctx.script.ui) ? ctx.script.ui : {};
  }

  function notMeasured(ctx) {
    return words(ui(ctx).not_measured) || "not measured";
  }

  function spaced(id) {
    return String(id).replace(/_/g, " ");
  }

  function make(doc, tag, className, text) {
    var el = doc.createElement(tag);
    if (className) { el.className = className; }
    if (text !== undefined) { el.textContent = text; }
    return el;
  }

  function clear(node) {
    while (node.firstChild) { node.removeChild(node.firstChild); }
  }

  // ---- the pure helpers (contracts 4b) ---------------------------------------------------------------------

  // Text with markers to a list of tokens: { type: "text", text }, { type: "code", text }, { type: "term", id, label }.
  function parse(text) {
    var out = [];
    if (typeof text !== "string" || text === "") { return out; }
    var last = 0;
    var match;
    MARKUP.lastIndex = 0;
    while ((match = MARKUP.exec(text)) !== null) {
      if (match.index > last) { out.push({ type: "text", text: text.slice(last, match.index) }); }
      if (match[3] !== undefined) {
        out.push({ type: "code", text: match[3] });
      } else {
        out.push({ type: "term", id: match[1], label: match[2] !== undefined ? match[2] : null });
      }
      last = MARKUP.lastIndex;
    }
    if (last < text.length) { out.push({ type: "text", text: text.slice(last) }); }
    return out;
  }

  // Fills {tool}, {gate} and {n}. Any other name is left as it is. A slot with no value is left as it is too, unless `missing` is a
  // string, which then takes its place (the panel passes "not measured", so a brace never reaches the page).
  function fill(text, slots, missing) {
    if (typeof text !== "string") { return ""; }
    return text.replace(SLOT, function (whole, name) {
      if (SLOT_NAMES.indexOf(name) < 0) { return whole; }
      var value = own(slots, name) ? slots[name] : null;
      if (value === null || value === undefined) { return typeof missing === "string" ? missing : whole; }
      return String(value);
    });
  }

  // The three slots, and only these. A value the beat cannot give is null (the one exception is {tool}, which ends in "this tool").
  function slotsFor(ctx, state, beat) {
    var b = isObject(beat) ? beat : null;
    var st = isObject(state) ? state : {};
    var tool = b ? words(b.tool) : null;
    if (tool === null && b && b.kind === "gate" && b.gate === "G6" && isObject(st.blast)) { tool = words(st.blast.current); }
    if (tool === null && isObject(st.code)) { tool = words(st.code.tool); }
    if (tool === null) { tool = words(ui(ctx).this_tool) || "this tool"; }

    var gate = b ? words(b.gate) : null;
    if (gate === null && b && b.kind === "lifecycle" && b.phase === "rejected" && isObject(st.stamp)) { gate = words(st.stamp.gate); }

    // The count comes from the beat itself. The room of the state is not used: it holds a number on every beat, and would hide `step`.
    var n = null;
    if (b) {
      if (isNumber(b.count)) { n = b.count; }
      else if (isObject(b.room) && isNumber(b.room.decoy_reads)) { n = b.room.decoy_reads; }
      else if (isNumber(b.step)) { n = b.step; }
      else if (isNumber(b.result_bytes)) { n = b.result_bytes; }
      else if (isNumber(b.result_chars)) { n = b.result_chars; }
    }
    return { tool: tool, gate: gate, n: n };
  }

  // Which text belongs to this state: the intro of the act at time zero, otherwise the narration key of the current beat.
  function locate(ctx, state) {
    var none = { beat: null, key: null, entry: null, id: null };
    if (!isObject(ctx) || !isObject(state)) { return none; }
    var beats = ctx.timeline && Array.isArray(ctx.timeline.beats) ? ctx.timeline.beats : [];
    var key = null;
    var beat = null;
    var id = null;
    if (state.t_ms === 0) {
      var act = words(ctx.actId) || words(ctx.timeline && ctx.timeline.act_id);
      key = act ? "act.intro." + act : null;
      id = "intro";
    } else if (isNumber(state.beat_index) && state.beat_index >= 0 && state.beat_index < beats.length) {
      beat = isObject(beats[state.beat_index]) ? beats[state.beat_index] : null;
      key = beat ? words(beat.narration) : null;
      id = state.beat_index;
    }
    var keys = ctx.script && isObject(ctx.script.keys) ? ctx.script.keys : null;
    var entry = key !== null && own(keys, key) && isObject(keys[key]) ? keys[key] : null;
    return { beat: beat, key: key, entry: entry, id: id };
  }

  function pickMode(ctx, mode) {
    if (mode === "simple" || mode === "technical") { return mode; }
    return ctx && ctx.mode === "technical" ? "technical" : "simple";
  }

  // What a term means: a stage-only term is a string in the script, a shared term is an entry of the glossary.
  function definitionOf(ctx, id) {
    var own_terms = ctx && ctx.script ? ctx.script.terms : null;
    if (own(own_terms, id) && words(own_terms[id])) {
      return { name: spaced(id), text: own_terms[id], analogy: null };
    }
    var glossary = ctx ? ctx.glossary : null;
    if (own(glossary, id) && isObject(glossary[id]) && words(glossary[id].term)) {
      return { name: glossary[id].term, text: words(glossary[id].plain) || "", analogy: words(glossary[id].analogy) };
    }
    return null;
  }

  function labelOf(ctx, token, slots, missing) {
    var def = definitionOf(ctx, token.id);
    var raw = token.label !== null ? token.label : def ? def.name : spaced(token.id);
    return fill(raw, slots, missing);
  }

  // The plain text of the current beat: no markers, slots filled. Pure.
  function textFor(ctx, state, mode) {
    var found = locate(ctx, state);
    if (!found.entry) { return ""; }
    var raw = found.entry[pickMode(ctx, mode)];
    if (typeof raw !== "string") { return ""; }
    var slots = slotsFor(ctx, state, found.beat);
    var missing = notMeasured(ctx);
    return parse(raw)
      .map(function (token) {
        return token.type === "term" ? labelOf(ctx, token, slots, missing) : fill(token.text, slots, missing);
      })
      .join("");
  }

  // "took 137.8 s, shown in 3.6 s": only from figures that are in the beat (H5). Empty when the beat has no real duration.
  function timingText(ctx, beat) {
    if (!isObject(beat) || !isNumber(beat.duration_ms) || beat.duration_ms < 0) { return ""; }
    if (!isNumber(beat.show_ms) || beat.show_ms < 0) { return ""; }
    var pattern = words(ui(ctx).took_shown) || "took {real} s, shown in {shown} s";
    return pattern.replace(/\{(real|shown)\}/g, function (whole, name) {
      return ((name === "real" ? beat.duration_ms : beat.show_ms) / 1000).toFixed(1);
    });
  }

  // The base address of the repository's files comes from the page, never from this file (R11).
  function pageBase(doc) {
    var page = doc && typeof doc.getElementById === "function" ? doc.getElementById("stage") : null;
    var base = page && typeof page.getAttribute === "function" ? page.getAttribute("data-blob") : null;
    if (typeof base !== "string" || !BASE_OK.test(base)) { return null; }
    return base.charAt(base.length - 1) === "/" ? base : base + "/";
  }

  function safePath(path) {
    return typeof path === "string" && DOC_PATH.test(path) && path.split("/").indexOf("..") < 0;
  }

  // ---- the panel -------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    if (!container || !isObject(ctx)) { return null; }
    var doc = container.ownerDocument || document;
    var strings = ui(ctx);
    var missing = notMeasured(ctx);

    var root = make(doc, "div", "stg-notes");
    root.appendChild(make(doc, "h3", "stg-notes-title", words(strings.notes_title) || "Notes"));

    var group = make(doc, "div", "stg-notes-mode");
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", "Reading mode");
    var modeButtons = {};
    [["simple", words(strings.mode_simple) || "Simple"], ["technical", words(strings.mode_technical) || "Technical"]].forEach(
      function (pair) {
        var button = make(doc, "button", "stg-notes-mode-btn", pair[1]);
        button.setAttribute("type", "button");
        button.setAttribute("data-mode", pair[0]);
        button.setAttribute("aria-pressed", "false");
        button.addEventListener("click", function () {
          if (typeof ctx.setMode === "function") { ctx.setMode(pair[0]); }
        });
        modeButtons[pair[0]] = button;
        group.appendChild(button);
      }
    );
    root.appendChild(group);

    var paragraph = make(doc, "p", "stg-notes-text");
    root.appendChild(paragraph);

    var panel = make(doc, "div", "stg-notes-term");
    panel.id = "stg-term-panel";
    panel.hidden = true;
    var termName = make(doc, "p", "stg-term-name");
    var termPlain = make(doc, "p", "stg-term-plain");
    var termAnalogy = make(doc, "p", "stg-term-analogy");
    panel.appendChild(termName);
    panel.appendChild(termPlain);
    panel.appendChild(termAnalogy);
    root.appendChild(panel);

    var timing = make(doc, "p", "stg-notes-timing");
    timing.hidden = true;
    var docLine = make(doc, "p", "stg-notes-doc");
    docLine.hidden = true;
    root.appendChild(timing);
    root.appendChild(docLine);
    container.appendChild(root);

    var destroyed = false;
    var started = false;
    var shownId;
    var shownMode = null;
    var spokenId = null;
    var lastState = null;
    var openTerm = null;
    var unsubscribe = [];

    // ---- terms ----

    function syncTerm() {
      var present = false;
      var buttons = paragraph.querySelectorAll("button[data-term]");
      buttons.forEach(function (button) {
        if (button.getAttribute("data-term") === openTerm) { present = true; }
      });
      var def = openTerm !== null && present ? definitionOf(ctx, openTerm) : null;
      if (!def) { openTerm = null; }
      buttons.forEach(function (button) {
        button.setAttribute("aria-expanded", openTerm !== null && button.getAttribute("data-term") === openTerm ? "true" : "false");
      });
      if (!def) {
        panel.hidden = true;
        panel.removeAttribute("data-term");
        return;
      }
      panel.setAttribute("data-term", openTerm);
      termName.textContent = def.name;
      termPlain.textContent = def.text;
      termAnalogy.textContent = def.analogy ? (words(strings.in_the_shop) || "In the shop:") + " " + def.analogy : "";
      termAnalogy.hidden = !def.analogy;
      panel.hidden = false;
    }

    function toggleTerm(id) {
      openTerm = openTerm === id ? null : id;
      syncTerm();
    }

    // ---- drawing ----

    function writeText(slots, entry, mode) {
      clear(paragraph);
      var raw = entry && typeof entry[mode] === "string" ? entry[mode] : "";
      parse(raw).forEach(function (token) {
        if (token.type === "code") {
          paragraph.appendChild(make(doc, "code", "stg-notes-code", fill(token.text, slots, missing)));
        } else if (token.type === "term") {
          var label = labelOf(ctx, token, slots, missing);
          if (definitionOf(ctx, token.id)) {
            var button = make(doc, "button", "stg-term", label);
            button.setAttribute("type", "button");
            button.setAttribute("data-term", token.id);
            button.setAttribute("aria-expanded", "false");
            button.setAttribute("aria-controls", "stg-term-panel");
            button.addEventListener("click", function () { toggleTerm(token.id); });
            paragraph.appendChild(button);
          } else {
            paragraph.appendChild(doc.createTextNode(label));
          }
        } else {
          paragraph.appendChild(doc.createTextNode(fill(token.text, slots, missing)));
        }
      });
    }

    function writeTiming(beat) {
      var text = timingText(ctx, beat);
      timing.textContent = text;
      timing.hidden = text === "";
    }

    function writeDoc(entry) {
      clear(docLine);
      var path = entry ? words(entry.doc) : null;
      if (path === null) {
        docLine.hidden = true;
        return;
      }
      docLine.appendChild(make(doc, "span", "stg-notes-doc-label", (words(strings.read_more) || "Read more") + ": "));
      var base = pageBase(doc);
      if (base !== null && safePath(path)) {
        var link = make(doc, "a", "stg-notes-doc-link", path);
        link.setAttribute("href", base + path);
        link.setAttribute("target", "_blank");
        link.setAttribute("rel", "noopener noreferrer");
        docLine.appendChild(link);
      } else {
        docLine.appendChild(make(doc, "span", "stg-notes-doc-path", path));
      }
      docLine.hidden = false;
    }

    function paint(state, found, mode, beatChanged) {
      var slots = slotsFor(ctx, state, found.beat);
      if (beatChanged) { openTerm = null; } // changing beat closes the definition
      writeText(slots, found.entry, mode);
      syncTerm();
      writeTiming(found.beat);
      writeDoc(found.entry);
    }

    function pressed(mode) {
      Object.keys(modeButtons).forEach(function (name) {
        modeButtons[name].setAttribute("aria-pressed", name === mode ? "true" : "false");
      });
    }

    // ---- announcing ----

    // While the clock plays faster than 1x the live region would chatter, so the beat waits until the clock pauses, holds or ends.
    function quiet() {
      var clock = ctx.clock;
      return !!clock && typeof clock.isPlaying === "function" && typeof clock.getSpeed === "function" && clock.isPlaying() && clock.getSpeed() > 1;
    }

    function announce(state, found) {
      spokenId = found.id;
      if (typeof ctx.speak !== "function") { return; }
      var text = textFor(ctx, state, pickMode(ctx, null));
      if (text !== "") { ctx.speak(text); }
    }

    function settle() {
      if (destroyed || !started || !lastState) { return; }
      var found = locate(ctx, lastState);
      if (found.id !== spokenId) { announce(lastState, found); }
    }

    if (ctx.clock && typeof ctx.clock.on === "function") {
      ["pause", "hold", "end"].forEach(function (name) {
        var off = ctx.clock.on(name, settle);
        if (typeof off === "function") { unsubscribe.push(off); }
      });
    }

    // ---- the part's API ----

    function render(state) {
      if (destroyed || !root.parentNode || !isObject(state)) { return; }
      lastState = state;
      var found = locate(ctx, state);
      var mode = pickMode(ctx, null);
      var beatChanged = found.id !== shownId;
      if (beatChanged || mode !== shownMode) {
        paint(state, found, mode, beatChanged);
        pressed(mode);
        shownId = found.id;
        shownMode = mode;
      }
      if (!started) {
        started = true;
        spokenId = found.id; // never announce on the first render
      } else if (beatChanged && !quiet()) {
        announce(state, found);
      }
    }

    function destroy() {
      destroyed = true;
      unsubscribe.forEach(function (off) { off(); });
      unsubscribe = [];
      root.remove();
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount, textFor: textFor, parse: parse, fill: fill, slotsFor: slotsFor };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.narration = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
