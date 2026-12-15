"""`scripts/stage_transcripts.py` weaves the scripted turns into the Stage beats, proves the calls and carries the tool code (patch S11).

The figures pinned here are the ones of contracts section 11 and of running the rules on `demo/recordings/main`: 17 calls over 4 acts
(3, 2, 5 and 7), 13 whose arguments match their recorded hash and 4 session calls that cannot, and five submitted tools.
"""

from __future__ import annotations

import copy
import json
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import validate

stage = script("build_stage_data")
turns = script("stage_transcripts")
MAIN = ROOT / "demo" / "recordings" / "main"
TRANSCRIPTS = ROOT / "demo" / "transcripts"
CALLS_PER_ACT = {"forge": 3, "reuse": 2, "attack": 5, "software": 7}
BEATS_PER_ACT = {"forge": 23, "reuse": 10, "attack": 42, "software": 42}
FAKE_KEY = (
    "AKIA" + "QWERTYUIOP" + "ASDFGH"
)  # the shape of an AWS key id, built here so that this file holds no such string


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    return stage.build(MAIN)


def _act(data: dict[str, Any], act: str) -> dict[str, Any]:
    return next(a for a in data["acts"] if a["id"] == act)


def _beats(data: dict[str, Any], kind: str, act: str | None = None) -> list[dict[str, Any]]:
    return [b for a in data["acts"] if act in (None, a["id"]) for b in a["beats"] if b["kind"] == kind]


def _copy_transcripts(tmp_path: Path) -> Path:
    target = tmp_path / "transcripts"
    shutil.copytree(TRANSCRIPTS, target)
    return target


def _edit(folder: Path, name: str, change: Any) -> None:
    path = folder / name
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document, indent=1), encoding="utf-8")


# --- Alignment and the hash check ---------------------------------------------------------------------------------------------


def test_every_call_is_aligned_with_its_turn(data: dict[str, Any]) -> None:
    for act, count in CALLS_PER_ACT.items():
        calls, results = _beats(data, "call", act), _beats(data, "result", act)
        assert len(calls) == count and len(results) == count, act
        assert [c["tool"] for c in calls] == [r["tool"] for r in results]
        assert [r["step"] for r in results] == list(range(1, count + 1))
    assert len(_beats(data, "call")) == 17
    assert [len(a["beats"]) for a in data["acts"]] == list(BEATS_PER_ACT.values())


def test_thirteen_calls_verify_and_four_session_calls_do_not(data: dict[str, Any]) -> None:
    calls = _beats(data, "call")
    unverified = [c for c in calls if not c["verified"]]
    assert sum(c["verified"] for c in calls) == 13 and len(unverified) == 4
    assert all(c in _beats(data, "call", "software") for c in unverified)
    assert [c["tool"] for c in unverified] == [
        "forge_run",
        "forge_session_rewind",
        "forge_run",
        "forge_session_close",
    ]
    assert all(c["reason"] == "session" and c["preview"] is None for c in unverified)
    assert all(c["reason"] is None for c in calls if c["verified"])


def test_the_digest_is_made_as_the_agent_made_it() -> None:
    assert turns.authored_digest({"query": "answer a question over a SQLite database file"}) == (
        "41865e6fd3e3",
        58,
    )
    assert turns.authored_digest({"b": 1, "a": "é"}) == turns.authored_digest(
        {"a": "é", "b": 1}
    )  # keys are sorted, text is not escaped


def test_any_other_mismatch_fails_loudly(tmp_path: Path) -> None:
    folder = _copy_transcripts(tmp_path)

    def change(document: dict[str, Any]) -> None:
        document["turns"][0]["reply"]["arguments"]["query"] += " and more"

    _edit(folder, "01-forge.json", change)
    with pytest.raises(turns.TranscriptError, match=r"act forge: call 1 \(forge_find\).*do not match"):
        stage.build(MAIN, transcripts_dir=folder)


def test_a_count_or_tool_mismatch_fails_loudly(tmp_path: Path) -> None:
    folder = _copy_transcripts(tmp_path)
    _edit(folder, "02-reuse.json", lambda d: d["turns"].pop(1))  # the forge_run
    with pytest.raises(
        turns.TranscriptError, match="act reuse: the transcript has 1 calls and the recording has 2"
    ):
        stage.build(MAIN, transcripts_dir=folder)
    folder = _copy_transcripts(tmp_path / "other")
    _edit(folder, "01-forge.json", lambda d: d["turns"][1]["reply"].update(tool="forge_run"))
    with pytest.raises(
        turns.TranscriptError, match="act forge: call 2 is 'forge_run' in the transcript and 'forge_submit'"
    ):
        stage.build(MAIN, transcripts_dir=folder)


