"""The Stage's operator desk (S60): the card that appears while the operator is waited for, and the Promote button that lets playback go on.

Runs the part in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). `ctx.decide` and `ctx.showPane` are stubs that record their calls. Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import STAGE_JS_DIR, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "60-operator.js"]
SOURCE = STAGE_JS_DIR / "60-operator.js"
CSS = ROOT / "site" / "src" / "stage" / "css" / "60-operator.css"
UI = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]
KEY = "toolforge-stage-pause-operator"


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str) -> Any:
    setup = f"""
      const base = JSON.parse({json.dumps(json.dumps(data))});
      const UI = JSON.parse({json.dumps(json.dumps(UI))});
      const model = window.ToolForgeStage.model, operator = window.ToolForgeStage.operator;
      const open = (actId = 'forge', extra = {{}}) => {{
        const stage = extra.stage || base;
        const timeline = model.build(stage, actId);
        const container = document.createElement('div');
        document.body.appendChild(container);
        const calls = [], panes = [];
        const decided = new Set();
        const ctx = {{ stage, actId, timeline, script: {{ ui: UI }}, reducedMotion: false, decided,
          decide: (id) => {{ calls.push(id); decided.add(id); }}, showPane: (name) => panes.push(name), ...extra.ctx }};
        const part = operator.mount(container, ctx);
        let last = null;
        const draw = (t, prev = last) => {{
          const state = model.stateAt(timeline, t, [...decided]);
          part.render(state, prev);
          last = state;
          return state;
        }};
        const hold = timeline.holds[0] || null;
        const beat = hold ? timeline.byId[hold.beat_id] : null;
        const one = (sel) => container.querySelector(sel);
        const card = () => one('.stg-op-card');
        const shown = () => !card().hidden;
        return {{ timeline, container, ctx, part, calls, panes, decided, draw, hold, beat, one, card, shown,
                  promote: () => one('.stg-op-promote'), idle: () => one('.stg-op-idle'), after: () => one('.stg-op-after'),
                  chips: () => container.querySelectorAll('.stg-op-chip'), box: () => one('.stg-op-pause-box') }};
      }};
    """
    return run_stage_js(FILES, setup + body)


def test_the_card_shows_only_while_waiting(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      const out = {};
      const at = (label, t) => { const s = w.draw(t, null); out[label] = [s.operator.waiting, w.shown(), !w.idle().hidden]; };
      at('start', 0);
      at('before', w.hold.at_ms - 1);
      at('hold', w.hold.at_ms);
      at('inside', (w.hold.at_ms + w.beat.end_ms) / 2);
      at('end', w.beat.end_ms);
      at('after', w.timeline.duration_ms);
      w.decided.add(w.beat.id);
      at('decided', w.hold.at_ms + 10);
      out.idleText = w.idle().textContent;
      out.hint = w.container.querySelector('.stg-op-hint').textContent;
      out.holds = w.timeline.holds.length;
      return out;
    """,
    )
    assert got["holds"] == 1
    for label in ("start", "before", "end", "after", "decided"):
        assert got[label] == [False, False, True], label
    for label in ("hold", "inside"):
        assert got[label] == [True, True, False], label
    assert got["idleText"] == "No decision needed right now"
    assert got["hint"] == UI["promote_hint"]


def test_the_card_follows_the_state_in_every_act(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const rows = [];
      for (const act of stage_acts()) {
        const w = open(act);
        let prev = null, bad = 0, waits = 0;
        for (let t = 0; t <= w.timeline.duration_ms; t += 250) {
          const s = w.draw(t, prev); prev = s;
          if (s.operator.waiting) waits += 1;
          if (w.shown() !== s.operator.waiting) bad += 1;
        }
        rows.push([act, w.timeline.holds.length, bad, waits > 0]);
      }
      function stage_acts() { return base.acts.map((a) => a.id); }
      return rows;
    """,
    )
    assert len(got) == 4
    for act, holds, bad, waited in got:
        assert bad == 0, act
        assert waited == (holds > 0), act


def test_promote_calls_decide_with_the_beat_id(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.hold.at_ms);
      const button = w.promote();
      const info = { tag: button.tagName, type: button.getAttribute('type'), label: button.textContent };
      button.click();
      button.click();
      const once = [...w.calls];
      const s = w.draw(w.hold.at_ms + 5);
      return { info, once, beat: w.beat.id, kind: w.beat.kind, pause: w.beat.pause, waiting: s.operator.waiting, shown: w.shown(),
               group: [w.card().getAttribute('role'), w.card().getAttribute('aria-label')] };
    """,
    )
    assert got["info"] == {"tag": "button", "type": "button", "label": UI["promote_button"]}
    assert got["kind"] == "operator" and got["pause"] == "operator"
    assert got["once"] == [got["beat"]], "one press, one decide, with the operator beat's id"
    assert got["waiting"] is False and got["shown"] is False
    assert got["group"][0] == "group" and got["group"][1]


