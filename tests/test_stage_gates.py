"""The Stage's gate strip (S31): seven stations that say, for the current moment, which gate is being worked, which passed, failed or
were skipped, and how long each really took against how long the stage shows it.

Runs the strip in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, SITE, script
from stage_helpers import STAGE_JS_DIR, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "31-gates.js"]
UI = json.loads((SITE / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]
GATE_JS = STAGE_JS_DIR / "31-gates.js"
GATE_CSS = SITE / "src" / "stage" / "css" / "31-gates.css"

SETUP = """
  const stage = JSON.parse(__DATA__);
  const model = window.ToolForgeStage.model, gates = window.ToolForgeStage.gates;
  const STATES = ['pending', 'working', 'passed', 'failed', 'skipped'];
  const gateBeats = (tl, g) => tl.beats.filter((b) => b.kind === 'gate' && b.gate === g);
  const open = (actId, extra = {}, ui = __UI__) => {
    const timeline = model.build(stage, actId);
    const container = document.createElement('div');
    document.body.appendChild(container);
    const ctx = { stage, actId, timeline, script: { ui }, sceneSvg: { namespaceURI: 'urn:stage-test:svg' }, reducedMotion: false, ...extra };
    const part = gates.mount(container, ctx);
    const at = (t) => { const s = model.stateAt(timeline, t, []); part.render(s, null); return s; };
    const read = (id) => {
      const li = container.querySelector('li[data-gate="' + id + '"]');
      const one = (c) => li.querySelector('.' + c);
      const path = li.querySelector('path');
      return {
        states: STATES.filter((s) => li.classList.contains('is-' + s)), word: one('stg-gate-word').textContent,
        time: one('stg-gate-time').textContent, reason: one('stg-gate-reason').textContent,
        timeHidden: one('stg-gate-time').hidden, reasonHidden: one('stg-gate-reason').hidden, label: li.getAttribute('aria-label'),
        d: path ? path.getAttribute('d') : null, mark: path ? null : one('stg-gate-glyph').textContent, name: one('stg-gate-name').textContent,
      };
    };
    const all = () => ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'].map(read);
    return { timeline, container, part, ctx, at, read, all };
  };
"""


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str, ui: dict[str, Any] | None = None) -> Any:
    setup = SETUP.replace("__DATA__", json.dumps(json.dumps(data))).replace(
        "__UI__", json.dumps(UI if ui is None else ui)
    )
    return run_stage_js(FILES, setup + body)


def test_seven_cells_with_ids_and_names(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const items = w.container.querySelectorAll('li');
      const root = w.container.querySelector('.stg-gates');
      return {
        ids: items.map((li) => li.getAttribute('data-gate')), names: w.all().map((c) => c.name),
        heads: items.map((li) => li.querySelector('.stg-gate-id').textContent),
        group: [root.getAttribute('role'), root.getAttribute('aria-label')], list: items.every((li) => li.parentNode.tagName === 'ol'),
        lists: w.container.querySelectorAll('ol').length,
      };
    """,
    )
    doc = (ROOT / "docs" / "verification.md").read_text(encoding="utf-8")
    gates_table = doc.split("<!-- gates:begin -->")[1].split("<!-- gates:end -->")[0]
    table = re.findall(r"^\| (G[1-7]) \| ([^|]+?) \|", gates_table, re.M)
    assert [i for i, _ in table] == got["ids"] == got["heads"] == [f"G{n}" for n in range(1, 8)]
    assert [n for _, n in table] == got["names"]  # the names are the table in docs/verification.md
    assert got["group"][0] == "group" and got["group"][1] and got["list"] and got["lists"] == 1


