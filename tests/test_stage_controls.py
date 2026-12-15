"""The Stage's controls (S70): buttons, scrubber and ticks, speeds, act and panel tabs, phone tabs and the keyboard.

Runs the part in Node on the stage's DOM stand-in, with the real model (S20) and clock (S21) and the committed recording
(`site/data/stage.json`). Every action is a press of the same button or key a visitor would use. Skipped without Node.
The rules are in `stage-guide/patches/S70-controls.md` and `stage-guide/01-CONTRACTS.md` (sections 3, 4 and 4b).
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import SITE
from stage_helpers import STAGE_JS_DIR, run_stage_js

FILES = ["10-model.js", "20-clock.js", "70-controls.js"]
CSS = SITE / "src" / "stage" / "css" / "70-controls.css"
JS = STAGE_JS_DIR / "70-controls.js"
DATA = SITE / "data" / "stage.json"
SCRIPT = SITE / "src" / "stage_script.json"

SETUP = r"""
const stage = JSON.parse(__STAGE__);
const script = JSON.parse(__SCRIPT__);
const { model, clock, controls } = window.ToolForgeStage;
const ALL = ['ledger', 'blast', 'code', 'operator', 'tamper', 'session', 'reuse'];

const open = (actId, extra = {}) => {
  const panes = extra.panes || ALL;
  const reduced = !!extra.reducedMotion;
  const timeline = model.build(stage, actId);
  const frame = document.createElement('div');
  frame.id = 'stg-frame';
  document.body.appendChild(frame);
  const container = document.createElement('div');
  container.id = 'stg-controls';
  frame.appendChild(container);
  panes.forEach((n) => { const d = document.createElement('div'); d.id = 'stg-pane-' + n; frame.appendChild(d); });
  const c = clock.create({ duration_ms: timeline.duration_ms, holds: timeline.holds, speed: 1, manual: true, reducedMotion: reduced });
  const decided = new Set();
  const calls = { decide: [], setAct: [], restart: 0, showPane: [] };
  const w = { stage, timeline, frame, container, clock: c, decided, calls };
  w.ctx = {
    stage, script, actId, timeline, clock: c, decided, mode: 'simple', reducedMotion: reduced,
    decide: (id) => { calls.decide.push(id); decided.add(id); c.release(); w.draw(); },
    setAct: (id) => { calls.setAct.push(id); },
    restart: () => { calls.restart += 1; decided.clear(); c.seek(0); },
    showPane: (n) => { calls.showPane.push(n); frame.setAttribute('data-pane', n); w.draw(); },
  };
  w.part = controls.mount(container, w.ctx);
  w.draw = () => w.part.render(model.stateAt(timeline, c.now(), decided), null);
  c.on('tick', () => w.draw());
  w.draw();
  w.$ = (sel) => container.querySelector(sel);
  w.$$ = (sel) => container.querySelectorAll(sel);
  w.state = () => model.stateAt(timeline, c.now(), decided);
  return w;
};
const press = (el, key, extra = {}) => {
  const e = new Event('keydown', { key, bubbles: true, ...extra });
  el.dispatchEvent(e);
  return e.defaultPrevented;
};
const selected = (list) => list.querySelectorAll('.stg-tab').filter((t) => t.getAttribute('aria-selected') === 'true').map((t) => t.getAttribute('data-id'));
"""


@pytest.fixture(scope="module")
def data() -> str:
    if not DATA.is_file():
        pytest.skip("site/data/stage.json is not built")
    return DATA.read_text(encoding="utf-8")


def run(data: str, body: str) -> Any:
    setup = SETUP.replace("__STAGE__", json.dumps(data)).replace(
        "__SCRIPT__", json.dumps(SCRIPT.read_text(encoding="utf-8"))
    )
    return run_stage_js(FILES, setup + body)


def test_the_buttons_have_names_and_play_toggles_the_clock(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const state = () => ({ playing: w.clock.isPlaying(), text: w.$('.stg-play').textContent, pressed: w.$('.stg-play').getAttribute('aria-pressed') });
      const names = ['back', 'play', 'next', 'restart'].map((n) => w.$('.stg-' + n).textContent);
      const types = w.$$('button').every((b) => b.getAttribute('type') === 'button');
      const before = state();
      w.$('.stg-play').click();
      const after = state();
      w.$('.stg-play').click();
      return { names, types, before, after, again: state(), ui: script.ui.controls };
    """,
    )
    ui = got["ui"]
    assert got["names"] == [ui["back"], ui["play"], ui["next"], ui["restart"]]
    assert got["types"] is True
    assert got["before"] == {"playing": False, "text": ui["play"], "pressed": "false"}
    assert got["after"] == {"playing": True, "text": ui["pause"], "pressed": "true"}
    assert got["again"] == got["before"]


