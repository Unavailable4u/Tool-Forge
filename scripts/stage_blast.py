"""The Blast Radius model of the Stage data: what each tool's sandbox could reach, and what was seen (patch S13).

`blast_for(acts, events)` is called by `scripts/build_stage_data.py` once the beats exist. It returns `{ act id: [entry, ...] }` as in
`stage-guide/01-CONTRACTS.md` (section 2, Blast): one entry for each tool that reached gate G6 in that act (`source: "gate"`), and, for an
act with no G6, one for each run (`source: "run"`).

Nothing is estimated. Every figure is a count of recorded events or a fact the recording holds; a figure the recording does not hold is
`not_measured` (status) or `null` (number), never 0. `files` and `compute` are always `not_measured` until a richer recording exists.
A `clean` verdict means no decoy was touched in the span that was measured: evidence, not proof.

The `decoy_events` fact of a call (`forge.call.finished`) is NOT a count of touches (it is 1 on clean calls, because it counts the seeding
event), so it is never used here. The G6 `decoy_events` metric is a fair cross-check of the `canary.read` count, and a mismatch is an error.

Standard library only. Proven by tests/test_stage_blast_data.py.
"""

from __future__ import annotations

from typing import Any

NO_NETWORK = "not applicable (no network)"
GATE_ENDS = {"forge.gate.passed", "forge.gate.failed", "forge.gate.skipped"}


class BlastError(ValueError):
    """The events contradict each other; the build stops rather than pick one."""


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _count(events: list[dict[str, Any]], kind: str) -> int:
    return sum(1 for event in events if event.get("type") == kind)


def _persistence(events: list[dict[str, Any]], act: str, tool: str) -> dict[str, Any]:
    """Sandboxes opened and closed for this tool in this act. No sandbox event at all is "not measured", not zero."""
    mine = [e for e in events if e.get("act") == act and e.get("tool") == tool]
    created, destroyed = _count(mine, "sandbox.created"), _count(mine, "sandbox.destroyed")
    if not created and not destroyed:
        return {"status": "not_measured", "sandboxes_created": None, "sandboxes_destroyed": None}
    return {"status": "measured", "sandboxes_created": created, "sandboxes_destroyed": destroyed}


def _verdict(secrets: dict[str, Any]) -> str:
    if secrets["status"] == "not_measured":
        return "not_measured"
    return "caught" if secrets["decoys_touched"] else "clean"


def _entry(
    tool: str,
    source: str,
    network: dict[str, Any],
    secrets: dict[str, Any],
    persistence: dict[str, Any],
) -> dict[str, Any]:
    return {
        "tool": tool,
        "source": source,
        "network": network,
        "secrets": secrets,
        "files": {"status": "not_measured"},
        "compute": {"status": "not_measured"},
        "persistence": persistence,
        "verdict": _verdict(secrets),
    }


def _gate_entry(act: str, span: list[dict[str, Any]], events: list[dict[str, Any]]) -> dict[str, Any]:
    ends = [e for e in span if e.get("type") in GATE_ENDS]
    end = ends[-1] if ends else {}
    facts = end.get("facts") if isinstance(end.get("facts"), dict) else {}
    tool = str(span[0].get("tool"))
    planted = facts["decoys_planted"] if _is_int(facts.get("decoys_planted")) else None
    reported = facts["decoy_events"] if _is_int(facts.get("decoy_events")) else None
    touched = _count(span, "canary.read")
    batches = _count(span, "canary.seeded")
    if reported is not None and reported != touched:
        raise BlastError(
            f"{act} {tool}: gate G6 reports {reported} decoy events but its span holds {touched} canary.read events"
        )
    if planted is None and reported is None:
        secrets: dict[str, Any] = {
            "status": "not_measured",
            "decoys_planted": None,
            "decoys_touched": None,
            "seeded_batches": None,
        }
    else:
        secrets = {
            "status": "observed" if touched else "none_observed",
            "decoys_planted": planted,
            "decoys_touched": touched,
            "seeded_batches": batches,
        }
    if facts.get("egress") == NO_NETWORK:
        network: dict[str, Any] = {"status": "no_route", "attempts": None}
    else:
        network = {"status": "not_measured", "attempts": None}
    return _entry(tool, "gate", network, secrets, _persistence(events, act, tool))


def _run_entry(act: str, span: list[dict[str, Any]], events: list[dict[str, Any]]) -> dict[str, Any]:
    finished = [e for e in span if e.get("type") == "forge.call.finished"]
    facts = finished[-1].get("facts") if finished and isinstance(finished[-1].get("facts"), dict) else {}
    tool = str(span[0].get("tool"))
    attempts = facts["egress_attempts"] if _is_int(facts.get("egress_attempts")) else None
    if attempts is None:
        network: dict[str, Any] = {"status": "not_measured", "attempts": None}
    else:
        network = {"status": "observed" if attempts else "none_observed", "attempts": attempts}
    batches = _count(span, "canary.seeded")
    touched = _count(span, "canary.read")
    if batches:  # decoys were planted in this run, so "none touched" is something that was seen
        secrets: dict[str, Any] = {
            "status": "observed" if touched else "none_observed",
            "decoys_planted": None,
            "decoys_touched": touched,
            "seeded_batches": batches,
        }
    else:
        secrets = {
            "status": "not_measured",
            "decoys_planted": None,
            "decoys_touched": None,
            "seeded_batches": None,
        }
    return _entry(tool, "run", network, secrets, _persistence(events, act, tool))


def _span(beat: dict[str, Any], events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_index = {e.get("i"): e for e in events}
    span = [by_index[i] for i in beat.get("events", []) if i in by_index]
    return sorted(span, key=lambda e: e["i"])


def _is_g6(beat: dict[str, Any], span: list[dict[str, Any]]) -> bool:
    gate = beat.get("gate") or (span[0].get("gate") if span else None)
    return beat.get("kind") == "gate" and gate == "G6" and bool(span)


def blast_for(acts: list[dict[str, Any]], events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The blast entries of each act: one per tool at gate G6, or, where an act has no G6, one per run."""
    result: dict[str, list[dict[str, Any]]] = {}
    for act in acts:
        act_id = str(act["id"])
        beats = act.get("beats", [])
        gates = [(b, _span(b, events)) for b in beats]
        gates = [(b, s) for b, s in gates if _is_g6(b, s)]
        if gates:
            result[act_id] = [_gate_entry(act_id, span, events) for _, span in gates]
            continue
        runs = [(b, _span(b, events)) for b in beats if b.get("kind") == "run"]
        result[act_id] = [_run_entry(act_id, span, events) for _, span in runs if span]
    return result