def test_each_state_has_a_word_a_glyph_and_an_outline_class(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const forge = open('forge'), attack = open('attack'), plain = open('attack', { sceneSvg: null });
      const [g1, g5] = [gateBeats(forge.timeline, 'G1')[0], gateBeats(forge.timeline, 'G5')[0]];
      const failed = gateBeats(attack.timeline, 'G1').find((b) => b.status === 'failed');
      const seen = {};
      forge.at(0); seen.pending = forge.read('G1');
      forge.at(g1.start_ms + 10); seen.working = forge.read('G1');
      forge.at(g1.end_ms); seen.passed = forge.read('G1');
      forge.at(g5.end_ms); seen.skipped = forge.read('G5');
      attack.at(failed.end_ms); seen.failed = attack.read('G1');
      plain.at(failed.end_ms); const marks = { failed: plain.read('G1').mark };
      plain.at(gateBeats(plain.timeline, 'G1').find((b) => b.status === 'passed').end_ms); marks.passed = plain.read('G1').mark;
      plain.at(gateBeats(plain.timeline, 'G5')[0].end_ms); marks.skipped = plain.read('G5').mark;
      plain.at(0); marks.pending = plain.read('G1').mark; marks.noPath = plain.read('G1').d;
      return { seen, marks };
    """,
    )
    words = {
        "pending": "waiting",
        "working": "working",
        "passed": "passed",
        "failed": "failed",
        "skipped": "skipped",
    }
    for state, cell in got["seen"].items():
        assert cell["states"] == [state], state  # one outline class at a time
        assert cell["word"] == words[state] and cell["d"], state
    assert len({cell["d"] for cell in got["seen"].values()}) == 5  # five different glyphs
    assert got["marks"]["passed"] == "✓" and got["marks"]["failed"] == "✗"  # plain text marks without a scene
    assert (
        got["marks"]["skipped"] != got["marks"]["passed"]
        and got["marks"]["pending"]
        and got["marks"]["noPath"] is None
    )


def test_a_skipped_gate_shows_its_reason_and_no_duration(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const g5 = gateBeats(w.timeline, 'G5')[0];
      w.at(g5.end_ms);
      const scripted = w.read('G5');
      const bare = open('forge', {}, {}); bare.at(g5.end_ms);
      return { scripted, bare: bare.read('G5'), beatText: g5.text, others: w.all().filter((c) => c.states[0] === 'passed').map((c) => c.reason) };
    """,
    )
    cell = got["scripted"]
    assert cell["states"] == ["skipped"] and cell["word"] == "skipped"
    assert cell["reason"] == UI["skipped_reason_G5"] and cell["reasonHidden"] is False
    assert cell["time"] == "not run" and "took" not in cell["time"] and cell["timeHidden"] is False
    assert (
        got["bare"]["reason"] == got["beatText"] and got["bare"]["time"] == "not run"
    )  # no script sentence: what the recording said
    assert set(got["others"]) == {""}  # only a skipped gate has a reason


def test_a_finished_gate_shows_real_and_shown_times(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const g6 = gateBeats(w.timeline, 'G6')[0], g1 = gateBeats(w.timeline, 'G1')[0];
      w.at(g6.start_ms + 10); const working = w.read('G6');
      w.at(g6.end_ms);
      const custom = open('forge', {}, { took_shown: 'real {real} / shown {shown}' }); custom.at(g6.end_ms);
      return { g6: w.read('G6'), g1: w.read('G1'), working, pending: w.read('G7'), custom: custom.read('G6').time,
               real: g6.duration_ms, shown: g6.show_ms };
    """,
    )
    assert (got["real"], got["shown"]) == (7310, 3600)
    assert (
        got["g6"]["time"] == "took 7.3 s, shown in 3.6 s"
    )  # the real time and the time the stage gives it, always both (H5)
    assert got["g1"]["time"] == "took 0.4 s, shown in 2.3 s"
    assert got["custom"] == "real 7.3 / shown 3.6"  # the sentence is the script's
    assert got["working"]["time"] == "" and got["working"]["timeHidden"] is True
    assert got["pending"]["time"] == "" and got["pending"]["states"] == ["pending"]


def test_a_null_duration_says_not_measured(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      stage.acts.find((a) => a.id === 'forge').beats.find((b) => b.kind === 'gate' && b.gate === 'G3').duration_ms = null;
      const w = open('forge');
      const g3 = gateBeats(w.timeline, 'G3')[0];
      w.at(g3.end_ms); const g3Cell = w.read('G3');
      w.at(w.timeline.duration_ms); const g7Cell = w.read('G7');
      const worded = open('forge', {}, { not_measured: 'no figure' }); worded.at(g3.end_ms);
      return { g3: g3Cell, g7: g7Cell, worded: worded.read('G3').time };
    """,
    )
    assert got["g3"]["states"] == ["passed"] and got["g3"]["time"] == "not measured"  # never 0 s
    assert (
        got["g7"]["states"] == ["passed"] and got["g7"]["time"] == "not measured"
    )  # the operator's wait is not timed
    assert got["worded"] == "no figure"


