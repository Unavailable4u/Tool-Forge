"""The Stage's chat pane (S40a): the task, the scripted agent's bubbles, tool cards and their results.

Runs the pane in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the committed recording
(`site/data/stage.json`) as the data. Skipped without Node.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from site_helpers import ROOT
from stage_helpers import run_stage_js

FILES = ["10-model.js", "40-chat.js"]
UI = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    return json.loads((ROOT / "site" / "data" / "stage.json").read_text(encoding="utf-8"))


def run(data: dict[str, Any], body: str, prepare: str = "") -> Any:
    setup = f"""
      const stage = JSON.parse({json.dumps(json.dumps(data))});
      const UI = JSON.parse({json.dumps(json.dumps(UI))});
      {prepare}
      const model = window.ToolForgeStage.model, chat = window.ToolForgeStage.chat;
      const open = (actId, extra = {{}}) => {{
        const timeline = model.build(stage, actId);
        const container = document.createElement('div');
        document.body.appendChild(container);
        const codeAsked = [];
        const ctx = {{ stage, actId, timeline, script: {{ ui: UI }}, reducedMotion: false, clock: {{ getSpeed: () => extra.speed || 1 }},
                      showCode: (k) => codeAsked.push(k), ...extra }};
        const part = chat.mount(container, ctx);
        const at = (t) => {{ const s = model.stateAt(timeline, t, []); part.render(s, null); return s; }};
        const entries = () => container.querySelectorAll('li');
        const entry = (id) => entries().find((li) => li.getAttribute('data-id') === id) || null;
        const part_ = (id, cls) => entry(id).querySelector(cls);
        const beats = (kind) => timeline.beats.filter((b) => b.kind === kind);
        return {{ timeline, container, part, ctx, at, entries, entry, part_, beats, codeAsked,
                  log: container.querySelector('.stg-chat-log') }};
      }};
    """
    return run_stage_js(FILES, setup + body)


def test_labels_are_the_scripted_agent_and_the_task_labels(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const label = (li) => li.querySelector('.stg-chat-label').textContent;
      return {
        task: w.entries().filter((li) => li.getAttribute('data-kind') === 'task').map(label),
        say: w.entries().filter((li) => li.getAttribute('data-kind') === 'say').map(label),
        role: w.log.getAttribute('role'), live: w.log.getAttribute('aria-live'),
      };
    """,
    )
    assert got["task"] == [UI["task_label"]]
    assert len(got["say"]) >= 3 and set(got["say"]) == {UI["scripted_label"]}
    assert "scripted reply" in UI["scripted_label"] and "no language model" in UI["scripted_label"]
    assert got["role"] == "log" and got["live"] == "off"


def test_typing_reveals_28_characters_a_second_capped_at_1_6_seconds(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        const says = w.beats('say');
        const short = says.find((b) => b.text.length >= 10 && b.text.length <= 40);
        const long = says.find((b) => b.text.length >= 50);
        const shown = (b, dt) => { w.at(b.start_ms + dt); return w.part_(b.id, '.stg-chat-text').textContent; };
        if (short && !out.short) out.short = { len: short.text.length, at250: shown(short, 250), text: short.text, whole: shown(short, short.show_ms + 10) };
        if (long && !out.long) out.long = { len: long.text.length, at800: shown(long, 800), text: long.text };
      }
      return out;
    """,
    )
    short, long = got["short"], got["long"]
    assert short["at250"] == short["text"][: short["len"] * 250 // round(short["len"] / 28 * 1000)]
    assert short["whole"] == short["text"]  # once the beat is over the whole text shows
    # Over 45 characters would take longer than 1.6 s to type, so the cap applies.
    assert long["len"] * 800 // 1600 == len(long["at800"])
    assert long["at800"] == long["text"][: len(long["at800"])]


def test_typing_is_instant_at_2x_and_4x_and_with_reduced_motion(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const probe = (extra) => {
        const w = open('forge', extra);
        const b = w.beats('say')[0];
        w.at(b.start_ms + 10);
        return { text: w.part_(b.id, '.stg-chat-text').textContent, want: b.text };
      };
      return { x1: probe({}), x2: probe({ speed: 2 }), x4: probe({ speed: 4 }), reduced: probe({ reducedMotion: true }) };
    """,
    )
    assert got["x1"]["text"] != got["x1"]["want"]
    for name in ("x2", "x4", "reduced"):
        assert got[name]["text"] == got[name]["want"], name


