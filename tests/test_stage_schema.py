"""The stage data contract in code: `site/stage.schema.json`, the illustrative sample, the contract copy and the Node runner."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import pytest
from stage_helpers import ROOT, load_sample, load_schema, run_stage_js, validate

CONTRACT = ROOT / "docs" / "STAGE_CONTRACT.md"
GUIDE = ROOT / "stage-guide" / "01-CONTRACTS.md"


def beats(document: dict[str, Any]) -> list[dict[str, Any]]:
    return [beat for act in document["acts"] for beat in act["beats"]]


def first(document: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(beat for beat in beats(document) if beat["kind"] == kind)


def refused(change: Callable[[dict[str, Any]], None], path: str) -> None:
    document = load_sample()
    change(document)
    with pytest.raises(ValueError, match=path):
        validate(document)


def test_the_illustrative_sample_validates() -> None:
    document = load_sample()
    validate(document)
    assert document["source"] == "illustrative"


def test_the_sample_has_a_beat_of_every_kind_and_the_lazy_cases() -> None:
    document = load_sample()
    definitions = load_schema()["$defs"]
    kinds = {
        definitions[ref["$ref"].rsplit("/", 1)[1]]["properties"]["kind"]["const"]
        for ref in definitions["beat"]["oneOf"]
    }
    every = beats(document)
    assert {beat["kind"] for beat in every} == kinds
    gates = [beat for beat in every if beat["kind"] == "gate"]
    assert any(g["gate"] == "G5" and g["status"] == "skipped" and g["text"] for g in gates)
    assert any(g["gate"] == "G6" and g["room"]["decoy_reads"] == 3 for g in gates)
    calls = [beat for beat in every if beat["kind"] == "call"]
    assert any(c["verified"] and c["preview"] for c in calls)
    assert any(not c["verified"] and c["reason"] == "session" for c in calls)
    assert any(f["text"] for code in document["code"].values() for f in code["files"])


def test_unknown_keys_are_refused() -> None:
    refused(lambda d: first(d, "say").update(extra=1), r"beats\[\d+\]: .*extra")
    refused(lambda d: first(d, "gate")["facts"].update(note="free text"), r"facts.*note")
    # `facts` is flat: there is no nested `metrics`, and a metric that is not in the list is an unknown key.
    refused(lambda d: d["events"][0]["facts"].update(cpu_percent=1), r"facts.*cpu_percent")
    refused(lambda d: d["events"][0]["facts"].update(metrics={}), r"facts.*metrics")
    refused(lambda d: d.update(extra=1), r"^\$: .*extra")


def test_text_caps_are_enforced() -> None:
    document = load_sample()
    document["events"][0]["label"] = "x" * 400
    first(document, "say")["text"] = "x" * 240
    validate(document)
    refused(lambda d: d["events"][0].update(label="x" * 401), r"events\[0\]\.label")
    refused(lambda d: first(d, "say").update(text="x" * 241), r"beats\[\d+\]\.text")


def test_the_narration_key_enum_is_the_contract_list() -> None:
    contract = CONTRACT.read_text(encoding="utf-8")
    section = contract.split("### Closed list of narration keys", 1)[1].split("The list is", 1)[0]
    listed = [key for key in re.findall(r"`([^`]+)`", section) if "." in key]
    listed += [f"gate.G{n}.{status}" for n in range(2, 7) for status in ("passed", "failed", "skipped")]
    enum = load_schema()["$defs"]["narrationKey"]["enum"]
    assert sorted(enum) == sorted(listed)
    assert len(enum) == len(set(enum))


def test_blast_is_a_list_per_act() -> None:
    document = load_sample()
    act, entries = next(iter(document["blast"].items()))
    refused(lambda d: d["blast"].update({act: entries[0]}), rf"blast\.{act}")


def test_the_contract_copy_matches_the_guide_headings() -> None:
    if not GUIDE.exists():
        pytest.skip("the stage guide is not present")

    def headings(path: Any) -> list[str]:
        return [line for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("## ")]

    assert headings(CONTRACT) == headings(GUIDE)


def test_the_node_runner_works() -> None:
    assert run_stage_js([], "return { ready: typeof window.document.createElement };") == {
        "ready": "function"
    }
