// The stage model: pure functions that turn one act's beats into a timeline, and any moment on that timeline into a state.
// Every picture on the stage is drawn from `stateAt`. There is no page access, no clock, no randomness and no hidden state,
// so seeking forwards or backwards gives the same state for the same moment. Proven by tests/test_stage_model.py.
(function () {
  "use strict";

  var HOLD_OFFSET_MS = 400; // the operator wait starts this long after the operator beat starts (S21 and S60 read `holds`)
  var BACK_WINDOW_MS = 300; // Back goes to the previous beat when t is this close to the start of the current one
  var DEFAULT_SHOW_MS = 900; // a beat with no usable display time
  var DEFAULT_GAP_MS = 250;
  var DECOY_SLOTS = 3;
  var GATE_IDS = ["G1", "G2", "G3", "G4", "G5", "G6", "G7"];
  var PART_IDS = ["user", "agent", "wire", "server", "shelf", "room", "operator", "ledger"];
  var FINAL_GATE_STATES = { passed: true, failed: true, skipped: true };

  function isNumber(x) {
    return typeof x === "number" && isFinite(x);
  }

  function clamp01(x) {
    return x < 0 ? 0 : x > 1 ? 1 : x;
  }

  function textOrNull(x) {
    return typeof x === "string" ? x : null;
  }

  function numberOrNull(x) {
    return isNumber(x) ? x : null;
  }

  function count(x) {
    return isNumber(x) && x > 0 ? Math.floor(x) : 0;
  }

  function holdAt(beat) {
    return Math.min(beat.start_ms + HOLD_OFFSET_MS, beat.end_ms - 1);
  }

  function lookup(decided) {
    var found = Object.create(null);
    if (decided && typeof decided.forEach === "function") {
      decided.forEach(function (id) {
        found[id] = true;
      });
    }
    return found;
  }

  // ---- timeline --------------------------------------------------------------------------------------------

  function build(stage, actId) {
    var acts = stage && Array.isArray(stage.acts) ? stage.acts : null;
    if (!acts) {
      throw new Error("model.build: the stage has no acts");
    }
    var act = null;
    for (var a = 0; a < acts.length; a++) {
      if (acts[a] && acts[a].id === actId) {
        act = acts[a];
        break;
      }
    }
    if (!act) {
      throw new Error("model.build: unknown act id " + JSON.stringify(String(actId)));
    }
    var gap = stage.timemap && isNumber(stage.timemap.gap_ms) ? stage.timemap.gap_ms : DEFAULT_GAP_MS;
    var source = Array.isArray(act.beats) ? act.beats : [];
    var beats = [];
    var holds = [];
    var byId = {};
    var cursor = 0;
    for (var i = 0; i < source.length; i++) {
      var beat = {};
      Object.keys(source[i]).forEach(function (key) {
        beat[key] = source[i][key];
      });
      var show = isNumber(beat.show_ms) && beat.show_ms > 0 ? beat.show_ms : DEFAULT_SHOW_MS;
      beat.show_ms = show;
      beat.index = i;
      beat.start_ms = cursor;
      beat.end_ms = cursor + show;
      cursor = beat.end_ms + (isNumber(beat.gap_ms) && beat.gap_ms >= 0 ? beat.gap_ms : gap);
      beats.push(beat);
      if (typeof beat.id === "string" && beat.id !== "__proto__") {
        byId[beat.id] = beat;
      }
      if (beat.pause === "operator") {
        holds.push({ at_ms: holdAt(beat), beat_id: beat.id });
      }
    }
    var summary = {};
    Object.keys(act).forEach(function (key) {
      if (key !== "beats") {
        summary[key] = act[key];
      }
    });
    return {
      act_id: act.id,
      act: summary,
      duration_ms: beats.length ? beats[beats.length - 1].end_ms : 0,
      beats: beats,
      holds: holds,
      byId: byId,
    };
  }

  function beatIndexAt(timeline, t_ms) {
    var beats = timeline.beats;
    var low = 0;
    var high = beats.length - 1;
    var found = -1;
    while (low <= high) {
      var mid = (low + high) >> 1;
      if (beats[mid].start_ms <= t_ms) {
        found = mid;
        low = mid + 1;
      } else {
        high = mid - 1;
      }
    }
    return found;
  }

  function stepTarget(timeline, t_ms, dir) {
    var beats = timeline.beats;
    var end = timeline.duration_ms;
    var at = isNumber(t_ms) ? t_ms : 0;
    var target;
    if (dir > 0) {
      target = end;
      for (var i = 0; i < beats.length; i++) {
        if (beats[i].start_ms > at) {
          target = beats[i].start_ms;
          break;
        }
      }
    } else {
      var here = beatIndexAt(timeline, at);
      if (here < 0) {
        target = 0;
      } else if (at - beats[here].start_ms <= BACK_WINDOW_MS && here > 0) {
        target = beats[here - 1].start_ms;
      } else {
        target = beats[here].start_ms;
      }
    }
    return Math.max(0, Math.min(end, target));
  }

  function acts(stage) {
    var list = stage && Array.isArray(stage.acts) ? stage.acts : [];
    return list.map(function (act) {
      return { id: act.id, number: act.number, title: act.title };
    });
  }

  // ---- state -----------------------------------------------------------------------------------------------

  function freshGates() {
    var gates = {};
    GATE_IDS.forEach(function (id) {
      gates[id] = { state: "pending", duration_ms: null, shown_ms: null, progress: 0, text: null, note: null };
    });
    return gates;
  }

  function freshRoom() {
    return { open: false, audited: false, destroyed: false, decoy_reads: 0, reads_shown: 0 };
  }

  function pushOnce(list, value) {
    if (value !== null && list.indexOf(value) < 0) {
      list.push(value);
    }
  }

  function stateAt(timeline, t_ms, decided) {
    var beats = timeline.beats;
    var t = isNumber(t_ms) ? t_ms : 0;
    var promoted = lookup(decided);
    var cur = beatIndexAt(timeline, t);

    var hasG6 = beats.some(function (b) {
      return b.kind === "gate" && b.gate === "G6";
    });
    var gates = freshGates();
    var g7 = { state: "pending", progress: 0 };
    var parts = {};
    PART_IDS.forEach(function (id) {
      parts[id] = "idle";
    });
    var room = freshRoom();
    var chat = [];
    var events = [];
    var shelf = [];
    var wire = null;
    var session = null;
    var operator = { waiting: false, tool: null };
    var verdict = null;
    var stamp = null;
    var code = null;
    var permissions = null;
    var tool = null; // the tool of the latest submit: gates have no tool of their own
    var failedGate = null;
    var blastCurrent = null;
    var blastReached = [];

    for (var j = 0; j <= cur; j++) {
      var b = beats[j];
      var active = j === cur && t < b.end_ms; // start_ms <= t < end_ms; once it is over, a beat shows its final result
      var p = active ? clamp01((t - b.start_ms) / b.show_ms) : 1;

      (Array.isArray(b.parts) ? b.parts : []).forEach(function (id) {
        if (PART_IDS.indexOf(id) >= 0) {
          parts[id] = active ? "active" : "done";
        }
      });

      var own = (Array.isArray(b.events) ? b.events : []).filter(isNumber);
      var shown = active && own.length ? Math.min(own.length, Math.floor(p * own.length) + 1) : own.length;
      for (var e = 0; e < shown; e++) {
        events.push(own[e]);
      }

      var kind = b.kind;
      if (kind === "task" || kind === "say") {
        chat.push({
          id: b.id,
          kind: kind,
          text: textOrNull(b.text),
          tool: null,
          status: active ? "typing" : "done",
          typed: p,
        });
      } else if (kind === "call") {
        chat.push({
          id: b.id,
          kind: kind,
          text: textOrNull(b.preview),
          tool: textOrNull(b.tool),
          status: active ? "calling" : "called",
          typed: p,
        });
        if (active) {
          wire = { dir: "out", tool: textOrNull(b.tool), progress: p };
        }
      } else if (kind === "result") {
        chat.push({
          id: b.id,
          kind: kind,
          text: null,
          tool: textOrNull(b.tool),
          status: b.ok === false ? "failed" : "ok",
          typed: p,
        });
        if (active) {
          wire = { dir: "back", tool: textOrNull(b.tool), progress: p };
        }
      } else if (kind === "shelf") {
        if (b.outcome === "found" || b.outcome === "empty") {
          shelf.push({ tool: textOrNull(b.tool), status: b.outcome });
        }
      } else if (kind === "lifecycle") {
        if (b.phase === "submitted") {
          gates = freshGates();
          g7 = { state: "pending", progress: 0 };
          room = freshRoom();
          stamp = null;
          failedGate = null;
          tool = textOrNull(b.tool);
          code = { tool: tool };
          permissions = b.permissions && typeof b.permissions === "object" ? b.permissions : null;
        } else if (b.phase === "rejected") {
          stamp = { kind: "rejected", gate: failedGate, tool: textOrNull(b.tool) || tool };
        }
      } else if (kind === "gate") {
        var entry = gates[b.gate];
        if (entry && b.gate !== "G7") {
          var settled = FINAL_GATE_STATES[b.status] === true ? b.status : "pending";
          entry.state = active ? "working" : settled;
          entry.progress = p;
          entry.duration_ms = numberOrNull(b.duration_ms);
          entry.shown_ms = numberOrNull(b.show_ms); // the time the stage gives this gate, to set beside its real time (H5)
          entry.text = entry.state === "skipped" ? textOrNull(b.text) : null;
          if (!active && settled === "failed") {
            failedGate = b.gate;
          }
          if (b.gate === "G6") {
            if (active) {
              blastCurrent = tool;
            } else {
              pushOnce(blastReached, tool);
            }
          }
        }
      } else if (kind === "run") {
        if (!hasG6) {
          if (active) {
            blastCurrent = textOrNull(b.tool);
          } else {
            pushOnce(blastReached, textOrNull(b.tool));
          }
        }
      } else if (kind === "operator") {
        var decidedNow = !active || promoted[b.id] === true;
        var waiting = active && !decidedNow && t >= holdAt(b);
        g7 = decidedNow ? { state: "passed", progress: 1 } : waiting ? { state: "working", progress: p } : { state: "pending", progress: 0 };
        if (j === cur) {
          operator = { waiting: waiting, tool: textOrNull(b.tool) };
        }
        if (decidedNow) {
          shelf.push({ tool: textOrNull(b.tool), status: "promoted" });
        }
      } else if (kind === "sandbox") {
        if (b.phase === "created") {
          room = freshRoom();
          room.open = true;
        } else if (b.phase === "audit") {
          room.audited = room.audited || !active;
        } else if (b.phase === "destroyed" && !active) {
          room.open = false;
          room.audited = true;
          room.destroyed = true;
        }
      } else if (kind === "decoy") {
        if (b.phase === "read") {
          var reads = count(b.count);
          room.decoy_reads = reads;
          room.reads_shown = active ? Math.floor(p * reads) : reads;
        }
      } else if (kind === "session") {
        if (b.phase === "opened" || session === null) {
          session = { open: true, steps: 0, rewound_to: null };
        }
        if (b.phase === "step") {
          session.steps = isNumber(b.step) ? Math.max(session.steps, b.step) : session.steps + 1;
        } else if (b.phase === "rewound") {
          session.rewound_to = numberOrNull(b.to_step);
        } else if (b.phase === "closed") {
          session.open = false;
        }
      } else if (kind === "verdict") {
        verdict = b.checker === "accepted" || b.checker === "rejected" ? b.checker : null;
      }

      // A gate or a run carries its own room: the sandbox opens with it and, when the beat is over, is audited and destroyed.
      if ((kind === "gate" || kind === "run") && b.room && typeof b.room === "object") {
        var r = b.room;
        var total = count(r.decoy_reads);
        if (r.opened || r.decoys_seeded || total > 0) {
          room = {
            open: !!r.opened && (active || !r.destroyed),
            audited: !active && !!r.audited,
            destroyed: !active && !!r.destroyed,
            decoy_reads: total,
            reads_shown: active ? Math.floor(p * total) : total,
          };
        }
      }
    }

    gates.G7.state = g7.state;
    gates.G7.progress = g7.progress;
    if (
      (g7.state === "working" || g7.state === "passed") &&
      permissions &&
      permissions.network_hosts === 0 &&
      permissions.secrets === 0
    ) {
      gates.G7.note = "no_approval_brief";
    }

    var phase = "running";
    if (t < 0) {
      phase = "idle";
    } else if (operator.waiting) {
      phase = "paused-operator";
    } else if (t >= timeline.duration_ms) {
      phase = "ended";
    }

    return {
      t_ms: t,
      beat_index: cur,
      phase: phase,
      parts: parts,
      wire: wire,
      chat: chat,
      gates: gates,
      room: {
        open: room.open,
        network: "none",
        decoys: DECOY_SLOTS,
        decoy_reads: room.decoy_reads,
        reads_shown: room.reads_shown,
        audited: room.audited,
        destroyed: room.destroyed,
      },
      shelf: shelf,
      ledger: { count: events.length, events: events },
      session: session,
      operator: operator,
      verdict: verdict,
      stamp: stamp,
      code: code,
      blast: { current: blastCurrent, reached: blastReached },
    };
  }

  var api = { build: build, stateAt: stateAt, beatIndexAt: beatIndexAt, stepTarget: stepTarget, acts: acts };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.model = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
