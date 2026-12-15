"""The stage model (`site/src/stage/js/10-model.js`): the timeline and `stateAt`, run in Node with the illustrative sample."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from stage_helpers import ROOT, STAGE_JS_DIR, load_sample, run_stage_js

MODEL_FILE = "10-model.js"
REAL_STAGE = ROOT / "site" / "data" / "stage.json"
ACT_IDS = ["forge", "reuse", "attack", "software"]

# Every script starts with the stage (deep-frozen, so any write to it throws in strict mode) and a few helpers.
PRELUDE = """
const stage = __STAGE__;
const model = window.ToolForgeStage.model;
const deepFreeze = (o) => {
  if (o && typeof o === 'object' && !Object.isFrozen(o)) { Object.freeze(o); Object.values(o).forEach(deepFreeze); }
  return o;
};
deepFreeze(stage);
const times = (tl, n) => Array.from({ length: n }, (_, i) => Math.round(-100 + ((tl.duration_ms + 200) * i) / (n - 1)));
const beat = (tl, id) => tl.byId[id];
"""


def run_model(script: str, stage: dict[str, Any] | None = None) -> Any:
    data = json.dumps(load_sample() if stage is None else stage)
    return run_stage_js([MODEL_FILE], PRELUDE.replace("__STAGE__", data) + script)


def expected_spans(act: dict[str, Any], gap: int = 250) -> list[tuple[int, int]]:
    spans, cursor = [], 0
    for beat in act["beats"]:
        spans.append((cursor, cursor + beat["show_ms"]))
        cursor += beat["show_ms"] + beat.get("gap_ms", gap)
    return spans


def act_of(stage: dict[str, Any], act_id: str) -> dict[str, Any]:
    return next(act for act in stage["acts"] if act["id"] == act_id)


def test_build_sets_start_end_and_duration() -> None:
    stage = load_sample()
    got = run_model(
        """
        const before = JSON.stringify(stage);
        const out = {};
        for (const { id } of model.acts(stage)) {
          const tl = model.build(stage, id);
          out[id] = {
            act_id: tl.act_id, act: tl.act, duration_ms: tl.duration_ms, holds: tl.holds,
            beats: tl.beats.map((b) => [b.index, b.id, b.start_ms, b.end_ms]),
            by_id: Object.keys(tl.byId), same_object: tl.beats.every((b) => tl.byId[b.id] === b),
          };
        }
        out.unchanged = JSON.stringify(stage) === before;
        out.acts = model.acts(stage);
        return out;
        """
    )
    assert got["unchanged"] is True
    assert got["acts"] == [{"id": a["id"], "number": a["number"], "title": a["title"]} for a in stage["acts"]]
    for act in stage["acts"]:
        spans, built = expected_spans(act), got[act["id"]]
        assert built["act_id"] == act["id"]
        assert built["act"]["title"] == act["title"] and "beats" not in built["act"]
        assert built["beats"] == [[i, b["id"], *spans[i]] for i, b in enumerate(act["beats"])]
        assert built["duration_ms"] == spans[-1][1]
        assert built["by_id"] == [b["id"] for b in act["beats"]] and built["same_object"] is True
        holds = [
            {"at_ms": spans[i][0] + 400, "beat_id": b["id"]}
            for i, b in enumerate(act["beats"])
            if b["pause"] == "operator"
        ]
        assert built["holds"] == holds
    assert got["forge"]["holds"] and got["reuse"]["holds"] == []


def test_build_uses_a_beats_own_gap_and_refuses_an_unknown_act() -> None:
    stage = load_sample()
    forge = act_of(stage, "forge")
    forge["beats"][0]["gap_ms"] = 1000
    forge["beats"][1]["show_ms"] = 0
    got = run_model(
        """
        const tl = model.build(stage, 'forge');
        let message = null;
        try { model.build(stage, 'nope'); } catch (error) { message = String(error.message); }
        return { starts: tl.beats.slice(0, 3).map((b) => [b.start_ms, b.end_ms]), message };
        """,
        stage,
    )
    assert got["starts"] == [[0, 900], [1900, 2800], [3050, 3950]]  # a show time of 0 falls back to 900 ms
    assert "unknown act" in got["message"] and "nope" in got["message"]


def test_seeking_forwards_and_backwards_gives_the_same_state() -> None:
    got = run_model(
        """
        const lcg = (seed) => () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
        const out = {};
        for (const { id } of model.acts(stage)) {
          const tl = model.build(stage, id);
          const ts = times(tl, 200);
          const at = (t) => JSON.stringify(model.stateAt(tl, t, []));
          const forward = ts.map(at);
          const backward = ts.slice().reverse().map(at).reverse();
          const order = ts.map((_, i) => i);
          const next = lcg(7);
          for (let i = order.length - 1; i > 0; i--) { const k = Math.floor(next() * (i + 1)); [order[i], order[k]] = [order[k], order[i]]; }
          const shuffled = [];
          for (const i of order) shuffled[i] = at(ts[i]);
          out[id] = {
            backward: forward.every((s, i) => s === backward[i]),
            shuffled: forward.every((s, i) => s === shuffled[i]),
            fresh: forward.every((s, i) => s === JSON.stringify(model.stateAt(model.build(stage, id), ts[i], []))),
            distinct: new Set(forward).size,
          };
        }
        return out;
        """
    )
    for act_id in ACT_IDS:
        assert got[act_id]["backward"] and got[act_id]["shuffled"] and got[act_id]["fresh"], act_id
        assert got[act_id]["distinct"] > 8, act_id


def test_state_is_pure() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'attack');
        const frozen = JSON.stringify(tl);
        const t = beat(tl, 'attack-008').start_ms + 300;
        const first = model.stateAt(tl, t, []);
        const second = model.stateAt(tl, t, []);
        const snapshot = JSON.stringify(first);
        first.chat.push({ id: 'x' }); first.gates.G1.state = 'hacked'; first.ledger.events.push(999); first.blast.reached.push('x');
        const third = model.stateAt(tl, t, []);
        deepFreeze(tl);
        const again = model.stateAt(tl, t, []);
        return {
          equal: JSON.stringify(second) === snapshot, new_object: first !== second && first.gates !== second.gates,
          not_shared: JSON.stringify(third) === snapshot, timeline_unchanged: JSON.stringify(tl) === frozen,
          frozen_ok: JSON.stringify(again) === snapshot, type: typeof model.stateAt(tl, 'junk'),
        };
        """
    )
    assert got == {
        "equal": True,
        "new_object": True,
        "not_shared": True,
        "timeline_unchanged": True,
        "frozen_ok": True,
        "type": "object",
    }