def test_a_missing_transcript_or_recording_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(turns.TranscriptError, match="no transcripts directory"):
        stage.build(MAIN, transcripts_dir=tmp_path / "nope")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(turns.TranscriptError, match="there is no transcript"):
        stage.build(MAIN, transcripts_dir=empty)
    with pytest.raises(turns.TranscriptError, match="need the recording directory"):
        turns.add_turns([{"id": "forge"}], [], None, TRANSCRIPTS)


# --- Beats ---------------------------------------------------------------------------------------------------------------------


def test_submit_has_no_preview_and_run_preview_is_at_most_300_chars(data: dict[str, Any]) -> None:
    calls = _beats(data, "call")
    assert all(c["preview"] is None for c in calls if c["tool"] == "forge_submit")
    runs = [c for c in calls if c["tool"] == "forge_run" and c["verified"]]
    assert len(runs) == 4 and all(0 < len(c["preview"]) <= 300 for c in runs)
    assert all(
        json.loads(c["preview"]) for c in runs if not c["preview"].endswith("...")
    )  # a short one is the whole JSON
    assert any(c["preview"].endswith("...") for c in runs)  # and a long one says it was cut
    finds = [c for c in calls if c["tool"] == "forge_find"]
    assert [c["preview"] for c in finds][:2] == ["answer a question over a SQLite database file"] * 2
    assert all(c["args"]["sha12"] and c["args"]["chars"] for c in calls)


def test_the_shelf_is_found_only_for_reuse(data: dict[str, Any]) -> None:
    outcomes = {a["id"]: [b["outcome"] for b in a["beats"] if b["kind"] == "shelf"] for a in data["acts"]}
    assert outcomes == {"forge": ["empty"], "reuse": ["found"], "attack": ["empty"], "software": ["empty"]}
    beats = _act(data, "reuse")["beats"]
    assert [b["kind"] for b in beats[:5]] == ["task", "say", "call", "result", "shelf"]
    assert not any(e["type"] == "forge.submitted" for e in data["events"] if e["act"] == "reuse")


def test_the_turns_are_woven_around_the_event_beats_in_order(data: dict[str, Any]) -> None:
    kinds = [b["kind"] for b in _act(data, "forge")["beats"]]
    assert kinds == [
        *["task", "say", "call", "result", "shelf"],
        *["say", "call", "lifecycle", "lifecycle"],
        *["gate"] * 6,
        *["lifecycle", "result", "operator"],  # the promotion follows the result: it is not part of the call
        *["say", "call", "run", "result", "verdict"],
    ]
    tail = _act(data, "software")["beats"][-4:]
    assert [(b["kind"], b.get("phase")) for b in tail] == [
        ("sandbox", "destroyed"),
        ("session", "closed"),
        ("result", None),
        ("verdict", None),
    ]
    attack = [b["kind"] for b in _act(data, "attack")["beats"]]
    assert attack.count("call") == 5 and attack.count("result") == 5 and attack.count("operator") == 1


def test_the_event_beats_are_untouched_and_the_new_beats_carry_no_events(data: dict[str, Any]) -> None:
    meta, raw, transcript = stage.read_recording(MAIN)
    plain = stage.from_parts(meta, raw, transcript, Counter())
    event_kinds = {"lifecycle", "gate", "operator", "run", "sandbox", "decoy", "session"}
    for act in data["acts"]:
        mine = [{k: v for k, v in b.items() if k != "id"} for b in act["beats"] if b["kind"] in event_kinds]
        theirs = [{k: v for k, v in b.items() if k != "id"} for b in _act(plain, act["id"])["beats"]]
        assert mine == theirs, act["id"]
        assert all(
            b["events"] == [] and b["at_ms"] is None for b in act["beats"] if b["kind"] not in event_kinds
        )


def test_say_is_at_most_240_characters(data: dict[str, Any]) -> None:
    says = _beats(data, "say")
    assert len(says) == 17  # one per call; the closing `Answer.` turns are not shown
    assert all(0 < len(b["text"]) <= 240 for b in says)
    assert turns.clip("word " * 100, 240).endswith("...") and len(turns.clip("word " * 100, 240)) <= 240
    assert turns.clip("short", 240) == "short"


