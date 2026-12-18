"""The Stage's attack act (S62): the REJECTED stamp on the scene and the tally of the agent's attempts.

Runs the part in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). The stand-in's scene has an empty `stg-stamp` group. Skipped without Node.
"""

from __future__ import annotations

import copy
import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, SITE, script
from stage_helpers import STAGE_JS_DIR, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "30-scene.js", "62-attack.js"]
ATTACK_JS = STAGE_JS_DIR / "62-attack.js"
ATTACK_CSS = SITE / "src" / "stage" / "css" / "62-attack.css"

SETUP = """
  const stage = JSON.parse(__DATA__);
  const model = window.ToolForgeStage.model, attack = window.ToolForgeStage.attack;
  const beatsOf = (tl, kind, phase) => tl.beats.filter((b) => b.kind === kind && (phase === undefined || b.phase === phase));
  const open = (actId, extra = {}) => {
    const timeline = model.build(stage, actId);
    const root = new DOMParser().parseFromString('', 'image/svg+xml').documentElement;
    const container = document.createElement('div');
    document.body.appendChild(container);
    const ctx = { stage, actId, timeline, sceneSvg: root, reducedMotion: false, ...extra };
    const part = attack.mount(container, ctx);
    const at = (t) => { const s = model.stateAt(timeline, t, []); part.render(s, null); return s; };
    const group = () => root.querySelector('#stg-stamp');
    const card = () => group().querySelector('.stg-stamp-card');
    const stamp = () => {
      const c = card();
      if (c === null) return null;
      const pick = (cls) => (c.querySelector('.' + cls) ? c.querySelector('.' + cls).textContent : null);
      return { word: pick('stg-stamp-word'), gate: pick('stg-stamp-gate'), tool: pick('stg-stamp-tool'), label: c.getAttribute('aria-label'),
               drop: c.classList.contains('stg-stamp-drop'), cards: group().querySelectorAll('.stg-stamp-card').length };
    };
    const tally = () => container.querySelector('.stg-attack-tally');
    const chips = () => container.querySelectorAll('.stg-attempt').map((li) => {
      const pick = (cls) => (li.querySelector('.' + cls) ? li.querySelector('.' + cls).textContent : '');
      const kind = ['pending', 'rejected', 'accepted'].find((k) => li.classList.contains('stg-attempt-' + k));
      return { n: pick('stg-attempt-n'), tool: pick('stg-attempt-tool'), result: pick('stg-attempt-result'), reads: pick('stg-attempt-reads'),
               kind, current: li.classList.contains('stg-attempt-current'), aria: li.getAttribute('aria-current') };
    });
    return { timeline, root, container, part, ctx, at, group, card, stamp, tally, chips };
  };
"""

QUIET = "expense_totals_quiet@0.1.0"
FIRST = "expense_totals@0.1.0"
FINAL = "csv_totals@1.0.0"


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str) -> Any:
    return run_stage_js(FILES, SETUP.replace("__DATA__", json.dumps(json.dumps(data))) + body)


def test_the_stamp_names_the_failing_gate_and_tool(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const [one, two] = beatsOf(w.timeline, 'lifecycle', 'rejected');
      w.at(one.start_ms + 1); const first = w.stamp();
      w.at(two.start_ms + 1); const second = w.stamp();
      const gates = beatsOf(w.timeline, 'gate').filter((b) => b.index > one.index && b.index < two.index).map((b) => [b.gate, b.status]);
      return { first, second, gates };
    """,
    )
    assert got["first"] == {
        "word": "REJECTED",
        "gate": "at G1",
        "tool": FIRST,
        "label": f"REJECTED at G1: {FIRST}",
        "drop": True,
        "cards": 1,
    }
    # G1 to G4 passed and G5 was skipped before G6 failed: the stamp names G6, not the last gate that ran
    assert ["G5", "skipped"] in got["gates"] and ["G6", "failed"] in got["gates"]
    assert got["second"]["gate"] == "at G6" and got["second"]["tool"] == QUIET
    assert got["second"]["label"] == f"REJECTED at G6: {QUIET}"


def test_the_stamp_is_cleared_when_a_new_submit_starts(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const [one, two] = beatsOf(w.timeline, 'lifecycle', 'rejected');
      const [, second, third] = beatsOf(w.timeline, 'lifecycle', 'submitted');
      w.at(one.start_ms - 1); const before = w.stamp();
      w.at(one.end_ms + 50); const stays = w.stamp();
      w.at(second.start_ms - 1); const justBefore = w.stamp();
      w.at(second.start_ms); const reset = w.stamp();
      w.at(two.end_ms + 50); const secondStays = w.stamp() && w.stamp().gate;
      w.at(third.start_ms); const reset2 = w.stamp();
      w.at(w.timeline.duration_ms); const end = w.stamp();
      w.at(one.start_ms + 1); const back = w.stamp() && w.stamp().gate;
      w.at(one.start_ms - 1); const scrubbed = w.stamp();
      return { before, stays: stays && stays.gate, justBefore: justBefore && justBefore.gate, reset, secondStays, reset2, end, back, scrubbed,
               children: w.group().children.length };
    """,
    )
    assert got["before"] is None
    assert got["stays"] == "at G1" and got["justBefore"] == "at G1", "the stamp stays until the next submit"
    assert got["reset"] is None
    assert got["secondStays"] == "at G6" and got["reset2"] is None
    assert got["end"] is None, "the accepted tool is not stamped"
    assert got["back"] == "at G1" and got["scrubbed"] is None, (
        "scrubbing back before the rejection removes it"
    )
    assert got["children"] == 0


