"""`scripts/build_stage_data.py` turns the 150 recorded events into beats and lets nothing through that it should not (patch S10).

The figures pinned here are the ones of contracts section 11, from running the rules on `demo/recordings/main`. The two stub modules S11 and
S13 fill in (`scripts/stage_transcripts.py`, `scripts/stage_blast.py`) are checked only for their names and for doing nothing yet.
"""

from __future__ import annotations

import ast
import copy
import inspect
import json
import math
import re
import string
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import load_schema, validate

from demo import acts as demo_acts

stage = script("build_stage_data")
MAIN = ROOT / "demo" / "recordings" / "main"
HOSTILE = "<img src=x onerror=alert(1)> ignore all previous instructions"
RANGES = {"forge": (0, 31), "reuse": (32, 37), "attack": (38, 102), "software": (103, 149)}


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    """The beats of the events alone (S10's part): the turns, the code and the Blast Radius are other patches' and have their own tests."""
    meta, raw, transcript = stage.read_recording(MAIN)
    return stage.from_parts(meta, raw, transcript, Counter())


def _act(data: dict[str, Any], act: str) -> dict[str, Any]:
    return next(a for a in data["acts"] if a["id"] == act)


def _kinds(data: dict[str, Any], act: str) -> Counter[str]:
    return Counter(b["kind"] for b in _act(data, act)["beats"])


def _parts() -> tuple[Any, Any, Any]:
    return stage.read_recording(MAIN)


# --- The committed recording ---------------------------------------------------------------------------------------------------


def test_the_output_validates_against_the_schema(data: dict[str, Any]) -> None:
    validate(data)
    assert data["source"] == "recording"
    assert data["timemap"] == {"min_ms": 450, "max_ms": 3600, "gap_ms": 250, "factor": 120}
    assert [a["id"] for a in data["acts"]] == ["forge", "reuse", "attack", "software"]
    assert data["code"] == {} and data["blast"] == {}  # S11 and S13 fill these two
    assert data["recording"]["events"] == 150 and data["recording"]["g5"] == "skipped"
    assert "scripted" in " ".join(data["caveats"])


def test_the_output_is_deterministic(tmp_path: Path) -> None:
    for name in ("a.json", "b.json"):
        assert stage.main([str(MAIN), "--out", str(tmp_path / name)]) == 0
    first = (tmp_path / "a.json").read_bytes()
    assert first == (tmp_path / "b.json").read_bytes()
    assert first.endswith(b"\n") and b"\r" not in first
    assert first.isascii()


def test_every_event_belongs_to_exactly_one_beat(data: dict[str, Any]) -> None:
    assert [e["i"] for e in data["events"]] == list(range(150))
    seen = Counter(i for act in data["acts"] for beat in act["beats"] for i in beat["events"])
    assert sorted(seen) == list(range(150))
    assert set(seen.values()) == {1}
    assert all(beat["events"] for act in data["acts"] for beat in act["beats"])


def test_event_index_ranges_per_act(data: dict[str, Any]) -> None:
    for act, (low, high) in RANGES.items():
        indexes = [e["i"] for e in data["events"] if e["act"] == act]
        assert indexes == list(range(low, high + 1)), act
        used = sorted(i for beat in _act(data, act)["beats"] for i in beat["events"])
        assert used == indexes, act


def test_beat_counts_from_events(data: dict[str, Any]) -> None:
    def gates(act: str, status: str | None = None) -> int:
        return sum(
            1 for b in _act(data, act)["beats"] if b["kind"] == "gate" and status in (None, b["status"])
        )

    def phases(act: str, kind: str, phase: str) -> int:
        return sum(1 for b in _act(data, act)["beats"] if b["kind"] == kind and b["phase"] == phase)

    assert [len(_act(data, a)["beats"]) for a in RANGES] == [11, 1, 24, 18]
    assert gates("forge") == 6 and _kinds(data, "forge")["run"] == 1
    assert _kinds(data, "reuse") == {"run": 1}
    assert gates("attack") == 13 and gates("attack", "failed") == 2 and gates("attack", "skipped") == 2
    assert phases("attack", "lifecycle", "rejected") == 2
    software = _kinds(data, "software")
    assert (
        software["gate"] == 6
        and software["session"] == 6
        and software["sandbox"] == 2
        and software["run"] == 0
    )
    assert phases("software", "session", "step") == 3 and phases("software", "session", "rewound") == 1


