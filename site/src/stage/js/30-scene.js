/*
 * The Stage's scene renderer (S30b, namespace `scene`). It loads the scene file as text, checks it, puts it in the page, and sets one
 * state class on each part from the state. It is the only part that creates the picture the other parts draw on.
 * Proven by tests/test_stage_scene.py.
 *
 * Rules kept here (contracts section 1): the scene is parsed with DOMParser and imported, never written as markup (R1); no web address
 * appears in this file, so a new element takes the namespace of the scene that was parsed (R11, `scene.el`); the address of the scene comes
 * from `ctx.config.scene`, held in a variable (R3); presentation is classes plus CSSOM custom properties, never a style attribute (R2).
 */
(function () {
  "use strict";

  var GATE_IDS = ["G1", "G2", "G3", "G4", "G5", "G6", "G7"];
  // The parts the state carries (`state.parts`), each drawn by the group `stg-<part>`.
  var PART_IDS = ["user", "agent", "wire", "server", "shelf", "room", "operator", "ledger"];
  // Every id of contracts section 3 that the scene file must hold. A scene without one is refused (the page falls back, H9).
  var REQUIRED_IDS = ["stg-user", "stg-agent", "stg-wire", "stg-wire-path", "stg-server", "stg-room", "stg-shelf", "stg-operator", "stg-ledger", "stg-stamp"]
    .concat(GATE_IDS.map(function (g) { return "stg-gate-" + g; }))
    .concat([1, 2, 3].map(function (n) { return "stg-decoy-" + n; }));

  // The first group of state classes: a part has at most one of them at a time (contracts section 3).
  var FIRST_GROUP = ["is-idle", "is-active", "is-working", "is-passed", "is-failed", "is-skipped", "is-pending"];
  // `done` has no class of its own: a part that has had its moment looks like one that is waiting.
  var PART_CLASS = { idle: "is-idle", active: "is-active", done: "is-idle" };
  var GATE_STATES = { pending: true, working: true, passed: true, failed: true, skipped: true };
  // The shapes the dashboard draws (viz.js): a tick, a cross and the hatch of a check that did not run.
  var GLYPH = {
    passed: "M-12 1 l8 8 l16 -18",
    failed: "M-10 -10 l20 20 M10 -10 l-20 20",
    skipped: "M-12 -8 l9 8 l-9 8 M2 -8 l9 8 l-9 8"
  };

  // ---- creating elements: the only door for SVG nodes -------------------------------------------------------

  // `ctx.sceneSvg` is the parsed scene's root, so its namespace is the one every new element must carry (rule R11).
  function el(ctx, tag, attrs) {
    var svg = ctx && ctx.sceneSvg;
    if (!svg) {
      throw new Error("the scene is not loaded");
    }
    var node = svg.ownerDocument.createElementNS(svg.namespaceURI, tag);
    Object.keys(attrs || {}).forEach(function (name) {
      if (name === "style" || /^on/i.test(name)) {
        throw new Error("rule R2: no " + name + " attribute");
      }
      if (attrs[name] !== null && attrs[name] !== undefined) {
        node.setAttribute(name, String(attrs[name]));
      }
    });
    return node;
  }

  // ---- loading and checking the scene file ------------------------------------------------------------------

  function load(config) {
    var address = config && typeof config.scene === "string" ? config.scene : "";
    if (address === "") {
      return Promise.reject(new Error("the scene has no address"));
    }
    return fetch(address).then(function (response) {
      if (!response || !response.ok) {
        throw new Error("the scene did not load");
      }
      return response.text();
    });
  }

  function walk(node, visit) {
    var kids = node.children || [];
    for (var i = 0; i < kids.length; i += 1) {
      visit(kids[i]);
      walk(kids[i], visit);
    }
  }

  // The parsed root, or an error: not valid SVG, not an svg root, a script or an event handler in it, or a missing id.
  function accept(doc) {
    if (!doc || !doc.documentElement || doc.querySelector("parsererror")) {
      throw new Error("the scene file is not valid SVG");
    }
    var root = doc.documentElement;
    if (String(root.localName || root.tagName).toLowerCase() !== "svg") {
      throw new Error("the scene file does not start with svg");
    }
    var banned = null;
    function inspect(node) {
      var name = String(node.localName || node.tagName).toLowerCase();
      var list = node.attributes || [];
      var handler = false;
      for (var i = 0; i < list.length; i += 1) {
        handler = handler || /^on/i.test(list[i].name);
      }
      banned = banned || (name === "script" ? "a script" : handler ? "an event handler" : null);
    }
    inspect(root);
    walk(root, inspect);
    if (banned) {
      throw new Error("the scene file holds " + banned);
    }
    REQUIRED_IDS.forEach(function (id) {
      if (!root.querySelector("#" + id)) {
        throw new Error("the scene file has no " + id);
      }
    });
    return root;
  }

  // ---- changing the picture: only what differs from what is already there ----------------------------------

  function setFirst(node, name) {
    var stale = FIRST_GROUP.filter(function (c) {
      return c !== name && node.classList.contains(c);
    });
    if (stale.length) {
      node.classList.remove.apply(node.classList, stale);
    }
    if (!node.classList.contains(name)) {
      node.classList.add(name);
    }
  }

  function setClass(node, name, on) {
    if (node.classList.contains(name) !== on) {
      node.classList.toggle(name, on);
    }
  }

  function setProgress(node, working, progress) {
    var now = node.style.getPropertyValue("--stg-progress");
    if (!working) {
      if (now !== "") {
        node.style.removeProperty("--stg-progress");
      }
      return;
    }
    var p = typeof progress === "number" && progress > 0 ? Math.min(progress, 1) : 0;
    var value = p.toFixed(3);
    if (now !== value) {
      node.style.setProperty("--stg-progress", value);
    }
  }

  function setGlyph(ctx, group, state) {
    if (!group) {
      return;
    }
    var want = GLYPH[state] || null;
    var path = group.firstChild;
    if (want !== null && path && group.childNodes.length === 1 && path.getAttribute("d") === want) {
      return;
    }
    if (want === null && !path) {
      return;
    }
    while (group.firstChild) {
      group.removeChild(group.firstChild);
    }
    if (want !== null) {
      group.appendChild(el(ctx, "path", { d: want }));
    }
  }

  function setTitle(ctx, group, text) {
    var title = group.querySelector("title");
    if (!title) {
      title = el(ctx, "title");
      group.insertBefore(title, group.firstChild);
    }
    if (title.textContent !== text) {
      title.textContent = text;
    }
  }

  // ---- mount ------------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    var found = null; // the parts of the scene once it is in the page
    var svg = null;
    var closed = false;

    function register(root) {
      var one = function (id) { return root.querySelector("#" + id); };
      var shelf = one("stg-shelf");
      var gates = {};
      GATE_IDS.forEach(function (g) {
        var group = one("stg-gate-" + g);
        gates[g] = { group: group, glyph: group.querySelector(".stg-glyph") };
      });
      var parts = {};
      PART_IDS.forEach(function (id) {
        parts[id] = one("stg-" + id);
      });
      return {
        parts: parts,
        gates: gates,
        decoys: [1, 2, 3].map(function (n) { return one("stg-decoy-" + n); }),
        slots: shelf.querySelectorAll(".stg-slot")
      };
    }

    var ready;
    if (!container || !ctx) {
      ready = Promise.reject(new Error("the scene needs a container and a context"));
    } else {
      ready = load(ctx.config).then(function (text) {
        if (closed) {
          return null;
        }
        var root = accept(new window.DOMParser().parseFromString(text, "image/svg+xml"));
        svg = (container.ownerDocument || document).importNode(root, true);
        container.appendChild(svg);
        // The whole scene is one image for assistive technology (S82); the gate strip and the panes carry the detail.
        svg.setAttribute("role", "img");
        svg.setAttribute("aria-labelledby", "stg-title stg-desc");
        ctx.sceneSvg = svg;
        found = register(svg);
        return svg;
      });
    }

    function render(state) {
      if (!found || !state) {
        return;
      }
      var parts = state.parts || {};
      PART_IDS.forEach(function (id) {
        if (typeof parts[id] === "string" && found.parts[id]) {
          setFirst(found.parts[id], PART_CLASS[parts[id]] || "is-idle");
        }
      });

      var gates = state.gates || {};
      GATE_IDS.forEach(function (g) {
        var entry = gates[g] || {};
        var word = GATE_STATES[entry.state] === true ? entry.state : "pending";
        var one = found.gates[g];
        setFirst(one.group, "is-" + word);
        setProgress(one.group, word === "working", entry.progress);
        setGlyph(ctx, one.glyph, word);
        setTitle(ctx, one.group, g + ": " + word);
      });

      var room = state.room || {};
      setClass(found.parts.room, "is-open", room.open === true);
      var shown = typeof room.reads_shown === "number" ? room.reads_shown : 0;
      found.decoys.forEach(function (decoy, i) {
        setClass(decoy, "is-alarm", i + 1 <= shown);
      });

      // An entry that says the shelf was empty fills no place; a found or promoted tool fills the next one.
      var filled = (Array.isArray(state.shelf) ? state.shelf : []).filter(function (entry) {
        return entry && entry.status !== "empty";
      }).length;
      for (var i = 0; i < found.slots.length; i += 1) {
        setClass(found.slots[i], "is-active", i < filled);
      }
    }

    function destroy() {
      closed = true;
      if (svg && svg.parentNode) {
        svg.parentNode.removeChild(svg);
      }
      if (ctx && ctx.sceneSvg === svg) {
        ctx.sceneSvg = null;
      }
      svg = null;
      found = null;
    }

    return { render: render, destroy: destroy, ready: ready };
  }

  var api = { mount: mount, el: el };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.scene = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
