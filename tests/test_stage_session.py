"""The Stage's session filmstrip (S64): one frame for each step of a session, a ghost for the step a rewind threw away.

Runs the part in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). The part reads only `state.beat_index`, so most tests draw at a beat of the act and
a few go through `model.stateAt`. Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import STAGE_JS_DIR, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "64-session.js"]
SOURCE = STAGE_JS_DIR / "64-session.js"
CSS_DIR = ROOT / "site" / "src" / "stage" / "css"
CSS = CSS_DIR / "64-session.css"
SCRIPT = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))
UI = SCRIPT["ui"]
KEYS = SCRIPT["keys"]
REWOUND = KEYS["session.rewound"]

SETUP = """
  const base = JSON.parse(__BASE__);
  const UI = JSON.parse(__UI__);
  const KEYS = JSON.parse(__KEYS__);
  const model = window.ToolForgeStage.model, session = window.ToolForgeStage.session;
  const open = (actId = 'software', extra = {}) => {
    const stage = extra.stage || base;
    const timeline = model.build(stage, actId);
    const container = document.createElement('div');
    document.body.appendChild(container);
    const ctx = { stage, actId, timeline, script: { ui: UI, keys: KEYS }, reducedMotion: false, mode: 'simple', ...extra.ctx };
    const part = session.mount(container, ctx);
    const marks = timeline.beats.filter((b) => b.kind === 'session');
    const one = (sel) => container.querySelector(sel);
    const frames = () => container.querySelectorAll('.stg-sess-frame');
    const kindOf = (li) => li.className.split(/\\s+/).find((c) => /^stg-sess-(opened|step|rewound|closed)$/.test(c)).slice(9);
    const facts = (li) => li.querySelectorAll('.stg-sess-fact').map((p) => p.textContent);
    return {
      timeline, container, ctx, part, marks, one, frames, facts,
      draw: (index) => part.render({ beat_index: index }),
      hint: () => one('.stg-sess-hint'),
      body: () => one('.stg-sess-body'),
      kinds: () => frames().map(kindOf),
      names: () => frames().map((li) => li.querySelector('.stg-sess-name').textContent),
      labels: () => frames().map((li) => li.getAttribute('aria-label')),
      ghosts: () => frames().filter((li) => li.classList.contains('is-ghost')),
    };
  };
"""


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str) -> Any:
    setup = (
        SETUP.replace("__BASE__", json.dumps(json.dumps(data)))
        .replace("__UI__", json.dumps(json.dumps(UI)))
        .replace("__KEYS__", json.dumps(json.dumps(KEYS)))
    )
    return run_stage_js(FILES, setup + body)


def test_the_software_act_shows_the_right_frames_in_order(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      const out = { phases: w.marks.map((b) => b.phase) };
      w.draw(-1);
      out.before = [w.frames().length, !w.hint().hidden, w.body().hidden];
      out.counts = [];
      for (const b of w.marks) { w.draw(b.index); out.counts.push(w.frames().length); }
      out.kinds = w.kinds();
      out.names = w.names();
      out.after = [w.frames().length, w.hint().hidden, !w.body().hidden];
      out.closing = w.facts(w.frames()[5]);
      out.sentence = w.one('.stg-sess-what').textContent;
      out.numbers = w.one('.stg-sess-numbers').textContent;
      out.title = w.one('.stg-sess-title').textContent;
      out.list = w.one('.stg-sess-strip').tagName;
      out.tags = w.frames().map((li) => li.tagName);
      const v = open();
      const gap = v.timeline.beats.find((b) => b.kind !== 'session' && b.index > v.marks[2].index && b.index < v.marks[3].index);
      v.draw(v.marks[2].index);
      const atStep = v.frames().length;
      v.draw(gap.index);
      out.gap = [atStep, v.frames().length];
      return out;
    """,
    )
    assert got["phases"] == ["opened", "step", "step", "rewound", "step", "closed"]
    assert got["before"] == [0, True, True], "before the session opens there is only the hint"
    assert got["counts"] == [1, 2, 3, 4, 5, 6]
    assert got["kinds"] == ["opened", "step", "step", "rewound", "step", "closed"]
    assert got["names"] == [
        "Session opened",
        "Step 1",
        "Step 2",
        "Rewound: from step 2 back to step 1",
        "Step 2",
        "Session closed",
    ]
    assert got["after"] == [6, True, True]
    assert got["closing"] == ["2 steps"]
    assert got["sentence"] == REWOUND["simple"], "the rewind sentence is the script's"
    assert "size of what the tool saved" in got["numbers"] and "snapshot" in got["numbers"].lower()
    assert got["title"] == UI["panes"]["session"]
    assert got["list"] == "ol" and set(got["tags"]) == {"li"}
    assert got["gap"] == [3, 3], "a beat that is not a session beat changes nothing"