def test_back_and_next_follow_step_targets_and_never_step_over_an_unreleased_operator_beat(data: str) -> None:
    got = run(
        data,
        """
      const out = {};
      for (const act of stage.acts) {
        const tl = model.build(stage, act.id);
        const decided = new Set();
        let t = 0, jumped = false, promoted = 0;
        for (let steps = 0; steps < 500; steps += 1) {
          const n = controls.nextTarget(tl, t, decided, false);
          tl.holds.forEach((h) => { if (!decided.has(h.beat_id) && t < h.at_ms && n > h.at_ms) jumped = true; });
          if (n === t) {
            const h = tl.holds.find((x) => !decided.has(x.beat_id) && t >= x.at_ms && t < tl.byId[x.beat_id].end_ms);
            if (!h) break;
            decided.add(h.beat_id);
            promoted += 1;
            continue;
          }
          if (n < t) jumped = true;
          t = n;
        }
        const all = new Set(tl.holds.map((h) => h.beat_id));
        let backOk = true, reducedOk = true;
        [0, 1, 300, 1234, tl.duration_ms / 2, tl.duration_ms].forEach((x) => {
          if (controls.backTarget(tl, x, false) !== model.stepTarget(tl, x, -1)) backOk = false;
        });
        tl.beats.forEach((b, i) => {
          if (controls.nextTarget(tl, b.start_ms, all, true) !== b.end_ms) reducedOk = false;
          if (controls.backTarget(tl, b.start_ms, true) !== (i ? tl.beats[i - 1].end_ms : 0)) reducedOk = false;
        });
        out[act.id] = { jumped, reached: t, duration: tl.duration_ms, promoted, holds: tl.holds.length, backOk, reducedOk };
      }
      const times = [0, 7000, 31000, 61500, 59999, -5, null, 'x'].map((x) => controls.formatTime(x));
      return { out, times };
    """,
    )
    assert len(got["out"]) >= 4
    for act, found in got["out"].items():
        assert found["jumped"] is False, act
        assert found["reached"] == found["duration"], act
        assert found["promoted"] == found["holds"], act
        assert found["backOk"] and found["reducedOk"], act
    assert got["times"] == ["0:00", "0:07", "0:31", "1:01", "0:59", "0:00", "0:00", "0:00"]


def test_next_while_the_operator_waits_calls_decide_with_the_beat_id(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const hold = w.timeline.holds[0];
      w.clock.seek(hold.at_ms);
      const waiting = w.state().operator.waiting;
      w.$('.stg-next').click();
      const afterNext = { decide: w.calls.decide.slice(), t: w.clock.now(), decided: [...w.decided] };
      const v = open('forge');
      v.clock.seek(hold.at_ms);
      v.$('.stg-play').click();
      return { hold, waiting, afterNext, play: { panes: v.calls.showPane.slice(), playing: v.clock.isPlaying(), decide: v.calls.decide.length, decided: v.decided.size } };
    """,
    )
    hold = got["hold"]
    assert got["waiting"] is True
    assert got["afterNext"] == {"decide": [hold["beat_id"]], "t": hold["at_ms"], "decided": [hold["beat_id"]]}
    assert "operator" in got["play"]["panes"]
    assert got["play"]["playing"] is False and got["play"]["decide"] == 0 and got["play"]["decided"] == 0


def test_reduced_motion_disables_play_and_next_applies_a_whole_beat(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge', { reducedMotion: true });
      const play = w.$('.stg-play');
      play.click();
      const hint = w.$('.stg-reduced-hint');
      w.$('.stg-next').click();
      const first = w.clock.now();
      w.$('.stg-next').click();
      const second = w.clock.now();
      w.$('.stg-back').click();
      const back = w.clock.now();
      const calm = open('forge');
      return { disabled: play.getAttribute('aria-disabled'), playing: w.clock.isPlaying(), hintHidden: hint.hidden, hint: hint.textContent,
               ui: script.ui.reduced_hint, first, second, back, ends: w.timeline.beats.slice(0, 3).map((b) => b.end_ms),
               calmHidden: calm.$('.stg-reduced-hint').hidden, calmDisabled: calm.$('.stg-play').getAttribute('aria-disabled') };
    """,
    )
    assert got["disabled"] == "true" and got["playing"] is False
    assert got["hintHidden"] is False and got["hint"] == got["ui"]
    assert [got["first"], got["second"], got["back"]] == [got["ends"][0], got["ends"][1], got["ends"][0]]
    assert got["calmHidden"] is True and got["calmDisabled"] == "false"