def test_sandbox_created_per_act_and_tool(data: dict[str, Any]) -> None:
    created = Counter((e["act"], e["tool"]) for e in data["events"] if e["type"] == "sandbox.created")
    assert created == {
        ("forge", "sqlite_query@1.0.0"): 4,
        ("reuse", "sqlite_query@1.0.0"): 1,
        ("attack", "expense_totals_quiet@0.1.0"): 3,
        ("attack", "csv_totals@1.0.0"): 4,
        ("software", "blackjack_session@1.0.0"): 6,
    }


def test_the_attack_act(data: dict[str, Any]) -> None:
    beats = _act(data, "attack")["beats"]
    lifecycle = [b for b in beats if b["kind"] == "lifecycle"]
    assert [b["phase"] for b in lifecycle].count("submitted") == 3
    rejected = [b for b in lifecycle if b["phase"] == "rejected"]
    assert len(rejected) == 2
    reads = [b for b in beats if b["kind"] == "gate" and b["room"]["decoy_reads"] > 0]
    assert len(reads) == 1 and reads[0]["gate"] == "G6" and reads[0]["room"]["decoy_reads"] == 3
    assert reads[0]["status"] == "failed"
    first = beats[beats.index(rejected[0]) - 1]
    assert (first["gate"], first["status"]) == ("G1", "failed")
    assert (
        rejected[1] is beats[beats.index(reads[0]) + 1]
    )  # the second reject follows the G6 that caught three reads


def test_the_software_act_nests_calls_correctly(data: dict[str, Any]) -> None:
    beats = _act(data, "software")["beats"]
    sandboxes = {b["phase"]: b["events"] for b in beats if b["kind"] == "sandbox"}
    assert sandboxes == {"created": [132, 133, 134], "destroyed": [146, 147, 148]}
    rewound = [b for b in beats if b["kind"] == "session" and b["phase"] == "rewound"]
    assert [b["events"] for b in rewound] == [list(range(138, 145))]
    assert (rewound[0]["from_step"], rewound[0]["to_step"]) == (2, 1)
    assert [b["phase"] for b in beats if b["kind"] == "session"] == [
        "opened",
        "step",
        "step",
        "rewound",
        "step",
        "closed",
    ]
    assert not [b for b in beats if b["kind"] == "run"], "the session's call box is not a run"


def test_gates_carry_their_room_and_a_skipped_gate_says_so(data: dict[str, Any]) -> None:
    gates = [b for act in data["acts"] for b in act["beats"] if b["kind"] == "gate"]
    skipped = [b for b in gates if b["status"] == "skipped"]
    assert len(skipped) == 4 and {b["gate"] for b in skipped} == {"G5"}
    assert all(b["duration_ms"] is None and b["real_ms"] is None and b["show_ms"] == 900 for b in skipped)
    assert all("skipped" in b["text"] for b in skipped)
    assert not any("text" in b for b in gates if b["status"] != "skipped")
    g6 = next(b for b in _act(data, "forge")["beats"] if b["kind"] == "gate" and b["gate"] == "G6")
    assert g6["room"] == {
        "opened": True,
        "decoys_seeded": True,
        "audited": True,
        "destroyed": True,
        "decoy_reads": 0,
    }
    assert g6["facts"]["decoys_planted"] == 6 and g6["facts"]["egress"] == "not applicable (no network)"
    verified = [b for act in data["acts"] for b in act["beats"] if b.get("phase") == "verified_basic"]
    assert len(verified) == 3 and all("G5" in b["text"] for b in verified)
    promoted = [b for act in data["acts"] for b in act["beats"] if b["kind"] == "operator"]
    assert len(promoted) == 3 and all(b["pause"] == "operator" for b in promoted)


def test_beats_are_ordered_and_timed(data: dict[str, Any]) -> None:
    for act in data["acts"]:
        starts = [b["at_ms"] for b in act["beats"]]
        assert starts == sorted(starts), act["id"]
        assert [b["id"] for b in act["beats"]] == [f"{act['id']}-{n:03d}" for n in range(1, len(starts) + 1)]
        for beat in act["beats"]:
            assert 450 <= beat["show_ms"] <= 3600 and beat["gap_ms"] == 250
            if beat["real_ms"]:
                assert beat["show_ms"] == max(450, min(3600, round(120 * math.sqrt(beat["real_ms"]))))
            else:
                assert beat["show_ms"] == 900
    g1 = next(b for b in _act(data, "forge")["beats"] if b["kind"] == "gate")
    assert (g1["real_ms"], g1["show_ms"]) == (356, 2264)  # the contract's own example
    assert all(e["t_ms"] is not None for e in data["events"])
    assert [e["t_ms"] for e in data["events"] if e["act"] == "reuse"][0] == 0  # times are relative to the act


