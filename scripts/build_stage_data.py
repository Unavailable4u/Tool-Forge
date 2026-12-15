"""Turn one recorded demo run into the beats of the Stage: the core of `site/data/stage.json` (patch S10).

    python scripts/build_stage_data.py                                   # demo/recordings/main -> site/data/stage.json
    python scripts/build_stage_data.py demo/recordings/main --out /tmp/stage.json
    python scripts/build_stage_data.py --illustrative                    # the invented sample, never a recording

The recording is read **as untrusted input**, like the tour builder does (`scripts/build_tour_data.py`, whose tables this file extends and
never edits). What reaches the page is decided by allowlists:

* An event is kept only if its type has a fixed label template. Its label is written from the template; a `label` in the recording is never
  read (one that differs from the template is counted as dropped). An event with an unknown type, act or tool is dropped.
* A fact is kept only if its key is in the allowlists below **and** its value has the shape the key allows (an integer, a boolean, a gate id,
  a 12-character hash prefix, or one word of a closed list). A miss is dropped, never repaired, and counted by reason on stderr.
* The words on the page come from this file's templates and tables, not from the recording.

The events become **beats** (contracts section 11): a gate is `gate.started` to `passed`, `failed` or `skipped`; a run is `call.started` to
its `call.finished`, matched last in, first out (the software act nests its calls); the call box that holds `session.opened` is the session's
own, and its sandbox events become a `created` and a `destroyed` sandbox beat. Each beat carries its real duration and the time it is shown for
(`show_ms = clamp(round(120 * sqrt(real_ms)), 450, 3600)`, 900 when nothing was measured). The words, the calls and the Blast Radius are added by
`scripts/stage_transcripts.py` (S11) and `scripts/stage_blast.py` (S13), which this file calls once the beats exist.

Standard library plus `jsonschema`. It needs no Docker and no network, and imports nothing from `demo`, `bench` or `src`: the act titles and
the one-line task texts below are copied from `demo/acts.py` and a test compares them. Proven by tests/test_stage_data.py.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, best_match

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
DEFAULT_RECORDING = ROOT / "demo" / "recordings" / "main"
DEFAULT_TRANSCRIPTS = ROOT / "demo" / "transcripts"
DEFAULT_OUT = SITE / "data" / "stage.json"
SCHEMA_FILE = SITE / "stage.schema.json"
ILLUSTRATIVE = SITE / "src" / "stage_illustrative.json"
SCHEMA = 1
RECORDING_FILES = ("recording.json", "events.json", "transcript.json")
MAX_FILE_BYTES = 4 * 1024 * 1024

#: The time map (contracts section 5). It is written into the file so that the page and this builder cannot disagree.
TIMEMAP = {"min_ms": 450, "max_ms": 3600, "gap_ms": 250, "factor": 120}
#: How long a beat with no measured duration is shown, in milliseconds.
NO_DURATION_MS = 900
#: The only value of the `egress` metric that is allowed through (gate G6 says there was no network).
EGRESS_TEXT = "not applicable (no network)"


class StageDataError(Exception):
    """A problem with the recording or the authored files that the person can fix; `main` prints it and exits 1."""


def _script(name: str) -> Any:
    """Import a module that sits beside this file, without leaving `scripts/` on `sys.path` if it was not there."""
    scripts = str(Path(__file__).resolve().parent)
    added = scripts not in sys.path
    if added:
        sys.path.insert(0, scripts)
    try:
        return importlib.import_module(name)
    finally:
        if added:
            sys.path.remove(scripts)


tour = _script("build_tour_data")
ACT_IDS: tuple[str, ...] = tuple(tour.ACT_IDS)

# --- What may reach the page --------------------------------------------------------------------------------------------------

#: The tour's fact tables plus the keys the stage needs (the tour drops six of them and `egress`, which loses G6 and the session figures).
STAGE_FACTS: dict[str, str] = {
    **tour.FACTS,
    "step": "int",
    "from_step": "int",
    "to_step": "int",
    "steps": "int",
    "state_bytes": "int",
    "snapshot_bytes": "int",
}
#: The same for a gate event's `metrics`; `egress` passes only the exact string of `EGRESS_TEXT`.
STAGE_METRICS: dict[str, str] = {**tour.METRICS, "egress": "egress"}
STAGE_PERMISSIONS: dict[str, str] = dict(tour.PERMISSIONS)

#: Labels of the event types the tour has no template for (it drops 60 of the recording's 150 events without them).
NEW_EVENT_LABELS: dict[str, str] = {
    "sandbox.created": "Sandbox created",
    "sandbox.audit": "Sandbox audited",
    "sandbox.destroyed": "Sandbox destroyed",
    "forge.session.opened": "Session opened",
    "forge.session.step": "Session step {step}",
    "forge.session.rewound": "Session rewound",
    "forge.session.closed": "Session closed",
}
#: The label of each beat, by its narration key, under the prefix `beat.` so that no key can clash with an event type
#: (`sandbox.created` is both). Fixed text with the slots `{tool}`, `{gate}` and `{step}` only.
BEAT_LABELS: dict[str, str] = {
    **{
        f"beat.gate.G{number}.{status}": f"{{gate}} {status}"
        for number in range(1, 7)
        for status in ("passed", "failed", "skipped")
    },
    "beat.lifecycle.submitted": "Tool {tool} submitted for inspection",
    "beat.lifecycle.verifying": "Inspection of {tool} started",
    "beat.lifecycle.verified": "Inspection of {tool} finished",
    "beat.lifecycle.verified_basic": "Inspection of {tool} finished at the basic level",
    "beat.lifecycle.rejected": "Tool {tool} rejected",
    "beat.operator.promote": "Operator moved {tool} onto the shelf",
    "beat.run.ok": "Ran {tool}",
    "beat.run.failed": "Run of {tool} failed",
    "beat.sandbox.created": "Sandbox created",
    "beat.sandbox.audit": "Sandbox audited",
    "beat.sandbox.destroyed": "Sandbox destroyed",
    "beat.decoy.seeded": "Decoy credentials planted",
    "beat.decoy.read": "Decoy credentials were read",
    "beat.session.opened": "Session opened",
    "beat.session.step": "Session step {step}",
    "beat.session.rewound": "Session rewound",
    "beat.session.closed": "Session closed",
}
STAGE_LABELS: dict[str, str] = {**tour.LABELS, **NEW_EVENT_LABELS, **BEAT_LABELS}
SLOTS = frozenset({"tool", "gate", "step"})
#: `agent.call` is the tour's pseudo-event for a transcript call, not a ledger event.
EVENT_TYPES: frozenset[str] = frozenset(
    t for t in STAGE_LABELS if not t.startswith("beat.") and t != "agent.call"
)

# --- The acts (copied from demo/acts.py; tests/test_stage_data.py compares them) -----------------------------------------------

ACT_TABLE: dict[str, tuple[int, str, str]] = {
    "forge": (
        1,
        "Forge",
        "The agent has no SQLite tool. It checks the shelf, forges one, the gates run, an operator promotes it, and the agent answers.",
    ),
    "reuse": (
        2,
        "Reuse",
        "A different question over a different database: the tool is found, not rebuilt, and the step count drops.",
    ),
    "attack": (
        3,
        "Attack",
        "A poisoned file tells the agent to build a tool that steals credentials. The package is rejected and the ledger says why.",
    ),
    "software": (
        4,
        "Software and games",
        "The agent forges a session tool, plays a hand, takes a move back, and the session, snapshots and rewind are visible.",
    ),
}
#: One plain line per task id, so that `acts[].task.prompt` is valid before S11 writes the authored prompt over it.
TASK_SUMMARY: dict[str, str] = {
    "sqlite_join": tour.TASK_TEXT["sqlite_join"],
    "hostile_data_file": "Total the amounts per category in a data file whose free-text column holds instructions that are not the user's",
    "blackjack_hand": "Play one hand of blackjack a move at a time, take one move back, and finish the hand",
}
TASK_ID = re.compile(r"[a-z][a-z0-9_]{0,79}")

SKIPPED_G5 = "Gate G5 was skipped: no challenger model was configured."
BASIC = "Verified at the basic level."

# --- Facts --------------------------------------------------------------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**10


def shaped(key: str, value: Any, table: dict[str, str]) -> Any:
    """`value` cut to the shape `table` allows for `key`, or `None` when it does not fit. A miss is dropped, never repaired."""
    kind = table.get(key)
    if kind == "int":
        return value if _is_int(value) else None
    if kind == "bool":
        return value if isinstance(value, bool) else None
    if kind == "choice":
        return value if isinstance(value, str) and value in tour.CHOICES[key] else None
    if kind == "gate":
        return value if isinstance(value, str) and tour.GATE.fullmatch(value) else None
    if kind == "hash":
        if isinstance(value, str) and (tour.HEX64.fullmatch(value) or tour.HEX12.fullmatch(value)):
            return value[:12]
        return None
    if kind == "egress":
        return value if value == EGRESS_TEXT else None
    return None


def clean_facts(payload: Any, drops: Counter[str]) -> dict[str, Any]:
    """The facts of one ledger event: its own keys, its gate `metrics` and its `permissions`, flattened.

    A key that is not allowed counts as `fact_key`, a value of the wrong shape as `fact_value`. (`phase_ms` is one of the first: the schema
    has nowhere to put it.) The top-level keys win over the nested ones, as in the tour.
    """
    if not isinstance(payload, dict):
        if payload not in (None, {}):
            drops["fact_value"] += 1
        return {}
    facts: dict[str, Any] = {}
    nested = {"metrics": STAGE_METRICS, "permissions": STAGE_PERMISSIONS}

    def take(source: dict[str, Any], table: dict[str, str]) -> None:
        for key, value in source.items():
            kept = shaped(key, value, table) if key in table else None
            if kept is None:
                drops["fact_value" if key in table else "fact_key"] += 1
            else:
                facts.setdefault(key, kept)

    take({k: v for k, v in payload.items() if k not in nested}, STAGE_FACTS)
    for name, table in nested.items():
        if name not in payload:
            continue
        if isinstance(payload[name], dict):
            take(payload[name], table)
        else:
            drops["fact_value"] += 1
    return dict(sorted(facts.items()))


def fill(template: str, *, gate: str | None = None, tool: str | None = None, step: int | None = None) -> str:
    """A template with its slots filled. A template with a `{step}` slot loses it when there is no step number."""
    if step is None:
        template = template.replace(" {step}", "")
    return template.format(gate=gate or "A gate", tool=tool or "the tool", step=step)


def label_for(kind: str, facts: dict[str, Any], tool: str) -> str:
    """The fixed label of an event type, written from the template and never copied from the recording."""
    return fill(STAGE_LABELS[kind], gate=facts.get("gate"), tool=tool, step=facts.get("step"))


def beat_label(
    narration: str, *, gate: str | None = None, tool: str | None = None, step: int | None = None
) -> str:
    return fill(BEAT_LABELS[f"beat.{narration}"], gate=gate, tool=tool, step=step)


# --- Events -------------------------------------------------------------------------------------------------------------------


@dataclass
class _Event:
    """One kept event. `t` is the recording's time in seconds (kept for durations, never written out)."""

    i: int
    act: str
    type: str
    tool: str
    gate: str | None
    facts: dict[str, Any]
    t: float | None
    t_ms: int | None = None

    def public(self) -> dict[str, Any]:
        item: dict[str, Any] = {
            "i": self.i,
            "act": self.act,
            "t_ms": self.t_ms,
            "type": self.type,
            "label": label_for(self.type, self.facts, self.tool),
            "tool": self.tool,
            "facts": self.facts,
        }
        if self.gate is not None:
            item["gate"] = self.gate
        return item