def test_the_scrubber_seeks_follows_the_clock_and_suspends_while_dragging(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const slider = w.$('.stg-slider');
      slider.value = '5000';
      slider.dispatchEvent(new Event('input'));
      const seeked = w.clock.now();
      w.clock.seek(8000);
      const follows = { value: slider.value, text: slider.getAttribute('aria-valuetext'),
                        want: 'Beat ' + (model.beatIndexAt(w.timeline, 8000) + 1) + ' of ' + w.timeline.beats.length };
      const log = [];
      w.clock.on('pause', (p) => log.push('pause:' + p.reason));
      w.clock.on('play', (p) => log.push('play:' + p.reason));
      w.clock.seek(0);
      w.clock.play();
      slider.dispatchEvent(new Event('pointerdown'));
      slider.value = '1234';
      w.clock.seek(3000);
      const held = slider.value;
      slider.dispatchEvent(new Event('pointerup'));
      slider.dispatchEvent(new Event('pointerdown'));
      slider.dispatchEvent(new Event('blur'));
      slider.dispatchEvent(new Event('pointerdown'));
      slider.dispatchEvent(new Event('change'));
      w.clock.seek(3500);
      return { seeked, follows, held, log, value: slider.value, max: slider.getAttribute('max'), duration: w.timeline.duration_ms };
    """,
    )
    assert got["seeked"] == 5000
    assert got["follows"]["value"] == "8000" and got["follows"]["text"] == got["follows"]["want"]
    assert got["held"] == "1234", "the thumb is not moved while it is dragged"
    suspended = ["pause:scrub", "play:scrub"]
    assert got["log"] == ["play:play", *suspended, *suspended, *suspended], (
        "a drag suspends playback and every way out resumes it"
    )
    assert got["value"] == "3500" and got["max"] == str(got["duration"])


def test_there_is_a_tick_for_every_beat_and_the_operator_and_rejected_ticks_are_marked(data: str) -> None:
    got = run(
        data,
        """
      const out = {};
      for (const act of stage.acts) {
        const w = open(act.id);
        const ticks = w.$$('.stg-tick');
        const d = w.timeline.duration_ms;
        out[act.id] = {
          hidden: w.$('.stg-ticks').getAttribute('aria-hidden'),
          count: ticks.length, beats: w.timeline.beats.length,
          places: ticks.every((t, i) => t.style.getPropertyValue('--stg-at') === String(w.timeline.beats[i].start_ms / d)),
          op: ticks.filter((t) => t.classList.contains('stg-tick-op')).length,
          stop: ticks.filter((t) => t.classList.contains('stg-tick-stop')).length,
          wantOp: w.timeline.beats.filter((b) => b.pause === 'operator').length,
          wantStop: w.timeline.beats.filter((b) => b.kind === 'lifecycle' && b.phase === 'rejected').length,
        };
      }
      return out;
    """,
    )
    assert set(got) >= {"forge", "reuse", "attack", "software"}
    for act, found in got.items():
        assert found["hidden"] == "true" and found["count"] == found["beats"] and found["places"], act
        assert found["op"] == found["wantOp"] and found["stop"] == found["wantStop"], act
    assert got["attack"]["stop"] == 2 and got["forge"]["op"] == 1 and got["reuse"]["op"] == 0


def test_speed_buttons_set_the_clock_and_use_only_the_documented_key_and_blocked_storage_is_fine(
    data: str,
) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const labels = w.$$('.stg-speed').map((b) => b.textContent);
      w.$$('.stg-speed')[2].click();
      const pressed = () => w.$$('.stg-speed').map((b) => b.getAttribute('aria-pressed'));
      const first = { speed: w.clock.getSpeed(), stored: localStorage.getItem('toolforge-stage-speed'), pressed: pressed(), group: w.$('.stg-speeds').getAttribute('role') };
      const at = (value) => { localStorage.setItem('toolforge-stage-speed', value); return open('forge').clock.getSpeed(); };
      const mounted = { four: at('4'), half: at('0.5'), odd: at('3'), text: at('fast') };
      window.blockStorage = true;
      const b = open('forge');
      b.$$('.stg-speed')[3].click();
      return { labels, first, mounted, blocked: { speed: b.clock.getSpeed(), pressed: b.$$('.stg-speed').map((x) => x.getAttribute('aria-pressed')) } };
    """,
    )
    assert got["labels"] == ["0.5x", "1x", "2x", "4x"]
    assert got["first"] == {
        "speed": 2,
        "stored": "2",
        "pressed": ["false", "false", "true", "false"],
        "group": "group",
    }
    assert got["mounted"] == {"four": 4, "half": 0.5, "odd": 1, "text": 1}
    assert got["blocked"] == {"speed": 4, "pressed": ["false", "false", "false", "true"]}


