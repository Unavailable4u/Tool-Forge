"""The Stage's reuse pane (S63): act 1 and act 2 as bars on steps, gates and real wall time, with the note that it is one recording.

Runs the pane in Node on the stage's DOM stand-in, with the model (S20) turning time into state, on the real recording's data
(`demo/recordings/main` through the builder) and on the illustrative sample, whose steps and wall times are `null`. Skipped without
Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import STAGE_JS_DIR, load_sample, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "63-reuse.js"]
SCRIPT_UI = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]
CSS = STAGE_JS_DIR.parent / "css" / "63-reuse.css"

SETUP = """
  const model = window.ToolForgeStage.model, reuse = window.ToolForgeStage.reuse;
  const open = (actId, extra = {}) => {
    const timeline = model.build(stage, actId);
    const container = document.createElement('div');
    document.body.appendChild(container);
    const ctx = { stage, actId, timeline, script: { ui: scriptUi }, reducedMotion: false, ...extra };
    const part = reuse.mount(container, ctx);
    const at = (t) => { const s = model.stateAt(timeline, t, []); part.render(s, null); return s; };
    const q = (selector, from = container) => from.querySelector(selector);
    const all = (selector, from = container) => from.querySelectorAll(selector);
    const text = (el) => el.textContent;
    const table = () => all('.stg-reuse-row').map((row) => ({
      row: row.getAttribute('data-row'),
      title: text(q('.stg-reuse-title', row)),
      lines: all('.stg-reuse-line', row).map((line) => ({
        act: line.getAttribute('data-act'),
        label: text(q('.stg-reuse-act', line)),
        value: text(q('.stg-reuse-value', line)),
        bar: q('.stg-reuse-bar', line) ? q('.stg-reuse-bar', line).style.getPropertyValue('--stg-bar') : null,
        missing: q('.stg-reuse-track', line).classList.contains('stg-reuse-missing'),
        hiddenTrack: q('.stg-reuse-track', line).getAttribute('aria-hidden'),
      })),
    }));
    return { timeline, container, part, ctx, at, q, all, text, table };
  };
"""


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str, ui: dict[str, Any] | None = None) -> Any:
    head = (
        f"const stage = JSON.parse({json.dumps(json.dumps(data))});\n"
        f"const scriptUi = JSON.parse({json.dumps(json.dumps(SCRIPT_UI if ui is None else ui))});\n"
    )
    return run_stage_js(FILES, head + SETUP + body)


def without_act(data: dict[str, Any], act_id: str) -> dict[str, Any]:
    copy = json.loads(json.dumps(data))
    copy["acts"] = [a for a in copy["acts"] if a["id"] != act_id]
    return copy


def test_it_renders_three_rows_with_the_real_numbers(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return { rows: w.table(), bars: w.q('.stg-reuse-bars').hidden, hint: w.q('.stg-reuse-hint').hidden };
    """,
    )
    assert got["bars"] is False and got["hint"] is True
    assert [r["row"] for r in got["rows"]] == ["steps", "gates", "wall"]
    values = {r["row"]: [line["value"] for line in r["lines"]] for r in got["rows"]}
    assert values["steps"] == ["3 steps", "2 steps"]
    assert values["gates"][0] == "6 gates, 1 skipped"
    assert values["gates"][1].startswith("0 gates")
    assert values["wall"] == ["145.2 s", "6.9 s"]
    assert [line["act"] for line in got["rows"][0]["lines"]] == ["forge", "reuse"]
    assert [line["label"] for line in got["rows"][0]["lines"]] == ["Act 1: Forge", "Act 2: Reuse"]
    acts = {a["id"]: a["result"] for a in real["acts"]}
    assert (acts["forge"]["steps"], acts["reuse"]["steps"]) == (3, 2)
    assert (acts["forge"]["wall_ms"], acts["reuse"]["wall_ms"]) == (145230, 6919)
    gate_beats = {a["id"]: sum(b["kind"] == "gate" for b in a["beats"]) for a in real["acts"]}
    assert (gate_beats["forge"], gate_beats["reuse"]) == (6, 0)


