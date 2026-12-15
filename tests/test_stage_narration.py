"""The Stage's narration panel (S71): the text of the current beat, Simple or Technical, with terms, timing, a document line and
one announcement per beat.

Runs the panel in Node on the stage's DOM stand-in, with the model (S20) and the clock (S21) turning time into state. The data is the
committed `site/data/stage.json` (the sample file when it is missing), the real script and the real glossary. Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT
from stage_helpers import STAGE_JS_DIR, load_sample, run_stage_js

FILES = ["10-model.js", "20-clock.js", "71-narration.js"]
STAGE_JSON = ROOT / "site" / "data" / "stage.json"
SCRIPT = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))
GLOSSARY = json.loads((ROOT / "site" / "src" / "glossary.json").read_text(encoding="utf-8"))
MARKS = re.compile(r"\[\[([a-z_]+)(?:\|([^\]]+))?\]\]|`([^`]+)`")
SLOTS = re.compile(r"\{([a-z_]+)\}")


@pytest.fixture(scope="module")
def data() -> dict[str, Any]:
    if STAGE_JSON.exists():
        return json.loads(STAGE_JSON.read_text(encoding="utf-8"))
    return load_sample()


def run(data: dict[str, Any], body: str) -> Any:
    setup = f"""
      const stage = JSON.parse({json.dumps(json.dumps(data))});
      const script = JSON.parse({json.dumps(json.dumps(SCRIPT))});
      const glossary = JSON.parse({json.dumps(json.dumps(GLOSSARY))});
      const T = window.ToolForgeStage;
      const model = T.model, narration = T.narration;
      const page = document.createElement('section');
      page.id = 'stage';
      document.body.appendChild(page);
      const open = (actId, extra = {{}}) => {{
        const timeline = model.build(stage, actId);
        const container = document.createElement('div');
        document.body.appendChild(container);
        const spoken = [];
        const modes = [];
        const clock = T.clock.create({{ duration_ms: timeline.duration_ms, holds: timeline.holds, speed: 1, reducedMotion: false }});
        const ctx = {{ stage, script, glossary, actId, timeline, clock, mode: 'simple', decided: new Set(), reducedMotion: false,
          speak: (t) => spoken.push(t), setMode: (m) => modes.push(m), ...extra }};
        const part = narration.mount(container, ctx);
        const at = (t) => {{ const s = model.stateAt(timeline, t, []); part.render(s, null); return s; }};
        const beat = (narrationKey) => timeline.beats.find((b) => b.narration === narrationKey);
        const q = (sel) => container.querySelector(sel);
        const qa = (sel) => container.querySelectorAll(sel);
        return {{ timeline, container, part, ctx, clock, at, beat, q, qa, spoken, modes }};
      }};
    """
    return run_stage_js(FILES, setup + body)


def strip(text: str) -> str:
    return MARKS.sub(lambda m: m[3] if m[3] is not None else (m[2] or m[1]), text)


def test_text_comes_from_the_script_by_the_beats_narration_key(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const out = {};
      for (const key of ['task.prompt', 'say.agent', 'gate.G1.passed', 'result.ok']) {
        const b = w.beat(key);
        if (!b) continue;
        w.ctx.mode = 'simple';
        const s = w.at(b.start_ms + 1);
        out[key] = { index: b.index, at: s.beat_index, simple: w.q('.stg-notes-text').textContent };
      }
      w.ctx.mode = 'technical';
      const g = w.beat('gate.G1.passed');
      w.at(g.start_ms + 2);
      out.technical = w.q('.stg-notes-text').textContent;
      return out;
    """,
    )
    keys = SCRIPT["keys"]
    for key in ("task.prompt", "say.agent", "gate.G1.passed", "result.ok"):
        if key not in got:
            continue
        assert got[key]["index"] == got[key]["at"]
        raw = keys[key]["simple"]
        if not MARKS.search(raw) and not SLOTS.search(raw):
            assert got[key]["simple"] == raw
        else:
            assert got[key]["simple"] != "" and "{" not in got[key]["simple"]
    assert got["technical"] != got["gate.G1.passed"]["simple"]
    assert got["technical"] == strip(keys["gate.G1.passed"]["technical"])