def test_act_tabs_and_number_keys_call_set_act_and_the_new_mount_takes_focus(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const list = w.$$('.stg-tabs')[0];
      const tabs = list.querySelectorAll('.stg-tab');
      const roving = () => tabs.map((t) => t.getAttribute('tabindex'));
      const out = { role: list.getAttribute('role'), tabRoles: tabs.map((t) => t.getAttribute('role')), texts: tabs.map((t) => t.textContent),
                    selected: selected(list), roving: roving(), ids: tabs.map((t) => t.getAttribute('data-id')) };
      press(tabs[0], 'ArrowRight');
      out.right = document.activeElement.getAttribute('data-id');
      out.rovingAfter = roving();
      press(tabs[1], 'End');
      out.end = document.activeElement.getAttribute('data-id');
      press(tabs[3], 'Home');
      out.home = document.activeElement.getAttribute('data-id');
      out.noCalls = w.calls.setAct.length;
      tabs[1].click();
      out.clicked = w.calls.setAct.slice();
      out.three = (press(w.frame, '3'), w.calls.setAct.slice());
      out.five = [press(w.frame, '5'), w.calls.setAct.length];

      const r = open('forge');
      r.ctx.setAct = (id) => { r.calls.setAct.push(id); r.part.destroy(); controls.mount(r.container, { ...r.ctx, actId: id }); };
      press(r.frame, '4');
      const focused = document.activeElement;
      out.focus = focused.getAttribute('data-id');
      out.focusSelected = focused.getAttribute('aria-selected');
      out.emptyThenFull = r.container.querySelectorAll('.stg-tab').length;
      open('forge');
      out.focusKept = document.activeElement === focused;
      out.acts = stage.acts.map((a) => a.id);
      return out;
    """,
    )
    assert got["role"] == "tablist" and got["tabRoles"] == ["tab"] * 4
    assert got["texts"][:2] == ["Act 1: Forge", "Act 2: Reuse"]
    assert got["selected"] == ["forge"] and got["roving"] == ["0", "-1", "-1", "-1"]
    assert got["right"] == got["ids"][1] and got["rovingAfter"] == ["-1", "0", "-1", "-1"]
    assert got["end"] == got["ids"][3] and got["home"] == got["ids"][0] and got["noCalls"] == 0
    assert got["clicked"] == [got["ids"][1]]
    assert got["three"] == [got["ids"][1], got["acts"][2]]
    assert got["five"] == [False, 2]
    assert got["focus"] == got["acts"][3] and got["focusSelected"] == "true" and got["emptyThenFull"] >= 4
    assert got["focusKept"] is True, "only the mount after a setAct takes the focus"


def test_keys_work_only_inside_the_frame_and_not_in_inputs_sliders_tabs_or_scrolling_blocks(
    data: str,
) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const out = { tabindex: w.frame.getAttribute('tabindex') };
      out.space = (press(w.frame, ' '), w.clock.isPlaying());
      press(w.frame, ' ');
      out.spaceAgain = w.clock.isPlaying();
      press(w.frame, 'ArrowRight');
      out.right = w.clock.now() > 0;
      press(w.frame, 'ArrowLeft');
      out.left = w.clock.now();
      out.restart = (press(w.frame, 'R'), w.calls.restart);

      const mk = (tag, attrs = {}) => {
        const e = document.createElement(tag);
        Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
        w.frame.appendChild(e);
        return e;
      };
      const cases = { input: mk('input'), textarea: mk('textarea'), select: mk('select'), editable: mk('div', { contenteditable: 'true' }),
                      slider: mk('div', { role: 'slider' }), tab: mk('div', { role: 'tab' }), scroll: mk('div', { tabindex: '0' }) };
      out.ignored = {};
      for (const [name, el] of Object.entries(cases)) {
        const t0 = w.clock.now(), p0 = w.clock.isPlaying(), r0 = w.calls.restart;
        const prevented = [press(el, ' '), press(el, 'ArrowRight'), press(el, 'ArrowLeft'), press(el, 'r'), press(el, '2')].some(Boolean);
        out.ignored[name] = !prevented && w.clock.now() === t0 && w.clock.isPlaying() === p0 && w.calls.restart === r0 && w.calls.setAct.length === 0;
      }
      const button = mk('button');
      out.buttonSpace = [press(button, ' '), press(button, 'Enter'), w.clock.isPlaying()];
      const t1 = w.clock.now();
      press(button, 'ArrowRight');
      out.buttonArrow = w.clock.now() > t1;
      out.link = [press(mk('a'), 'Enter'), w.clock.isPlaying()];

      const t2 = w.clock.now();
      out.modifiers = [press(w.frame, ' ', { ctrlKey: true }), press(w.frame, 'ArrowRight', { metaKey: true }), press(w.frame, ' ', { altKey: true }),
                       press(w.frame, ' ', { shiftKey: true })].some(Boolean) || w.clock.isPlaying() || w.clock.now() !== t2;
      const outside = document.createElement('div');
      document.body.appendChild(outside);
      out.outside = [press(outside, ' '), press(outside, 'ArrowRight'), w.clock.isPlaying(), w.clock.now() === t2];
      out.unhandled = press(w.frame, 'x');
      const early = new Event('keydown', { key: ' ', bubbles: true });
      early.preventDefault();
      w.frame.dispatchEvent(early);
      out.alreadyPrevented = w.clock.isPlaying();
      w.part.destroy();
      out.afterDestroy = [press(w.frame, ' '), w.clock.isPlaying(), w.container.children.length];
      w.part.destroy();
      return out;
    """,
    )
    assert got["tabindex"] == "-1"
    assert got["space"] is True and got["spaceAgain"] is False
    assert got["right"] is True and got["left"] == 0 and got["restart"] == 1
    assert all(got["ignored"].values()), got["ignored"]
    assert got["buttonSpace"] == [False, False, False] and got["buttonArrow"] is True
    assert got["link"] == [False, False]
    assert got["modifiers"] is False
    assert got["outside"] == [False, False, False, True]
    assert got["unhandled"] is False and got["alreadyPrevented"] is False
    assert got["afterDestroy"] == [False, False, 0]