def test_a_rewind_ghosts_the_discarded_step_and_adds_a_new_one(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      const [opened, s1, s2, rewound, s2b, closed] = w.marks;
      w.draw(s2.index);
      const old = w.frames()[2];
      const before = { n: w.frames().length, ghosts: w.ghosts().length, label: old.getAttribute('aria-label') };
      w.draw(rewound.index);
      const arc = w.frames()[3].querySelector('.stg-sess-arc');
      const mid = {
        n: w.frames().length, same: w.frames()[2] === old, ghosts: w.ghosts().length, only: w.ghosts()[0] === old,
        word: old.querySelector('.stg-sess-ghostword').textContent, label: old.getAttribute('aria-label'),
        kinds: w.kinds(), arc: [arc !== null, arc.getAttribute('aria-hidden')],
        stepOneGhost: w.frames()[1].classList.contains('is-ghost'),
      };
      w.draw(s2b.index);
      const after = {
        n: w.frames().length, ghosts: w.ghosts().length, same: w.frames()[2] === old, kinds: w.kinds(),
        fresh: [w.frames()[4] !== old, w.frames()[4].classList.contains('is-ghost')],
        label: w.frames()[4].getAttribute('aria-label'), words: w.frames()[4].querySelectorAll('.stg-sess-ghostword').length,
      };
      return { before, mid, after };
    """,
    )
    assert got["before"] == {
        "n": 3,
        "ghosts": 0,
        "label": "Step 2, state 31 bytes, snapshot 16149 bytes",
    }
    mid = got["mid"]
    assert mid["n"] == 4 and mid["same"] is True, "the step stays, as the same card, and fades"
    assert mid["ghosts"] == 1 and mid["only"] is True and mid["stepOneGhost"] is False
    assert mid["word"] == "discarded"
    assert mid["label"] == "Step 2, state 31 bytes, snapshot 16149 bytes, discarded by the rewind"
    assert mid["kinds"] == ["opened", "step", "step", "rewound"]
    assert mid["arc"] == [True, "true"], "the arrow is decoration only"
    after = got["after"]
    assert after["n"] == 5 and after["ghosts"] == 1 and after["same"] is True
    assert after["kinds"] == ["opened", "step", "step", "rewound", "step"]
    assert after["fresh"] == [True, False], "the new step 2 is a new card after the ghost, and is not faded"
    assert after["label"] == "Step 2, state 33 bytes, snapshot 16266 bytes" and after["words"] == 0


def test_frames_show_the_recorded_byte_counts_as_text(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.marks[5].index);
      const out = { steps: [1, 2, 4].map((i) => w.facts(w.frames()[i])) };
      out.rewound = w.facts(w.frames()[3]);
      out.opened = w.facts(w.frames()[0]);
      const beats = w.marks.filter((b) => b.phase === 'step');
      out.data = beats.map((b) => [b.facts.state_bytes, b.facts.snapshot_bytes, b.facts.duration_ms]);
      const copy = JSON.parse(JSON.stringify(base));
      const steps = copy.acts.find((a) => a.id === 'software').beats.filter((b) => b.kind === 'session' && b.phase === 'step');
      delete steps[0].facts.state_bytes;
      delete steps[0].facts.duration_ms;
      steps[1].facts.snapshot_bytes = null;
      steps[1].facts.duration_ms = -5;
      const v = open('software', { stage: copy });
      v.draw(v.marks[5].index);
      out.missing = { steps: [1, 2].map((i) => v.facts(v.frames()[i])), labels: v.labels().slice(1, 3) };
      out.dirty = v.container.textContent;
      return out;
    """,
    )
    assert got["steps"] == [
        ["State: 26 bytes", "Snapshot: 16156 bytes", "Took: 1.7 s"],
        ["State: 31 bytes", "Snapshot: 16149 bytes", "Took: 1.7 s"],
        ["State: 33 bytes", "Snapshot: 16266 bytes", "Took: 1.8 s"],
    ]
    recorded = [[26, 16156, 1653], [31, 16149, 1686], [33, 16266, 1771]]
    assert got["data"] == recorded, "the text is the recording's"
    assert got["rewound"] == [] and got["opened"] == []
    nm = UI["not_measured"]
    assert got["missing"]["steps"] == [
        [f"State: {nm}", "Snapshot: 16156 bytes", f"Took: {nm}"],
        ["State: 31 bytes", f"Snapshot: {nm}", f"Took: {nm}"],
    ]
    assert got["missing"]["labels"] == [
        f"Step 1, state {nm}, snapshot 16156 bytes",
        f"Step 2, state 31 bytes, snapshot {nm}, discarded by the rewind",
    ]
    for bad in ("NaN", "undefined", "null", "Infinity", "-5"):
        assert bad not in got["dirty"], bad