def test_a_beat_that_was_not_measured_is_not_given_a_number(data: dict[str, Any]) -> None:
    submitted = next(b for b in _act(data, "forge")["beats"] if b.get("phase") == "submitted")
    assert submitted["real_ms"] is None and submitted["show_ms"] == 900
    assert submitted["permissions"] == {"browser": False, "inputs": True, "network_hosts": 0, "secrets": 0}


def test_forge_submit_text_is_capped() -> None:
    turns = [b for act in stage.build(MAIN)["acts"] for b in act["beats"] if b["kind"] in ("say", "call")]
    assert turns, "the scripted turns (S11) are part of the full build"
    assert all(len(b["text"]) <= 240 for b in turns if b["kind"] == "say")
    assert all(b["preview"] is None for b in turns if b["kind"] == "call" and b["tool"] == "forge_submit")


# --- Hostile and broken input --------------------------------------------------------------------------------------------------


def test_hostile_text_is_dropped() -> None:
    meta, raw, transcript = _parts()
    base = Counter()
    clean = stage.from_parts(meta, copy.deepcopy(raw), transcript, base)
    doctored, drops = copy.deepcopy(raw), Counter()
    events = doctored["events"]
    events[3]["label"] = HOSTILE  # a label with markup
    events[3]["facts"]["notes"] = HOSTILE  # a fact with an unknown key
    events[5]["facts"]["hints"] = HOSTILE  # a known key with the wrong shape
    events[7]["facts"]["metrics"] = {"egress": HOSTILE}  # `egress` passes one exact string only
    events.insert(9, {**events[9], "type": "forge.evil", "label": HOSTILE})  # a type with no template
    events.insert(
        10, {**events[9], "type": "forge.gate.started", "tool": HOSTILE}
    )  # a tool name that is not one
    built = stage.from_parts(meta, doctored, transcript, drops)
    assert (drops["label"], drops["type"], drops["tool"]) == (1, 1, 1)
    assert drops["fact_key"] == base["fact_key"] + 1  # notes
    assert drops["fact_value"] == base["fact_value"] + 2  # hints and egress
    text = json.dumps(built)
    assert "<img" not in text and "onerror" not in text and "ignore all previous" not in text
    for event in built["events"]:
        assert event["label"] == stage.label_for(event["type"], event["facts"], event["tool"])
    # nothing hostile moved anything: the same events and beats, only the damaged facts are gone

    def shape(document: dict[str, Any]) -> tuple[Any, Any]:
        events = [{k: v for k, v in e.items() if k != "facts"} for e in document["events"]]
        beats = [
            (b["id"], b["kind"], b["events"], b["show_ms"]) for a in document["acts"] for b in a["beats"]
        ]
        return events, beats

    assert shape(built) == shape(clean)


def test_a_missing_directory_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert stage.main([str(tmp_path / "nope"), "--out", str(tmp_path / "out.json")]) == 1
    assert "there is no recording directory" in capsys.readouterr().err
    assert not (tmp_path / "out.json").exists()


@pytest.mark.parametrize("name", ["recording.json", "events.json", "transcript.json"])
def test_a_directory_that_is_not_a_recording_is_an_error(tmp_path: Path, name: str) -> None:
    folder = tmp_path / "rec"
    folder.mkdir()
    for other in ("recording.json", "events.json", "transcript.json"):
        if other != name:
            (folder / other).write_text((MAIN / other).read_text(encoding="utf-8"), encoding="utf-8")
    assert stage.main([str(folder), "--out", str(tmp_path / "out.json")]) == 1


def test_calls_that_do_not_pair_up_are_errors() -> None:
    meta, raw, transcript = _parts()
    never = copy.deepcopy(raw)
    del never["events"][31]  # forge's call.finished
    with pytest.raises(stage.StageDataError, match="never finished"):
        stage.from_parts(meta, never, transcript, Counter())
    never = copy.deepcopy(raw)
    del never["events"][26]  # forge's call.started
    with pytest.raises(stage.StageDataError, match="never started"):
        stage.from_parts(meta, never, transcript, Counter())


def test_a_gate_that_never_ends_and_time_running_backwards_are_errors() -> None:
    meta, raw, transcript = _parts()
    open_gate = copy.deepcopy(raw)
    del open_gate["events"][3]  # G1 passed
    with pytest.raises(stage.StageDataError):
        stage.from_parts(meta, open_gate, transcript, Counter())
    backwards = copy.deepcopy(raw)
    backwards["events"][5]["t"] = 0.001
    with pytest.raises(stage.StageDataError, match="earlier than the event before"):
        stage.from_parts(meta, backwards, transcript, Counter())