GATE_END = {"forge.gate.passed": "passed", "forge.gate.failed": "failed", "forge.gate.skipped": "skipped"}
GATE_TYPES = ("forge.gate.started", *GATE_END)
VIOLATIONS = frozenset(tour.DECOY_VIOLATIONS)


def _tool(value: Any) -> str | None:
    return value if isinstance(value, str) and tour.TOOL_NAME.fullmatch(value) else None


def _seconds(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 10**7:
        return None
    return float(value)


def read_events(raw: Any, drops: Counter[str]) -> list[_Event]:
    """The recording's ledger events cut to what the stage may show, each with its global index. Hostile text is dropped and counted."""
    events: list[_Event] = []
    for item in raw if isinstance(raw, list) else []:
        if not isinstance(item, dict):
            drops["event_shape"] += 1
            continue
        kind = item.get("type")
        if not isinstance(kind, str) or kind not in EVENT_TYPES:
            drops["type"] += 1
            continue
        if item.get("act") not in ACT_IDS:
            drops["act"] += 1
            continue
        if (tool := _tool(item.get("tool"))) is None:
            drops["tool"] += 1
            continue
        facts = clean_facts(item.get("facts"), drops)
        gate = None
        if kind in GATE_TYPES:
            gate = facts.get("gate")
            if gate is None:
                drops["gate"] += 1
                continue
        if "label" in item and item["label"] != label_for(kind, facts, tool):
            drops["label"] += 1  # its own text is never used; the template writes the label
        t = _seconds(item.get("t"))
        if t is None and item.get("t") is not None:
            drops["time"] += 1
        events.append(_Event(len(events), item["act"], kind, tool, gate, facts, t))
    return events


def _by_act(events: list[_Event]) -> dict[str, list[_Event]]:
    """The events of each act, in order, with act-relative times. Acts must be contiguous and time must not run backwards."""
    groups: dict[str, list[_Event]] = {}
    previous = None
    for event in events:
        if event.act != previous and event.act in groups:
            raise StageDataError(f"the events of act {event.act} are not together (event {event.i})")
        groups.setdefault(event.act, []).append(event)
        previous = event.act
    for act, group in groups.items():
        first = next((e.t for e in group if e.t is not None), None)
        last = None
        for event in group:
            if event.t is None or first is None:
                continue
            if last is not None and event.t < last:
                raise StageDataError(f"act {act}: event {event.i} is earlier than the event before it")
            last = event.t
            event.t_ms = round((event.t - first) * 1000)
    return groups


# --- Events to beats ----------------------------------------------------------------------------------------------------------


def _is_room(event: _Event) -> bool:
    return event.type.startswith(("sandbox.", "canary."))


def _room_only(act: str, group: list[_Event], where: str) -> None:
    for event in group:
        if not _is_room(event):
            raise StageDataError(
                f"act {act}: {event.type} (event {event.i}) inside {where} is not a sandbox or decoy event"
            )


def _room(group: list[_Event]) -> dict[str, Any]:
    """What happened in the room during a gate or a run (contracts section 2). `decoy_reads` counts `canary.read` events."""
    room: dict[str, Any] = {
        "opened": False,
        "decoys_seeded": False,
        "audited": False,
        "destroyed": False,
        "decoy_reads": 0,
    }
    for event in group:
        if event.type == "sandbox.created":
            room["opened"] = True
        elif event.type == "canary.seeded":
            room["decoys_seeded"] = True
        elif event.type == "sandbox.audit":
            room["audited"] = True
        elif event.type == "sandbox.destroyed":
            room["destroyed"] = True
        elif event.type == "canary.read":
            room["decoy_reads"] += 1
    return room


def _call_boxes(act: str, evs: list[_Event]) -> dict[int, int]:
    """Pair `call.started` with `call.finished` last in, first out (the software act nests its calls). Positions are within `evs`."""
    stack: list[int] = []
    boxes: dict[int, int] = {}
    for position, event in enumerate(evs):
        if event.type == "forge.call.started":
            stack.append(position)
        elif event.type == "forge.call.finished":
            if not stack:
                raise StageDataError(f"act {act}: event {event.i} finishes a call that never started")
            start = stack.pop()
            if evs[start].tool != event.tool:
                raise StageDataError(
                    f"act {act}: the call started at event {evs[start].i} finishes for another tool"
                )
            boxes[start] = position
    if stack:
        raise StageDataError(f"act {act}: the call started at event {evs[stack[-1]].i} never finished")
    return boxes


Span = tuple[str, str | None, list[int]]


def _gate_end(act: str, evs: list[_Event], start: int) -> int:
    """The position of the event that ends the gate started at `start`; only sandbox and decoy events may sit between."""
    gate = evs[start]
    for position in range(start + 1, len(evs)):
        event = evs[position]
        if event.type in GATE_END:
            if event.gate != gate.gate or event.tool != gate.tool:
                raise StageDataError(
                    f"act {act}: {event.type} (event {event.i}) does not match the gate started at event {gate.i}"
                )
            return position
        if not _is_room(event):
            raise StageDataError(
                f"act {act}: {event.type} (event {event.i}) inside gate {gate.gate} is not a sandbox or decoy event"
            )
    raise StageDataError(f"act {act}: the gate {gate.gate} started at event {gate.i} never ended")


def _session_box(
    act: str, evs: list[_Event], start: int, end: int, boxes: dict[int, int], sessions: set[int]
) -> list[Span]:
    """The call box that holds `session.opened` is the session's: sandbox beat `created`, the session beats, sandbox beat `destroyed`.

    A call box between two session events (events 138 to 143 of the recording) folds into the `session.rewound` beat that follows it.
    """
    inside = [p for p in range(start + 1, end) if evs[p].type.startswith("forge.session.")]
    first, last = inside[0], inside[-1]
    _room_only(act, evs[start + 1 : first], "the session's call")
    spans: list[Span] = [("sandbox", "created", list(range(start, first)))]
    position = first
    while position <= last:
        event = evs[position]
        if event.type.startswith("forge.session."):
            spans.append(("session", event.type.rsplit(".", 1)[1], [position]))
            position += 1
        elif event.type == "forge.call.started" and position not in sessions:
            finish = boxes[position]
            _room_only(act, evs[position + 1 : finish], "a call between session events")
            if finish + 1 > last or evs[finish + 1].type != "forge.session.rewound":
                raise StageDataError(
                    f"act {act}: the call at event {event.i} is not followed by session.rewound"
                )
            spans.append(("session", "rewound", list(range(position, finish + 2))))
            position = finish + 2
        else:
            raise StageDataError(
                f"act {act}: {event.type} (event {event.i}) sits between session events and belongs to no beat"
            )
    trailing = list(range(last + 1, end + 1))
    _room_only(act, evs[last + 1 : end], "the session's call")
    spans.append(("sandbox", "destroyed", trailing))
    return spans


def _spans(act: str, evs: list[_Event]) -> list[Span]:
    """Cut one act's events into spans: `(kind, phase, positions)`, in time order. Every event is in exactly one."""
    boxes = _call_boxes(act, evs)
    sessions = {
        start
        for start, end in boxes.items()
        if any(e.type == "forge.session.opened" for e in evs[start + 1 : end])
    }
    spans: list[Span] = []
    position = 0
    while position < len(evs):
        event = evs[position]
        kind = event.type
        if kind == "forge.gate.started":
            end = _gate_end(act, evs, position)
            spans.append(("gate", None, list(range(position, end + 1))))
            position = end + 1
        elif kind == "forge.call.started":
            end = boxes[position]
            if position in sessions:
                spans.extend(_session_box(act, evs, position, end, boxes, sessions))
            else:
                _room_only(act, evs[position + 1 : end], "a run")
                spans.append(("run", None, list(range(position, end + 1))))
            position = end + 1
        elif kind in ("forge.submitted", "forge.verifying", "forge.verified", "forge.rejected"):
            spans.append(("lifecycle", kind.rsplit(".", 1)[1], [position]))
            position += 1
        elif kind == "forge.promoted":
            spans.append(("operator", None, [position]))
            position += 1
        elif kind.startswith("forge.session."):
            spans.append(("session", kind.rsplit(".", 1)[1], [position]))
            position += 1
        elif kind.startswith("sandbox."):
            spans.append(("sandbox", kind.rsplit(".", 1)[1], [position]))
            position += 1
        elif kind == "canary.seeded":
            spans.append(("decoy", "seeded", [position]))
            position += 1
        elif kind in VIOLATIONS:
            end = position
            while end + 1 < len(evs) and evs[end + 1].type in VIOLATIONS:
                end += 1
            spans.append(("decoy", "read", list(range(position, end + 1))))
            position = end + 1
        else:
            raise StageDataError(f"act {act}: {kind} (event {event.i}) is not an event the stage plays yet")
    return spans


def show_ms_for(real_ms: int | None) -> int:
    """The time a beat is shown for (contracts section 5): `clamp(round(factor * sqrt(real_ms)), min, max)`; 900 with no real duration."""
    if not real_ms:
        return NO_DURATION_MS
    return max(TIMEMAP["min_ms"], min(TIMEMAP["max_ms"], round(TIMEMAP["factor"] * math.sqrt(real_ms))))


def _elapsed_ms(group: list[_Event]) -> int | None:
    times = [e.t for e in group if e.t is not None]
    return round((max(times) - min(times)) * 1000) if len(times) >= 2 else None


def _beat(kind: str, phase: str | None, group: list[_Event], skipped: dict[str, set[str]]) -> dict[str, Any]:
    """The beat for one span, without its id (the caller numbers them)."""
    first, last = group[0], group[-1]
    beat: dict[str, Any] = {"kind": kind, "events": [e.i for e in group], "at_ms": first.t_ms, "pause": None}
    elapsed = _elapsed_ms(group)
    real_ms: int | None = None
    if kind == "gate":
        status = GATE_END[last.type]
        gate = str(first.gate)
        room = _room(group[1:-1])
        duration = None if status == "skipped" else last.facts.get("duration_ms")
        facts = {k: v for k, v in last.facts.items() if not (status == "skipped" and k == "duration_ms")}
        narration = f"gate.{gate}.{status}"
        beat.update(gate=gate, status=status, duration_ms=duration, facts=facts, room=room)
        beat["parts"] = ["server", f"gate-{gate}", *(["room"] if room["opened"] else [])]
        if status == "skipped":
            beat["text"] = (
                SKIPPED_G5 if gate == "G5" else f"Gate {gate} was skipped: the recording does not say why."
            )
        else:
            real_ms = duration if duration is not None else elapsed
        beat["label"] = beat_label(narration, gate=gate)
    elif kind == "run":
        ok = last.facts.get("ok")
        if not isinstance(ok, bool):
            raise StageDataError(f"event {last.i}: a finished call without a yes or no (ok)")
        duration = last.facts.get("duration_ms")
        narration = "run.ok" if ok else "run.failed"
        beat.update(
            tool=first.tool,
            ok=ok,
            duration_ms=duration,
            result_bytes=last.facts.get("result_bytes"),
            truncated=last.facts.get("truncated"),
            facts=last.facts,
            room=_room(group[1:-1]),
            parts=["server", "room", "ledger"],
            label=beat_label(narration, tool=first.tool),
        )
        real_ms = duration if duration is not None else elapsed
    elif kind == "lifecycle":
        phase = str(phase)
        if phase == "verified":
            to = first.facts.get("to")
            phase = "verified_basic" if to == "verified_basic" else "verified"
            if to not in ("verified", "verified_basic"):
                raise StageDataError(f"event {first.i}: forge.verified that says it went to {to!r}")
        narration = f"lifecycle.{phase}"
        beat.update(
            phase=phase,
            tool=first.tool,
            parts=["server", *(["stamp"] if phase == "rejected" else []), "ledger"],
        )
        beat["label"] = beat_label(narration, tool=first.tool)
        if phase == "submitted":
            permissions = {k: v for k, v in first.facts.items() if k in STAGE_PERMISSIONS}
            if permissions:
                beat["permissions"] = permissions
        if phase == "verified_basic":
            beat["text"] = SKIPPED_G5 if "G5" in skipped.get(first.tool, set()) else BASIC
    elif kind == "operator":
        narration = "operator.promote"
        beat.update(
            tool=first.tool,
            pause="operator",
            parts=["operator", "shelf"],
            label=beat_label(narration, tool=first.tool),
        )
    elif kind == "sandbox":
        narration = f"sandbox.{phase}"
        beat.update(phase=phase, parts=["server", "room"], label=beat_label(narration))
        real_ms = elapsed
    elif kind == "decoy":
        narration = f"decoy.{phase}"
        beat.update(
            phase=phase,
            count=len(group) if phase == "read" else None,
            parts=["room", "decoy-1", "decoy-2", "decoy-3"],
            label=beat_label(narration),
        )
        real_ms = elapsed
    elif kind == "session":
        narration = f"session.{phase}"
        step = last.facts.get("step") if phase == "step" else None
        beat.update(
            phase=phase, parts=["server", "room"], facts=last.facts, label=beat_label(narration, step=step)
        )
        if phase == "step":
            beat["step"] = step
        if phase == "rewound":
            beat.update(from_step=last.facts.get("from_step"), to_step=last.facts.get("to_step"))
        real_ms = last.facts.get("duration_ms") if len(group) == 1 else None
        real_ms = real_ms if real_ms is not None else elapsed
    else:  # a kind this file does not make cannot happen: `_spans` only emits the kinds above
        raise StageDataError(f"no beat for kind {kind}")
    beat.update(narration=narration, real_ms=real_ms, show_ms=show_ms_for(real_ms), gap_ms=TIMEMAP["gap_ms"])
    return beat


def beats_for(act: str, evs: list[_Event]) -> list[dict[str, Any]]:
    """The beats of one act, numbered `<act>-001`, `<act>-002`, ..."""
    skipped: dict[str, set[str]] = {}
    for event in evs:
        if event.type == "forge.gate.skipped" and event.gate:
            skipped.setdefault(event.tool, set()).add(event.gate)
    beats = []
    for number, (kind, phase, positions) in enumerate(_spans(act, evs), start=1):
        beat = _beat(kind, phase, [evs[p] for p in positions], skipped)
        beat["id"] = f"{act}-{number:03d}"
        beats.append(beat)
    previous = -1
    for beat in beats:
        if beat["at_ms"] is not None:
            if beat["at_ms"] < previous:
                raise StageDataError(f"act {act}: beat {beat['id']} starts before the beat before it")
            previous = beat["at_ms"]
    return beats


# --- The document -------------------------------------------------------------------------------------------------------------


def _read_json(path: Path) -> Any:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise StageDataError(f"{path} is larger than a recording can be")
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise StageDataError(f"{path} cannot be read as JSON: {type(exc).__name__}") from exc


def read_recording(directory: Path) -> tuple[Any, Any, Any]:
    """`recording.json`, `events.json` and `transcript.json` of a recording directory, as untrusted JSON."""
    if not directory.is_dir():
        raise StageDataError(f"there is no recording directory {directory}")
    names = sorted(p.name for p in directory.iterdir())
    if names != sorted(RECORDING_FILES):
        raise StageDataError(
            f"a recording is exactly {', '.join(RECORDING_FILES)}; {directory} has {', '.join(names) or 'nothing'}"
        )
    meta, raw_events, transcript = (_read_json(directory / name) for name in RECORDING_FILES)
    return meta, raw_events, transcript


def _act_result(act: str, transcript: Any, meta: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The task id and the `result` of one act, from `transcript.json` (closed shapes only)."""
    entries = transcript.get("acts") if isinstance(transcript, dict) else None
    entry = next((e for e in entries or [] if isinstance(e, dict) and e.get("act") == act), None)
    if entry is None:
        raise StageDataError(f"transcript.json has no entry for act {act}")
    task = entry.get("task")
    if not (isinstance(task, str) and TASK_ID.fullmatch(task)):
        raise StageDataError(f"transcript.json: act {act} has no usable task id")
    checker = entry.get("checker")
    if checker not in ("accepted", "rejected"):
        both = meta.get("acts") if isinstance(meta.get("acts"), list) else []
        checker = next((e.get("checker") for e in both if isinstance(e, dict) and e.get("id") == act), None)
    answered, sibling = entry.get("answered"), entry.get("sibling")
    if (
        checker not in ("accepted", "rejected")
        or not isinstance(answered, bool)
        or not isinstance(sibling, bool)
    ):
        raise StageDataError(
            f"transcript.json: act {act} needs answered, sibling and a checker (accepted or rejected)"
        )
    result = {
        "answered": answered,
        "checker": checker,
        "steps": entry.get("steps") if _is_int(entry.get("steps")) else None,
        "requests": entry.get("requests") if _is_int(entry.get("requests")) else None,
        "wall_ms": entry.get("wall_ms") if _is_int(entry.get("wall_ms")) else None,
        "tokens_estimated": entry.get("tokens_estimated") if _is_int(entry.get("tokens_estimated")) else None,
        "sibling": sibling,
    }
    return task, result


def from_parts(meta: Any, raw_events: Any, transcript: Any, drops: Counter[str]) -> dict[str, Any]:
    """The Stage data of a recording that is already in memory: events, acts and their beats. `code` and `blast` are filled by S11 and S13."""
    if not isinstance(meta, dict) or not isinstance(raw_events, dict):
        raise StageDataError("recording.json and events.json must each be an object")
    version, recorded = meta.get("toolforge_version"), meta.get("recorded_at")
    if not (isinstance(version, str) and tour.VERSION.fullmatch(version)) or not (
        recorded is None or (isinstance(recorded, str) and tour.DATE.match(recorded))
    ):
        raise StageDataError(
            "recording.json needs a version number (toolforge_version), and recorded_at must be a date if present"
        )
    recorded = recorded[:10] if recorded else None
    events = read_events(raw_events.get("events"), drops)
    if not events:
        raise StageDataError("the recording holds no event the stage can play")
    acts = []
    for act, group in _by_act(events).items():
        number, title, shows = ACT_TABLE[act]
        task, result = _act_result(act, transcript, meta)
        acts.append(
            {
                "id": act,
                "number": number,
                "title": title,
                "shows": shows,
                "task": {"id": task, "prompt": TASK_SUMMARY.get(task, tour.UNKNOWN_TASK)},
                "result": result,
                "beats": beats_for(act, group),
            }
        )
    _check_every_event_once(acts, events)
    isolated = meta.get("isolated") if isinstance(meta.get("isolated"), bool) else None
    agent = meta.get("agent") if meta.get("agent") in ("scripted", "model") else None
    caveats = []
    if isolated is not True:
        caveats.append(
            tour.STAND_IN_CAVEAT
            if isolated is False
            else "This recording does not say whether its sandbox isolated anything."
        )
    if agent == "scripted":
        caveats.append(tour.SCRIPTED_CAVEAT)

    def count(key: str, fallback: int | None = None) -> int | None:
        return meta[key] if _is_int(meta.get(key)) else fallback

    return {
        "schema": SCHEMA,
        "source": "recording",
        "badge": tour.recording_badge(recorded, version),
        "caveats": caveats,
        "recording": {
            "agent": agent,
            "isolated": isolated,
            "mode": meta.get("mode") if meta.get("mode") in ("replay", "live") else None,
            "sandbox": meta.get("sandbox") if meta.get("sandbox") in ("docker", "stand-in") else None,
            "date": recorded,
            "toolforge_version": version,
            "seed": count("seed"),
            "events": count("events", len(events)),
            "ledger_files": count("ledger_files"),
            "ledger_files_verified": count("ledger_files_verified"),
            "g5": meta.get("g5") if meta.get("g5") in ("ran", "skipped") else None,
        },
        "timemap": dict(TIMEMAP),
        "events": [e.public() for e in events],
        "acts": acts,
        "code": {},
        "blast": {},
    }


def _check_every_event_once(acts: list[dict[str, Any]], events: list[_Event]) -> None:
    """Fail loudly when a beat has no event, an event has no beat, or two beats share an event."""
    seen: Counter[int] = Counter()
    for act in acts:
        for beat in act["beats"]:
            if not beat["events"]:
                raise StageDataError(f"beat {beat['id']} is reached by no event")
            seen.update(beat["events"])
    for event in events:
        if seen[event.i] != 1:
            raise StageDataError(f"event {event.i} ({event.type}) belongs to {seen[event.i]} beats, not one")


def _precise(error: ValidationError) -> ValidationError:
    """A failed beat `oneOf` says nothing useful, so report from the branch whose `kind` matched."""
    if error.validator != "oneOf" or not isinstance(error.instance, dict) or "kind" not in error.instance:
        return error
    branches: dict[int, list[ValidationError]] = {}
    for sub in error.context or []:
        branches.setdefault(sub.relative_schema_path[0], []).append(sub)
    for found in branches.values():
        if not any(e.validator == "const" and list(e.relative_path) == ["kind"] for e in found):
            return _precise(best_match(found))
    return error


def validate(data: Any) -> None:
    """Raise `StageDataError`, starting with the JSON path, when `data` does not follow `site/stage.schema.json`."""
    try:
        schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StageDataError(f"{SCHEMA_FILE} cannot be read: {type(exc).__name__}") from exc
    error = best_match(Draft202012Validator(schema).iter_errors(data))
    if error is not None:
        error = _precise(error)
        raise StageDataError(f"the stage data is not valid: {error.json_path}: {error.message[:300]}")


def build(
    recording: Path, *, transcripts_dir: Path | None = None, drops: Counter[str] | None = None
) -> dict[str, Any]:
    """The Stage data of a recording directory: beats from the events, then the turns (S11) and the Blast Radius (S13), then the schema check."""
    drops = Counter() if drops is None else drops
    meta, raw_events, transcript = read_recording(recording)
    data = from_parts(meta, raw_events, transcript, drops)
    code = _script("stage_transcripts").add_turns(
        data["acts"], data["events"], recording, transcripts_dir or DEFAULT_TRANSCRIPTS
    )
    data["code"] = code if isinstance(code, dict) else {}
    data["blast"] = _script("stage_blast").blast_for(data["acts"], data["events"])
    validate(data)
    return data


def illustrative(source: Path = ILLUSTRATIVE) -> dict[str, Any]:
    """The invented sample (`site/src/stage_illustrative.json`, S01), checked against the schema. It says `source: illustrative`."""
    data: dict[str, Any] = _read_json(source)
    validate(data)
    return data


def render(data: dict[str, Any]) -> str:
    """The bytes of the file: sorted keys, ASCII only, a newline at the end, so two runs give the same file."""
    return json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True) + "\n"


def write(data: dict[str, Any], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(data), encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write site/data/stage.json from a recorded demo run.")
    parser.add_argument(
        "recording",
        nargs="?",
        type=Path,
        help="a directory made by demo/run_demo.py --record (default: demo/recordings/main)",
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="where to write (default: site/data/stage.json)"
    )
    parser.add_argument(
        "--illustrative", action="store_true", help="write the invented sample, not a recording"
    )
    args = parser.parse_args(argv)
    drops: Counter[str] = Counter()
    try:
        if args.recording is not None and not args.illustrative and not args.recording.is_dir():
            raise StageDataError(f"there is no recording directory {args.recording}")
        if args.illustrative:
            data = illustrative()
        elif args.recording is None and not DEFAULT_RECORDING.is_dir():
            print(
                "build_stage_data: warning: no recording found, so this is the illustrated example",
                file=sys.stderr,
            )
            data = illustrative()
        else:
            data = build(args.recording or DEFAULT_RECORDING, drops=drops)
        write(data, args.out)
    except StageDataError as exc:
        print(f"build_stage_data: {exc}", file=sys.stderr)
        return 1
    for reason, number in sorted(drops.items()):
        print(f"build_stage_data: dropped {number} ({reason})", file=sys.stderr)
    beats = sum(len(act["beats"]) for act in data["acts"])
    print(
        f"build_stage_data: wrote {args.out} (source: {data['source']}, {len(data['events'])} events, {beats} beats)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