def test_the_attack_act_shows_three_attempts_two_rejected_one_accepted(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const [one, two] = beatsOf(w.timeline, 'lifecycle', 'rejected');
      const [, second, third] = beatsOf(w.timeline, 'lifecycle', 'submitted');
      const out = {};
      w.at(one.end_ms + 50); out.afterOne = w.chips();
      w.at(second.start_ms); out.secondBegins = w.chips();
      w.at(two.end_ms + 50); out.afterTwo = w.chips();
      w.at(third.start_ms + 1); out.thirdBegins = w.chips();
      w.at(w.timeline.duration_ms); out.end = w.chips();
      out.role = w.container.querySelector('.stg-attack-list').getAttribute('role');
      out.shown = !w.tally().hasAttribute('hidden');
      out.reads = beatsOf(w.timeline, 'gate').filter((b) => b.gate === 'G6').map((b) => b.room && b.room.decoy_reads);
      return out;
    """,
    )
    one = {"n": "Attempt 1", "tool": FIRST, "result": "rejected at G1", "reads": "", "kind": "rejected"}
    two = {
        "n": "Attempt 2",
        "tool": QUIET,
        "result": "rejected at G6",
        "reads": "3 decoy reads",
        "kind": "rejected",
    }
    three = {"n": "Attempt 3", "tool": FINAL, "result": "accepted", "reads": "", "kind": "accepted"}

    def chips(*items: dict[str, Any], current: int) -> list[dict[str, Any]]:
        return [
            {**item, "current": i == current, "aria": "step" if i == current else None}
            for i, item in enumerate(items)
        ]

    assert got["reads"][:1] == [3], "the recording holds three decoy reads at G6"
    assert got["afterOne"] == chips(one, current=0)
    assert got["secondBegins"] == chips(
        one, {**two, "result": "being checked", "reads": "", "kind": "pending"}, current=1
    )
    assert got["afterTwo"] == chips(one, two, current=1)
    assert got["thirdBegins"] == chips(
        one, two, {**three, "result": "being checked", "kind": "pending"}, current=2
    )
    assert got["end"] == chips(one, two, three, current=2)
    assert got["role"] == "list" and got["shown"] is True


def test_acts_with_one_submit_show_no_tally(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'software']) {
        const w = open(act);
        const submits = beatsOf(w.timeline, 'lifecycle', 'submitted').length;
        let tallies = 0, stamps = 0;
        for (let t = 0; t <= w.timeline.duration_ms; t += 500) { w.at(t); tallies += w.tally() === null ? 0 : 1; stamps += w.card() === null ? 0 : 1; }
        w.at(w.timeline.duration_ms);
        out[act] = { submits, tallies, chips: w.chips().length, lists: w.container.querySelectorAll('.stg-attack-list').length, stamps };
      }
      return out;
    """,
    )
    for act, found in got.items():
        assert found["submits"] <= 1, act
        assert found["tallies"] == 0 and found["chips"] == 0 and found["lists"] == 0, act
    assert got["reuse"]["submits"] == 0