def test_the_script_uses_only_the_three_slots() -> None:
    used = {
        m[1]
        for entry in SCRIPT["keys"].values()
        for mode in ("simple", "technical")
        for m in SLOTS.finditer(entry[mode])
    }
    assert used <= {"tool", "gate", "n"}, used


def test_slots_are_filled_from_the_beat_and_no_brace_is_left_for_any_beat_of_the_real_data() -> None:
    if not STAGE_JSON.exists():
        pytest.skip("site/data/stage.json is missing")
    real = json.loads(STAGE_JSON.read_text(encoding="utf-8"))
    got = run(
        real,
        """
      const problems = [];
      let checked = 0;
      for (const act of stage.acts) {
        const w = open(act.id);
        for (const beat of w.timeline.beats) {
          const s = model.stateAt(w.timeline, beat.start_ms + 1, []);
          if (s.beat_index !== beat.index) { problems.push(beat.id + ': the state is on another beat'); continue; }
          const slots = narration.slotsFor(w.ctx, s, beat);
          const entry = script.keys[beat.narration];
          if (!entry) { problems.push(beat.id + ': no script entry for ' + beat.narration); continue; }
          for (const mode of ['simple', 'technical']) {
            checked += 1;
            const text = narration.textFor(w.ctx, s, mode);
            if (text === '') problems.push(beat.id + ' ' + mode + ': empty');
            if (/[{}]/.test(text)) problems.push(beat.id + ' ' + mode + ': a brace is left');
            if (/\\[\\[|\\]\\]|`/.test(text)) problems.push(beat.id + ' ' + mode + ': a marker is left');
            for (const m of entry[mode].matchAll(/\\{([a-z_]+)\\}/g)) {
              if (slots[m[1]] === null || slots[m[1]] === undefined) problems.push(beat.id + ' ' + mode + ': {' + m[1] + '} has no value');
            }
          }
        }
      }
      return { problems, checked };
    """,
    )
    assert got["problems"] == []
    assert got["checked"] >= 2 * sum(len(a["beats"]) for a in real["acts"])


def test_the_slot_rules_for_tool_gate_and_n(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const ctx = { script: { ui: { this_tool: 'this tool' } } };
      const s = (extra) => ({ blast: { current: null }, code: null, stamp: null, ...extra });
      return {
        own: narration.slotsFor(ctx, s({}), { tool: 'a@1', gate: 'G2', count: 3, room: { decoy_reads: 9 }, step: 4 }),
        g6: narration.slotsFor(ctx, s({ blast: { current: 'b@2' }, code: { tool: 'c@3' } }), { kind: 'gate', gate: 'G6', room: { decoy_reads: 3 } }),
        code: narration.slotsFor(ctx, s({ code: { tool: 'c@3' } }), { kind: 'gate', gate: 'G2' }),
        none: narration.slotsFor(ctx, s({}), { kind: 'say' }),
        rejected: narration.slotsFor(ctx, s({ stamp: { kind: 'rejected', gate: 'G1', tool: 't' } }), { kind: 'lifecycle', phase: 'rejected', tool: 't' }),
        step: narration.slotsFor(ctx, s({}), { kind: 'session', step: 2 }),
        bytes: narration.slotsFor(ctx, s({}), { kind: 'run', result_bytes: 142, result_chars: 9 }),
        chars: narration.slotsFor(ctx, s({}), { kind: 'result', result_chars: 721 }),
        zero: narration.slotsFor(ctx, s({}), { kind: 'gate', gate: 'G6', room: { decoy_reads: 0 } }),
        fill: narration.fill('{tool} {gate} {n} {other}', { tool: 't', gate: 'G1', n: 3 }),
        fillMissing: narration.fill('{gate} and {other}', { gate: null }, 'not measured'),
        fillKept: narration.fill('{gate}', { gate: null }),
      };
    """,
    )
    assert got["own"] == {"tool": "a@1", "gate": "G2", "n": 3}
    assert got["g6"] == {"tool": "b@2", "gate": "G6", "n": 3}
    assert got["code"]["tool"] == "c@3" and got["code"]["n"] is None
    assert got["none"] == {"tool": "this tool", "gate": None, "n": None}
    assert got["rejected"]["gate"] == "G1"
    assert got["step"]["n"] == 2
    assert got["bytes"]["n"] == 142 and got["chars"]["n"] == 721
    assert got["zero"]["n"] == 0
    assert got["fill"] == "t G1 3 {other}"
    assert got["fillMissing"] == "not measured and {other}"
    assert got["fillKept"] == "{gate}"


def test_the_intro_of_the_act_shows_at_time_zero(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const out = {};
      for (const act of stage.acts) {
        const w = open(act.id);
        w.ctx.mode = 'simple';
        w.at(0);
        out[act.id] = { zero: w.q('.stg-notes-text').textContent, want: narration.textFor(w.ctx, model.stateAt(w.timeline, 0, []), 'simple') };
        w.at(1);
        out[act.id].later = w.q('.stg-notes-text').textContent;
      }
      return out;
    """,
    )
    for act_id, found in got.items():
        raw = SCRIPT["keys"]["act.intro." + act_id]["simple"]
        assert found["zero"] == found["want"] == strip(raw)
        assert found["later"] != found["zero"]