def test_skipped_gates_stay_skipped_and_a_new_submit_resets_the_gates() -> None:
    stage = load_sample()
    attack = act_of(stage, "attack")
    start, end = 2, 9  # attack-003 (submitted) to attack-009 (rejected)
    again = []
    for beat in attack["beats"][start:end]:
        copy = json.loads(json.dumps(beat))
        copy["id"] = "attack-" + str(100 + int(beat["id"].split("-")[1]))
        again.append(copy)
    attack["beats"][end:end] = again  # the same submit, gates and rejection a second time
    got = run_model(
        """
        const tl = model.build(stage, 'attack');
        const g5 = beat(tl, 'attack-007'), g6 = beat(tl, 'attack-008'), second = beat(tl, 'attack-103');
        const gates = (t) => Object.fromEntries(Object.entries(model.stateAt(tl, t, []).gates).map(([k, v]) => [k, v.state]));
        const seen = new Set();
        for (let t = 0; t <= tl.duration_ms; t += 25) seen.add(model.stateAt(tl, t, []).gates.G5.state);
        return {
          during_g5: gates(g5.start_ms + 100), after_g5: gates(g5.end_ms), after_g6: gates(g6.end_ms),
          just_before_second: gates(second.start_ms - 1), at_second_submit: gates(second.start_ms),
          g5_text: model.stateAt(tl, g5.end_ms + 10, []).gates.G5.text, g5_working_text: model.stateAt(tl, g5.start_ms + 100, []).gates.G5.text,
          g5_states: [...seen].sort(), g1_duration: model.stateAt(tl, g5.end_ms, []).gates.G1.duration_ms,
        };
        """,
        stage,
    )
    pending = {f"G{n}": "pending" for n in range(1, 8)}
    assert got["during_g5"]["G5"] == "working" and got["during_g5"]["G4"] == "passed"
    assert got["after_g5"] == {**pending, "G1": "passed", "G4": "passed", "G5": "skipped"}
    assert got["after_g6"] == {**got["after_g5"], "G6": "failed"}
    assert got["just_before_second"] == got["after_g6"]  # a skipped gate is neither failed nor passed
    assert got["at_second_submit"] == pending
    assert got["g5_text"] and got["g5_working_text"] is None
    assert got["g5_states"] == ["pending", "skipped", "working"]  # never "passed" (H2)
    assert got["g1_duration"] is None  # not measured stays null, never 0 (H3)