def test_pressing_again_after_a_seek_back_calls_decide_again(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.hold.at_ms);
      w.promote().click();
      w.draw(w.hold.at_ms + 5);
      w.decided.delete(w.beat.id);
      w.draw(0);
      w.draw(w.hold.at_ms);
      w.promote().click();
      return w.calls;
    """,
    )
    assert len(got) == 2 and got[0] == got[1]


def test_the_chips_change_nothing_and_the_replay_note_is_shown(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.hold.at_ms);
      const labels = w.chips().map((c) => c.textContent);
      const beforeText = w.card().textContent;
      w.chips()[0].click();
      const first = w.chips().map((c) => c.getAttribute('aria-pressed'));
      w.chips()[2].click();
      const second = w.chips().map((c) => c.getAttribute('aria-pressed'));
      w.chips()[2].click();
      const third = w.chips().map((c) => c.getAttribute('aria-pressed'));
      return { labels, first, second, third, calls: w.calls, panes: w.panes, shown: w.shown(), stored: localStorage.getItem('toolforge-stage-pause-operator'),
               same: beforeText === w.card().textContent, note: w.card().textContent, decided: w.decided.size };
    """,
    )
    assert got["labels"] == ["Permissions match the task", "Evidence looks right", "I need a second look"]
    assert got["first"] == ["true", "false", "false"]
    assert got["second"] == ["false", "false", "true"], "one reason at a time"
    assert got["third"] == ["false", "false", "false"]
    assert got["calls"] == [] and got["decided"] == 0 and got["shown"] is True and got["stored"] is None
    assert got["same"] is True
    assert "Your choice is not recorded: this is a replay." in got["note"]


def test_the_button_works_with_the_keyboard(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const [label, key] of [['enter', 'Enter'], ['space', ' '], ['escape', 'Escape'], ['other', 'a']]) {
        const w = open();
        w.draw(w.hold.at_ms);
        const event = new Event('keydown', { bubbles: true });
        event.key = key;
        w.promote().dispatchEvent(event);
        out[label] = { calls: w.calls.length, prevented: event.defaultPrevented, shown: w.shown() };
      }
      return out;
    """,
    )
    assert got["enter"] == {"calls": 1, "prevented": True, "shown": True}
    assert got["space"] == {"calls": 1, "prevented": True, "shown": True}
    assert got["escape"] == {"calls": 0, "prevented": False, "shown": True}, "Escape does nothing"
    assert got["other"] == {"calls": 0, "prevented": False, "shown": True}


def test_focus_moves_to_promote_only_when_the_hold_arrives_by_playback(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      const focused = (w) => document.activeElement === w.promote();
      {
        const w = open();
        w.draw(w.hold.at_ms - 32);
        w.draw(w.hold.at_ms);
        out.playback = [focused(w), [...w.panes]];
      }
      {
        const w = open();
        w.draw(0);
        w.draw(w.hold.at_ms + 120);
        out.scrub = [focused(w), [...w.panes]];
      }
      {
        const w = open();
        w.draw(w.hold.at_ms + 10, null);
        out.mounted = [focused(w), [...w.panes]];
      }
      {
        const w = open();
        w.draw(w.hold.at_ms + 200);
        w.draw(w.hold.at_ms - 100);
        w.draw(w.hold.at_ms - 100 + 16);
        out.backwards = focused(w);
      }
      {
        const w = open('forge', { ctx: { showPane: undefined } });
        w.draw(w.hold.at_ms - 32);
        w.draw(w.hold.at_ms);
        out.noPane = focused(w);
      }
      return out;
    """,
    )
    assert got["playback"] == [True, ["operator"]]
    assert got["scrub"] == [False, ["operator"]], "a scrub shows the pane but does not steal focus"
    assert got["mounted"] == [False, ["operator"]]
    assert got["backwards"] is False and got["noPane"] is True