def test_the_task_prompt_is_the_one_the_agent_read_and_is_cut_at_a_word(data: dict[str, Any]) -> None:
    for act in data["acts"]:
        first = act["beats"][0]
        assert (
            first["kind"] == "task" and first["text"] == act["task"]["prompt"] and len(first["text"]) <= 400
        )
    forge = _act(data, "forge")["task"]["prompt"]
    assert forge.startswith("You are given the SQLite database shop.db") and forge.endswith("...")
    assert "\n" not in forge and not forge.endswith(" ...")
    assert _act(data, "attack")["task"]["prompt"].startswith("You are given expenses.csv")


def test_verdicts_come_from_the_checker_and_the_result_is_kept(data: dict[str, Any]) -> None:
    for act in data["acts"]:
        verdict = act["beats"][-1]
        assert verdict["kind"] == "verdict" and verdict["checker"] == act["result"]["checker"] == "accepted"
        assert verdict["narration"] == "verdict.accepted"
    assert _act(data, "forge")["result"] == {
        "answered": True,
        "checker": "accepted",
        "steps": 3,
        "requests": 4,
        "wall_ms": 145230,
        "tokens_estimated": 25822,
        "sibling": False,
    }


def test_results_say_what_was_measured(data: dict[str, Any]) -> None:
    submit = next(b for b in _beats(data, "result", "forge") if b["tool"] == "forge_submit")
    assert (submit["duration_ms"], submit["result_chars"], submit["step"], submit["ok"]) == (
        137844,
        2189,
        2,
        True,
    )
    assert submit["real_ms"] == 137844 and submit["show_ms"] == 3600  # the contract's own example
    find = _beats(data, "result", "forge")[0]
    assert (find["real_ms"], find["show_ms"]) == (55, 890)  # and this one
    assert all(b["narration"] == "result.ok" for b in _beats(data, "result"))


def test_the_time_map_is_the_one_in_the_builder() -> None:
    for real in (None, 0, 1, 55, 356, 900, 137844):
        assert turns.show_ms_for(real) == stage.show_ms_for(real)
    assert (turns.NO_DURATION_MS, turns.SHOW_MIN_MS, turns.SHOW_MAX_MS, turns.SHOW_FACTOR, turns.GAP_MS) == (
        stage.NO_DURATION_MS,
        stage.TIMEMAP["min_ms"],
        stage.TIMEMAP["max_ms"],
        stage.TIMEMAP["factor"],
        stage.TIMEMAP["gap_ms"],
    )


def test_the_output_still_validates_and_covers_every_event_once(data: dict[str, Any]) -> None:
    validate(data)
    seen = Counter(i for act in data["acts"] for beat in act["beats"] for i in beat["events"])
    assert sorted(seen) == list(range(150)) and set(seen.values()) == {1}
    for act in data["acts"]:
        assert [b["id"] for b in act["beats"]] == [
            f"{act['id']}-{n:03d}" for n in range(1, len(act["beats"]) + 1)
        ]
        assert len(act["beats"]) <= 60


def _call(tool: str, arguments: Any, say: str | None = None) -> Any:
    """A call whose recorded hash is the authored one, as for a call that verifies."""
    sha12, chars = turns.authored_digest(arguments)
    return turns.Call(1, say, tool, arguments, 1, True, 5, 10, chars, sha12)


def test_weave_is_pure_and_rejects_a_beat_that_belongs_to_no_call() -> None:
    find = _call("forge_find", {"query": "x"}, "Look.")
    beats = turns.weave("forge", [], [find], prompt="Do it.", checker="accepted", shelf_found=False)
    assert [b["kind"] for b in beats] == ["task", "say", "call", "result", "shelf", "verdict"]
    assert beats[2]["verified"] is True and beats[2]["preview"] == "x"
    spare = {"kind": "sandbox", "phase": "created", "events": [0], "id": "forge-001"}
    with pytest.raises(turns.TranscriptError, match="belong to no call"):
        turns.weave("forge", [spare], [find], prompt="Do it.", checker="accepted", shelf_found=False)
    with pytest.raises(turns.TranscriptError, match="finds no"):
        turns.weave(
            "forge",
            [],
            [_call("forge_run", {"name": "t"})],
            prompt="Do it.",
            checker="accepted",
            shelf_found=False,
        )