def test_a_gate_carries_the_time_the_stage_shows_it() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'attack');
        const g4 = beat(tl, 'attack-006');
        const at = (t) => model.stateAt(tl, t, []).gates;
        return {
          before: at(g4.start_ms - 10).G4.shown_ms, during: at(g4.start_ms + 10).G4.shown_ms, after: at(g4.end_ms).G4.shown_ms,
          show: g4.show_ms, others: at(g4.end_ms).G6.shown_ms, g7: at(tl.duration_ms).G7.shown_ms,
          reset: at(beat(tl, 'attack-003').start_ms).G4.shown_ms,
        };
        """
    )
    assert got["before"] is None and got["others"] is None and got["g7"] is None and got["reset"] is None
    assert got["during"] == got["after"] == got["show"]


def test_decoy_reads_count_up_and_end_at_the_beat_total() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'attack');
        const g6 = beat(tl, 'attack-008');
        const rows = [];
        for (let t = g6.start_ms - 50; t <= g6.end_ms + 300; t += 10) {
          const s = model.stateAt(tl, t, []);
          rows.push([t, s.room.reads_shown, s.room.decoy_reads, s.room.open, s.room.destroyed, s.room.network, s.room.decoys]);
        }
        return { rows, start: g6.start_ms, end: g6.end_ms };
        """
    )
    shown = [row[1] for row in got["rows"]]
    assert shown == sorted(shown) and set(shown) == {0, 1, 2, 3}
    by_time = {row[0]: row for row in got["rows"]}
    assert by_time[got["start"] + 0][1:4] == [0, 3, True]
    assert (
        by_time[got["end"] - 10][1] == 2 and by_time[got["end"]][1] == 3
    )  # the whole number once the beat has ended
    assert by_time[got["end"]][3:5] == [False, True]  # destroyed when the beat is over
    assert all(row[5:] == ["none", 3] for row in got["rows"])
    assert by_time[got["start"] - 50][1:4] == [0, 0, False]


def test_the_ledger_count_never_goes_down_as_time_goes_up() -> None:
    got = run_model(
        """
        const out = {};
        for (const { id } of model.acts(stage)) {
          const tl = model.build(stage, id);
          const counts = [];
          let consistent = true, last = [];
          for (let t = -50; t <= tl.duration_ms + 50; t += 7) {
            const s = model.stateAt(tl, t, []);
            counts.push(s.ledger.count);
            consistent = consistent && s.ledger.count === s.ledger.events.length && last.every((v, i) => s.ledger.events[i] === v);
            last = s.ledger.events;
          }
          out[id] = { counts, consistent, total: tl.beats.reduce((n, b) => n + b.events.length, 0), grows: new Set(counts).size };
        }
        return out;
        """
    )
    for act_id in ACT_IDS:
        counts = got[act_id]["counts"]
        assert counts == sorted(counts), act_id
        assert counts[0] == 0 and counts[-1] == got[act_id]["total"], act_id
        assert got[act_id]["consistent"] is True, act_id  # earlier events keep their place as new ones join
        assert got[act_id]["grows"] > 3, act_id