def test_a_failed_gate_does_not_make_later_gates_look_passed(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const g1 = gateBeats(w.timeline, 'G1'), g6 = gateBeats(w.timeline, 'G6');
      const failed = g1.find((b) => b.status === 'failed');
      const out = {};
      w.at(failed.end_ms); out.afterG1 = w.all();
      const submits = w.timeline.beats.filter((b) => b.kind === 'lifecycle' && b.phase === 'submitted');
      w.at(submits[1].start_ms); out.secondSubmit = w.all();
      const g6failed = g6.find((b) => b.status === 'failed');
      w.at(g6failed.end_ms); out.afterG6 = w.all();
      const g6ok = g6.find((b) => b.status === 'passed');
      w.at(g6ok.end_ms); out.afterG6ok = w.all();
      w.at(w.timeline.duration_ms); out.end = w.all();
      return out;
    """,
    )
    after = got["afterG1"]
    assert after[0]["states"] == ["failed"] and after[0]["word"] == "failed"
    for cell in after[1:]:
        assert cell["states"] == ["pending"] and cell["word"] == "not reached", (
            cell
        )  # not waiting, not passed, not run
    assert {c["word"] for c in got["secondSubmit"]} == {"waiting"}  # a new submit starts clean
    final = got["afterG6"]
    assert [c["states"][0] for c in final] == [
        "passed",
        "passed",
        "passed",
        "passed",
        "skipped",
        "failed",
        "pending",
    ]
    assert final[6]["word"] == "not reached"
    ok = got["afterG6ok"]
    assert [c["states"][0] for c in ok] == [
        "passed",
        "passed",
        "passed",
        "passed",
        "skipped",
        "passed",
        "pending",
    ]
    assert ok[6]["word"] == "waiting"  # nothing failed this time, so the last gate is still to come
    assert [c["states"][0] for c in got["end"]] == [
        "passed",
        "passed",
        "passed",
        "passed",
        "skipped",
        "passed",
        "passed",
    ]


def test_labels_are_text_not_markup(real: dict[str, Any]) -> None:
    hostile = '<img src=x onerror="alert(1)">'
    got = run(
        real,
        """
      const hostile = '<img src=x onerror="alert(1)">';
      stage.acts.find((a) => a.id === 'forge').beats.find((b) => b.kind === 'gate' && b.gate === 'G5').text = hostile;
      const w = open('forge', {}, { took_shown: '<b>{real}</b> {shown}', skipped_reason_G4: hostile });
      const g5 = gateBeats(w.timeline, 'G5')[0];
      w.at(g5.end_ms);
      const cells = w.container.querySelectorAll('li');
      return { reason: w.read('G5').reason, time: w.read('G6').time, g1: w.read('G1').time,
               children: cells.map((li) => ['stg-gate-word', 'stg-gate-time', 'stg-gate-reason'].map((c) => li.querySelector('.' + c).children.length)),
               tags: ['img', 'b', 'script'].map((t) => w.container.querySelectorAll(t).length) };
    """,
        ui={"took_shown": "<b>{real}</b> {shown}", "skipped_reason_G4": hostile},
    )
    assert got["reason"] == hostile  # shown as the characters it is made of
    assert got["g1"] == "<b>0.4</b> 2.3"
    assert all(
        count == 0 for row in got["children"] for count in row
    )  # the three text spans hold text and no elements
    assert got["tags"] == [0, 0, 0]


def test_only_changed_cells_are_touched(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const g1 = gateBeats(w.timeline, 'G1')[0], g2 = gateBeats(w.timeline, 'G2')[0];
      const cells = () => w.container.querySelectorAll('li').map((li) => JSON.stringify(li));
      const counts = () => ({ ...document.stats });
      const elements = () => document.querySelectorAll('div, ol, li, span, svg, path').length;
      const delta = (a, b) => Object.fromEntries(Object.keys(a).map((k) => [k, b[k] - a[k]]));
      w.at(g1.start_ms + 10);
      const first = cells(), c0 = counts();
      w.at(g1.start_ms + 10);
      const same = delta(c0, counts());
      w.at(g1.start_ms + 700);  // the gate is further along, but nothing the strip shows has changed
      const moved = delta(c0, counts());
      const c1 = counts(), made = elements();
      w.at(g1.end_ms);
      const changed = cells().map((s, i) => (s === first[i] ? null : i)).filter((i) => i !== null);
      const appended = delta(c1, counts()).appended;
      const sameElements = elements() === made;
      const before = cells();
      w.at(g2.start_ms + 10);
      const next = cells().map((s, i) => (s === before[i] ? null : i)).filter((i) => i !== null);
      return { same, moved, changed, appended, sameElements, next, laterElements: elements() === made };
    """,
    )
    assert all(v == 0 for v in got["same"].values()) and all(v == 0 for v in got["moved"].values())
    assert got["changed"] == [0]  # only G1 differs after G1 finishes
    assert (
        got["appended"] == 0 and got["sameElements"] and got["laterElements"]
    )  # no element is added after mount
    assert got["next"] == [1]