def test_acts_without_a_session_show_the_hint_only(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const rows = [];
      for (const act of ['forge', 'reuse', 'attack']) {
        const w = open(act);
        w.draw(w.timeline.beats.length - 1);
        rows.push([act, w.marks.length, w.frames().length, !w.hint().hidden, w.body().hidden, w.hint().textContent]);
      }
      const early = open('software');
      early.draw(0);
      const fresh = open('forge');
      return { rows, early: [early.frames().length, !early.hint().hidden], fresh: [!fresh.hint().hidden, fresh.body().hidden] };
    """,
    )
    assert [row[0] for row in got["rows"]] == ["forge", "reuse", "attack"]
    for _, marks, frames, hint_shown, body_hidden, text in got["rows"]:
        assert (marks, frames, hint_shown, body_hidden) == (0, 0, True, True)
        assert text.startswith("No session to show here")
    assert got["early"] == [0, True], "the software act shows the hint until the session opens"
    assert got["fresh"] == [True, True], "before the first draw the hint is what shows"


def test_a_backwards_seek_removes_later_frames_and_unghosts_a_step(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.marks[5].index);
      const step2 = w.frames()[2];
      const full = { n: w.frames().length, ghosts: w.ghosts().length, label: step2.getAttribute('aria-label') };
      w.draw(w.marks[2].index);
      const back = {
        n: w.frames().length, ghosts: w.ghosts().length, same: w.frames()[2] === step2, kinds: w.kinds(),
        label: step2.getAttribute('aria-label'), words: step2.querySelectorAll('.stg-sess-ghostword').length,
        faded: step2.classList.contains('is-ghost'),
      };
      w.draw(w.marks[3].index);
      const forward = { n: w.frames().length, ghosts: w.ghosts().length, same: w.frames()[2] === step2 };
      w.draw(-1);
      const none = { n: w.frames().length, hint: !w.hint().hidden, body: w.body().hidden };
      w.draw(w.marks[5].index);
      const again = { n: w.frames().length, ghosts: w.ghosts().length, kinds: w.kinds() };
      const v = open();
      v.draw(v.marks[5].index);
      v.draw(v.marks[0].index);
      const one = { n: v.frames().length, kinds: v.kinds(), ghosts: v.ghosts().length };
      return { full, back, forward, none, again, one, strip: w.one('.stg-sess-strip').childNodes.length };
    """,
    )
    assert got["full"] == {
        "n": 6,
        "ghosts": 1,
        "label": "Step 2, state 31 bytes, snapshot 16149 bytes, discarded by the rewind",
    }
    back = got["back"]
    assert back["n"] == 3 and back["kinds"] == ["opened", "step", "step"]
    assert back["ghosts"] == 0 and back["faded"] is False and back["words"] == 0
    assert back["same"] is True and back["label"] == "Step 2, state 31 bytes, snapshot 16149 bytes"
    assert got["forward"] == {"n": 4, "ghosts": 1, "same": True}
    assert got["none"] == {"n": 0, "hint": True, "body": True}
    assert got["again"]["n"] == 6 and got["again"]["ghosts"] == 1
    assert got["again"]["kinds"] == ["opened", "step", "step", "rewound", "step", "closed"]
    assert got["one"] == {"n": 1, "kinds": ["opened"], "ghosts": 0}
    assert got["strip"] == 6, "nothing stays behind in the strip after a seek"


