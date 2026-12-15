"""The words of the stage (`site/src/stage_script.json`): a plain and a technical text for every narration key, the stage-only terms and
the fixed interface strings. The rules are the tour's (45 words, short sentences, no unmarked jargon, every reference resolves) plus the
stage's honesty rules H1, H2, H4, H6 and H8."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from stage_helpers import ROOT, SAMPLE, load_sample, load_schema
from test_tour_captions import GLOSSARY, JARGON, MARKUP, MAX_WORDS, SPEC_TERMS

from toolforge.server.tools import META_TOOLS

SCRIPT_PATH = ROOT / "site" / "src" / "stage_script.json"
SCRIPT = json.loads(SCRIPT_PATH.read_text(encoding="utf-8"))
KEYS: dict[str, dict[str, Any]] = SCRIPT["keys"]
TERMS: dict[str, str] = SCRIPT["terms"]
UI: dict[str, Any] = SCRIPT["ui"]
SLOT = re.compile(r"\{([a-z_]+)\}")
#: The slots the narration may use, and the narration keys whose beats can fill the ones that are not always filled (S71 step 3).
SLOTS = {"tool", "gate", "n"}
GATE_KEYS = {key for key in KEYS if key.startswith("gate.")} | {"lifecycle.rejected"}
N_KEYS = {"gate.G6.passed", "gate.G6.failed", "gate.G6.skipped", "session.step"}
UI_SLOTS = {"real", "shown", "x", "i", "n", "title", "reason"}
#: The strings the parts read (S12 step 5). `controls`, `panes` and `tabs` are objects.
UI_KEYS = {
    "replay_label", "scripted_label", "task_label", "took_shown", "skipped_reason_G5", "not_measured", "withheld",
    "unverified_session", "promote_button", "promote_hint", "tamper_note", "chain_ok", "chain_broken", "controls",
    "mode_simple", "mode_technical", "fallback", "blast_title", "evidence_not_proof", "not_a_benchmark", "notes_title",
    "read_more", "in_the_shop", "this_tool", "reduced_hint", "panes", "tabs",
}  # fmt: skip
CONTROLS = {
    "play", "pause", "back", "next", "restart", "speed", "speed_value", "scrubber", "stage_time", "beat_of", "acts", "act_n",
    "panels", "keys_hint",
}  # fmt: skip
PANES = {"ledger", "blast", "code", "operator", "tamper", "session", "reuse"}
TABS = {"chat", "ledger", "notes"}
#: The tour's list, plus what the stage may never claim (H6). "not proof" is how the stage says a clean result is only evidence.
HYPE = (
    "revolutionary", "enterprise-grade", "military-grade", "seamless", "cutting-edge", "safe", "secure", "proof", "guarantee",
    "guaranteed", "unhackable", "bulletproof", "foolproof", "flawless", "perfect", "best", "safest", "strongest", "fully", "completely",
    "totally", "absolutely", "impossible",
)  # fmt: skip


def texts(entry: dict[str, Any]) -> list[str]:
    return [entry["simple"], entry["technical"]]


def plain(text: str) -> str:
    """The text as it reads: marked terms replaced by the words shown."""

    def shown(match: re.Match[str]) -> str:
        if match[2]:
            return match[2]
        return GLOSSARY[match[1]]["term"] if match[1] in GLOSSARY else match[1].replace("_", " ")

    return MARKUP.sub(shown, text)


def all_strings(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if not isinstance(node, dict | list):
        return []
    items = node.values() if isinstance(node, dict) else node
    return [text for item in items for text in all_strings(item)]


def test_there_is_an_entry_for_every_narration_key_and_no_other() -> None:
    enum = load_schema()["$defs"]["narrationKey"]["enum"]
    assert sorted(KEYS) == sorted(enum)
    assert len(KEYS) == 52
    assert SCRIPT["schema"] == 1
    assert set(SCRIPT) == {"schema", "keys", "terms", "ui"}


def test_every_entry_has_simple_technical_terms_and_doc() -> None:
    for key, entry in KEYS.items():
        assert set(entry) == {"simple", "technical", "terms", "doc"}, key
        assert entry["simple"].strip() and entry["technical"].strip(), key
        assert isinstance(entry["terms"], list) and len(entry["terms"]) == len(set(entry["terms"])), key
        assert entry["doc"] is None or isinstance(entry["doc"], str), key


def test_each_text_is_at_most_45_words() -> None:
    long = {
        f"{key} {variant}": len(plain(entry[variant]).split())
        for key, entry in KEYS.items()
        for variant in ("simple", "technical")
        if len(plain(entry[variant]).split()) > MAX_WORDS
    }
    assert not long, long


def test_simple_sentences_average_20_words_or_fewer() -> None:
    for key, entry in KEYS.items():
        sentences = [s for s in re.split(r"(?<=[.!?])\s+", plain(entry["simple"])) if s]
        average = sum(len(s.split()) for s in sentences) / len(sentences)
        assert average <= 20, f"{key}: {average:.1f} words a sentence"


def test_simple_has_no_unmarked_jargon() -> None:
    for key, entry in KEYS.items():
        unmarked = SLOT.sub(" ", MARKUP.sub(" ", entry["simple"])).lower()
        assert "`" not in unmarked, f"{key}: no code in the simple words"
        found = [word for word in JARGON if re.search(rf"\b(?:{word})\b", unmarked)]
        assert not found, f"{key}: mark these as terms or say them plainly: {found}"


def test_every_term_resolves() -> None:
    # The shared glossary is exactly the tour's set: no stage term was added to it.
    assert set(GLOSSARY) == SPEC_TERMS
    assert not set(TERMS) & set(GLOSSARY), "a term in the glossary is referenced, not copied"
    assert all(isinstance(text, str) and text.strip() for text in TERMS.values())
    used_everywhere: set[str] = set()
    for key, entry in KEYS.items():
        used = {m[1] for text in texts(entry) for m in MARKUP.finditer(text)}
        assert used == set(entry["terms"]), f"{key}: the marked terms are not the listed terms"
        assert used <= set(GLOSSARY) | set(TERMS), f"{key}: {used - set(GLOSSARY) - set(TERMS)}"
        used_everywhere |= used
        for text in texts(entry):
            left = MARKUP.sub("", text)
            assert "[[" not in left and "]]" not in left, f"{key}: a broken mark"
            assert left.count("`") % 2 == 0, f"{key}: an unclosed code span"
    assert set(TERMS) <= used_everywhere, f"a stage term no text opens: {set(TERMS) - used_everywhere}"


def test_every_doc_link_exists() -> None:
    for key, entry in KEYS.items():
        doc = entry["doc"]
        assert doc is None or (ROOT / doc).is_file(), f"{key}: {doc}"
        assert doc is None or "://" not in doc, key


def test_slots_are_only_tool_gate_and_n() -> None:
    for key, entry in KEYS.items():
        for text in texts(entry):
            slots = set(SLOT.findall(text))
            assert slots <= SLOTS, f"{key}: {slots - SLOTS}"
            assert "{" not in SLOT.sub("", text) and "}" not in SLOT.sub("", text), f"{key}: a stray brace"
            # A slot is used only where the beat of that key can fill it (S71 step 3), and the same in both texts.
            assert ("gate" in slots) <= (key in GATE_KEYS), key
            assert ("n" in slots) <= (key in N_KEYS), key


def test_every_slot_can_be_filled_from_the_beats_of_the_sample() -> None:
    """The way S71 fills a slot: `tool` falls back to a stand-in, `gate` and `n` need a field on the beat."""
    for act in load_sample()["acts"]:
        for beat in act["beats"]:
            slots = {s for text in texts(KEYS[beat["narration"]]) for s in SLOT.findall(text)}
            if "gate" in slots:
                assert beat.get("gate") or beat["narration"] == "lifecycle.rejected", beat["id"]
            if "n" in slots:
                room = beat.get("room") or {}
                fields = (beat.get("count"), room.get("decoy_reads"), beat.get("step"))
                assert any(value is not None for value in fields), beat["id"]
    assert SAMPLE.is_file()


def test_verified_basic_says_g5_was_skipped() -> None:
    for text in texts(KEYS["lifecycle.verified_basic"]):
        words = plain(text).lower()
        assert "g5" in words and "skipped" in words, text
        assert "no challenger model was configured" in words, text
    assert "no challenger model was configured" in UI["skipped_reason_G5"].lower()
    for gate in ("G1", "G2", "G3", "G4", "G5", "G6"):
        skipped = KEYS[f"gate.{gate}.skipped"]
        assert all("skipped" in plain(t).lower() for t in texts(skipped)), gate


def test_no_hype_words() -> None:
    # `evidence_not_proof` is the one place that may say "proof", and only to say a clean result is not that.
    assert "not proof" in UI["evidence_not_proof"]
    text = " ".join(all_strings(SCRIPT)).lower().replace("not proof", "")
    for banned in HYPE:
        assert not re.search(rf"\b{re.escape(banned)}\b", text), banned
    for word in (r"\blive\b", r"\breal-time\b", r"\bhacked\b", r"\battacker\b"):
        assert not re.search(word, text), word


def test_no_measurement_is_typed_into_the_script() -> None:
    """H1: a number reaches the page through a slot. Only gate ids and names inside code spans carry digits."""
    for key, entry in KEYS.items():
        for text in texts(entry):
            bare = re.sub(r"`[^`]*`", "", text)
            bare = re.sub(r"\bG[1-7]\b", "", bare)
            assert not re.search(r"\d", SLOT.sub("", bare)), f"{key}: {text}"


def test_the_technical_text_names_real_things() -> None:
    names = {tool.name for tool in META_TOOLS}
    for key, entry in KEYS.items():
        for span in re.findall(r"`([^`]+)`", entry["technical"]):
            if span.endswith(".py"):
                assert (ROOT / "src" / "toolforge" / span).is_file() or (ROOT / span).is_file(), (
                    f"{key}: {span}"
                )
            elif re.fullmatch(r"forge_[a-z_]+", span):
                assert span in names, f"{key}: {span}"
        match = re.fullmatch(r"gate\.(G\d)\.\w+", key)
        if match:
            assert match[1] in entry["technical"], f"{key} does not name {match[1]}"
    for key in (k for k in KEYS if k.startswith("call.")):
        assert f"`{key.removeprefix('call.')}`" in KEYS[key]["technical"], key


def test_the_agent_is_never_called_a_model_and_the_replay_is_never_called_a_run() -> None:
    for key in ("task.prompt", "say.agent", "act.intro.forge", "act.intro.attack"):
        for text in texts(KEYS[key]):
            assert not re.search(r"agent[^.]*\b(?:is|was) an? (?:language )?model", plain(text).lower()), key
    assert "scripted" in KEYS["say.agent"]["technical"]
    assert "scripted" in UI["scripted_label"] and "no language model" in UI["scripted_label"]
    assert UI["replay_label"].startswith("Replay of a recorded run.")
    assert "scripted" in UI["replay_label"] and "real" in UI["replay_label"]


def test_ui_has_every_string_the_parts_need() -> None:
    assert set(UI) == UI_KEYS
    assert set(UI["controls"]) == CONTROLS
    assert set(UI["panes"]) == PANES
    assert set(UI["tabs"]) == TABS
    assert all(isinstance(text, str) and text.strip() for text in all_strings(UI))
    # Slots in `ui` are a fixed list, and the strings that need one have it.
    for text in all_strings(UI):
        assert set(SLOT.findall(text)) <= UI_SLOTS, text
    assert UI["took_shown"] == "took {real} s, shown in {shown} s"
    assert UI["controls"]["speed_value"] == "{x}x"
    assert UI["controls"]["beat_of"] == "Beat {i} of {n}"
    assert UI["controls"]["act_n"] == "Act {n}: {title}"
    assert "{reason}" in UI["withheld"]
    for text in all_strings({k: v for k, v in UI.items() if k not in {"controls", "withheld", "took_shown"}}):
        assert "{" not in text, text
    assert "browser" in UI["tamper_note"] and "not the recorded ledger" in UI["tamper_note"]
    assert UI["task_label"] == "You (the task)"
    assert "benchmark" in UI["not_a_benchmark"]


@pytest.mark.parametrize("variant", ["simple", "technical"])
def test_every_text_is_a_sentence(variant: str) -> None:
    for key, entry in KEYS.items():
        text = plain(entry[variant]).strip()
        assert text[0].isupper() or text[0] in "`{", f"{key}: starts with {text[:12]!r}"
        assert text[-1] in ".!?", f"{key}: no final stop"