def test_going_back_before_an_operator_beat_makes_it_wait_again(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const hold = w.timeline.holds[0];
      const beat = w.timeline.byId[hold.beat_id];
      w.clock.seek(hold.at_ms);
      w.$('.stg-next').click();
      const promoted = w.decided.has(hold.beat_id);
      w.clock.seek(beat.end_ms + 500);
      const slider = w.$('.stg-slider');
      slider.value = String(hold.at_ms - 500);
      slider.dispatchEvent(new Event('input'));
      const scrubbed = { decided: w.decided.has(hold.beat_id), t: w.clock.now() };
      w.clock.play();
      w.clock.step(2000);
      const waits = { waiting: w.state().operator.waiting, t: w.clock.now(), playing: w.clock.isPlaying() };
      w.decided.add(hold.beat_id);
      w.clock.seek(beat.start_ms + 500);
      w.$('.stg-back').click();
      const back = { decided: w.decided.has(hold.beat_id), t: w.clock.now() };
      const kept = open('forge');
      kept.decided.add(hold.beat_id);
      const ahead = kept.$('.stg-slider');
      ahead.value = String(beat.end_ms + 500);
      ahead.dispatchEvent(new Event('input'));
      return { hold, beat: { start: beat.start_ms }, promoted, scrubbed, waits, back, forwardKeeps: kept.decided.has(hold.beat_id) };
    """,
    )
    assert got["promoted"] is True
    assert got["scrubbed"]["decided"] is False
    assert got["waits"] == {"waiting": True, "t": got["hold"]["at_ms"], "playing": False}
    assert got["back"] == {"decided": False, "t": got["beat"]["start"]}
    assert got["forwardKeeps"] is True, "going forwards never forgets a promotion"


def test_panel_tabs_call_show_pane_the_phone_tabs_set_data_tab_and_the_operator_pane_follows_the_wait(
    data: str,
) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const panes = w.$$('.stg-tabs')[1];
      const tabs = panes.querySelectorAll('.stg-tab');
      const out = { role: panes.getAttribute('role'), labels: tabs.map((t) => t.textContent), ids: tabs.map((t) => t.getAttribute('data-id')), first: selected(panes) };
      tabs[1].click();
      out.clicked = { calls: w.calls.showPane.slice(), pane: w.frame.getAttribute('data-pane'), selected: selected(panes) };

      const phone = w.$$('.stg-phone-tab');
      const pressed = () => phone.map((b) => b.getAttribute('aria-pressed'));
      out.phone = { labels: phone.map((b) => b.textContent), first: pressed(), tab: w.frame.getAttribute('data-tab') };
      phone[2].click();
      out.phone.after = { tab: w.frame.getAttribute('data-tab'), pressed: pressed() };

      const f = open('forge');
      const hold = f.timeline.holds[0];
      f.clock.seek(hold.at_ms);
      f.draw();
      f.draw();
      const count = () => f.calls.showPane.filter((x) => x === 'operator').length;
      out.follow = { once: count(), pane: f.frame.getAttribute('data-pane') };
      f.clock.seek(0);
      f.draw();
      out.follow.stays = [f.frame.getAttribute('data-pane'), count()];

      const few = open('forge', { panes: ['ledger', 'code'] });
      out.few = few.$$('.stg-tabs')[1].querySelectorAll('.stg-tab').map((t) => t.getAttribute('data-id'));
      const none = open('forge', { panes: [] });
      out.none = none.$$('.stg-tabs').length;
      return out;
    """,
    )
    assert got["role"] == "tablist" and got["ids"] == [
        "ledger",
        "blast",
        "code",
        "operator",
        "tamper",
        "session",
        "reuse",
    ]
    assert got["labels"][:3] == ["Ledger", "Blast Radius", "Code"] and got["first"] == ["ledger"]
    assert got["clicked"] == {"calls": ["blast"], "pane": "blast", "selected": ["blast"]}
    assert got["phone"]["labels"] == ["Chat", "Ledger", "Notes"]
    assert got["phone"]["first"] == ["true", "false", "false"] and got["phone"]["tab"] is None
    assert got["phone"]["after"] == {"tab": "notes", "pressed": ["false", "false", "true"]}
    assert got["follow"] == {"once": 1, "pane": "operator", "stays": ["operator", 1]}
    assert got["few"] == ["ledger", "code"] and got["none"] == 1