def test_with_pause_off_the_part_decides_by_itself_and_the_key_is_stored(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      {
        const w = open();
        out.default = [w.box().checked, localStorage.getItem('toolforge-stage-pause-operator')];
        w.box().checked = false;
        w.box().dispatchEvent(new Event('change', { bubbles: true }));
        out.off = localStorage.getItem('toolforge-stage-pause-operator');
        w.draw(w.hold.at_ms - 32);
        out.before = w.calls.length;
        w.draw(w.hold.at_ms);
        w.draw(w.hold.at_ms + 16);
        out.calls = [...w.calls];
        out.beat = w.beat.id;
        const s = w.draw(w.hold.at_ms + 32);
        out.then = { waiting: s.operator.waiting, current: s.beat_index === w.beat.index, shown: w.shown(), after: !w.after().hidden };
      }
      {
        const w = open();
        out.remembered = w.box().checked;
        w.box().checked = true;
        w.box().dispatchEvent(new Event('change', { bubbles: true }));
        out.on = localStorage.getItem('toolforge-stage-pause-operator');
        w.draw(w.hold.at_ms);
        out.stays = [w.calls.length, w.shown()];
      }
      return out;
    """,
    )
    assert got["default"] == [True, None], "on by default, and nothing is stored until the visitor changes it"
    assert got["off"] == "0" and got["before"] == 0
    assert got["calls"] == [got["beat"]], "decided once, with the beat's id, however many draws"
    assert got["then"] == {"waiting": False, "current": True, "shown": False, "after": True}, (
        "the operator beat is still the one on show"
    )
    assert got["remembered"] is False and got["on"] == "1" and got["stays"] == [0, True]
    assert KEY in SOURCE.read_text(encoding="utf-8")


def test_blocked_storage_does_not_break_it(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      window.blockStorage = true;
      const w = open();
      const start = w.box().checked;
      w.box().checked = false;
      w.box().dispatchEvent(new Event('change', { bubbles: true }));
      w.draw(w.hold.at_ms);
      const auto = w.calls.length;
      window.blockStorage = false;
      const v = open();
      v.draw(v.hold.at_ms);
      v.promote().click();
      return { start, auto, pressed: v.calls.length };
    """,
    )
    assert got == {"start": True, "auto": 1, "pressed": 1}


def test_it_states_that_no_approval_brief_was_needed_when_permissions_are_empty(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.hold.at_ms);
      const text = (sel) => w.one(sel).textContent;
      const out = { real: { tool: text('.stg-op-tool'), perms: w.container.querySelectorAll('.stg-op-perm').map((li) => li.textContent), brief: text('.stg-op-brief') } };
      const edit = (change) => {
        const copy = JSON.parse(JSON.stringify(base));
        const act = copy.acts.find((a) => a.id === 'forge');
        const op = act.beats.find((b) => b.kind === 'operator');
        for (const b of act.beats) if (b.kind === 'lifecycle' && b.tool === op.tool) change(b);
        const v = open('forge', { stage: copy });
        v.draw(v.hold.at_ms);
        return { perms: v.container.querySelectorAll('.stg-op-perm').map((li) => li.textContent), brief: v.one('.stg-op-brief').textContent };
      };
      out.network = edit((b) => { if (b.permissions) b.permissions.network_hosts = 2; });
      out.secret = edit((b) => { if (b.permissions) b.permissions.secrets = 1; });
      out.missing = edit((b) => { delete b.permissions; });
      return out;
    """,
    )
    assert got["real"]["tool"] == "Tool: sqlite_query, version 1.0.0"
    assert got["real"]["perms"] == ["Network hosts: 0", "Secrets: 0"]
    assert (
        "No approval brief was needed" in got["real"]["brief"]
        and "no network and no secrets" in got["real"]["brief"]
    )
    assert got["network"]["perms"] == ["Network hosts: 2", "Secrets: 0"]
    assert (
        "No approval brief was needed" not in got["network"]["brief"]
        and "approval brief" in got["network"]["brief"]
    )
    assert got["secret"]["perms"] == ["Network hosts: 0", "Secrets: 1"]
    assert "No approval brief was needed" not in got["secret"]["brief"]
    assert got["missing"]["perms"] == [
        f"Network hosts: {UI['not_measured']}",
        f"Secrets: {UI['not_measured']}",
    ]
    assert "No approval brief was needed" not in got["missing"]["brief"], (
        "nothing is claimed about a tool whose permissions are not in the data"
    )


def test_the_text_is_text_only(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const copy = JSON.parse(JSON.stringify(base));
      const act = copy.acts.find((a) => a.id === 'forge');
      const op = act.beats.find((b) => b.kind === 'operator');
      const odd = '<img src=x onerror=1>@<b>1</b>';
      for (const b of act.beats) if (b.tool === op.tool) b.tool = odd;
      const w = open('forge', { stage: copy });
      w.draw(w.hold.at_ms);
      const line = w.one('.stg-op-tool');
      return { text: line.textContent, children: line.childNodes.length, img: w.container.querySelector('img'), bold: w.container.querySelector('b') };
    """,
    )
    assert "<img src=x onerror=1>" in got["text"] and "<b>1</b>" in got["text"]
    assert got["children"] == 1 and got["img"] is None and got["bold"] is None