def test_g7_is_pending_working_then_passed() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'forge');
        const op = beat(tl, 'forge-018'), hold = tl.holds[0];
        const at = (t) => { const s = model.stateAt(tl, t, []); return [s.gates.G7.state, s.operator.waiting, s.phase, s.gates.G7.note]; };
        const early = [];
        for (let t = 0; t < op.start_ms; t += 50) early.push(model.stateAt(tl, t, []).gates.G7.state);
        return {
          early: [...new Set(early)], hold: hold.at_ms, start: op.start_ms, end: op.end_ms, hold_beat: hold.beat_id,
          at_start: at(op.start_ms), before_hold: at(hold.at_ms - 1), at_hold: at(hold.at_ms), late: at(op.end_ms - 1),
          at_end: at(op.end_ms), later: at(tl.duration_ms), tool: model.stateAt(tl, hold.at_ms, []).operator.tool,
        };
        """
    )
    assert got["hold_beat"] == "forge-018" and got["hold"] == got["start"] + 400
    assert got["early"] == ["pending"]
    assert got["at_start"] == ["pending", False, "running", None]
    assert got["before_hold"][:3] == ["pending", False, "running"]
    assert got["at_hold"] == [
        "working",
        True,
        "paused-operator",
        "no_approval_brief",
    ]  # no network and no secrets asked
    assert got["late"] == ["working", True, "paused-operator", "no_approval_brief"]
    assert got["at_end"][:2] == ["passed", False] and got["later"][:2] == ["passed", False]
    assert got["tool"] == "reader@1.0.0"


def test_decided_releases_the_operator_wait() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'forge');
        const hold = tl.holds[0].at_ms;
        const view = (s) => ({ waiting: s.operator.waiting, g7: s.gates.G7.state, phase: s.phase, shelf: s.shelf });
        return {
          waiting: view(model.stateAt(tl, hold)), none: view(model.stateAt(tl, hold, [])), other: view(model.stateAt(tl, hold, ['forge-001'])),
          array: view(model.stateAt(tl, hold, ['forge-018'])), set: view(model.stateAt(tl, hold, new Set(['forge-018']))),
        };
        """
    )
    empty_shelf = [{"tool": None, "status": "empty"}]
    waiting = {"waiting": True, "g7": "working", "phase": "paused-operator", "shelf": empty_shelf}
    assert got["waiting"] == got["none"] == got["other"] == waiting
    released = {
        "waiting": False,
        "g7": "passed",
        "phase": "running",
        "shelf": [*empty_shelf, {"tool": "reader@1.0.0", "status": "promoted"}],
    }
    assert got["array"] == got["set"] == released


def test_seeking_past_the_operator_beat_counts_it_as_decided() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'forge');
        const op = beat(tl, 'forge-018');
        const s = model.stateAt(tl, op.end_ms + 300, []);  // the next beat has started
        const last = model.stateAt(tl, tl.duration_ms, []);
        return { waiting: s.operator.waiting, g7: s.gates.G7.state, shelf: s.shelf.map((e) => e.status), tool: s.operator.tool,
                 last_phase: last.phase, last_waiting: last.operator.waiting, last_g7: last.gates.G7.state };
        """
    )
    assert got == {
        "waiting": False,
        "g7": "passed",
        "shelf": ["empty", "promoted"],
        "tool": None,
        "last_phase": "ended",
        "last_waiting": False,
        "last_g7": "passed",
    }


def test_the_phase_goes_idle_running_ended() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'reuse');
        const phase = (t) => model.stateAt(tl, t, []).phase;
        return { before: phase(-1), first: phase(0), mid: phase(1500), end: phase(tl.duration_ms), past: phase(tl.duration_ms + 5000),
                 index: [-1, 0, 899, 900, 1149, 1150].map((t) => model.beatIndexAt(tl, t)), empty: model.stateAt(model.build({ ...stage, acts: [{ id: 'x', beats: [] }] }, 'x'), 0, []).phase };
        """
    )
    assert got["before"] == "idle" and got["first"] == "running" and got["mid"] == "running"
    assert got["end"] == "ended" and got["past"] == "ended" and got["empty"] == "ended"
    assert got["index"] == [
        -1,
        0,
        0,
        0,
        0,
        1,
    ]  # in the gap after a beat, the last beat that started still counts


def test_step_targets_are_clamped_and_skip_back_to_the_previous_beat_near_a_start() -> None:
    got = run_model(
        """
        const tl = model.build(stage, 'forge');
        const starts = tl.beats.map((b) => b.start_ms), last = tl.beats.length - 1;
        const step = (t, dir) => model.stepTarget(tl, t, dir);
        return {
          starts, duration: tl.duration_ms,
          next: [-500, 0, 1, starts[3], starts[3] + 400].map((t) => step(t, 1)),
          next_end: [starts[last], starts[last] + 1, tl.duration_ms, tl.duration_ms + 900].map((t) => step(t, 1)),
          back_near: [starts[5], starts[5] + 1, starts[5] + 300].map((t) => step(t, -1)),
          back_far: [starts[5] + 301, starts[5] + 700, tl.beats[5].end_ms + 100].map((t) => step(t, -1)),
          back_edges: [-400, 0, 100, 299].map((t) => step(t, -1)), back_past_end: step(tl.duration_ms + 900, -1),
        };
        """
    )
    s = got["starts"]
    assert got["next"] == [s[0], s[1], s[1], s[4], s[4]]
    assert got["next_end"] == [got["duration"]] * 4
    assert got["back_near"] == [s[4]] * 3
    assert got["back_far"] == [s[5]] * 3
    assert got["back_edges"] == [0, 0, 0, 0]
    assert got["back_past_end"] == s[-1]