def test_roles_and_states_are_set(data: str) -> None:
    got = run(
        data,
        """
      const w = open('forge');
      const slider = w.$('.stg-slider');
      const at0 = { back: w.$('.stg-back').getAttribute('aria-disabled'), next: w.$('.stg-next').getAttribute('aria-disabled'),
                    time: w.$('.stg-time').textContent, backDisabled: w.$('.stg-back').hasAttribute('disabled') };
      w.clock.seek(w.timeline.duration_ms);
      const atEnd = { back: w.$('.stg-back').getAttribute('aria-disabled'), next: w.$('.stg-next').getAttribute('aria-disabled'),
                      time: w.$('.stg-time').textContent, nextDisabled: w.$('.stg-next').hasAttribute('disabled') };
      const nextAtEnd = (w.$('.stg-next').click(), w.clock.now());
      return {
        slider: { type: slider.getAttribute('type'), name: slider.getAttribute('aria-label'), min: slider.getAttribute('min'), step: slider.getAttribute('step'),
                  max: slider.getAttribute('max'), text: slider.getAttribute('aria-valuetext') },
        lists: w.$$('.stg-tabs').map((l) => ({ role: l.getAttribute('role'), label: l.getAttribute('aria-label'), selected: selected(l).length })),
        tabs: w.$$('.stg-tab').every((t) => t.getAttribute('role') === 'tab' && ['true', 'false'].includes(t.getAttribute('aria-selected'))),
        group: { role: w.$('.stg-speeds').getAttribute('role'), label: w.$('.stg-speeds').getAttribute('aria-label') },
        pressed: w.$$('.stg-speed').map((b) => b.getAttribute('aria-pressed')),
        playPressed: w.$('.stg-play').getAttribute('aria-pressed'),
        title: w.$('.stg-time').getAttribute('title'), hint: w.$('.stg-keys').textContent,
        duration: w.timeline.duration_ms, beats: w.timeline.beats.length, at0, atEnd, nextAtEnd, ui: script.ui.controls,
      };
    """,
    )
    ui = got["ui"]
    assert got["slider"]["type"] == "range" and got["slider"]["name"] == ui["scrubber"]
    assert (got["slider"]["min"], got["slider"]["step"], got["slider"]["max"]) == (
        "0",
        "1",
        str(got["duration"]),
    )
    assert got["slider"]["text"] == f"Beat {got['beats']} of {got['beats']}"
    assert [x["role"] for x in got["lists"]] == ["tablist", "tablist"]
    assert [x["label"] for x in got["lists"]] == [ui["acts"], ui["panels"]]
    assert [x["selected"] for x in got["lists"]] == [1, 1] and got["tabs"] is True
    assert got["group"] == {"role": "group", "label": ui["speed"]}
    assert got["pressed"] == ["false", "true", "false", "false"] and got["playPressed"] == "false"
    assert got["title"] == ui["stage_time"] and got["hint"] == ui["keys_hint"]
    assert re.fullmatch(r"0:00 / \d+:\d\d", got["at0"]["time"])
    assert (
        got["at0"]["back"] == "true" and got["at0"]["next"] == "false" and got["at0"]["backDisabled"] is False
    )
    assert (
        got["atEnd"]["back"] == "false"
        and got["atEnd"]["next"] == "true"
        and got["atEnd"]["nextDisabled"] is False
    )
    assert got["nextAtEnd"] == got["duration"], "Next at the end does nothing"