def test_the_toggle_calls_set_mode_and_marks_the_pressed_button(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      w.at(0);
      const buttons = w.qa('button[data-mode]');
      const state = () => buttons.map((b) => [b.textContent, b.getAttribute('aria-pressed'), b.getAttribute('type')]);
      const before = state();
      const simpleText = w.q('.stg-notes-text').textContent;
      buttons[1].click();
      const calls = w.modes.slice();
      w.ctx.mode = 'technical'; // what boot's setMode does before it draws again
      w.at(0);
      return { before, after: state(), calls, simpleText, technicalText: w.q('.stg-notes-text').textContent,
               group: w.q('[role="group"]') !== null, title: w.q('.stg-notes-title').textContent };
    """,
    )
    ui = SCRIPT["ui"]
    assert got["group"] and got["title"] == ui["notes_title"]
    assert got["before"] == [[ui["mode_simple"], "true", "button"], [ui["mode_technical"], "false", "button"]]
    assert got["calls"] == ["technical"]
    assert got["after"] == [[ui["mode_simple"], "false", "button"], [ui["mode_technical"], "true", "button"]]
    assert got["technicalText"] == strip(SCRIPT["keys"]["act.intro.forge"]["technical"])
    assert got["technicalText"] != got["simpleText"]


def test_terms_open_a_definition_from_the_stage_terms_or_the_glossary_and_an_unknown_term_is_plain_text(
    data: dict[str, Any],
) -> None:
    got = run(
        data,
        """
      const out = {};
      let w = open('forge');
      const verified = w.beat('lifecycle.verified_basic');
      w.at(verified.start_ms + 1);
      const skipped = w.qa('button[data-term]').find((b) => b.getAttribute('data-term') === 'skipped');
      const panel = w.q('#stg-term-panel');
      out.closed = panel.hidden;
      out.attrs = [skipped.getAttribute('aria-controls'), skipped.getAttribute('aria-expanded'), skipped.getAttribute('type')];
      skipped.click();
      out.stage = { hidden: panel.hidden, name: w.q('.stg-term-name').textContent, plain: w.q('.stg-term-plain').textContent,
                    expanded: skipped.getAttribute('aria-expanded'), analogy: w.q('.stg-term-analogy').hidden };
      skipped.click();
      out.toggled = panel.hidden;
      skipped.click();
      w.at(w.beat('gate.G5.skipped').start_ms + 1); // another beat closes it
      out.afterBeat = panel.hidden;

      w = open('attack');
      const g6 = w.beat('gate.G6.failed');
      w.at(g6.start_ms + 1);
      const room = w.qa('button[data-term]').find((b) => b.getAttribute('data-term') === 'sandbox');
      room.click();
      out.glossary = { label: room.textContent, name: w.q('.stg-term-name').textContent, plain: w.q('.stg-term-plain').textContent,
                       analogy: w.q('.stg-term-analogy').textContent, hidden: w.q('.stg-term-analogy').hidden };

      script.keys['lifecycle.verified_basic'].simple = 'A [[nope|mystery]] and [[nope_either]] and [[constructor]] and [[gate]].';
      w = open('forge');
      w.at(w.beat('lifecycle.verified_basic').start_ms + 1);
      out.unknown = { text: w.q('.stg-notes-text').textContent, buttons: w.qa('button[data-term]').map((b) => b.getAttribute('data-term')) };
      return out;
    """,
    )
    assert got["closed"] is True
    assert got["attrs"] == ["stg-term-panel", "false", "button"]
    assert got["stage"]["hidden"] is False and got["stage"]["expanded"] == "true"
    assert got["stage"]["name"] == "skipped" and got["stage"]["plain"] == SCRIPT["terms"]["skipped"]
    assert got["stage"]["analogy"] is True
    assert got["toggled"] is True and got["afterBeat"] is True
    entry = GLOSSARY["sandbox"]
    assert got["glossary"]["label"] == "room"
    assert got["glossary"]["name"] == entry["term"] and got["glossary"]["plain"] == entry["plain"]
    assert got["glossary"]["analogy"] == f"{SCRIPT['ui']['in_the_shop']} {entry['analogy']}"
    assert got["unknown"]["text"] == "A mystery and nope either and constructor and gate."
    assert got["unknown"]["buttons"] == ["gate"]


def test_beats_with_a_real_duration_show_the_took_shown_line_and_others_do_not(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const rows = [];
      for (const act of stage.acts) {
        const w = open(act.id);
        for (const beat of w.timeline.beats) {
          w.at(beat.start_ms + 1);
          const line = w.q('.stg-notes-timing');
          rows.push({ id: beat.id, duration: beat.duration_ms, show: beat.show_ms, text: line.textContent, hidden: line.hidden });
        }
      }
      return rows;
    """,
    )
    timed = 0
    for row in got:
        if isinstance(row.get("duration"), (int, float)):
            timed += 1
            want = SCRIPT["ui"]["took_shown"].replace("{real}", f"{row['duration'] / 1000:.1f}")
            want = want.replace("{shown}", f"{row['show'] / 1000:.1f}")
            assert row["text"] == want and row["hidden"] is False, row
        else:
            assert row["text"] == "" and row["hidden"] is True, row
    assert timed > 0
    if STAGE_JSON.exists():
        submit = [r for r in got if r["id"] == "forge-017"]
        assert submit and submit[0]["text"] == "took 137.8 s, shown in 3.6 s"
        skipped = [r for r in got if r["id"] == "forge-014"]
        assert skipped and skipped[0]["hidden"] is True