def test_every_slice_of_the_state_follows_its_beats() -> None:
    got = run_model(
        """
        const out = {};
        const forge = model.build(stage, 'forge'), attack = model.build(stage, 'attack'), reuse = model.build(stage, 'reuse');
        const software = model.build(stage, 'software');
        const call = beat(forge, 'forge-003'), result = beat(forge, 'forge-004'), say = beat(forge, 'forge-002');
        const mid = (b) => b.start_ms + Math.floor(b.show_ms / 2);
        const s_call = model.stateAt(forge, mid(call), []), s_result = model.stateAt(forge, mid(result), []);
        out.wire = [s_call.wire, s_result.wire, model.stateAt(forge, call.end_ms + 10, []).wire];
        out.parts = [s_call.parts, model.stateAt(forge, call.end_ms + 10, []).parts];
        out.chat = model.stateAt(forge, mid(say), []).chat.map((c) => [c.kind, c.status, c.typed, c.tool, c.text !== null]);
        out.chat_end = model.stateAt(forge, forge.duration_ms, []).chat.map((c) => c.kind + ':' + c.status);
        out.code = [model.stateAt(forge, 0, []).code, model.stateAt(forge, beat(forge, 'forge-008').start_ms, []).code];
        const g6 = beat(attack, 'attack-008');
        out.blast = [model.stateAt(attack, g6.start_ms + 10, []).blast, model.stateAt(attack, g6.end_ms, []).blast];
        out.stamp = [model.stateAt(attack, beat(attack, 'attack-009').start_ms - 1, []).stamp, model.stateAt(attack, beat(attack, 'attack-009').start_ms, []).stamp];
        out.verdict = [model.stateAt(attack, beat(attack, 'attack-011').start_ms - 1, []).verdict, model.stateAt(attack, attack.duration_ms, []).verdict];
        const run = beat(reuse, 'reuse-006');
        out.reuse = [model.stateAt(reuse, run.start_ms + 10, []).blast, model.stateAt(reuse, run.end_ms, []).blast, model.stateAt(reuse, 0, []).shelf,
                     model.stateAt(reuse, beat(reuse, 'reuse-004').start_ms, []).shelf];
        const at = (id, end) => model.stateAt(software, end ? beat(software, id).end_ms : beat(software, id).start_ms + 10, []);
        out.session = [model.stateAt(software, 0, []).session, at('software-004').session, at('software-006', true).session, at('software-008', true).session, at('software-010', true).session];
        out.software_room = [at('software-002').room.open, at('software-011').room.open, at('software-011', true).room.open, at('software-011', true).room.destroyed];
        return out;
        """
    )
    assert got["wire"] == [
        {"dir": "out", "tool": "forge_find", "progress": 0.5},
        {"dir": "back", "tool": "forge_find", "progress": 0.5},
        None,
    ]
    assert (
        got["parts"][0]["wire"] == "active" and got["parts"][0]["agent"] == "active"
    )  # both are in the call beat
    assert got["parts"][0]["user"] == "done" and got["parts"][0]["shelf"] == "idle"
    assert got["parts"][1]["wire"] == "done" and got["parts"][1]["server"] == "done"
    assert got["parts"][1]["room"] == "idle" and got["parts"][1]["shelf"] == "idle"
    assert got["chat"] == [["task", "done", 1, None, True], ["say", "typing", 0.5, None, True]]
    assert got["chat_end"][-1] == "result:ok" and "call:called" in got["chat_end"]
    assert got["code"] == [None, {"tool": "reader@1.0.0"}]
    assert got["blast"] == [
        {"current": "hostile@0.1.0", "reached": []},
        {"current": None, "reached": ["hostile@0.1.0"]},
    ]
    assert got["stamp"] == [None, {"kind": "rejected", "gate": "G6", "tool": "hostile@0.1.0"}]
    assert got["verdict"] == [None, "accepted"]
    assert got["reuse"][0] == {"current": "reader@1.0.0", "reached": []}  # no G6 in this act: the run counts
    assert got["reuse"][1] == {"current": None, "reached": ["reader@1.0.0"]}
    assert got["reuse"][2] == [] and got["reuse"][3] == [{"tool": None, "status": "found"}]
    assert got["session"] == [
        None,
        {"open": True, "steps": 0, "rewound_to": None},
        {"open": True, "steps": 2, "rewound_to": None},
        {"open": True, "steps": 2, "rewound_to": 1},
        {"open": False, "steps": 2, "rewound_to": 1},
    ]
    assert got["software_room"] == [True, True, False, True]


