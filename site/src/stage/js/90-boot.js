// The stage's boot: the one place that reads the data attributes, loads the three data files, builds the timeline, the clock and the
// shared context, mounts every part whose module and container exist, draws the state after every tick and falls back to the written
// tour when anything fails (H9). `start(root)` is called by the loader; `build(config, data, root)` is the part tests call.
// Proven by tests/test_stage_boot.py.
(function () {
  "use strict";

  var MODE_KEY = "toolforge-tour-mode";
  var REDUCED_QUERY = "(prefers-reduced-motion: reduce)";
  var HASH_ACT = /^#stage-([1-4])$/;
  var PANES = ["ledger", "blast", "code", "operator", "tamper", "session", "reuse"];
  var MAX_PASSES = 4; // a part that keeps asking for another draw cannot keep boot busy for ever
  var FALLBACK_TEXT = "The animated stage did not load, so it is not shown. The written guided tour tells the same story.";
  var FALLBACK_LINK = "Go to the guided tour";
  var PAUSED_BY = { hidden: "Paused (tab hidden)", offscreen: "Paused (scrolled out of view)" };
  var ENDED = "Ended"; // the status line shows it, and the live region says it once when the act ends (S82)

  // The order of the table in contracts 4b: [container id, module name]. The scene comes first and is awaited, so that
  // `ctx.sceneSvg` is set before `packets` and `attack` mount.
  var PLAN = [
    ["stg-scene", "scene"],
    ["stg-scene", "packets"],
    ["stg-scene", "attack"],
    ["stg-gates", "gates"],
    ["stg-pane-chat", "chat"],
    ["stg-pane-code", "code"],
    ["stg-pane-ledger", "ledger"],
    ["stg-pane-tamper", "tamper"],
    ["stg-pane-operator", "operator"],
    ["stg-pane-blast", "blast"],
    ["stg-pane-session", "session"],
    ["stg-pane-reuse", "reuse"],
    ["stg-controls", "controls"],
    ["stg-pane-notes", "narration"]
  ];

  // ---- small helpers ---------------------------------------------------------------------------------------

  function isObject(x) {
    return x !== null && typeof x === "object" && !Array.isArray(x);
  }

  function has(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function quietly(fn) {
    try {
      fn();
    } catch (error) {
      /* a part that fails to clean up must not stop the others */
    }
  }

  function listOf(set) {
    var out = [];
    set.forEach(function (value) {
      out.push(value);
    });
    return out;
  }

  // ---- storage and media: both can be blocked, and the page must work without them (R4, R6) ---------------

  function readMode() {
    try {
      return window.localStorage.getItem(MODE_KEY) === "technical" ? "technical" : "simple";
    } catch (error) {
      return "simple";
    }
  }

  function saveMode(value) {
    try {
      window.localStorage.setItem(MODE_KEY, value);
    } catch (error) {
      /* not saved; the choice still applies to this visit */
    }
  }

  function prefersReducedMotion() {
    try {
      return !!(window.matchMedia && window.matchMedia(REDUCED_QUERY).matches);
    } catch (error) {
      return false;
    }
  }

  // ---- loading (R3: the addresses come from the page, never from this file) ------------------------------

  function readConfig(root) {
    function read(name) {
      var value = root && typeof root.getAttribute === "function" ? root.getAttribute(name) : null;
      return typeof value === "string" && value !== "" ? value : null;
    }
    return {
      stage: read("data-stage"),
      script: read("data-script"),
      scene: read("data-scene"),
      glossary: read("data-glossary")
    };
  }

  function getJson(address) {
    return Promise.resolve()
      .then(function () {
        if (typeof address !== "string") {
          throw new Error("no address");
        }
        return window.fetch(address, { credentials: "omit" });
      })
      .then(function (response) {
        if (!response || !response.ok) {
          throw new Error("request failed");
        }
        return response.json();
      });
  }

  function attempt(address) {
    return getJson(address).then(
      function (value) {
        return value;
      },
      function () {
        return null;
      }
    );
  }

  // A file that did not load comes back as null; `build` turns that into the fallback. The script is tried separately so that its
  // own fallback sentence can still be used when only another file failed.
  function load(config) {
    return Promise.all([attempt(config.stage), attempt(config.script), attempt(config.glossary)]).then(function (found) {
      return { stage: found[0], script: found[1], glossary: found[2] };
    });
  }

  // ---- what the data must hold before anything is built (never trust more than this) -------------------

  function isValid(input) {
    var stage = input.stage;
    var script = input.script;
    if (!isObject(stage) || stage.schema !== 1 || !Array.isArray(stage.acts) || stage.acts.length === 0) {
      return false;
    }
    for (var i = 0; i < stage.acts.length; i += 1) {
      var act = stage.acts[i];
      if (!isObject(act) || typeof act.id !== "string" || !Array.isArray(act.beats) || act.beats.length === 0) {
        return false;
      }
    }
    if (!isObject(script) || !isObject(script.keys) || !isObject(script.ui)) {
      return false;
    }
    if (typeof script.ui.replay_label !== "string" || script.ui.replay_label === "") {
      return false; // H4: the stage is never shown without its label
    }
    return isObject(input.glossary);
  }

  function hasAct(stage, id) {
    if (typeof id !== "string") {
      return false;
    }
    for (var i = 0; i < stage.acts.length; i += 1) {
      if (stage.acts[i].id === id) {
        return true;
      }
    }
    return false;
  }

  // The first act, or the one named by `#stage-1` to `#stage-4` in the address; anything else in the hash is ignored.
  function firstAct(stage) {
    var hash = "";
    try {
      hash = window.location.hash;
    } catch (error) {
      hash = "";
    }
    var found = HASH_ACT.exec(typeof hash === "string" ? hash : "");
    if (found) {
      for (var i = 0; i < stage.acts.length; i += 1) {
        if (stage.acts[i].number === Number(found[1])) {
          return stage.acts[i].id;
        }
      }
    }
    return stage.acts[0].id;
  }

  // ---- the fallback (H9) and teardown ------------------------------------------------------------------

  function showFallback(find, script) {
    var frame = find("stg-frame");
    var start = find("stg-start");
    var box = find("stg-fallback");
    if (frame) {
      frame.hidden = true;
    }
    if (start) {
      start.hidden = true;
    }
    if (!box) {
      return;
    }
    var text = isObject(script) && isObject(script.ui) && typeof script.ui.fallback === "string" ? script.ui.fallback : FALLBACK_TEXT;
    var paragraph = document.createElement("p");
    paragraph.appendChild(document.createTextNode(text + " "));
    var link = document.createElement("a");
    link.setAttribute("href", "#tour");
    link.textContent = FALLBACK_LINK;
    paragraph.appendChild(link);
    while (box.firstChild) {
      box.removeChild(box.firstChild);
    }
    box.appendChild(paragraph);
    box.hidden = false;
  }

  function teardown(s) {
    s.closed = true;
    quietly(function () {
      s.clock.destroy();
    });
    var parts = s.parts;
    s.parts = [];
    parts.reverse().forEach(function (part) {
      quietly(function () {
        if (typeof part.handle.destroy === "function") {
          part.handle.destroy();
        }
      });
    });
  }

  // ---- the status line ---------------------------------------------------------------------------------

  function wording(s) {
    var state = s.previous;
    if (state && state.phase === "ended") {
      return ENDED;
    }
    if (state && state.operator && state.operator.waiting) {
      return "Waiting for the operator";
    }
    if (s.pausedBy !== null) {
      return has(PAUSED_BY, s.pausedBy) ? PAUSED_BY[s.pausedBy] : "Paused";
    }
    return s.clock.isPlaying() ? "Playing" : "Paused";
  }

  function writeStatus(s) {
    if (!s.statusLine) {
      return;
    }
    var text = wording(s);
    if (text !== s.statusText) {
      s.statusText = text;
      s.statusLine.textContent = text;
    }
  }

  // ---- the picture's description (S82) -----------------------------------------------------------------
  // The scene is one image for assistive technology. Its description is the text of the current beat and its title says which beat it is.
  // A node is written only when its text changed, so a tick that changes nothing touches nothing.

  function describe(s, state) {
    var svg = s.ctx.sceneSvg;
    if (!svg || typeof svg.querySelector !== "function" || !state) {
      return;
    }
    if (!s.described) {
      s.described = true;
      quietly(function () {
        s.titleNode = svg.querySelector("#stg-title");
        s.descNode = svg.querySelector("#stg-desc");
        s.baseTitle = s.titleNode ? String(s.titleNode.textContent) : "";
      });
    }
    var ns = window.ToolForgeStage;
    quietly(function () {
      if (!s.descNode || !ns.narration || typeof ns.narration.textFor !== "function") {
        return;
      }
      var text = ns.narration.textFor(s.ctx, state, s.ctx.mode);
      if (typeof text === "string" && text !== "" && s.descNode.textContent !== text) {
        s.descNode.textContent = text;
      }
    });
    quietly(function () {
      if (!s.titleNode) {
        return;
      }
      var controls = isObject(s.ctx.script.ui) && isObject(s.ctx.script.ui.controls) ? s.ctx.script.ui.controls : {};
      var title = s.baseTitle;
      if (typeof controls.beat_of === "string" && typeof state.beat_index === "number" && state.beat_index >= 0) {
        title += ". " + controls.beat_of.split("{i}").join(String(state.beat_index + 1)).split("{n}").join(String(s.timeline.beats.length));
      }
      if (s.titleNode.textContent !== title) {
        s.titleNode.textContent = title;
      }
    });
  }

  // ---- build: one stage, from loaded data -----------------------------------------------------------------

  function build(config, data, root) {
    var scope = root || document;
    var input = data || {};
    var cfg = config || {};
    var mode = readMode();
    var reduced = prefersReducedMotion();
    var session = null;
    var lastSpoken = null; // the live region says nothing twice in a row: a repeat of the last text is ignored, the newest text wins
    var handle = {
      context: function () {
        return session ? session.ctx : null;
      }
    };

    function find(id) {
      return scope.querySelector("#" + id);
    }

    function giveUp() {
      if (session) {
        teardown(session);
        session = null;
      }
      showFallback(find, input.script);
      return null;
    }

    // One drawing pass: the state at the clock's time goes to every part that has not been disabled. A part that throws is disabled and
    // the others carry on.
    function pass(s) {
      var state = window.ToolForgeStage.model.stateAt(s.timeline, s.clock.now(), listOf(s.ctx.decided));
      var before = s.previous;
      s.previous = state;
      s.parts.forEach(function (part) {
        if (part.disabled || typeof part.handle.render !== "function") {
          return;
        }
        try {
          part.handle.render(state, before);
        } catch (error) {
          part.disabled = true;
        }
      });
      quietly(function () {
        describe(s, state);
      });
    }

    // A part may call `ctx` while it renders (S60 does, to show its pane). That asks for another pass after this one, never a nested one.
    function draw(s) {
      if (session !== s || s.closed) {
        return;
      }
      if (s.drawing) {
        s.again = true;
        return;
      }
      s.drawing = true;
      var failed = false;
      try {
        var passes = 0;
        do {
          s.again = false;
          pass(s);
          passes += 1;
        } while (s.again && passes < MAX_PASSES);
        writeStatus(s);
      } catch (error) {
        failed = true;
      } finally {
        s.drawing = false;
      }
      if (failed) {
        giveUp();
      }
    }

    // A tick that goes back in time is a seek backwards: the operator must wait again at every hold that is now ahead (the clock
    // re-arms the same holds). S70 does the same for its own buttons; doing it twice changes nothing.
    function follow(s, t) {
      if (t < s.lastT) {
        s.timeline.holds.forEach(function (hold) {
          if (hold.at_ms > t) {
            s.ctx.decided.delete(hold.beat_id);
          }
        });
      }
      s.lastT = t;
    }

    function choosePane(name) {
      var frame = find("stg-frame");
      if (!frame || PANES.indexOf(name) < 0 || frame.getAttribute("data-pane") === name) {
        return false;
      }
      frame.setAttribute("data-pane", name);
      return true;
    }

    function open(actId, speed) {
      var api = window.ToolForgeStage;
      var timeline = api.model.build(input.stage, actId);
      var clock = api.clock.create({
        duration_ms: timeline.duration_ms,
        holds: timeline.holds,
        speed: speed,
        reducedMotion: reduced,
        watch: root
      });
      var s = {
        closed: false,
        drawing: false,
        again: false,
        timeline: timeline,
        clock: clock,
        parts: [],
        previous: null,
        lastT: 0,
        pausedBy: null,
        statusLine: find("stg-status"),
        statusText: null,
        ctx: null
      };

      // A context that has been replaced (a new act) or given up does nothing any more, so a late call from an old part is harmless.
      function alive() {
        return session === s && !s.closed;
      }

      s.ctx = {
        config: { stage: cfg.stage, script: cfg.script, scene: cfg.scene, glossary: cfg.glossary },
        stage: input.stage,
        script: input.script,
        glossary: input.glossary,
        actId: actId,
        timeline: timeline,
        clock: clock,
        decided: new Set(),
        mode: mode,
        reducedMotion: reduced,
        sceneSvg: null,
        codeTool: null,
        speak: function (text) {
          var region = alive() ? find("stg-live") : null;
          var said = typeof text === "string" ? text : "";
          if (region && said !== lastSpoken) {
            lastSpoken = said;
            region.textContent = said;
          }
        },
        setMode: function (value) {
          if (!alive() || (value !== "simple" && value !== "technical")) {
            return;
          }
          mode = value;
          s.ctx.mode = value;
          saveMode(value);
          draw(s);
        },
        setAct: function (id) {
          if (!alive() || !hasAct(input.stage, id)) {
            return Promise.resolve(null);
          }
          var kept = s.clock.getSpeed();
          teardown(s);
          session = null;
          return begin(id, kept);
        },
        restart: function () {
          if (!alive()) {
            return;
          }
          s.ctx.decided.clear();
          s.ctx.codeTool = null;
          s.clock.seek(0); // a seek always ticks, and the tick draws
        },
        decide: function (id) {
          var beat = alive() && typeof id === "string" ? s.timeline.byId[id] : null;
          if (!beat || beat.pause !== "operator") {
            return;
          }
          s.ctx.decided.add(id);
          s.clock.release();
          draw(s);
        },
        showPane: function (name) {
          if (alive() && choosePane(name)) {
            draw(s);
          }
        },
        showCode: function (tool) {
          if (!alive() || typeof tool !== "string" || tool === "") {
            return;
          }
          s.ctx.codeTool = tool;
          choosePane("code");
          draw(s);
        }
      };
      return s;
    }

    // Mount one part. Only the scene can fail the whole boot, through its `ready` promise (the picture cannot be left out, H9).
    function mountOne(s, id, name) {
      var part = window.ToolForgeStage[name];
      var container = find(id);
      if (s.closed || !container || !part || typeof part.mount !== "function") {
        return null;
      }
      var made = null;
      try {
        made = part.mount(container, s.ctx);
      } catch (error) {
        return null;
      }
      if (!made || typeof made !== "object") {
        return null;
      }
      if (s.closed) {
        quietly(function () {
          if (typeof made.destroy === "function") {
            made.destroy();
          }
        });
        return null;
      }
      s.parts.push({ name: name, handle: made, disabled: false });
      return name === "scene" && made.ready && typeof made.ready.then === "function" ? made.ready : null;
    }

    function mountAll(s) {
      return PLAN.reduce(function (chain, step) {
        return chain.then(function () {
          return mountOne(s, step[0], step[1]);
        });
      }, Promise.resolve());
    }

    function wire(s) {
      s.clock.on("tick", function (event) {
        follow(s, event && typeof event.t_ms === "number" ? event.t_ms : s.clock.now());
        draw(s);
      });
      s.clock.on("play", function () {
        s.pausedBy = null;
        writeStatus(s);
      });
      s.clock.on("pause", function (event) {
        s.pausedBy = event && typeof event.reason === "string" ? event.reason : "pause";
        writeStatus(s);
      });
      s.clock.on("end", function () {
        if (session === s && !s.closed) {
          s.ctx.speak(ENDED);
        }
      });
    }

    // The label and the badge are written, and the frame shown, only after the first draw has been made (H4, H9).
    function reveal() {
      var label = find("stg-label");
      var badge = find("stg-badge");
      var frame = find("stg-frame");
      var start = find("stg-start");
      if (label) {
        label.textContent = input.script.ui.replay_label;
      }
      if (badge) {
        badge.textContent = typeof input.stage.badge === "string" ? input.stage.badge : "";
      }
      if (frame) {
        frame.hidden = false;
      }
      if (start) {
        start.hidden = true;
      }
    }

    function begin(actId, speed) {
      var s;
      try {
        s = open(actId, speed);
      } catch (error) {
        return Promise.resolve(giveUp());
      }
      session = s;
      return mountAll(s)
        .then(function () {
          if (session !== s) {
            return null;
          }
          wire(s);
          draw(s);
          if (session !== s) {
            return null; // the first draw gave up
          }
          reveal();
          return handle;
        })
        .catch(function () {
          return session === s ? giveUp() : null;
        });
    }

    if (!isValid(input) || !find("stg-frame")) {
      return Promise.resolve(giveUp());
    }
    return begin(firstAct(input.stage), 1);
  }

  // ---- start: called once by the loader --------------------------------------------------------------------

  function start(root) {
    var config = readConfig(root);
    return load(config).then(function (data) {
      return build(config, data, root);
    });
  }

  var api = { start: start, build: build };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.boot = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