def test_labels_for_assistive_tech_follow_the_state(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const g1 = gateBeats(w.timeline, 'G1')[0], g5 = gateBeats(w.timeline, 'G5')[0];
      const out = {};
      out.start = w.all().map((c) => c.label);
      w.at(g1.start_ms + 10); out.working = w.read('G1').label;
      w.at(g5.end_ms); out.later = [w.read('G1').label, w.read('G5').label, w.read('G6').label];
      return out;
    """,
    )
    assert got["start"] == [f"Gate G{n}: waiting" for n in range(1, 8)]
    assert got["working"] == "Gate G1: working"
    assert got["later"] == ["Gate G1: passed", "Gate G5: skipped", "Gate G6: waiting"]


def test_every_cell_matches_the_state_at_every_moment(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        let bad = 0, checked = 0;
        for (let t = -100; t <= w.timeline.duration_ms + 100; t += 130) {
          const s = w.at(t);
          for (const [i, c] of w.all().entries()) {
            const id = 'G' + (i + 1), want = s.gates[id].state;
            checked += 1;
            if (c.states.length !== 1 || c.states[0] !== want || c.label !== 'Gate ' + id + ': ' + c.word || c.word === '') bad += 1;
            if ((want === 'passed' || want === 'failed') && c.time === '') bad += 1;
            if (c.word === 'passed' && want !== 'passed') bad += 1;
          }
        }
        out[act] = { bad, checked };
      }
      return out;
    """,
    )
    for act in ("forge", "reuse", "attack", "software"):
        assert got[act]["bad"] == 0 and got[act]["checked"] > 100, act


def test_it_does_nothing_without_a_container_and_destroy_removes_it(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const none = [gates.mount(null, w.ctx), gates.mount(document.createElement('div'), null)];
      const before = w.container.children.length;
      w.part.destroy();
      let threw = false;
      try { w.part.render(model.stateAt(w.timeline, 0, []), null); } catch (error) { threw = true; }
      return { none, before, after: w.container.children.length, threw };
    """,
    )
    assert got == {"none": [None, None], "before": 1, "after": 0, "threw": False}


def test_the_source_has_no_markup_writes_namespace_address_style_or_timer() -> None:
    source = GATE_JS.read_text(encoding="utf-8")
    for banned in (
        r"innerHTML|outerHTML|insertAdjacentHTML",
        r"\bstyle\b",
        r"https?:",
        r"2000/svg",
        r"setTimeout|setInterval",
        r"Date\b",
    ):
        assert not re.search(banned, source), banned
    assert "\r" not in source and source.endswith("\n")
    for banned in (r"#[0-9a-fA-F]{3,8}\b", r"url\(", r"@import", r"@keyframes", r"animation", r"https?:"):
        assert not re.search(banned, GATE_CSS.read_text(encoding="utf-8")), (
            banned
        )  # motion lives in 90-motion.css (R6)
    selectors = re.findall(
        r"([^{}]+)\{", re.sub(r"/\*.*?\*/", "", GATE_CSS.read_text(encoding="utf-8"), flags=re.S)
    )
    for group in selectors:
        for one in group.split(","):
            assert one.strip().startswith(("#stg-gates", "@media")), one