def test_the_module_uses_no_timers_and_sets_text_only_with_textcontent() -> None:
    text = JS.read_text(encoding="utf-8")
    for pattern in (
        r"setTimeout",
        r"setInterval",
        r"requestAnimationFrame",
        r"\bDate\b",
        r"performance\.now",
        r"innerHTML",
        r"outerHTML",
        r"innerText",
        r"insertAdjacent",
        r"document\.write",
        r"setAttribute\(\s*[\"']style",
        r"https?://",
    ):
        assert not re.search(pattern, text), f"70-controls.js holds {pattern}"
    assert "textContent" in text
    assert set(re.findall(r"[\"'](toolforge-[a-z-]+)[\"']", text)) == {"toolforge-stage-speed"}
    assert "\r" not in text and not re.search(r"[0-9a-fA-F]{40}", text)


def test_the_stylesheet_follows_the_rules() -> None:
    css = CSS.read_text(encoding="utf-8")
    assert "\r" not in css
    assert "url(" not in css and "@import" not in css
    assert not re.search(r"#[0-9a-fA-F]{3,8}(?![\w-])", css), "tokens only, no hex colour"
    assert "min-width: 44px" in css and "min-height: 44px" in css
    assert ":focus-visible" in css
    assert not re.search(r"transition[^;{}]*inset-inline-start", css)
    assert re.search(r"inset-inline-start:\s*calc\(var\(--stg-at\) \* 100%\)", css)
    assert re.search(r"\.stg-phone-tabs\s*\{[^}]*display:\s*none", css)
    assert re.search(r"@media \(max-width: 759px\)\s*\{[^@]*\.stg-phone-tabs\s*\{[^}]*display:\s*flex", css)
    assert re.search(r"@media \(prefers-reduced-motion: reduce\)[^@]*transition:\s*none", css)
    assert 'aria-pressed="true"' in css and 'aria-selected="true"' in css
    assert not re.search(r"(?m)^(?!#stg-controls|@media|\s|\}|/\*|$)", css.split("*/", 1)[1]), (
        "selectors stay in the controls"
    )