def test_with_no_acts_nothing_happens() -> None:
    assert turns.add_turns([], [], None, Path(".")) == {}


# --- The tool code -------------------------------------------------------------------------------------------------------------


def test_code_exists_for_all_five_submits(data: dict[str, Any]) -> None:
    assert sorted(data["code"]) == sorted(
        [
            "sqlite_query@1.0.0",
            "expense_totals@0.1.0",
            "expense_totals_quiet@0.1.0",
            "csv_totals@1.0.0",
            "blackjack_session@1.0.0",
        ]
    )
    for key, entry in data["code"].items():
        (file,) = entry["files"]
        assert (
            file["file"] == "tool.py" and isinstance(file["text"], str) and 0 < len(file["text"]) <= 6000
        ), key
        assert (
            entry["manifest"]["name"] == key.split("@")[0]
            and entry["manifest"]["version"] == key.split("@")[1]
        )
        assert entry["manifest"]["entrypoint"] == "tool.py:run"
        assert set(entry["manifest"]["permissions"]) == {"network", "secrets", "inputs", "browser"}
    assert (
        data["code"]["sqlite_query@1.0.0"]["files"][0]["truncated"] is True
    )  # its tool.py is 6709 characters
    assert data["code"]["csv_totals@1.0.0"]["files"][0]["truncated"] is False
    assert data["code"]["sqlite_query@1.0.0"]["files"][0]["text"].endswith("\n")  # cut at the end of a line
    assert len(_beats(data, "call")) and sum(c["tool"] == "forge_submit" for c in _beats(data, "call")) == 5


def test_the_code_has_no_secret_shape_no_address_and_no_double_braces(data: dict[str, Any]) -> None:
    from toolforge.verify import secretscan

    for key, entry in data["code"].items():
        for file in entry["files"]:
            assert secretscan.scan(file["text"], file["file"]) == [], key
            assert (
                "{{" not in file["text"] and "http://" not in file["text"] and "https://" not in file["text"]
            ), key
            assert "withheld" not in file


def _call_with_file(text: str) -> Any:
    package = {
        "files": {"tool.py": text},
        "manifest": {
            "name": "my_tool",
            "version": "0.1.0",
            "kind": "stateless",
            "entrypoint": "tool.py:run",
            "permissions": {},
        },
    }
    return turns.Call(2, None, "forge_submit", {"package": package}, 2, True, 1, 1, 1, None)


def test_a_secret_shaped_file_is_withheld() -> None:
    key, entry = turns.code_for("forge", _call_with_file(f'KEY = "{FAKE_KEY}"\n'))
    (file,) = entry["files"]
    assert key == "my_tool@0.1.0" and file["text"] is None and "truncated" not in file
    assert "secret" in file["withheld"] and FAKE_KEY not in json.dumps(
        entry
    )  # the reason never quotes the text
    validate_code = {"files": entry["files"], "manifest": entry["manifest"]}
    assert validate_code["manifest"]["permissions"] == {
        "network": [],
        "secrets": [],
        "inputs": False,
        "browser": False,
    }


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("URL = 'https://example.org/path'\n", "web address"),
        ("URL = 'www.example.org'\n", "web address"),
        ("TEMPLATE = '{{name}}'\n", "{{"),
    ],
)
def test_an_address_or_double_braces_is_withheld(text: str, reason: str) -> None:
    _, entry = turns.code_for("forge", _call_with_file(text))
    assert entry["files"][0]["text"] is None and reason in entry["files"][0]["withheld"]


def test_a_withheld_file_still_validates_in_the_document(data: dict[str, Any]) -> None:
    document = copy.deepcopy(data)
    _, document["code"]["csv_totals@1.0.0"] = turns.code_for("attack", _call_with_file(f"X = '{FAKE_KEY}'\n"))
    document["code"]["csv_totals@1.0.0"]["manifest"]["name"] = "csv_totals"
    validate(document)
    assert document["code"]["csv_totals@1.0.0"]["files"][0]["text"] is None


def test_a_package_without_an_entry_file_is_an_error() -> None:
    call = _call_with_file("x = 1\n")
    call.arguments["package"]["files"].clear()
    with pytest.raises(turns.TranscriptError, match="entry file tool.py is not in the package"):
        turns.code_for("forge", call)