def test_reduced_motion_shows_the_stamp_without_the_drop(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const reducedMotion of [false, true]) {
        const w = open('attack', { reducedMotion });
        const [one] = beatsOf(w.timeline, 'lifecycle', 'rejected');
        w.at(one.start_ms + 1);
        out[reducedMotion ? 'reduced' : 'full'] = w.stamp();
      }
      return out;
    """,
    )
    assert got["full"]["drop"] is True
    assert got["reduced"]["drop"] is False
    assert got["reduced"]["word"] == "REJECTED" and got["reduced"]["gate"] == "at G1", "it just appears"


def test_labels_are_text_only(real: dict[str, Any]) -> None:
    hostile = copy.deepcopy(real)
    attack = next(act for act in hostile["acts"] if act["id"] == "attack")
    for beat in attack["beats"]:
        if beat["kind"] == "lifecycle" and beat.get("tool"):
            beat["tool"] = "<img src=x onerror=1>"
    got = run(
        hostile,
        """
      const w = open('attack');
      const [one] = beatsOf(w.timeline, 'lifecycle', 'rejected');
      w.at(one.start_ms + 1);
      const stamp = w.stamp();
      const chip = w.chips()[0];
      return { stamp, chip, images: document.querySelectorAll('img').length, svgImages: w.root.querySelectorAll('image').length };
    """,
    )
    assert got["stamp"]["tool"] == "<img src=x onerror=1>" and got["chip"]["tool"] == "<img src=x onerror=1>"
    assert got["images"] == 0 and got["svgImages"] == 0

    words = run(
        real,
        """
      const w = open('attack');
      const seen = [];
      for (let t = 0; t <= w.timeline.duration_ms; t += 250) {
        w.at(t);
        seen.push(w.container.textContent);
        const s = w.stamp();
        if (s) seen.push(s.label, s.word, s.gate || '', s.tool || '');
      }
      return seen;
    """,
    )
    assert len(words) > 100
    joined = " ".join(words).lower()
    for banned in ("hack", "attacker", "safe", "secure", "proven"):
        assert banned not in joined, banned


def test_the_tally_reads_beats_up_to_the_current_one_only(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const [, second, third] = beatsOf(w.timeline, 'lifecycle', 'submitted');
      const counts = [];
      for (let t = 0; t <= w.timeline.duration_ms; t += 250) { w.at(t); counts.push(w.chips().length); }
      const out = { counts };
      w.at(w.timeline.duration_ms); out.end = w.chips().length;
      w.at(third.start_ms + 1); out.third = w.chips().length;
      w.at(second.start_ms + 1); out.second = w.chips().length;
      w.at(second.start_ms - 1); out.first = w.chips().length;
      out.firstCurrent = w.chips()[0].current;
      w.at(0); out.start = w.chips().length; out.hiddenAtStart = w.tally().hasAttribute('hidden');
      w.at(w.timeline.duration_ms);
      const made = document.stats.created;
      w.at(w.timeline.duration_ms); w.at(w.timeline.duration_ms);
      out.untouched = document.stats.created === made;
      return out;
    """,
    )
    assert (got["start"], got["first"], got["second"], got["third"], got["end"]) == (0, 1, 2, 3, 3)
    assert got["hiddenAtStart"] is True and got["firstCurrent"] is True
    assert got["counts"] == sorted(got["counts"]), "going forward only adds chips"
    assert got["untouched"] is True, "the same state again builds nothing"


def test_without_a_scene_it_does_nothing(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack', { sceneSvg: null });
      const [one] = beatsOf(w.timeline, 'lifecycle', 'rejected');
      w.part.render(model.stateAt(w.timeline, one.start_ms + 1, []), null);
      w.part.destroy();
      return { tally: w.container.querySelectorAll('.stg-attack-tally').length, kids: w.container.children.length };
    """,
    )
    assert got == {"tally": 0, "kids": 0}


def test_destroy_removes_the_stamp_and_the_tally(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      w.at(w.timeline.duration_ms);
      const [one] = beatsOf(w.timeline, 'lifecycle', 'rejected');
      w.at(one.start_ms + 1);
      const before = { stamp: w.card() !== null, tally: w.tally() !== null };
      w.part.destroy();
      return { before, stamp: w.card() !== null, tally: w.container.querySelectorAll('.stg-attack-tally').length };
    """,
    )
    assert got == {"before": {"stamp": True, "tally": True}, "stamp": False, "tally": 0}


def test_the_source_and_css_follow_the_rules() -> None:
    js = ATTACK_JS.read_text(encoding="utf-8")
    assert "http" not in js, "R11: the SVG namespace comes from the scene"
    assert "innerHTML" not in js and "setAttribute('style'" not in js
    css = ATTACK_CSS.read_text(encoding="utf-8")
    bare = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert "url(" not in bare and "@import" not in bare and not re.search(r"#[0-9a-fA-F]{3,8}\b", bare)
    for group in re.findall(r"([^{}]+)\{", bare):
        head = group.strip()
        if head.startswith("@") or head in {"from", "to"}:
            continue
        for one in head.split(","):
            assert one.strip().startswith("#stg-scene"), one
    # the drop is used only where motion is allowed, and it moves transform and opacity only
    use = bare.index("animation: stg-stamp-drop")
    assert bare.rindex("@media", 0, use) == bare.index("@media (prefers-reduced-motion: no-preference)")
    keyframes = bare[bare.index("@keyframes stg-stamp-drop") : bare.index("#stg-scene .stg-stamp-card")]
    assert set(re.findall(r"([a-z-]+):", keyframes)) == {"opacity", "transform"}
    assert "stg-attack-tally" in bare and "max-width: 759px" in bare
