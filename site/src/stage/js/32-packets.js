/*
 * The Stage's wire motion (S30c, namespace `packets`). One small packet rides the MCP wire when a call goes out and when its result
 * comes back. Where it sits is a pure function of `state.wire` (direction, tool, progress), so it follows play, pause and scrubbing
 * exactly: there is no timer here and no animation of its own, only the state it is given. Proven by tests/test_stage_packets.py.
 *
 * Rules kept here (contracts section 1): the packet is made through `scene.el`, so no namespace address appears in this file (R11);
 * the tool name goes in with `textContent` (R1); the place is a `transform` set with `setAttribute`, which R2 allows for geometry;
 * the look comes from the classes S22 already styles (`#stg-wire > g`, `.is-dim`), so this patch creates no CSS.
 */
(function () {
  "use strict";

  var HIDDEN = "is-dim";
  // The easing of the motion table (contracts: `cubic-bezier(.2,.8,.2,1)`), as the four numbers of the curve.
  var X1 = 0.2;
  var Y1 = 0.8;
  var X2 = 0.2;
  var Y2 = 1;

  // ---- easing: a pure function of progress -------------------------------------------------------------------

  function bezier(t, a, b) {
    var u = 1 - t;
    return 3 * u * u * t * a + 3 * u * t * t * b + t * t * t;
  }

  function slope(t, a, b) {
    var u = 1 - t;
    return 3 * u * u * a + 6 * u * t * (b - a) + 3 * t * t * (1 - b);
  }

  function clamp01(n) {
    return typeof n === "number" && n === n ? Math.min(Math.max(n, 0), 1) : 0;
  }

  // The eased progress for `p` in 0..1: find the curve parameter whose x is `p` (Newton, then bisection if it did not settle), return its y.
  function ease(p) {
    var x = clamp01(p);
    if (x === 0 || x === 1) {
      return x;
    }
    var t = x;
    for (var i = 0; i < 8; i += 1) {
      var miss = bezier(t, X1, X2) - x;
      var d = slope(t, X1, X2);
      if (Math.abs(miss) < 1e-7 || Math.abs(d) < 1e-6) {
        break;
      }
      t -= miss / d;
    }
    if (!(t >= 0 && t <= 1) || Math.abs(bezier(t, X1, X2) - x) > 1e-5) {
      var low = 0;
      var high = 1;
      t = 0.5;
      for (var j = 0; j < 40; j += 1) {
        t = (low + high) / 2;
        if (bezier(t, X1, X2) < x) {
          low = t;
        } else {
          high = t;
        }
      }
    }
    return bezier(t, Y1, Y2);
  }

  // How far along the wire (0 at the agent, 1 at the server) the packet is. Reduced motion has no travel: the packet waits at the end.
  function placeAt(wire, reduced) {
    if (reduced) {
      return 1;
    }
    var eased = ease(wire.progress);
    return wire.dir === "back" ? 1 - eased : eased;
  }

  function num(n) {
    return String(Math.round(n * 100) / 100);
  }

  // ---- mount -------------------------------------------------------------------------------------------------

  function mount(container, ctx) {
    var scene = typeof window !== "undefined" && window.ToolForgeStage ? window.ToolForgeStage.scene : null;
    var svg = ctx && ctx.sceneSvg ? ctx.sceneSvg : null;
    var path = svg ? svg.querySelector("#stg-wire-path") : null;
    var group = svg ? svg.querySelector("#stg-wire") : null;
    if (!container || !svg || !path || !group || !scene || typeof scene.el !== "function") {
      return { render: function () {}, destroy: function () {} };
    }

    // The length is read once: asking a long path for it on every frame is slow.
    var total = path.getTotalLength();
    var packet = scene.el(ctx, "g", { "class": "stg-packet " + HIDDEN });
    var box = scene.el(ctx, "rect", { x: -22, y: -11, width: 44, height: 22, rx: 6 });
    var label = scene.el(ctx, "text", { x: 0, y: 4, "text-anchor": "middle", "font-size": 12 });
    packet.appendChild(box);
    packet.appendChild(label);
    group.appendChild(packet);

    function put(node, name, value) {
      if (node.getAttribute(name) !== value) {
        node.setAttribute(name, value);
      }
    }

    function hide() {
      if (!packet.classList.contains(HIDDEN)) {
        packet.classList.add(HIDDEN);
      }
    }

    function show(name) {
      if (label.textContent !== name) {
        label.textContent = name;
      }
      // The box is as wide as the name needs, a function of the name alone.
      var width = Math.max(44, name.length * 7.5 + 16);
      put(box, "width", num(width));
      put(box, "x", num(-width / 2));
      if (packet.classList.contains(HIDDEN)) {
        packet.classList.remove(HIDDEN);
      }
    }

    function render(state) {
      if (!packet) {
        return;
      }
      var wire = state && state.wire;
      if (!wire || typeof wire !== "object") {
        hide();
        return;
      }
      var at = placeAt(wire, !!ctx.reducedMotion);
      var point = path.getPointAtLength(at * total);
      put(packet, "transform", "translate(" + num(point.x) + " " + num(point.y) + ")");
      show(typeof wire.tool === "string" ? wire.tool : "");
    }

    function destroy() {
      if (packet && packet.parentNode) {
        packet.parentNode.removeChild(packet);
      }
      packet = null;
      box = null;
      label = null;
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount, ease: ease };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.packets = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