def test_earlier_entries_are_always_whole(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const says = w.beats('say');
      w.at(says[1].start_ms + 10);
      return { first: w.part_(w.beats('task')[0].id, '.stg-chat-text').textContent, want: w.beats('task')[0].text,
               second: w.part_(says[0].id, '.stg-chat-text').textContent, wantSecond: says[0].text };
    """,
    )
    assert got["first"] == got["want"] and got["second"] == got["wantSecond"]


def test_a_call_card_shows_real_duration_and_shown_time(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const timing = (call) => w.part_(call.id, '.stg-chat-timing').textContent;
      const calls = w.beats('call');
      return calls.map((c) => ({ tool: c.tool, real: c.duration_ms, text: timing(c) }));
    """,
    )
    by_tool = {c["tool"]: c for c in got}
    submit = by_tool["forge_submit"]
    assert submit["text"] == f"took {submit['real'] / 1000:.1f} s, shown in 3.6 s"
    assert submit["text"] == "took 137.8 s, shown in 3.6 s"
    find = by_tool["forge_find"]
    assert find["text"] == f"took {find['real'] / 1000:.3f} s" and "shown in" not in find["text"]


def test_a_verified_call_shows_its_preview_and_a_session_call_shows_the_reason_and_no_preview(
    data: dict[str, Any],
) -> None:
    got = run(
        data,
        """
      const out = {};
      const f = open('forge');
      f.at(f.timeline.duration_ms);
      const find = f.beats('call').find((b) => b.tool === 'forge_find');
      out.find = { preview: f.part_(find.id, '.stg-chat-preview').textContent, want: find.preview,
                   verify: f.part_(find.id, '.stg-chat-verify').textContent };
      const s = open('software');
      s.at(s.timeline.duration_ms);
      out.session = s.beats('call').filter((b) => b.verified === false).map((b) => ({
        tool: b.tool, preview: s.part_(b.id, '.stg-chat-preview'), verify: s.part_(b.id, '.stg-chat-verify').textContent }));
      return out;
    """,
    )
    assert got["find"]["preview"] == got["find"]["want"]
    assert "match the recording" in got["find"]["verify"]
    assert len(got["session"]) == 4  # both session runs, the rewind and the close
    for call in got["session"]:
        assert call["preview"] is None and UI["unverified_session"] in call["verify"]


def test_submit_never_shows_arguments(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const out = [];
      for (const act of stage.acts) for (const b of act.beats) if (b.tool === 'forge_submit') b.preview = 'LEAKED-ARGUMENTS';
      for (const act of ['forge', 'attack', 'software']) {
        const w = open(act);
        w.at(w.timeline.duration_ms);
        const submits = w.beats('call').filter((b) => b.tool === 'forge_submit');
        out.push({ n: submits.length, previews: submits.filter((b) => w.part_(b.id, '.stg-chat-preview')).length,
                   leaked: w.container.textContent.includes('LEAKED-ARGUMENTS') });
      }
      return out;
    """,
    )
    assert [g["n"] for g in got] == [1, 3, 1]
    assert all(g["previews"] == 0 and not g["leaked"] for g in got)


def test_a_backwards_seek_removes_later_entries(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const full = w.entries().map((li) => li.getAttribute('data-id'));
      const mid = w.timeline.duration_ms / 3;
      const s = w.at(mid);
      const ids = w.entries().map((li) => li.getAttribute('data-id'));
      const upto = w.timeline.beats.slice(0, s.beat_index + 1).map((b) => b.id);
      const start = w.at(0);
      return { full, ids, upto, atStart: w.entries().length, startBeat: start.beat_index };
    """,
    )
    assert len(got["ids"]) < len(got["full"]) and set(got["ids"]) <= set(got["full"])
    assert set(got["ids"]) <= set(got["upto"]) and got["ids"] == got["full"][: len(got["ids"])]
    assert got["atStart"] == 1  # only the task at time 0


