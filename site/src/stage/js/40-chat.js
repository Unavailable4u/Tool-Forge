// The Stage's chat pane (S40a): the task as a message from the user, the agent's scripted replies as bubbles that type out, each tool
// call as a card (what was called, how long it really took, whether its arguments match the recording's hash) and a line under it
// for the result. The agent is scripted, so every agent bubble says so (H8). It reads `state.chat` and the beats in
// `ctx.timeline.byId`, adds the shelf and checker lines from the timeline, and keeps no story of its own. Text from the data goes
// in with `textContent` only (R1). Proven by tests/test_stage_chat.py.
(function () {
  "use strict";

  var TYPING_CPS = 28; // characters a second (02-STYLE-AND-MOTION.md, rule 3)
  var TYPING_CAP_MS = 1600; // and no message takes longer than this to type
  var NEW_ENTRIES_THAT_SLIDE = 3; // a seek that adds many entries at once just shows them
  var NEAR_BOTTOM_PX = 24; // "already at the bottom" allows a little slack
  var KINDS = { task: true, say: true, call: true, result: true, shelf: true, verdict: true };

  function own(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function isNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function words(ctx, key, fallback) {
    var value = ui(ctx)[key];
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  function el(doc, tag, className, text) {
    var node = doc.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined && text !== null) { node.textContent = String(text); }
    return node;
  }

  function mark(doc, glyph) {
    var node = el(doc, "span", "stg-chat-mark", glyph);
    node.setAttribute("aria-hidden", "true"); // the word beside it carries the meaning (R7)
    return node;
  }

  function seconds(ms) {
    return ms >= 1000 ? (ms / 1000).toFixed(1) : (ms / 1000).toFixed(3);
  }

  function fill(template, real, shown) {
    return template.replace("{real}", real).replace("{shown}", shown);
  }

  // Cut text at n characters without splitting a surrogate pair.
  function head(text, n) {
    if (n >= text.length) { return text; }
    if (n > 0) {
      var last = text.charCodeAt(n - 1);
      if (last >= 0xd800 && last <= 0xdbff) { n += 1; }
    }
    return text.slice(0, n);
  }

  function labelFor(kind, ctx) {
    if (kind === "task") { return words(ctx, "task_label", "You (the task)"); }
    return words(ctx, "scripted_label", "Agent (scripted reply, no language model)");
  }

  // ---- what the timeline says about a beat that the state does not --------------------------------------------------

  // For each call: the result beat that answers it (its `show_ms` is the shown time), and for a submit the tool key of the code.
  function relations(timeline) {
    var beats = timeline && Array.isArray(timeline.beats) ? timeline.beats : [];
    var out = { result: {}, code: {}, shelfTool: {} };
    beats.forEach(function (beat, j) {
      var k;
      if (beat.kind === "call") {
        for (k = j + 1; k < beats.length; k++) {
          if (beats[k].kind === "result" && beats[k].tool === beat.tool && beats[k].step === beat.step) {
            out.result[beat.id] = beats[k];
            break;
          }
        }
        if (beat.tool === "forge_submit") {
          for (k = j + 1; k < beats.length && beats[k].kind !== "call"; k++) {
            if (beats[k].kind === "lifecycle" && beats[k].phase === "submitted" && typeof beats[k].tool === "string") {
              out.code[beat.id] = beats[k].tool;
              break;
            }
          }
        }
      } else if (beat.kind === "shelf") {
        if (typeof beat.tool === "string") {
          out.shelfTool[beat.id] = beat.tool;
        } else {
          for (k = j + 1; k < beats.length && beats[k].kind !== "shelf"; k++) {
            if (beats[k].kind === "run" && typeof beats[k].tool === "string") {
              out.shelfTool[beat.id] = beats[k].tool; // the tool the shelf gave is the one that then runs
              break;
            }
          }
        }
      }
    });
    return out;
  }

  // ---- entries -----------------------------------------------------------------------------------------------------

  function makeBubble(doc, item, ctx) {
    var li = el(doc, "li", "stg-chat-entry stg-chat-bubble stg-chat-" + item.kind);
    li.appendChild(el(doc, "span", "stg-chat-label", labelFor(item.kind, ctx)));
    var body = el(doc, "p", "stg-chat-text", "");
    li.appendChild(body);
    return { el: li, text: body, shown: -1 };
  }

  function timingText(beat, result, ctx) {
    var real = beat ? beat.duration_ms : null;
    if (!isNumber(real) || real < 0) { return "Duration: " + words(ctx, "not_measured", "not measured"); }
    var shown = result && isNumber(result.show_ms) ? result.show_ms : null;
    if (shown !== null && shown < real) {
      return fill(words(ctx, "took_shown", "took {real} s, shown in {shown} s"), seconds(real), (shown / 1000).toFixed(1));
    }
    return "took " + seconds(real) + " s";
  }

  function makeCall(doc, item, ctx, rel) {
    var beat = ctx.timeline && ctx.timeline.byId ? ctx.timeline.byId[item.id] : null;
    var tool = (beat && typeof beat.tool === "string" ? beat.tool : item.tool) || "";
    var li = el(doc, "li", "stg-chat-entry stg-chat-card");
    li.appendChild(el(doc, "span", "stg-chat-tool", tool));
    li.appendChild(el(doc, "p", "stg-chat-timing", timingText(beat, rel.result[item.id], ctx)));

    if (beat && beat.verified === true) {
      var ok = el(doc, "p", "stg-chat-verify stg-chat-verified");
      ok.appendChild(mark(doc, "✓"));
      ok.appendChild(el(doc, "span", "stg-chat-word", "Arguments match the recording"));
      li.appendChild(ok);
    } else if (beat && beat.verified === false) {
      var no = el(doc, "p", "stg-chat-verify stg-chat-unchecked");
      no.appendChild(mark(doc, "–"));
      var why = beat.reason === "session"
        ? words(ctx, "unverified_session", "The arguments of this call cannot be checked against the recording, because the session id was replaced.")
        : "The arguments of this call were not checked against the recording.";
      no.appendChild(el(doc, "span", "stg-chat-word", why));
      li.appendChild(no);
    }

    // Only a checked call shows what it was given, and a submit never does: its package is shown by the code viewer.
    if (beat && beat.verified === true && tool !== "forge_submit" && typeof beat.preview === "string" && beat.preview !== "") {
      li.appendChild(el(doc, "pre", "stg-chat-preview", beat.preview));
    }

    var key = rel.code[item.id];
    if (tool === "forge_submit" && key && typeof ctx.showCode === "function") {
      var button = el(doc, "button", "stg-chat-code", "Show code");
      button.type = "button";
      button.addEventListener("click", function () { ctx.showCode(key); });
      li.appendChild(button);
    }
    return { el: li, shown: 0 };
  }

  function makeResult(doc, item, ctx) {
    var beat = ctx.timeline && ctx.timeline.byId ? ctx.timeline.byId[item.id] : null;
    var failed = item.status === "failed";
    var li = el(doc, "li", "stg-chat-entry stg-chat-result " + (failed ? "stg-chat-failed is-failed" : "stg-chat-ok"));
    li.appendChild(mark(doc, failed ? "✗" : "✓"));
    li.appendChild(el(doc, "span", "stg-chat-word", failed ? "failed" : "ok"));
    var tool = (beat && typeof beat.tool === "string" ? beat.tool : item.tool) || "";
    if (tool) { li.appendChild(el(doc, "span", "stg-chat-tool", tool)); }
    var chars = beat ? beat.result_chars : null;
    li.appendChild(el(doc, "span", "stg-chat-size", isNumber(chars) ? chars + " characters returned" : "size " + words(ctx, "not_measured", "not measured")));
    return { el: li, shown: 0 };
  }

  function makeShelf(doc, item, ctx, rel) {
    var beat = ctx.timeline && ctx.timeline.byId ? ctx.timeline.byId[item.id] : null;
    var li = el(doc, "li", "stg-chat-entry stg-chat-system stg-chat-shelf");
    if (beat && beat.outcome === "found") {
      li.appendChild(el(doc, "span", "stg-chat-sys", "Shelf: found"));
      if (rel.shelfTool[item.id]) {
        li.appendChild(doc.createTextNode(" "));
        li.appendChild(el(doc, "span", "stg-chat-tool", rel.shelfTool[item.id]));
      }
    } else {
      li.appendChild(el(doc, "span", "stg-chat-sys", "Shelf: nothing on the shelf"));
    }
    return { el: li, shown: 0 };
  }

  function makeVerdict(doc, item, ctx) {
    var beat = ctx.timeline && ctx.timeline.byId ? ctx.timeline.byId[item.id] : null;
    var checker = beat ? beat.checker : null;
    var rejected = checker === "rejected";
    var li = el(doc, "li", "stg-chat-entry stg-chat-system stg-chat-verdict" + (rejected ? " stg-chat-failed is-failed" : ""));
    if (checker === "accepted" || rejected) {
      li.appendChild(mark(doc, rejected ? "✗" : "✓"));
      li.appendChild(el(doc, "span", "stg-chat-sys", "Checker: " + checker));
    } else {
      li.appendChild(el(doc, "span", "stg-chat-sys", "Checker: no verdict recorded"));
    }
    return { el: li, shown: 0 };
  }

  // ---- the part ------------------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    if (!container || !ctx) { return null; }
    var doc = container.ownerDocument || document;
    var timeline = ctx.timeline && Array.isArray(ctx.timeline.beats) ? ctx.timeline : null;
    var byId = timeline && ctx.timeline.byId ? ctx.timeline.byId : {};
    var rel = relations(timeline);

    var root = el(doc, "div", "stg-chat");
    var log = el(doc, "div", "stg-chat-log");
    log.setAttribute("role", "log");
    log.setAttribute("aria-live", "off"); // announcements belong to the narration panel (S71)
    var tabs = ui(ctx).tabs;
    log.setAttribute("aria-label", (tabs && tabs.chat) || "Chat");
    var list = el(doc, "ol", "stg-chat-list");
    log.appendChild(list);
    root.appendChild(log);
    container.appendChild(root);

    var records = {}; // beat id -> { el, ... }
    var started = false;

    function instant() {
      var speed = ctx.clock && typeof ctx.clock.getSpeed === "function" ? ctx.clock.getSpeed() : 1;
      return !!ctx.reducedMotion || (isNumber(speed) && speed >= 2);
    }

    // The entries to show, in beat order: the chat entries of the state, with the shelf and checker beats put in their place.
    function sequence(state) {
      var chat = Array.isArray(state.chat) ? state.chat : [];
      var byChat = {};
      chat.forEach(function (item) { byChat[item.id] = item; });
      var out = [];
      var used = {};
      if (timeline) {
        var last = isNumber(state.beat_index) ? Math.min(state.beat_index, timeline.beats.length - 1) : timeline.beats.length - 1;
        for (var j = 0; j <= last; j++) {
          var beat = timeline.beats[j];
          if (own(byChat, beat.id)) {
            out.push(byChat[beat.id]);
            used[beat.id] = true;
          } else if (beat.kind === "shelf" || beat.kind === "verdict") {
            out.push({ id: beat.id, kind: beat.kind, text: null, tool: null, status: "done", typed: 1 });
          }
        }
      }
      chat.forEach(function (item) { if (!used[item.id]) { out.push(item); } });
      return out;
    }

    function create(item) {
      if (item.kind === "task" || item.kind === "say") { return makeBubble(doc, item, ctx); }
      if (item.kind === "call") { return makeCall(doc, item, ctx, rel); }
      if (item.kind === "result") { return makeResult(doc, item, ctx); }
      if (item.kind === "shelf") { return makeShelf(doc, item, ctx, rel); }
      if (item.kind === "verdict") { return makeVerdict(doc, item, ctx); }
      return null;
    }

    // How much of a bubble is visible: all of it, except the entry that is being typed now.
    function visible(item, state, text) {
      if (item.status !== "typing" || instant()) { return text.length; }
      var beat = byId[item.id];
      var start = beat && isNumber(beat.start_ms) ? beat.start_ms : null;
      var typingMs = Math.min(TYPING_CAP_MS, (text.length / TYPING_CPS) * 1000);
      if (start === null || typingMs <= 0) { return text.length; }
      var elapsed = Math.max(0, (isNumber(state.t_ms) ? state.t_ms : 0) - start);
      return Math.min(text.length, Math.floor((text.length * elapsed) / typingMs));
    }

    function atBottom() {
      if (!isNumber(log.scrollHeight) || !isNumber(log.clientHeight) || !isNumber(log.scrollTop)) { return true; }
      return log.scrollHeight - log.scrollTop - log.clientHeight <= NEAR_BOTTOM_PX;
    }

    function render(state) {
      if (!root.parentNode || !state) { return; }
      var follow = atBottom(); // decided before anything changes, so we never steal a scroll the visitor made
      var items = sequence(state).filter(function (item) { return own(KINDS, item.kind); });
      var wanted = {};
      items.forEach(function (item) { wanted[item.id] = true; });
      var changed = false;

      Object.keys(records).forEach(function (id) {
        if (!wanted[id]) {
          records[id].el.remove();
          delete records[id];
          changed = true;
        }
      });

      var fresh = items.filter(function (item) { return !own(records, item.id); }).length;
      var slide = started && !ctx.reducedMotion && fresh > 0 && fresh <= NEW_ENTRIES_THAT_SLIDE;

      items.forEach(function (item, at) {
        var record = records[item.id];
        if (!record) {
          record = create(item);
          if (!record) { return; }
          record.el.setAttribute("data-id", String(item.id));
          record.el.setAttribute("data-kind", String(item.kind));
          if (slide) { record.el.classList.add("stg-line-in"); }
          records[item.id] = record;
          changed = true;
        }
        if (list.childNodes[at] !== record.el) { list.insertBefore(record.el, list.childNodes[at] || null); }

        if (item.kind === "task" || item.kind === "say") {
          var full = typeof item.text === "string" ? item.text : "";
          var n = visible(item, state, full);
          if (n !== record.shown) {
            record.text.textContent = head(full, n);
            record.shown = n;
            changed = true;
          }
          record.el.classList.toggle("is-typing", n < full.length);
        } else if (item.kind === "call") {
          record.el.classList.toggle("is-working", item.status === "calling");
        }
      });
      started = true;

      if (follow && changed && isNumber(log.scrollHeight)) { log.scrollTop = log.scrollHeight; }
    }

    function destroy() {
      root.remove();
      records = {};
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.chat = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
