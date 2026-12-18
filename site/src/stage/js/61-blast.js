// The Stage's Blast Radius picture (S61a): the sandbox boundary being drawn, its lock, three decoy secrets inside, a line from the tool
// to each decoy it touched, a burst on each, and a slow wave outside that stops at the wall because there is no network route. It
// shows what was measured and nothing more (H1, H6): only the decoy reads are drawn as reached, and nothing is drawn for files or
// compute, which the recording did not measure. Every position is a pure function of `state` (and, for the walls drawing, of how far
// the opening beat has got), so it follows play, pause and seeking. Text from the data goes in with `textContent` only (R1) and the
// SVG is made with the scene's namespace (R11). S61b adds the cards to this file after the picture. Proven by
// tests/test_stage_blast.py.
(function () {
  "use strict";

  var SLOTS = 3;
  var PATH_LENGTH = 100; // the walls are one path of this length, so a dash pattern can be cut at any fraction of it
  var DASH = 2.5;
  var GAP = 1.5;

  // The 320 by 200 picture. Left to right: the network (a wave), the wall, the tool, the decoys.
  var WALL = { left: 80, top: 16, right: 304, bottom: 184, radius: 14 };
  var TOOL = { x: 120, y: 85, w: 64, h: 30 };
  var NETWORK = { x: 16, y: 100, radii: [12, 22, 32] };
  var LOCK = { x: 192, y: 16 };
  var DECOYS = [{ x: 252, y: 54 }, { x: 268, y: 100 }, { x: 252, y: 146 }];
  var HALO = 15;
  var REACH_FROM = { x: TOOL.x + TOOL.w, y: TOOL.y + TOOL.h / 2 };
  var RAY_ANGLES = [-40, 0, 40];

  // Wording the script's `ui` has no key for yet is built in, as in 63-reuse.js. `blast_title`, `this_tool` and `not_measured` are
  // read from `ctx.script.ui` whenever they are there.
  var WORDS = {
    title: "Blast Radius",
    tool: "this tool",
    notMeasured: "not measured"
  };

  // ---- small helpers ------------------------------------------------------------------------------------------

  function own(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function isNumber(x) {
    return typeof x === "number" && isFinite(x);
  }

  function clamp01(x) {
    return x < 0 ? 0 : x > 1 ? 1 : x;
  }

  function round1(x) {
    return Math.round(x * 10) / 10;
  }

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function word(ctx, key, fallback) {
    var value = ui(ctx)[key];
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  function actIdOf(ctx) {
    return ctx.actId || (ctx.timeline && ctx.timeline.act_id) || null;
  }

  // The blast entry of the tool the room is about: the one in G6 now, else the last one whose G6 (or run) has ended.
  function entryFor(ctx, state) {
    var list = ctx.stage && ctx.stage.blast && own(ctx.stage.blast, actIdOf(ctx)) ? ctx.stage.blast[actIdOf(ctx)] : null;
    var blast = state.blast || {};
    var reached = Array.isArray(blast.reached) ? blast.reached : [];
    var tool = blast.current || (reached.length ? reached[reached.length - 1] : null);
    if (!Array.isArray(list) || !tool) { return null; }
    for (var i = 0; i < list.length; i += 1) {
      if (list[i] && list[i].tool === tool) { return list[i]; }
    }
    return null;
  }

  // How much of the walls are drawn. A pure function of the beat that opens the room: 1 for any other beat, and always 1 when the
  // visitor asks for reduced motion (the final picture, no drawing).
  function wallProgress(state, ctx) {
    if (ctx.reducedMotion) { return 1; }
    var beats = ctx.timeline && Array.isArray(ctx.timeline.beats) ? ctx.timeline.beats : null;
    var beat = beats ? beats[state.beat_index] : null;
    if (!beat || !isNumber(state.t_ms) || state.t_ms >= beat.end_ms) { return 1; }
    var opens = ((beat.kind === "gate" || beat.kind === "run") && beat.room && beat.room.opened) || (beat.kind === "sandbox" && beat.phase === "created");
    return opens ? clamp01((state.t_ms - beat.start_ms) / beat.show_ms) : 1;
  }

  // A dash pattern that shows the first `p` of a dashed line of PATH_LENGTH and hides the rest.
  function dashes(p) {
    var shown = clamp01(p) * PATH_LENGTH;
    var list = [];
    var at = 0;
    while (at + DASH + GAP <= shown + 0.0001) {
      list.push(DASH, GAP);
      at += DASH + GAP;
    }
    if (shown - at > 0.0001) { list.push(round1(Math.min(DASH, shown - at)), PATH_LENGTH); }
    return list.length ? list.join(" ") : "0 " + PATH_LENGTH;
  }

  // What the picture says in words, from the data: the room's network, how many decoys were planted, how many were touched.
  function words(state, ctx) {
    var room = state.room || {};
    var exists = !!(room.open || room.destroyed);
    var entry = entryFor(ctx, state);
    var missing = word(ctx, "not_measured", WORDS.notMeasured);
    var out = { network: "", planted: "", touched: "" };
    if (!exists) { return out; }
    out.network = "network: " + (typeof room.network === "string" ? room.network : missing);
    if (entry) {
      var secrets = entry.secrets && typeof entry.secrets === "object" ? entry.secrets : {};
      out.planted = isNumber(secrets.decoys_planted) ? "decoys: " + secrets.decoys_planted + " planted" : "planted: " + missing;
      out.touched = secrets.status === "not_measured" ? "touched: " + missing : (isNumber(room.reads_shown) ? room.reads_shown : 0) + " touched";
    }
    return out;
  }

  // ---- the picture --------------------------------------------------------------------------------------------

  function mountPicture(host, ctx) {
    var doc = host.ownerDocument || document;
    var svgNs = ctx.sceneSvg && typeof ctx.sceneSvg.namespaceURI === "string" ? ctx.sceneSvg.namespaceURI : null;
    var last = {}; // what each element was last given, so an unchanged element is not touched

    function put(key, el, name, value) {
      var id = key + "|" + name;
      if (own(last, id) && last[id] === value) { return; }
      last[id] = value;
      el.setAttribute(name, value);
    }

    function show(key, el, visible) {
      var id = key + "|hidden";
      if (own(last, id) && last[id] === visible) { return; }
      last[id] = visible;
      if (visible) { el.removeAttribute("hidden"); } else { el.setAttribute("hidden", ""); }
    }

    function say(key, el, text) {
      var id = key + "|text";
      if (own(last, id) && last[id] === text) { return; }
      last[id] = text;
      el.textContent = text;
    }

    // ---- text only: no scene, so no drawing ----
    if (!svgNs) {
      var box = doc.createElement("div");
      box.className = "stg-blast-text";
      var lines = {};
      ["network", "planted", "touched"].forEach(function (name) {
        var line = doc.createElement("p");
        line.className = "stg-blast-line";
        line.setAttribute("id", "stg-blast-" + name);
        line.setAttribute("hidden", "");
        box.appendChild(line);
        lines[name] = line;
      });
      host.appendChild(box);
      return {
        render: function (state) {
          if (!box.parentNode || !state) { return; }
          var said = words(state, ctx);
          Object.keys(lines).forEach(function (name) {
            say(name, lines[name], said[name]);
            show(name, lines[name], said[name] !== "");
          });
        },
        destroy: function () { box.remove(); }
      };
    }

    function make(tag, attrs, parent) {
      var el = doc.createElementNS(svgNs, tag);
      Object.keys(attrs || {}).forEach(function (name) { el.setAttribute(name, String(attrs[name])); });
      if (parent) { parent.appendChild(el); }
      return el;
    }

    var svg = make("svg", { id: "stg-blast-svg", class: "stg-blast-svg", viewBox: "0 0 320 200", role: "img", "aria-labelledby": "stg-blast-title stg-blast-desc", focusable: "false" });
    var title = make("title", { id: "stg-blast-title" }, svg);
    title.textContent = word(ctx, "blast_title", WORDS.title);
    var desc = make("desc", { id: "stg-blast-desc" }, svg);

    // the network: a source on the left and three arcs that never get as far as the wall
    var wave = make("g", { id: "stg-blast-wave", class: "stg-blast-wave" }, svg);
    make("circle", { class: "stg-blast-source", cx: NETWORK.x, cy: NETWORK.y, r: 3 }, wave);
    var arcs = NETWORK.radii.map(function (r) {
      return make("path", { class: "stg-blast-arc", d: "M" + NETWORK.x + " " + (NETWORK.y - r) + " a" + r + " " + r + " 0 0 1 0 " + 2 * r }, wave);
    });
    var block = make("path", { id: "stg-blast-block", class: "stg-blast-block", d: "M" + WALL.left + " " + (NETWORK.y - 18) + " V" + (NETWORK.y + 18) }, svg);
    var network = make("text", { id: "stg-blast-network", class: "stg-blast-word", x: 4, y: 140 }, svg);

    // the walls: one rounded path, drawn clockwise from the top left
    var l = WALL.left, t = WALL.top, r = WALL.right, b = WALL.bottom, c = WALL.radius;
    var walls = make("path", {
      id: "stg-blast-walls", class: "stg-blast-walls", pathLength: PATH_LENGTH,
      d: "M" + (l + c) + " " + t + " H" + (r - c) + " A" + c + " " + c + " 0 0 1 " + r + " " + (t + c) + " V" + (b - c) +
        " A" + c + " " + c + " 0 0 1 " + (r - c) + " " + b + " H" + (l + c) + " A" + c + " " + c + " 0 0 1 " + l + " " + (b - c) +
        " V" + (t + c) + " A" + c + " " + c + " 0 0 1 " + (l + c) + " " + t + " Z"
    }, svg);

    var lock = make("g", { id: "stg-blast-lock", class: "stg-blast-lock", transform: "translate(" + LOCK.x + " " + LOCK.y + ")" }, svg);
    make("path", { class: "stg-blast-shackle", d: "M-5 -4 v-5 a5 5 0 0 1 10 0 v5" }, lock);
    make("rect", { class: "stg-blast-lock-body", x: -9, y: -4, width: 18, height: 14, rx: 2 }, lock);

    var tool = make("g", { id: "stg-blast-tool", class: "stg-blast-tool" }, svg);
    make("rect", { class: "stg-outline", x: TOOL.x, y: TOOL.y, width: TOOL.w, height: TOOL.h, rx: 4 }, tool);
    var toolName = make("text", { class: "stg-blast-word stg-blast-toolname", x: TOOL.x + TOOL.w / 2, y: TOOL.y + TOOL.h / 2 + 3, "text-anchor": "middle" }, tool);
    toolName.textContent = word(ctx, "this_tool", WORDS.tool);

    var planted = make("text", { id: "stg-blast-planted", class: "stg-blast-word", x: WALL.left + 14, y: 40 }, svg);
    var touched = make("text", { id: "stg-blast-touched", class: "stg-blast-word", x: WALL.left + 14, y: 54 }, svg);

    var reaches = [];
    var bursts = [];
    var decoys = DECOYS.map(function (spot, i) {
      var n = i + 1;
      var group = make("g", { id: "stg-blast-decoy-" + n, class: "stg-blast-decoy", transform: "translate(" + spot.x + " " + spot.y + ")" }, svg);
      make("circle", { class: "stg-outline", cx: 0, cy: 0, r: HALO }, group);
      make("path", { class: "stg-blast-key", d: "M-10 0 a4 4 0 1 0 8 0 a4 4 0 1 0 -8 0 M-2 0 H9 M5 0 v4 M9 0 v3" }, group);
      // the reach line stops at the decoy's halo
      var dx = REACH_FROM.x - spot.x;
      var dy = REACH_FROM.y - spot.y;
      var len = Math.sqrt(dx * dx + dy * dy);
      var end = { x: round1(spot.x + (dx / len) * HALO), y: round1(spot.y + (dy / len) * HALO) };
      reaches.push(make("path", { id: "stg-blast-reach-" + n, class: "stg-blast-reach", d: "M" + REACH_FROM.x + " " + REACH_FROM.y + " L" + end.x + " " + end.y }, svg));
      var burst = make("g", { id: "stg-blast-burst-" + n, class: "stg-blast-burst", transform: "translate(" + spot.x + " " + spot.y + ")" }, svg);
      RAY_ANGLES.forEach(function (angle) {
        var rad = (angle * Math.PI) / 180;
        make("path", { class: "stg-blast-ray", d: "M" + round1((HALO + 3) * Math.cos(rad)) + " " + round1((HALO + 3) * Math.sin(rad)) + " L" + round1((HALO + 11) * Math.cos(rad)) + " " + round1((HALO + 11) * Math.sin(rad)) }, burst);
      });
      bursts.push(burst);
      return group;
    });
    host.appendChild(svg);

    function render(state) {
      if (!svg.parentNode || !state || !state.room) { return; }
      var room = state.room;
      var exists = !!(room.open || room.destroyed);
      var motion = !ctx.reducedMotion;
      var reads = Math.max(0, Math.min(SLOTS, isNumber(room.reads_shown) ? Math.floor(room.reads_shown) : 0));
      var said = words(state, ctx);

      // the walls draw while the room opens, are drawn when it is open and fade when it is taken down
      put("walls", walls, "stroke-dasharray", dashes(room.open ? wallProgress(state, ctx) : 1));
      put("walls", walls, "class", "stg-blast-walls " + (room.open ? "is-open" : "is-dim"));
      put("tool", tool, "class", "stg-blast-tool" + (exists ? "" : " is-dim"));
      show("lock", lock, exists);
      show("block", block, exists);

      // the network wave runs while the room is up and has no route; it never reaches the wall
      var noRoute = room.network === "none";
      show("wave", wave, exists && noRoute);
      arcs.forEach(function (arc, i) {
        put("arc" + i, arc, "class", "stg-blast-arc" + (motion && room.open && noRoute ? " stg-wave" : ""));
      });

      decoys.forEach(function (group, i) {
        var touchedNow = i < reads;
        put("decoy" + i, group, "class", "stg-blast-decoy" + (touchedNow ? " is-alarm" : exists ? "" : " is-dim"));
        show("reach" + i, reaches[i], touchedNow);
        show("burst" + i, bursts[i], touchedNow);
        put("burst" + i, bursts[i], "class", "stg-blast-burst" + (motion ? " stg-burst" : ""));
      });

      say("network", network, said.network);
      say("planted", planted, said.planted);
      say("touched", touched, said.touched);
      show("network", network, said.network !== "");
      show("planted", planted, said.planted !== "");
      show("touched", touched, said.touched !== "");
      var spoken = [said.network, said.planted, said.touched].filter(function (s) { return s !== ""; }).join(". ");
      say("desc", desc, spoken === "" ? "" : spoken + ".");
    }

    render({ room: { open: false, destroyed: false, network: "none", reads_shown: 0 }, blast: {} });
    return { render: render, destroy: function () { svg.remove(); } };
  }

  // cards (S61b)
  // S61b adds its half here, as a function like `mountPicture`, and lists it in `halves` below.

  // ---- mounting -----------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.stage) { return null; }
    var doc = container.ownerDocument || document;
    var root = doc.createElement("div");
    root.className = "stg-blast";
    var host = doc.createElement("div");
    host.className = "stg-blast-picture";
    root.appendChild(host);
    container.appendChild(root);

    var halves = [mountPicture(host, ctx)];

    return {
      render: function (state, prev) {
        if (!root.parentNode || !state) { return; }
        halves.forEach(function (half) { half.render(state, prev); });
      },
      destroy: function () {
        halves.forEach(function (half) { half.destroy(); });
        halves = [];
        root.remove();
      }
    };
  }

  var api = { mount: mount };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.blast = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