def test_bars_are_scaled_to_the_larger_value_and_labelled_in_text(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return w.table();
    """,
    )
    want = {"steps": (3, 2), "gates": (6, 0), "wall": (145230, 6919)}
    for row in got:
        first, second = want[row["row"]]
        larger = max(first, second)
        assert [line["bar"] for line in row["lines"]] == [f"{first / larger:.4f}", f"{second / larger:.4f}"]
        assert max(float(line["bar"]) for line in row["lines"]) == 1.0
        for line in row["lines"]:
            assert re.search(r"\d", line["value"]) and re.search(r"[a-z]", line["value"]), "words and numbers"
            assert line["hiddenTrack"] == "true", "the bar is a picture; the text beside it carries the value"
    assert got[2]["lines"][1]["bar"] == "0.0476"


def test_the_not_a_benchmark_note_is_always_shown(real: dict[str, Any]) -> None:
    note = SCRIPT_UI["not_a_benchmark"]
    got = run(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        const states = {};
        for (const [name, t] of [['start', 0], ['middle', w.timeline.duration_ms / 2], ['end', w.timeline.duration_ms]]) {
          w.at(t);
          const n = w.q('.stg-reuse-note');
          states[name] = { text: w.text(n), hidden: n.hidden, parent: n.parentNode.hidden };
        }
        out[act] = states;
      }
      const bare = open('reuse', { script: {} });
      bare.at(bare.timeline.duration_ms);
      out.bare = bare.text(bare.q('.stg-reuse-note'));
      return out;
    """,
    )
    bare = got.pop("bare")
    assert "not a benchmark" in bare and "another run" in bare, "the note stays without the script file"
    for act, states in got.items():
        for name, state in states.items():
            assert state == {"text": note, "hidden": False, "parent": False}, (act, name)


def test_the_note_comes_from_the_script_when_it_is_there(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(0);
      return w.text(w.q('.stg-reuse-note'));
    """,
        ui={"not_a_benchmark": "One recording, one machine."},
    )
    assert got == "One recording, one machine."


def test_it_renders_nothing_when_an_act_is_missing(real: dict[str, Any]) -> None:
    for missing in ("forge", "reuse"):
        data = without_act(real, missing)
        got = run(
            data,
            """
          const container = document.createElement('div');
          const part = reuse.mount(container, { stage, actId: 'attack', script: { ui: scriptUi } });
          return { part, kids: container.childNodes.length };
        """,
        )
        assert got == {"part": None, "kids": 0}, missing
    got = run(
        real,
        """
      const container = document.createElement('div');
      return [reuse.mount(container, { stage: {} }), reuse.mount(null, { stage }), reuse.mount(container, null),
              container.childNodes.length];
    """,
    )
    assert got == [None, None, None, 0]


def test_a_missing_value_says_not_measured_and_draws_no_bar() -> None:
    sample = load_sample()
    acts = {a["id"]: a for a in sample["acts"]}
    assert acts["forge"]["result"]["steps"] is None and acts["reuse"]["result"]["wall_ms"] is None
    got = run(
        sample,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return w.table();
    """,
    )
    by_row = {r["row"]: r["lines"] for r in got}
    for row in ("steps", "wall"):
        for line in by_row[row]:
            assert line["value"] == "not measured" and line["bar"] is None and line["missing"] is True, row
    assert [line["bar"] for line in by_row["gates"]] == ["1.0000", "0.0000"], "gate beats are in the data"
    assert not any(line["missing"] for line in by_row["gates"])


def test_one_missing_value_leaves_the_other_bar_in_place(real: dict[str, Any]) -> None:
    data = json.loads(json.dumps(real))
    next(a for a in data["acts"] if a["id"] == "forge")["result"]["steps"] = None
    got = run(
        data,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return w.table()[0];
    """,
    )
    forge, reuse = got["lines"]
    assert (forge["value"], forge["bar"], forge["missing"]) == ("not measured", None, True)
    assert (reuse["value"], reuse["bar"], reuse["missing"]) == ("2 steps", "1.0000", False)


def test_estimated_tokens_are_not_shown_as_measured(real: dict[str, Any]) -> None:
    results = {a["id"]: a["result"] for a in real["acts"]}
    assert results["forge"]["tokens_estimated"] and results["reuse"]["tokens_estimated"]
    got = run(
        real,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return w.text(w.container);
    """,
    )
    assert "token" not in got.lower()
    for act in ("forge", "reuse"):
        assert str(results[act]["tokens_estimated"]) not in got


