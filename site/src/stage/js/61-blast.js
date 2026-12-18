// The Stage's Blast Radius picture (S61a): the sandbox boundary being drawn, its lock, three decoy secrets inside, a line from the tool
// to each decoy it touched, a burst on each, and a slow wave outside that stops at the wall because there is no network route. It
// shows what was measured and nothing more (H1, H6): only the decoy reads are drawn as reached, and nothing is drawn for files or
// compute, which the recording did not measure. Every position is a pure function of `state` (and, for the walls drawing, of how far
// the opening beat has got), so it follows play, pause and seeking. Text from the data goes in with `textContent` only (R1) and the
// SVG is made with the scene's namespace (R11). The cards (S61b) follow the picture: one block for each entry of the act's `blast`
// list, with the five dimensions, a count that counts up while the tool is being measured and a plain verdict. The two halves do
// not depend on each other: if the cards fail, the picture still draws. Proven by tests/test_stage_blast.py.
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
  // Everything below is the cards half. It reads `ctx.stage.blast[act]` (a list, one entry for each tool that reached G6 or, in the reuse
  // act, the run) and `state.blast`: the entry whose tool is `current` is live, one in `reached` is final, any other waits.

  var CARDS = ["network", "secrets", "files", "compute", "persistence"];
  var FACTS_PER = { network: 2, secrets: 4, files: 1, compute: 1, persistence: 3 };
  var GLYPH = { caught: "\u2717", clean: "\u2713", missing: "\u2013", pending: "" };

  // Wording the script's `ui` has no key for yet is built in. `not_measured` and `evidence_not_proof` are read from `ctx.script.ui`
  // whenever they are there.
  var CARD_WORDS = {
    cards: "Measured dimensions",
    network: "Network",
    secrets: "Secrets",
    files: "Files",
    compute: "Compute",
    persistence: "Persistence",
    noRoute: "no route (the sandbox had no network)",
    networkSeen: "network use observed",
    noneObserved: "none observed",
    observed: "observed",
    attemptsMissing: "attempts",
    attemptSeen: "attempt seen",
    attemptsSeen: "attempts seen",
    planted: "planted",
    batches: "seeded batches",
    touched: "touched",
    created: "sandboxes created",
    destroyed: "sandboxes destroyed",
    equal: "equal numbers: nothing was left running",
    differ: "created and destroyed numbers differ",
    caught: "caught",
    decoyRead: "decoy read",
    decoyReads: "decoy reads",
    clean: "clean in this run",
    measuring: "being measured",
    live: "live",
    final: "final",
    later: "not measured yet",
    fromRun: "Built from the run: this act has no decoy check (G6).",
    evidence: "This is evidence, not proof."
  };

  function plain(x) {
    return x && typeof x === "object" && !Array.isArray(x) ? x : {};
  }

  function figureOf(x) {
    return isNumber(x) && x >= 0 ? Math.floor(x) : null;
  }

  function statusOf(x) {
    return typeof x === "string" && x !== "" ? x : "not_measured";
  }

  function spoken(status, table) {
    return own(table, status) ? table[status] : status.replace(/_/g, " ");
  }

  function entriesOf(ctx) {
    var id = actIdOf(ctx);
    var list = ctx.stage && ctx.stage.blast && id !== null && own(ctx.stage.blast, id) ? ctx.stage.blast[id] : null;
    return Array.isArray(list) ? list.filter(function (entry) { return entry && typeof entry === "object" && !Array.isArray(entry); }) : [];
  }

  // live: the tool is in G6 (or, with no G6 in the act, in its run) now; final: that has ended; later: it has not begun.
  function phaseOf(entry, blast) {
    if (typeof entry.tool !== "string") { return "later"; }
    if (blast.current === entry.tool) { return "live"; }
    var reached = Array.isArray(blast.reached) ? blast.reached : [];
    return reached.indexOf(entry.tool) >= 0 ? "final" : "later";
  }

  // How far the beat that is playing has got, 0 to 1: the live counts run from 0 to their final value over it.
  function progressOf(state, ctx) {
    var beats = ctx.timeline && Array.isArray(ctx.timeline.beats) ? ctx.timeline.beats : null;
    var beat = beats ? beats[state.beat_index] : null;
    if (!beat || !isNumber(state.t_ms) || !isNumber(beat.start_ms) || !isNumber(beat.show_ms) || beat.show_ms <= 0) { return 1; }
    return clamp01((state.t_ms - beat.start_ms) / beat.show_ms);
  }

  function fact(text, missing) {
    return { text: text, missing: !!missing };
  }

  function pad(facts, count) {
    var out = facts.slice(0, count);
    while (out.length < count) { out.push(fact("", false)); }
    return out;
  }

  // What one entry shows, as plain data: the five cards (their lines, and whether the whole card is not measured), the verdict and
  // whether the evidence sentence goes with it. Nothing here touches the page.
  function viewOf(entry, phase, progress, reads, reduced, tx) {
    var net = plain(entry.network);
    var sec = plain(entry.secrets);
    var per = plain(entry.persistence);
    var ended = phase === "final";
    var whole = ended || reduced;

    // a count: the whole of it once final (or under reduced motion), else a linear climb from 0 over the beat
    function shownOf(total) {
      if (total === null) { return null; }
      return whole ? total : Math.min(total, Math.floor(clamp01(progress) * total));
    }

    function numbered(label, total) {
      var value = shownOf(total);
      return value === null ? fact(label + ": " + tx.missing, true) : fact(label + ": " + value, false);
    }

    function block(missing, facts, count) {
      return { missing: missing, facts: pad(facts, count) };
    }

    function notMeasured(count) {
      return block(true, [fact(tx.missing, true)], count);
    }

    var cards = {};

    // network: a status word, then how many attempts were seen (null is not zero)
    var netStatus = statusOf(net.status);
    if (netStatus === "not_measured") {
      cards.network = notMeasured(FACTS_PER.network);
    } else {
      var attempts = figureOf(net.attempts);
      var attemptsFact = attempts === null
        ? fact(CARD_WORDS.attemptsMissing + ": " + tx.missing, true)
        : fact(shownOf(attempts) + " " + (shownOf(attempts) === 1 ? CARD_WORDS.attemptSeen : CARD_WORDS.attemptsSeen), false);
      cards.network = block(false, [
        fact(spoken(netStatus, { no_route: CARD_WORDS.noRoute, observed: CARD_WORDS.networkSeen, none_observed: CARD_WORDS.noneObserved }), false),
        attemptsFact
      ], FACTS_PER.network);
    }

    // secrets: the decoys planted, the batches seeded, the decoys touched (the picture's own count while live) and a status word
    var secStatus = statusOf(sec.status);
    var touchedTotal = figureOf(sec.decoys_touched);
    var touchedShown = touchedTotal === null ? null
      : whole ? touchedTotal
      : Math.min(touchedTotal, Math.max(0, Math.floor(isNumber(reads) ? reads : 0)));
    if (secStatus === "not_measured") {
      cards.secrets = notMeasured(FACTS_PER.secrets);
    } else {
      var touchedFact = touchedShown === null ? fact(CARD_WORDS.touched + ": " + tx.missing, true) : fact(CARD_WORDS.touched + ": " + touchedShown, false);
      var secWord = ended
        ? spoken(secStatus, { observed: CARD_WORDS.observed, none_observed: CARD_WORDS.noneObserved })
        : (touchedShown !== null && touchedShown > 0 ? CARD_WORDS.observed : "");
      cards.secrets = block(false, [
        numbered(CARD_WORDS.planted, figureOf(sec.decoys_planted)),
        numbered(CARD_WORDS.batches, figureOf(sec.seeded_batches)),
        touchedFact,
        fact(secWord, false)
      ], FACTS_PER.secrets);
    }

    // files and compute: the recording does not hold them, so they are hatched and say so (H3)
    ["files", "compute"].forEach(function (name) {
      var status = statusOf(plain(entry[name]).status);
      cards[name] = status === "not_measured" ? notMeasured(FACTS_PER[name]) : block(false, [fact(spoken(status, {}), false)], FACTS_PER[name]);
    });

    // persistence: sandboxes made and taken down; the "nothing was left running" line only when the two are equal, and only once final
    var perStatus = statusOf(per.status);
    if (perStatus === "not_measured") {
      cards.persistence = notMeasured(FACTS_PER.persistence);
    } else {
      var made = figureOf(per.sandboxes_created);
      var gone = figureOf(per.sandboxes_destroyed);
      var facts = [numbered(CARD_WORDS.created, made), numbered(CARD_WORDS.destroyed, gone)];
      if (ended && made !== null && gone !== null) { facts.push(fact(made === gone ? CARD_WORDS.equal : CARD_WORDS.differ, false)); }
      cards.persistence = block(false, facts, FACTS_PER.persistence);
    }

    // the verdict: `caught` follows the touches being drawn, `clean` and `not measured` are said only once the measuring has ended
    var verdict = { kind: "pending", text: CARD_WORDS.measuring, evidence: false };
    var called = entry.verdict;
    var caughtText = function (n) {
      return n === null ? CARD_WORDS.caught : CARD_WORDS.caught + ": " + n + " " + (n === 1 ? CARD_WORDS.decoyRead : CARD_WORDS.decoyReads);
    };
    if (ended) {
      if (called === "caught") {
        verdict = { kind: "caught", text: caughtText(touchedTotal), evidence: false };
      } else if (called === "clean") {
        verdict = { kind: "clean", text: CARD_WORDS.clean, evidence: true };
      } else {
        verdict = { kind: "missing", text: tx.missing, evidence: false };
      }
    } else if (called === "caught" && touchedShown !== null && touchedShown > 0) {
      verdict = { kind: "caught", text: caughtText(touchedShown), evidence: false };
    }
    return { cards: cards, verdict: verdict };
  }

  function mountCards(host, ctx) {
    var doc = host.ownerDocument || document;
    var entries = entriesOf(ctx);
    var missing = word(ctx, "not_measured", WORDS.notMeasured);
    var evidence = word(ctx, "evidence_not_proof", CARD_WORDS.evidence);
    var tx = { missing: missing };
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

    function make(tag, cls, parent, text) {
      var el = doc.createElement(tag);
      el.className = cls;
      if (typeof text === "string") { el.textContent = text; }
      if (parent) { parent.appendChild(el); }
      return el;
    }

    var wrap = make("div", "stg-blast-cards");
    wrap.setAttribute("role", "group");
    wrap.setAttribute("aria-label", CARD_WORDS.cards);

    var rows = entries.map(function (entry) {
      var name = typeof entry.tool === "string" && entry.tool !== "" ? entry.tool : word(ctx, "this_tool", WORDS.tool);
      var item = make("div", "stg-blast-entry", wrap);
      item.setAttribute("role", "group");
      item.setAttribute("aria-label", name);
      var head = make("div", "stg-blast-entry-head", item);
      make("p", "stg-blast-tool-name", head, name);
      var when = make("p", "stg-blast-when", head);
      var source = make("p", "stg-blast-source", item, CARD_WORDS.fromRun);
      if (entry.source !== "run") { source.setAttribute("hidden", ""); }
      var verdict = make("div", "stg-blast-verdict", item);
      var glyph = make("span", "stg-blast-glyph", verdict);
      glyph.setAttribute("aria-hidden", "true");
      var verdictText = make("span", "stg-blast-verdict-text", verdict);
      var proof = make("p", "stg-blast-evidence", item, evidence);
      var list = make("ul", "stg-blast-card-list", item);
      var cards = {};
      CARDS.forEach(function (key) {
        var li = make("li", "stg-blast-card stg-blast-card-" + key, list);
        make("p", "stg-blast-card-name", li, CARD_WORDS[key]);
        var lines = [];
        for (var n = 0; n < FACTS_PER[key]; n += 1) { lines.push(make("p", "stg-blast-fact", li)); }
        cards[key] = { li: li, lines: lines };
      });
      return { entry: entry, item: item, when: when, source: source, verdict: verdict, glyph: glyph, verdictText: verdictText, proof: proof, list: list, cards: cards };
    });
    show("wrap", wrap, rows.length > 0);
    host.appendChild(wrap);

    function render(state) {
      if (!wrap.parentNode || !state) { return; }
      var blast = plain(state.blast);
      var progress = progressOf(state, ctx);
      var reads = state.room && isNumber(state.room.reads_shown) ? state.room.reads_shown : 0;
      rows.forEach(function (row, i) {
        var key = "row" + i;
        var phase = phaseOf(row.entry, blast);
        var later = phase === "later";
        // an entry that has not begun shows nothing of its figures, so it is given fixed ones and its hidden text never changes
        var view = viewOf(row.entry, phase, later ? 0 : progress, later ? 0 : reads, ctx.reducedMotion === true, tx);

        put(key, row.item, "class", "stg-blast-entry is-" + phase + (later ? " is-dim" : ""));
        say(key + "when", row.when, CARD_WORDS[phase]);
        show(key + "source", row.source, row.entry.source === "run");
        show(key + "verdict", row.verdict, !later);
        put(key + "verdict", row.verdict, "class", "stg-blast-verdict is-" + view.verdict.kind + (view.verdict.kind === "missing" ? " is-skipped" : ""));
        say(key + "glyph", row.glyph, GLYPH[view.verdict.kind]);
        show(key + "glyph", row.glyph, GLYPH[view.verdict.kind] !== "");
        say(key + "verdict", row.verdictText, view.verdict.text);
        show(key + "proof", row.proof, !later && view.verdict.evidence);
        show(key + "list", row.list, !later);

        CARDS.forEach(function (name) {
          var card = view.cards[name];
          var slot = row.cards[name];
          var ckey = key + name;
          put(ckey, slot.li, "class", "stg-blast-card stg-blast-card-" + name + (card.missing ? " is-skipped" : ""));
          slot.lines.forEach(function (el, n) {
            var line = card.facts[n];
            say(ckey + n, el, line.text);
            show(ckey + n, el, line.text !== "");
            put(ckey + n, el, "class", "stg-blast-fact" + (line.missing ? " is-skipped" : ""));
          });
        });
      });
    }

    render({ blast: {}, room: {}, t_ms: -1, beat_index: -1 });
    return { render: render, destroy: function () { wrap.remove(); } };
  }

  // ---- mounting -----------------------------------------------------------------------------------------------

  // One half failing (bad data, a throwing string) must not stop the other: each is made, drawn and removed on its own.
  function attempt(work) {
    try { return work(); } catch (error) { return null; }
  }

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.stage) { return null; }
    var doc = container.ownerDocument || document;
    var root = doc.createElement("div");
    root.className = "stg-blast";
    var host = doc.createElement("div");
    host.className = "stg-blast-picture";
    root.appendChild(host);
    var cardsHost = doc.createElement("div");
    cardsHost.className = "stg-blast-cards-host";
    root.appendChild(cardsHost);
    container.appendChild(root);

    var halves = [
      attempt(function () { return mountPicture(host, ctx); }),
      attempt(function () { return mountCards(cardsHost, ctx); })
    ].filter(function (half) { return half !== null; });

    return {
      render: function (state, prev) {
        if (!root.parentNode || !state) { return; }
        halves.forEach(function (half) { attempt(function () { return half.render(state, prev); }); });
      },
      destroy: function () {
        halves.forEach(function (half) { attempt(function () { return half.destroy(); }); });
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