def test_frames_are_focusable_and_labelled(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.marks[5].index);
      const region = w.one('.stg-sess-scroll');
      return {
        tab: w.frames().map((li) => li.getAttribute('tabindex')),
        labels: w.labels(),
        region: [region.getAttribute('role'), region.getAttribute('aria-label'), region.contains(w.one('.stg-sess-strip'))],
        order: w.one('.stg-sess-strip').children.length,
      };
    """,
    )
    assert got["tab"] == ["0"] * 6
    assert got["labels"] == [
        "Session opened",
        "Step 1, state 26 bytes, snapshot 16156 bytes",
        "Step 2, state 31 bytes, snapshot 16149 bytes, discarded by the rewind",
        "Rewound: from step 2 back to step 1",
        "Step 2, state 33 bytes, snapshot 16266 bytes",
        "Session closed, 2 steps",
    ]
    assert got["region"] == ["region", "Session filmstrip", True]
    assert got["order"] == 6


def test_text_is_text_only(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const odd = '<img src=x onerror=1>@<b>1</b>';
      const keys = JSON.parse(JSON.stringify(KEYS));
      keys['session.rewound'].simple = odd;
      const copy = JSON.parse(JSON.stringify(base));
      const step = copy.acts.find((a) => a.id === 'software').beats.find((b) => b.kind === 'session' && b.phase === 'step');
      step.facts.state_bytes = odd;
      const w = open('software', { stage: copy, ctx: { script: { ui: UI, keys } } });
      w.draw(w.marks[5].index);
      const what = w.one('.stg-sess-what');
      return {
        text: what.textContent, children: what.childNodes.length, img: w.container.querySelector('img'),
        bold: w.container.querySelector('b'), fact: w.facts(w.frames()[1])[0], label: w.labels()[1],
      };
    """,
    )
    assert got["text"] == "<img src=x onerror=1>@<b>1</b>"
    assert got["children"] == 1 and got["img"] is None and got["bold"] is None
    assert got["fact"] == f"State: {UI['not_measured']}", "markup where a number should be is not a number"
    assert "<" not in got["label"]


def test_the_sentence_follows_the_mode_without_redrawing_the_frames(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.marks[3].index);
      const card = w.frames()[2];
      const simple = w.one('.stg-sess-what').textContent;
      w.ctx.mode = 'technical';
      w.draw(w.marks[3].index);
      const technical = w.one('.stg-sess-what').textContent;
      w.ctx.mode = 'simple';
      w.draw(w.marks[3].index);
      return { simple, technical, back: w.one('.stg-sess-what').textContent, same: w.frames()[2] === card, n: w.frames().length };
    """,
    )
    assert got["simple"] == REWOUND["simple"] and got["back"] == REWOUND["simple"]
    assert got["technical"] == REWOUND["technical"].replace("`", "")
    assert got["technical"] != got["simple"]
    assert got["same"] is True and got["n"] == 4


def test_a_frame_that_arrives_in_playback_slides_in_unless_motion_is_reduced(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const reduced of [false, true]) {
        const w = open('software', { ctx: { reducedMotion: reduced } });
        const slid = () => w.frames().map((li) => li.classList.contains('stg-line-in'));
        w.draw(w.marks[0].index);
        const first = slid();
        w.draw(w.marks[1].index);
        const second = slid();
        w.draw(w.marks[5].index);
        out[reduced ? 'reduced' : 'normal'] = { first, second, jump: slid() };
      }
      const seek = open();
      seek.draw(seek.marks[5].index);
      out.seek = seek.frames().map((li) => li.classList.contains('stg-line-in'));
      return out;
    """,
    )
    assert got["normal"] == {
        "first": [False],
        "second": [False, True],
        "jump": [False, True, False, False, False, False],
    }, "one new frame slides in; a seek that brings four does not"
    assert got["reduced"] == {"first": [False], "second": [False, False], "jump": [False] * 6}
    assert got["seek"] == [False] * 6, "the first draw never animates"