def test_before_the_reuse_result_it_shows_only_the_hint(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      const look = (name, w, t) => {
        w.at(t);
        out[name] = { hint: w.text(w.q('.stg-reuse-hint')), hintHidden: w.q('.stg-reuse-hint').hidden,
                      barsHidden: w.q('.stg-reuse-bars').hidden, note: w.q('.stg-reuse-note').hidden };
      };
      for (const act of ['forge', 'attack', 'software']) {
        const w = open(act);
        look(act + '-start', w, 0);
        look(act + '-end', w, w.timeline.duration_ms);
      }
      const w = open('reuse');
      look('reuse-start', w, 0);
      look('reuse-middle', w, w.timeline.duration_ms / 2);
      look('reuse-end', w, w.timeline.duration_ms);
      look('reuse-back', w, 0);
      return out;
    """,
    )
    for name, state in got.items():
        shows_bars = name == "reuse-end"
        assert state["hint"] == "Open act 2 to compare", name
        assert state["hintHidden"] is shows_bars and state["barsHidden"] is (not shows_bars), name
        assert state["note"] is False, name


def test_the_zero_in_the_reuse_act_says_why_in_words(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return w.table().map((r) => [r.title, r.lines.map((l) => l.value)]);
    """,
    )
    titles = {title: values for title, values in got}
    assert titles["Gates"][1] == "0 gates: a tool on the shelf is not checked again"
    assert "whole act" in [t for t in titles if t.startswith("Real wall time")][0]
    assert not any("faster" in value or "times" in value for _, values in got for value in values)


def test_a_gate_that_was_skipped_is_not_counted_as_run_without_saying_so(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      return w.table()[1].lines[0].value;
    """,
    )
    skipped = [
        b["gate"]
        for a in real["acts"]
        if a["id"] == "forge"
        for b in a["beats"]
        if b["kind"] == "gate" and b["status"] == "skipped"
    ]
    assert skipped == ["G5"]
    assert got == "6 gates, 1 skipped"


def test_act_names_are_text_only(real: dict[str, Any]) -> None:
    hostile = json.loads(json.dumps(real))
    next(a for a in hostile["acts"] if a["id"] == "reuse")["title"] = "<img src=x onerror=alert(1)>"
    got = run(
        hostile,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      const line = w.q('.stg-reuse-line[data-act="reuse"]');
      return { label: w.text(w.q('.stg-reuse-act', line)), kids: line.children.map((c) => c.tagName) };
    """,
    )
    assert got["label"] == "Act 2: <img src=x onerror=alert(1)>"
    assert set(got["kids"]) == {"span"}


def test_bars_grow_only_with_motion(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const grows = (extra) => {
        const w = open('reuse', extra);
        w.at(w.timeline.duration_ms);
        return w.all('.stg-reuse-bar').map((b) => b.classList.contains('stg-bar-grow'));
      };
      return { motion: grows({}), reduced: grows({ reducedMotion: true }) };
    """,
    )
    assert got["motion"] == [True] * 6 and got["reduced"] == [False] * 6


def test_destroy_removes_the_pane(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('reuse');
      w.at(w.timeline.duration_ms);
      w.part.destroy();
      w.part.render(model.stateAt(w.timeline, 0, []), null);
      return w.container.childNodes.length;
    """,
    )
    assert got == 0


def _outside(css: str, header: str) -> tuple[str, str]:
    """The text of the block that starts with `header`, and the CSS with that block taken out."""
    start = css.index(header)
    opening = css.index("{", start)
    depth = 0
    for at in range(opening, len(css)):
        depth += {"{": 1, "}": -1}.get(css[at], 0)
        if depth == 0:
            return css[opening + 1 : at], css[:start] + css[at + 1 :]
    raise AssertionError(f"no end to {header}")


def test_the_source_has_no_innerhtml_namespace_address_timer_or_ratio_claim() -> None:
    source = (STAGE_JS_DIR / "63-reuse.js").read_text(encoding="utf-8")
    for banned in (
        "innerHTML",
        "insertAdjacentHTML",
        "createElementNS",
        "http:",
        "https:",
        "setTimeout",
        "setInterval",
        "Date.now",
        "faster",
    ):
        assert banned not in source
    css = CSS.read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css and not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    bare = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    heads = [h.strip() for h in re.findall(r"([^{}]+)\{", bare)]
    selectors = [
        s.strip() for h in heads if not h.startswith("@") and h not in {"from", "to"} for s in h.split(",")
    ]
    assert selectors and all(s.startswith("#stg-") for s in selectors), selectors


def test_the_bars_move_with_transform_only_and_only_when_motion_is_allowed() -> None:
    bare = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    frames, rest = _outside(bare, "@keyframes stg-bar-grow")
    assert not re.search(r"\b(width|height|top|left)\s*:", frames) and "scaleX" in frames
    allowed, rest = _outside(rest, "@media (prefers-reduced-motion: no-preference)")
    assert "animation: stg-bar-grow 400ms" in allowed
    assert "animation" not in rest and "transition" not in rest, "a movement outside the no-preference block"