def test_the_announcement_is_once_per_beat_and_quiet_when_playing_fast(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const wire = (w) => w.clock.on('tick', (e) => w.part.render(model.stateAt(w.timeline, e.t_ms, []), null));
      const id = (s) => (s.t_ms === 0 ? 'intro' : s.beat_index);
      const out = {};

      let w = open('forge');
      w.at(5000);
      out.first = w.spoken.length;

      // 1x: once for each beat change
      w = open('forge');
      wire(w);
      let state = w.at(0);
      let last = id(state), changes = 0;
      w.clock.play();
      while (w.clock.now() < 8000) {
        w.clock.step(40);
        state = model.stateAt(w.timeline, w.clock.now(), []);
        if (id(state) !== last) { changes += 1; last = id(state); }
      }
      out.slow = { spoken: w.spoken.length, changes, lastText: w.spoken[w.spoken.length - 1], want: narration.textFor(w.ctx, state, 'simple') };

      // 4x: silent while playing, one announcement when it pauses, none after a second pause
      w = open('forge');
      wire(w);
      w.at(0);
      w.clock.setSpeed(4);
      w.clock.play();
      while (w.clock.now() < 20000) w.clock.step(40);
      out.fastWhilePlaying = w.spoken.length;
      w.clock.pause();
      state = model.stateAt(w.timeline, w.clock.now(), []);
      out.fastAfterPause = { spoken: w.spoken.slice(), want: narration.textFor(w.ctx, state, 'simple') };
      w.clock.pause();
      out.fastAfterSecondPause = w.spoken.length;

      // 4x into the operator's hold: one announcement, for the operator beat
      w = open('forge');
      wire(w);
      const hold = w.timeline.holds[0];
      w.at(0);
      w.clock.seek(hold.at_ms - 1000);
      const before = w.spoken.length;
      w.clock.setSpeed(4);
      w.clock.play();
      for (let i = 0; i < 100 && w.clock.isPlaying(); i += 1) w.clock.step(40);
      out.hold = { delta: w.spoken.length - before, text: w.spoken[w.spoken.length - 1],
                   want: narration.textFor(w.ctx, model.stateAt(w.timeline, hold.at_ms, []), 'simple') };

      // after destroy nothing is spoken and nothing throws
      w = open('forge');
      wire(w);
      w.at(0);
      w.clock.setSpeed(4);
      w.clock.play();
      while (w.clock.now() < 6000) w.clock.step(40);
      w.part.destroy();
      w.clock.pause();
      w.part.render(model.stateAt(w.timeline, 9000, []), null);
      out.destroyed = w.spoken.length;
      return out;
    """,
    )
    assert got["first"] == 0
    assert got["slow"]["changes"] > 3 and got["slow"]["spoken"] == got["slow"]["changes"]
    assert got["slow"]["lastText"] == got["slow"]["want"]
    assert got["fastWhilePlaying"] == 0
    assert got["fastAfterPause"]["spoken"] == [got["fastAfterPause"]["want"]]
    assert got["fastAfterSecondPause"] == 1
    assert got["hold"]["delta"] == 1 and got["hold"]["text"] == got["hold"]["want"]
    assert got["destroyed"] == 0


def test_the_document_link_needs_the_page_attribute_and_is_plain_text_without_it(
    data: dict[str, Any],
) -> None:
    got = run(
        data,
        """
      const out = {};
      const shows = (key) => {
        const w = open('attack');
        w.at(w.beat(key).start_ms + 1);
        const line = w.q('.stg-notes-doc');
        const link = w.q('a');
        return { text: line.textContent, hidden: line.hidden, link: link ? [link.getAttribute('href'), link.getAttribute('target'), link.getAttribute('rel'), link.textContent] : null };
      };
      out.without = shows('gate.G6.failed');
      page.setAttribute('data-blob', 'https://example.test/repo/blob/main/');
      out.with = shows('gate.G6.failed');
      page.setAttribute('data-blob', 'https://example.test/repo/blob/main');
      out.noSlash = shows('gate.G6.failed').link;
      page.setAttribute('data-blob', 'javascript:alert(1)//');
      out.bad = shows('gate.G6.failed');
      page.setAttribute('data-blob', 'https://example.test/repo/blob/main/');
      script.keys['gate.G6.failed'].doc = '../<img src=x>';
      out.hostile = shows('gate.G6.failed');
      delete script.keys['gate.G6.failed'].doc;
      out.none = shows('gate.G6.failed');
      return out;
    """,
    )
    path = SCRIPT["keys"]["gate.G6.failed"]["doc"]
    label = SCRIPT["ui"]["read_more"]
    assert (
        got["without"]["link"] is None and path in got["without"]["text"] and label in got["without"]["text"]
    )
    assert got["with"]["link"] == [
        "https://example.test/repo/blob/main/" + path,
        "_blank",
        "noopener noreferrer",
        path,
    ]
    assert got["noSlash"][0] == "https://example.test/repo/blob/main/" + path
    assert got["bad"]["link"] is None and path in got["bad"]["text"]
    assert got["hostile"]["link"] is None and "<img src=x>" in got["hostile"]["text"]
    assert got["none"]["hidden"] is True


def test_text_for_strips_markers_and_is_pure(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const out = { texts: [] };
      const snapshot = () => JSON.stringify([w.ctx, script, glossary]);
      for (const key of ['lifecycle.verified_basic', 'gate.G5.skipped', 'run.ok', 'gate.G6.passed']) {
        const b = w.beat(key);
        const s = model.stateAt(w.timeline, b.start_ms + 1, []);
        const state = JSON.stringify(s);
        const before = snapshot();
        for (const mode of ['simple', 'technical']) {
          const one = narration.textFor(w.ctx, s, mode);
          const two = narration.textFor(w.ctx, s, mode);
          out.texts.push({ key, mode, one, same: one === two });
        }
        out.untouched = (out.untouched !== false) && snapshot() === before && JSON.stringify(s) === state;
      }
      out.tokens = narration.parse('a [[gate]] b [[sandbox|room]] `x` c').map((t) => [t.type, t.id || t.text, t.label || null]);
      out.empty = [narration.textFor(null, null, 'simple'), narration.textFor({}, {}, 'simple'),
                   narration.textFor(w.ctx, { t_ms: 5, beat_index: 9999 }, 'simple'), narration.textFor(w.ctx, null, 'x')];
      return out;
    """,
    )
    assert got["untouched"] is True
    for found in got["texts"]:
        assert found["same"] and found["one"] != ""
        assert not re.search(r"\[\[|\]\]|`|[{}]", found["one"]), found
    assert got["tokens"] == [
        ["text", "a ", None],
        ["term", "gate", None],
        ["text", " b ", None],
        ["term", "sandbox", "room"],
        ["text", " ", None],
        ["code", "x", None],
        ["text", " c", None],
    ]
    assert got["empty"] == ["", "", "", ""]