def test_every_act_follows_the_model_through_its_time(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const rows = [];
      for (const act of base.acts.map((a) => a.id)) {
        const w = open(act);
        let bad = 0, most = 0;
        for (let t = 0; t <= w.timeline.duration_ms; t += 250) {
          const state = model.stateAt(w.timeline, t, []);
          w.part.render(state, null);
          const expected = w.marks.filter((b) => b.index <= state.beat_index).length;
          if (w.frames().length !== expected) bad += 1;
          most = Math.max(most, w.frames().length);
        }
        rows.push([act, w.marks.length, bad, most, !w.hint().hidden]);
      }
      return rows;
    """,
    )
    assert got == [
        ["forge", 0, 0, 0, True],
        ["reuse", 0, 0, 0, True],
        ["attack", 0, 0, 0, True],
        ["software", 6, 0, 6, False],
    ]


def test_destroy_removes_the_part_and_a_bad_mount_does_nothing(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.marks[5].index);
      const had = w.container.childNodes.length;
      w.part.destroy();
      const left = w.container.childNodes.length;
      w.part.render({ beat_index: w.marks[5].index });
      w.part.render(null);
      const none = session.mount(null, w.ctx);
      const bare = session.mount(document.createElement('div'), {});
      const lonely = open('software', { ctx: { script: {} } });
      lonely.draw(lonely.marks[5].index);
      return {
        had, left, none, bare, title: lonely.one('.stg-sess-title').textContent,
        what: lonely.one('.stg-sess-what').textContent, names: lonely.names(), labels: lonely.labels(),
      };
    """,
    )
    assert got["had"] == 1 and got["left"] == 0 and got["none"] is None and got["bare"] is None
    assert got["title"] == "Session"
    assert got["what"] == "The agent goes back to an earlier step. The room returns to how it was then."
    assert got["names"][3] == "Rewound: from step 2 back to step 1" and len(got["labels"]) == 6, (
        "built-in wording when the script has none"
    )


# --- Rules on the source -------------------------------------------------------------------------------------------


def test_the_source_has_no_network_clock_storage_or_markup() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    for pattern in (
        r"\bfetch\b",
        r"XMLHttpRequest",
        r"WebSocket",
        r"sendBeacon",
        r"https?://",
        r"innerHTML",
        r"outerHTML",
        r"insertAdjacentHTML",
        r"document\.write",
        r"\beval\s*\(",
        r"\bnew\s+Function\b",
        r"Math\.random",
        r"Date\.now",
        r"localStorage",
        r"sessionStorage",
        r"document\.cookie",
        r"setAttribute\(\s*[\"']style[\"']",
        r"\.style\b",
        r"ctx\.clock",
        r"\bsetTimeout\b",
        r"\bsetInterval\b",
    ):
        assert not re.search(pattern, text), pattern
    assert "textContent" in text and "ns.session" in text and 'setAttribute("tabindex", "0")' in text


# --- Rules on the stylesheet ---------------------------------------------------------------------------------------


def test_the_stylesheet_uses_tokens_only_and_adds_no_keyframes() -> None:
    css = CSS.read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}(?![\w-])", css), "no hex colour"
    assert "url(" not in css and "@import" not in css and "!important" not in css
    assert "@keyframes" not in css, "the slide is the one in 90-motion.css"
    assert "animation" not in css and "transition" not in css
    bare = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    selectors = [part.strip() for head in re.findall(r"([^{}]+)\{", bare) for part in head.split(",")]
    assert selectors and all(sel.startswith("#stg-pane-session") for sel in selectors)
    tokens = (CSS_DIR / "00-tokens.css").read_text(encoding="utf-8")
    known = set(re.findall(r"(--stg-[\w-]+)\s*:", tokens)) | {"--sans", "--serif", "--mono"}
    used = set(re.findall(r"var\((--[\w-]+)", css))
    assert used and used <= known, sorted(used - known)


def test_the_strip_scrolls_sideways_and_a_ghost_is_faded_and_dashed() -> None:
    css = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
    rules = {head.strip(): body for head, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)}
    scroll = rules["#stg-pane-session .stg-sess-scroll"]
    assert "overflow-x: auto" in scroll and "overscroll-behavior-x: contain" in scroll
    strip = rules["#stg-pane-session .stg-sess-strip"]
    assert "display: flex" in strip and "list-style: none" in strip
    ghost = rules["#stg-pane-session .stg-sess-frame.is-ghost"]
    assert "dashed" in ghost and re.search(r"opacity:\s*0?\.\d+", ghost)
    arc = rules["#stg-pane-session .stg-sess-arc"]
    assert "border-radius" in arc and "border:" in arc
    assert rules["#stg-pane-session .stg-sess-frame:focus-visible"].count("outline") == 2