def test_text_with_markup_stays_text(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      return { text: w.part_(target.id, '.stg-chat-text').textContent, images: w.container.querySelectorAll('img').length };
    """,
        prepare="""
      const target = stage.acts[0].beats.filter((b) => b.kind === 'say')[0];
      target.text = '<img src=x onerror=alert(1)> & <b>bold</b>';
    """,
    )
    assert got["text"] == "<img src=x onerror=alert(1)> & <b>bold</b>" and got["images"] == 0


def test_entries_are_reused_not_rebuilt(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const first = w.timeline.beats.find((b) => b.kind === 'say');
      w.at(first.start_ms + 50);
      const before = w.entries().slice();
      w.at(first.start_ms + 400);
      w.at(w.timeline.duration_ms / 2);
      const after = w.entries();
      return { same: before.every((node, i) => after[i] === node), grew: after.length > before.length, n: before.length };
    """,
    )
    assert got["same"] and got["grew"] and got["n"] >= 2


def test_results_shelf_and_checker_lines(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const out = {};
      const f = open('forge');
      f.at(f.timeline.duration_ms);
      const res = f.beats('result')[0];
      out.result = f.entry(res.id).textContent;
      out.forgeShelf = f.entry(f.beats('shelf')[0].id).textContent;
      out.forgeVerdict = f.entry(f.beats('verdict')[0].id).textContent;
      out.forgeVerdictWant = f.beats('verdict')[0].checker;
      const r = open('reuse');
      r.at(r.timeline.duration_ms);
      out.reuseShelf = r.entry(r.beats('shelf')[0].id).textContent;
      out.reuseTool = r.beats('run')[0].tool;
      return out;
    """,
    )
    assert "ok" in got["result"] and "characters returned" in got["result"]
    assert got["forgeShelf"] == "Shelf: nothing on the shelf"
    assert got["forgeVerdict"] == f"✓Checker: {got['forgeVerdictWant']}"
    assert got["reuseShelf"] == f"Shelf: found {got['reuseTool']}"


def test_a_failed_result_has_the_cross_and_the_word_failed(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const li = w.entry(target.id);
      return { glyph: li.querySelector('.stg-chat-mark').textContent, hidden: li.querySelector('.stg-chat-mark').getAttribute('aria-hidden'),
               word: li.querySelector('.stg-chat-word').textContent, failed: li.classList.contains('is-failed') };
    """,
        prepare="""
      const target = stage.acts[0].beats.filter((b) => b.kind === 'result')[0];
      target.ok = false;
    """,
    )
    assert got == {"glyph": "✗", "hidden": "true", "word": "failed", "failed": True}


def test_show_code_asks_for_the_submitted_tool(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const submit = w.beats('call').find((b) => b.tool === 'forge_submit');
      const button = w.part_(submit.id, '.stg-chat-code');
      button.click();
      const find = w.beats('call').find((b) => b.tool === 'forge_find');
      const bare = open('forge', { showCode: undefined });
      bare.at(bare.timeline.duration_ms);
      return { asked: w.codeAsked, label: button.textContent, onFind: !!w.part_(find.id, '.stg-chat-code'),
               without: !!bare.part_(submit.id, '.stg-chat-code'), known: Object.keys(stage.code) };
    """,
    )
    assert got["asked"] == ["sqlite_query@1.0.0"] and got["asked"][0] in got["known"]
    assert got["label"] == "Show code" and not got["onFind"] and not got["without"]


def test_autoscroll_follows_only_when_the_visitor_was_at_the_bottom(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const first = w.timeline.beats[3].start_ms;
      w.at(first);
      Object.assign(w.log, { scrollHeight: 1000, clientHeight: 200, scrollTop: 800 }); // at the bottom
      w.at(w.timeline.duration_ms / 2);
      const followed = w.log.scrollTop;
      Object.assign(w.log, { scrollHeight: 2000, clientHeight: 200, scrollTop: 300 }); // scrolled up to read
      w.at(w.timeline.duration_ms);
      return { followed, kept: w.log.scrollTop };
    """,
    )
    assert got == {"followed": 1000, "kept": 300}


def test_a_missing_container_or_context_does_nothing(data: dict[str, Any]) -> None:
    got = run(data, "return { a: chat.mount(null, {}), b: chat.mount(document.createElement('div'), null) };")
    assert got == {"a": None, "b": None}