def test_hostile_text_stays_text(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      const hostile = '<img src=x onerror=alert(1)>';
      script.keys['lifecycle.verified_basic'].simple = hostile + ' {tool} [[gate|<b>g</b>]] `<i>c</i>`';
      const forge = stage.acts.find((a) => a.id === 'forge');
      forge.beats.find((b) => b.narration === 'lifecycle.verified_basic').tool = '<script>x</script> [[sandbox]] `y`';
      const w = open('forge');
      w.at(w.beat('lifecycle.verified_basic').start_ms + 1);
      const tags = {};
      for (const tag of ['img', 'script', 'b', 'i']) tags[tag] = w.qa(tag).length;
      return { text: w.q('.stg-notes-text').textContent, tags, codes: w.qa('code').map((c) => c.textContent),
               buttons: w.qa('button[data-term]').map((b) => b.textContent), spoken: w.spoken.length };
    """,
    )
    assert "<img src=x onerror=alert(1)>" in got["text"]
    assert "<script>x</script> [[sandbox]] `y`" in got["text"]
    assert got["tags"] == {"img": 0, "script": 0, "b": 0, "i": 0}
    assert got["codes"] == ["<i>c</i>"]
    assert got["buttons"] == ["<b>g</b>"]


def test_a_missing_key_shows_nothing_and_never_throws(data: dict[str, Any]) -> None:
    got = run(
        data,
        """
      delete script.keys['gate.G1.passed'];
      const w = open('forge');
      const s = w.at(w.beat('gate.G1.passed').start_ms + 1);
      const text = w.q('.stg-notes-text').textContent;
      const timing = w.q('.stg-notes-timing').hidden;
      return { text, timing, empty: narration.textFor(w.ctx, s, 'simple') };
    """,
    )
    assert got["text"] == "" and got["empty"] == ""


def test_the_module_has_no_address_no_innerhtml_and_no_timers() -> None:
    text = (STAGE_JS_DIR / "71-narration.js").read_text(encoding="utf-8")
    assert not re.search(r"https?://", text)
    assert not re.search(
        r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\s*\(|new\s+Function", text
    )
    assert not re.search(r"setTimeout|setInterval|requestAnimationFrame|Date\.now|Math\.random", text)
    assert not re.search(r"localStorage|sessionStorage|\bfetch\s*\(", text)
    css = (STAGE_JS_DIR.parent / "css" / "71-narration.css").read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}(?![\w-])", css)
