/* The Stage's virtual clock (S21): play, pause, seek, four speeds, holds for the operator, and a stop while hidden or off screen.
   It moves only when `step` is called (by its own animation-frame loop in a browser, by hand in a test), so nothing depends on
   real time. Proven by tests/test_stage_clock.py. */
(function () {
  "use strict";

  var SPEEDS = [0.5, 1, 2, 4];
  var MAX_FRAME_MS = 100;

  function create(options) {
    var opts = options || {};
    var duration = Math.max(0, Number(opts.duration_ms) || 0);
    var holds = (opts.holds || [])
      .map(function (h) { return { at_ms: h.at_ms, beat_id: h.beat_id }; })
      .sort(function (a, b) { return a.at_ms - b.at_ms; });
    var released = new Set();
    var listeners = {};
    var suspended = new Set();
    var t = 0;
    var speed = SPEEDS.indexOf(opts.speed) >= 0 ? opts.speed : 1;
    var playing = false;
    var resumeAfterHold = false;
    var ended = false;
    var destroyed = false;
    var frame = null;
    var last = null;
    var observer = null;
    var visibility = null;
    var loopWanted = typeof window !== "undefined" && typeof window.requestAnimationFrame === "function" && !opts.manual;

    function emit(name, payload) {
      (listeners[name] || []).slice().forEach(function (fn) {
        if (!destroyed || name === "destroy") { fn(payload); }
      });
    }

    function running() { return playing && suspended.size === 0 && !destroyed; }

    function schedule() {
      if (!loopWanted) { return; }
      if (running() && frame === null) {
        last = null;
        frame = window.requestAnimationFrame(onFrame);
      } else if (!running() && frame !== null) {
        window.cancelAnimationFrame(frame);
        frame = null;
      }
    }

    function onFrame(now) {
      frame = null;
      if (!running()) { return; }
      var dt = last === null ? 0 : Math.min(MAX_FRAME_MS, Math.max(0, now - last));
      last = now;
      step(dt);
      if (running()) { frame = window.requestAnimationFrame(onFrame); }
    }

    function nextHold() {
      for (var i = 0; i < holds.length; i += 1) {
        if (!released.has(holds[i]) && holds[i].at_ms >= t) { return holds[i]; }
      }
      return null;
    }

    function holdAtNow() {
      var h = nextHold();
      return h && h.at_ms === t ? h : null;
    }

    function stopPlaying(reason, keepWish) {
      if (!playing) { return; }
      playing = false;
      resumeAfterHold = !!keepWish;
      schedule();
      emit("pause", { reason: reason });
    }

    function step(dt) {
      if (destroyed || !(dt > 0) || holdAtNow() || t >= duration) { return; }
      var target = t + dt * speed;
      var hold = nextHold();
      var stopAt = hold && hold.at_ms <= duration ? hold.at_ms : null;
      if (stopAt !== null && target >= stopAt) {
        t = stopAt;
        emit("tick", { t_ms: t });
        emit("hold", hold);
        stopPlaying("hold", true);
        return;
      }
      if (target >= duration) {
        t = duration;
        emit("tick", { t_ms: t });
        if (!ended) {
          ended = true;
          emit("end", { t_ms: t });
        }
        stopPlaying("end", false);
        return;
      }
      t = target;
      emit("tick", { t_ms: t });
    }

    function seek(to) {
      if (destroyed) { return; }
      t = Math.min(duration, Math.max(0, Number(to) || 0));
      holds.forEach(function (h) {
        if (h.at_ms < t) { released.add(h); } else if (h.at_ms > t) { released.delete(h); }
      });
      ended = t >= duration;
      emit("tick", { t_ms: t });
    }

    function play() {
      if (destroyed || opts.reducedMotion || playing || t >= duration) { return; }
      if (holdAtNow()) { resumeAfterHold = true; return; }
      playing = true;
      schedule();
      if (suspended.size === 0) { emit("play", { reason: "play" }); }
    }

    function pause() {
      if (destroyed) { return; }
      resumeAfterHold = false;
      if (playing) { stopPlaying("pause", false); }
    }

    function release() {
      var hold = holdAtNow();
      if (destroyed || !hold) { return; }
      released.add(hold);
      if (resumeAfterHold) {
        resumeAfterHold = false;
        play();
      }
    }

    function suspend(reason) {
      if (destroyed || suspended.has(reason)) { return; }
      var was = running();
      suspended.add(reason);
      schedule();
      if (was) { emit("pause", { reason: reason }); }
    }

    function resume(reason) {
      if (destroyed || !suspended.delete(reason)) { return; }
      schedule();
      if (running()) { emit("play", { reason: reason }); }
    }

    function setSpeed(x) {
      if (destroyed || SPEEDS.indexOf(x) < 0 || x === speed) { return; }
      speed = x;
      emit("speed", { speed: speed });
    }

    function on(name, fn) {
      (listeners[name] = listeners[name] || []).push(fn);
      return function () {
        listeners[name] = (listeners[name] || []).filter(function (f) { return f !== fn; });
      };
    }

    function destroy() {
      if (destroyed) { return; }
      if (frame !== null && typeof window !== "undefined") { window.cancelAnimationFrame(frame); }
      frame = null;
      if (visibility) { document.removeEventListener("visibilitychange", visibility); }
      if (observer) { observer.disconnect(); }
      destroyed = true;
      playing = false;
      listeners = {};
    }

    if (typeof document !== "undefined" && document && typeof document.addEventListener === "function") {
      visibility = function () {
        if (document.hidden || document.visibilityState === "hidden") { suspend("hidden"); } else { resume("hidden"); }
      };
      document.addEventListener("visibilitychange", visibility);
      if (document.hidden) { suspend("hidden"); }
    }
    if (opts.watch && typeof IntersectionObserver !== "undefined") {
      observer = new IntersectionObserver(function (entries) {
        var entry = entries[entries.length - 1];
        if (entry && entry.isIntersecting) { resume("offscreen"); } else if (entry) { suspend("offscreen"); }
      });
      observer.observe(opts.watch);
    }

    return {
      play: play,
      pause: pause,
      toggle: function () { if (playing) { pause(); } else { play(); } },
      seek: seek,
      setSpeed: setSpeed,
      getSpeed: function () { return speed; },
      release: release,
      step: step,
      now: function () { return t; },
      isPlaying: function () { return playing; },
      suspend: suspend,
      resume: resume,
      on: on,
      destroy: destroy
    };
  }

  var api = { create: create };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.clock = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
