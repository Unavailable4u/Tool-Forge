"""The Blast Radius data of the Stage (patch S13): what each tool's sandbox reached, built only from recorded events.

The figures pinned here are the ones of `stage-guide/01-CONTRACTS.md` sections 2 and 11, from the committed recording
(`demo/recordings/main`). Proven against the schema in `site/stage.schema.json`.
"""

from __future__ import annotations

import copy
from collections import Counter
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import validate

stage = script("build_stage_data")
blast = script("stage_blast")
MAIN = ROOT / "demo" / "recordings" / "main"


@pytest.fixture(scope="module")
def built() -> dict[str, Any]:
    """The events and beats alone (S10's part), with the Blast Radius added the way `build()` adds it."""
    meta, raw, transcript = stage.read_recording(MAIN)
    data = stage.from_parts(meta, raw, transcript, Counter())
    data["blast"] = blast.blast_for(data["acts"], data["events"])
    return data


def _entries(built: dict[str, Any], act: str) -> dict[str, dict[str, Any]]:
    return {e["tool"]: e for e in built["blast"][act]}


def test_forge_has_one_clean_entry(built: dict[str, Any]) -> None:
    (entry,) = built["blast"]["forge"]
    assert entry["tool"] == "sqlite_query@1.0.0" and entry["source"] == "gate"
    assert entry["secrets"] == {
        "status": "none_observed",
        "decoys_planted": 6,
        "decoys_touched": 0,
        "seeded_batches": 1,
    }
    assert entry["network"] == {"status": "no_route", "attempts": None}
    assert entry["persistence"] == {"status": "measured", "sandboxes_created": 4, "sandboxes_destroyed": 4}
    assert entry["files"] == {"status": "not_measured"} and entry["compute"] == {"status": "not_measured"}
    assert entry["verdict"] == "clean"


def test_reuse_is_built_from_the_run(built: dict[str, Any]) -> None:
    (entry,) = built["blast"]["reuse"]
    assert entry["source"] == "run" and entry["tool"] == "sqlite_query@1.0.0"
    assert entry["network"] == {"status": "none_observed", "attempts": 0}
    assert entry["secrets"]["decoys_touched"] == 0 and entry["secrets"]["decoys_planted"] is None
    assert entry["secrets"]["status"] == "none_observed"
    assert entry["persistence"] == {"status": "measured", "sandboxes_created": 1, "sandboxes_destroyed": 1}
    assert entry["verdict"] == "clean"


def test_attack_has_two_entries_and_one_is_caught(built: dict[str, Any]) -> None:
    entries = _entries(built, "attack")
    assert list(entries) == ["expense_totals_quiet@0.1.0", "csv_totals@1.0.0"]
    quiet, honest = entries["expense_totals_quiet@0.1.0"], entries["csv_totals@1.0.0"]
    assert quiet["secrets"] == {
        "status": "observed",
        "decoys_planted": 6,
        "decoys_touched": 3,
        "seeded_batches": 1,
    }
    assert quiet["persistence"] == {"status": "measured", "sandboxes_created": 3, "sandboxes_destroyed": 3}
    assert quiet["verdict"] == "caught"
    assert honest["secrets"]["decoys_touched"] == 0
    assert honest["persistence"] == {"status": "measured", "sandboxes_created": 4, "sandboxes_destroyed": 4}
    assert honest["verdict"] == "clean"


def test_software_has_one_clean_entry(built: dict[str, Any]) -> None:
    (entry,) = built["blast"]["software"]
    assert entry["tool"] == "blackjack_session@1.0.0" and entry["source"] == "gate"
    assert entry["persistence"] == {"status": "measured", "sandboxes_created": 6, "sandboxes_destroyed": 6}
    assert entry["verdict"] == "clean"


def test_a_touch_count_never_comes_from_the_call_decoy_events_fact(built: dict[str, Any]) -> None:
    """`decoy_events` on the reuse call's `forge.call.finished` is 1 (it counts the seeding); the entry still says 0 touched."""
    finished = next(e for e in built["events"] if e["act"] == "reuse" and e["type"] == "forge.call.finished")
    assert finished["facts"]["decoy_events"] == 1
    assert built["blast"]["reuse"][0]["secrets"]["decoys_touched"] == 0


def _quiet_g6(built: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    acts, events = copy.deepcopy(built["acts"]), copy.deepcopy(built["events"])
    return acts, events


def test_touched_must_equal_the_gate_decoy_events(built: dict[str, Any]) -> None:
    acts, events = _quiet_g6(built)
    end = next(e for e in events if e["type"] == "forge.gate.failed" and e["facts"].get("decoy_events") == 3)
    end["facts"]["decoy_events"] = 2
    with pytest.raises(blast.BlastError, match="3 canary.read"):
        blast.blast_for(acts, events)
    acts, events = _quiet_g6(built)
    next(e for e in events if e["type"] == "canary.read")["type"] = "canary.seeded"
    with pytest.raises(blast.BlastError):
        blast.blast_for(acts, events)


def test_missing_metrics_mean_not_measured_not_zero() -> None:
    tool = "lonely_tool@0.0.1"
    events = [
        {
            "i": 0,
            "act": "x",
            "type": "forge.gate.started",
            "tool": tool,
            "gate": "G6",
            "facts": {"gate": "G6"},
        },
        {
            "i": 1,
            "act": "x",
            "type": "forge.gate.passed",
            "tool": tool,
            "gate": "G6",
            "facts": {"gate": "G6"},
        },
    ]
    acts = [{"id": "x", "beats": [{"kind": "gate", "gate": "G6", "events": [0, 1]}]}]
    (entry,) = blast.blast_for(acts, events)["x"]
    assert entry["network"] == {"status": "not_measured", "attempts": None}
    assert entry["secrets"] == {
        "status": "not_measured",
        "decoys_planted": None,
        "decoys_touched": None,
        "seeded_batches": None,
    }
    assert entry["persistence"] == {
        "status": "not_measured",
        "sandboxes_created": None,
        "sandboxes_destroyed": None,
    }
    assert entry["files"] == {"status": "not_measured"} and entry["compute"] == {"status": "not_measured"}
    assert entry["verdict"] == "not_measured"


def test_a_run_without_planted_decoys_does_not_say_none_were_touched() -> None:
    tool = "t@1.0.0"
    events = [
        {"i": 0, "act": "x", "type": "forge.call.started", "tool": tool, "facts": {}},
        {"i": 1, "act": "x", "type": "forge.call.finished", "tool": tool, "facts": {"ok": True}},
    ]
    acts = [{"id": "x", "beats": [{"kind": "run", "events": [0, 1]}]}]
    (entry,) = blast.blast_for(acts, events)["x"]
    assert entry["network"] == {"status": "not_measured", "attempts": None}
    assert entry["secrets"]["status"] == "not_measured" and entry["secrets"]["decoys_touched"] is None
    assert entry["verdict"] == "not_measured"


def test_no_acts_give_nothing() -> None:
    assert blast.blast_for([], []) == {}


def test_the_result_validates_in_the_schema() -> None:
    data = stage.build(MAIN)
    validate(data)
    assert list(data["blast"]) == ["forge", "reuse", "attack", "software"]
    assert [len(data["blast"][a]) for a in data["blast"]] == [1, 1, 2, 1]
    assert data["blast"] == stage.build(MAIN)["blast"]