def test_the_card_slides_in_unless_motion_is_reduced(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const reduced of [false, true]) {
        const w = open('forge', { ctx: { reducedMotion: reduced } });
        w.draw(w.hold.at_ms - 16);
        const before = w.card().classList.contains('stg-desk-in');
        w.draw(w.hold.at_ms);
        const on = w.card().classList.contains('stg-desk-in');
        w.draw(w.hold.at_ms + 16);
        const stays = w.card().classList.contains('stg-desk-in');
        w.promote().click();
        w.draw(w.hold.at_ms + 32);
        out[reduced ? 'reduced' : 'normal'] = [before, on, stays, w.shown()];
      }
      return out;
    """,
    )
    assert got["normal"] == [False, True, True, False]
    assert got["reduced"] == [False, False, False, False]


def test_destroy_removes_the_part_and_a_bad_mount_does_nothing(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open();
      w.draw(w.hold.at_ms);
      const had = w.container.childNodes.length;
      w.part.destroy();
      const none = operator.mount(null, w.ctx);
      const bare = operator.mount(document.createElement('div'), {});
      const lonely = open('forge', { ctx: { script: {}, decide: undefined, showPane: undefined } });
      lonely.draw(lonely.hold.at_ms);
      lonely.promote().click();
      return { had, left: w.container.childNodes.length, none, bare, words: [lonely.promote().textContent, lonely.one('.stg-op-hint').textContent] };
    """,
    )
    assert got["had"] == 1 and got["left"] == 0 and got["none"] is None and got["bare"] is None
    assert got["words"][0] == "Promote" and "not recorded" in got["words"][1], (
        "built-in wording when the script has none"
    )


# --- Rules on the source -------------------------------------------------------------------------------------------


def test_the_source_has_no_network_clock_or_markup() -> None:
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
        r"sessionStorage",
        r"document\.cookie",
        r"setAttribute\(\s*[\"']style[\"']",
        r"\.style\b",
        r"ctx\.clock",
    ):
        assert not re.search(pattern, text), pattern
    assert set(re.findall(r"toolforge-[\w-]+", text)) == {KEY}, "the one stored key"
    assert "ctx.decide" in text and "textContent" in text


def test_the_stylesheet_uses_tokens_only_and_adds_no_keyframes() -> None:
    css = CSS.read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}(?![\w-])", css), "no hex colour"
    assert "url(" not in css and "@import" not in css and "!important" not in css
    assert "@keyframes" not in css, "the slide is the one in 90-motion.css"
    bare = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    selectors = [part.strip() for head in re.findall(r"([^{}]+)\{", bare) for part in head.split(",")]
    assert selectors and all(sel.startswith("#stg-pane-operator") for sel in selectors)