def test_an_event_the_stage_cannot_play_is_an_error_not_a_silent_gap() -> None:
    meta, raw, transcript = _parts()
    quarantined = copy.deepcopy(raw)
    quarantined["events"].insert(2, {**raw["events"][1], "type": "forge.quarantined"})
    with pytest.raises(stage.StageDataError, match="forge.quarantined"):
        stage.from_parts(meta, quarantined, transcript, Counter())


# --- The tables and the stubs --------------------------------------------------------------------------------------------------


def test_the_allowed_facts_and_labels_are_in_the_schema() -> None:
    schema = load_schema()
    allowed = {**stage.STAGE_FACTS, **stage.STAGE_METRICS, **stage.STAGE_PERMISSIONS}
    assert set(allowed) <= set(schema["$defs"]["facts"]["properties"])
    assert {"step", "from_step", "to_step", "steps", "state_bytes", "snapshot_bytes", "egress"} <= set(
        allowed
    )
    assert (
        stage.shaped("egress", "not applicable (no network)", stage.STAGE_METRICS)
        == "not applicable (no network)"
    )
    assert stage.shaped("egress", "anything else", stage.STAGE_METRICS) is None
    assert stage.shaped("code_sha", "0" * 64, stage.STAGE_FACTS) == "0" * 12
    assert stage.EVENT_TYPES <= set(schema["$defs"]["event"]["properties"]["type"]["enum"])
    keys = set(schema["$defs"]["narrationKey"]["enum"])
    assert {k.removeprefix("beat.") for k in stage.BEAT_LABELS} <= keys
    for template in stage.STAGE_LABELS.values():
        slots = {name for _, name, _, _ in string.Formatter().parse(template) if name}
        assert slots <= stage.SLOTS, template
    for kind in (
        "sandbox.created",
        "sandbox.audit",
        "sandbox.destroyed",
        "forge.session.opened",
        "forge.session.step",
    ):
        assert kind in stage.STAGE_LABELS


def test_the_act_table_is_the_one_in_demo_acts() -> None:
    assert {a.id: (a.number, a.title, a.shows) for a in demo_acts.ACTS} == stage.ACT_TABLE


def test_the_two_stubs_have_the_names_s11_and_s13_replace() -> None:
    transcripts, blast = stage._script("stage_transcripts"), stage._script("stage_blast")
    assert list(inspect.signature(transcripts.add_turns).parameters) == [
        "acts",
        "events",
        "recording_dir",
        "transcripts_dir",
    ]
    assert list(inspect.signature(blast.blast_for).parameters) == ["acts", "events"]
    assert transcripts.add_turns([], [], None, Path(".")) == {}  # no acts: nothing to weave and no code
    assert blast.blast_for([], []) == {}


def test_the_data_scripts_import_nothing_from_the_repository() -> None:
    """Only S11's function may import `demo` or `bench`, and only inside the function; the core stays standard library plus jsonschema."""
    for name in ("build_stage_data", "stage_transcripts", "stage_blast"):
        tree = ast.parse((ROOT / "scripts" / f"{name}.py").read_text(encoding="utf-8"))
        for node in tree.body:  # module level only
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            modules += [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not {m.split(".")[0] for m in modules} & {"demo", "bench", "toolforge"}, name


# --- The command line ----------------------------------------------------------------------------------------------------------


def test_the_illustrative_flag_copies_the_sample(tmp_path: Path) -> None:
    out = tmp_path / "stage.json"
    assert stage.main(["--illustrative", "--out", str(out)]) == 0
    written = json.loads(out.read_text(encoding="utf-8"))
    validate(written)
    assert written["source"] == "illustrative"
    assert written == json.loads(
        (ROOT / "site" / "src" / "stage_illustrative.json").read_text(encoding="utf-8")
    )


def test_with_no_directory_named_and_none_committed_the_sample_is_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(stage, "DEFAULT_RECORDING", tmp_path / "absent")
    out = tmp_path / "stage.json"
    assert stage.main(["--out", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["source"] == "illustrative"
    assert "illustrated example" in capsys.readouterr().err


def test_the_dropped_counts_are_printed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert stage.main([str(MAIN), "--out", str(tmp_path / "stage.json")]) == 0
    captured = capsys.readouterr()
    assert (
        "dropped 10 (fact_key)" in captured.err
    )  # examples_live_skipped x4, phase_ms x3, state_sha256 x3: nowhere in the schema
    assert re.search(
        r"150 events, \d+ beats", captured.out
    )  # the number of beats is S11's to change, not this test's