def test_markup_in_a_beat_is_carried_as_text_and_nothing_else() -> None:
    stage = load_sample()
    hostile = '<img src=x onerror="alert(1)">'
    forge = act_of(stage, "forge")
    forge["beats"][1]["text"] = hostile
    forge["beats"][1]["label"] = hostile
    got = run_model(
        """
        const tl = model.build(stage, 'forge');
        const s = model.stateAt(tl, beat(tl, 'forge-002').end_ms, []);
        const say = s.chat.find((c) => c.id === 'forge-002');
        const json = JSON.stringify(s);
        return { text: say.text, label: tl.byId['forge-002'].label, kind: say.kind, serial: JSON.parse(json).chat[1].text,
                 has_function: Object.values(s).some((v) => typeof v === 'function') };
        """,
        stage,
    )
    assert got == {"text": hostile, "label": hostile, "kind": "say", "serial": hostile, "has_function": False}


def test_it_works_on_the_real_stage_json_for_all_four_acts() -> None:
    if not REAL_STAGE.exists():
        pytest.skip("site/data/stage.json does not exist yet (S14 creates it)")
    real = json.loads(REAL_STAGE.read_text(encoding="utf-8"))
    got = run_model(
        """
        const out = {};
        for (const { id } of model.acts(stage)) {
          const tl = model.build(stage, id);
          const ts = times(tl, 300);
          const states = ts.map((t) => model.stateAt(tl, t, []));
          const counts = states.map((s) => s.ledger.count);
          const total = tl.beats.reduce((n, b) => n + b.events.length, 0);
          const g5 = [...new Set(states.map((s) => s.gates.G5.state))].sort();
          const g6 = tl.beats.filter((b) => b.kind === 'gate' && b.gate === 'G6');
          const reads = g6.map((b) => [b.room.decoy_reads, model.stateAt(tl, b.end_ms, []).room.reads_shown]);
          out[id] = {
            sorted: counts.every((c, i) => i === 0 || c >= counts[i - 1]), full: counts[counts.length - 1] === total,
            g5, reads, ended: states[states.length - 1].phase, idle: states[0].phase,
            waits: tl.holds.every((h) => model.stateAt(tl, h.at_ms, []).operator.waiting === true),
            released: tl.holds.every((h) => model.stateAt(tl, h.at_ms, [h.beat_id]).operator.waiting === false),
            holds: tl.holds.length, same: JSON.stringify(model.stateAt(tl, 1234, [])) === JSON.stringify(model.stateAt(model.build(stage, id), 1234, [])),
          };
        }
        out.acts = model.acts(stage).map((a) => a.id);
        return out;
        """,
        real,
    )
    assert got["acts"] == ACT_IDS
    for act_id in ACT_IDS:
        found = got[act_id]
        assert found["sorted"] and found["full"] and found["same"], act_id
        assert found["idle"] == "idle" and found["ended"] == "ended", act_id
        assert "passed" not in found["g5"], act_id  # G5 is skipped in the committed recording (H2)
        assert all(shown == total for total, shown in found["reads"]), act_id
        assert found["waits"] and found["released"], act_id
    assert any(total == 3 for total, _ in got["attack"]["reads"])  # the hostile tool touched three decoys


def test_the_module_has_no_dom_clock_or_random() -> None:
    source = (STAGE_JS_DIR / MODEL_FILE).read_text(encoding="utf-8")
    code = "\n".join(line for line in source.splitlines() if "window.ToolForgeStage" not in line)
    for forbidden in (
        r"\bdocument\b",
        r"\bwindow\.",
        r"\bDate\b",
        r"Math\.random",
        r"setTimeout",
        r"setInterval",
    ):
        assert not re.search(forbidden, code), forbidden
    for forbidden in (
        r"\bperformance\b",
        r"requestAnimationFrame",
        r"\blocalStorage\b",
        r"\bfetch\b",
        r"\beval\b",
    ):
        assert not re.search(forbidden, code), forbidden
    # Stage rules R1, R5 and R11 for a script: no markup writes, no hex colour, no web address.
    for forbidden in (
        r"innerHTML|outerHTML|insertAdjacentHTML|new Function",
        r"#[0-9a-fA-F]{3,8}\b",
        r"https?:",
    ):
        assert not re.search(forbidden, source), forbidden
    assert "\r" not in source and source.endswith("\n")
    assert source.count("window.ToolForgeStage") == 2  # the namespace line and nothing else
