"""The Stage's virtual clock (S21): it moves only when stepped, stops on holds and at the end, and obeys suspend and reduced motion.

The API is in `stage-guide/01-CONTRACTS.md` section 4b. These tests run the script in Node (skipped without it).
"""

from __future__ import annotations

import re
from typing import Any

from stage_helpers import STAGE_JS_DIR, run_stage_js

FILES = ["20-clock.js"]
SETUP = """
const clock = window.ToolForgeStage.clock;
const make = (extra = {}) => clock.create({ duration_ms: 10000, holds: [], speed: 1, manual: true, ...extra });
const record = (c, names) => { const log = []; names.forEach((n) => c.on(n, (p) => log.push([n, p]))); return log; };
"""


def run(body: str) -> Any:
    return run_stage_js(FILES, SETUP + body)


def test_step_advances_by_dt_times_speed() -> None:
    got = run("""
      const out = {};
      for (const s of [0.5, 1, 2, 4]) { const c = make(); c.setSpeed(s); c.play(); c.step(100); out[s] = c.now(); }
      return out;
    """)
    assert got == {"0.5": 50, "1": 100, "2": 200, "4": 400}


def test_it_stops_at_the_end_and_emits_end_once() -> None:
    got = run("""
      const c = make({ duration_ms: 1000 });
      const log = record(c, ['end', 'pause']);
      c.play(); c.step(900); c.step(900); c.step(900);
      return { t: c.now(), playing: c.isPlaying(), log };
    """)
    assert got["t"] == 1000 and got["playing"] is False
    assert [name for name, _ in got["log"]].count("end") == 1


def test_it_stops_on_an_unreleased_hold_and_continues_after_release() -> None:
    got = run("""
      const c = make({ holds: [{ at_ms: 400, beat_id: 'forge-005' }] });
      const log = record(c, ['hold']);
      c.play(); c.step(1000);
      const stopped = { t: c.now(), playing: c.isPlaying() };
      c.step(500);
      const stayed = c.now();
      c.release();
      const after = { playing: c.isPlaying() };
      c.step(100);
      return { stopped, stayed, after, t: c.now(), log };
    """)
    assert got["stopped"] == {"t": 400, "playing": False}
    assert got["stayed"] == 400
    assert got["after"] == {"playing": True}
    assert got["t"] == 500
    assert got["log"] == [["hold", {"at_ms": 400, "beat_id": "forge-005"}]]


def test_a_hold_does_not_restart_playback_the_visitor_did_not_ask_for() -> None:
    got = run("""
      const c = make({ holds: [{ at_ms: 400, beat_id: 'b' }] });
      c.seek(400);
      c.release();
      return { playing: c.isPlaying(), t: c.now() };
    """)
    assert got == {"playing": False, "t": 400}


def test_seeking_back_before_a_hold_makes_it_active_again() -> None:
    got = run("""
      const c = make({ holds: [{ at_ms: 400, beat_id: 'b' }] });
      c.play(); c.step(1000); c.release(); c.step(1000);
      const past = c.now();
      c.seek(100);
      c.play(); c.step(1000);
      return { past, t: c.now() };
    """)
    assert got == {"past": 1400, "t": 400}


def test_seeking_past_a_hold_releases_it() -> None:
    got = run("""
      const c = make({ holds: [{ at_ms: 400, beat_id: 'b' }] });
      c.seek(900);
      c.play(); c.step(100);
      return c.now();
    """)
    assert got == 1000


def test_suspend_stops_the_clock_and_resume_restores_what_the_visitor_asked() -> None:
    got = run("""
      const c = make();
      const log = record(c, ['play', 'pause']);
      c.play();
      c.suspend('hidden'); c.suspend('offscreen');
      c.resume('hidden');
      const half = { playing: c.isPlaying() };
      c.resume('offscreen');
      const asked = c.isPlaying();
      const idle = make();
      idle.suspend('hidden'); idle.resume('hidden');
      return { half, asked, idle: idle.isPlaying(), log };
    """)
    assert got["asked"] is True and got["idle"] is False
    assert got["log"] == [
        ["play", {"reason": "play"}],
        ["pause", {"reason": "hidden"}],
        ["play", {"reason": "offscreen"}],
    ]


def test_a_suspended_clock_is_not_advanced_by_its_own_loop() -> None:
    got = run("""
      const c = clock.create({ duration_ms: 10000, holds: [] });
      c.play(); c.suspend('scrub');
      const before = c.now();
      c.resume('scrub');
      return { before, playing: c.isPlaying() };
    """)
    assert got == {"before": 0, "playing": True}


def test_reduced_motion_never_autoplays_but_still_steps_and_seeks() -> None:
    got = run("""
      const c = make({ reducedMotion: true });
      c.play(); c.toggle();
      const playing = c.isPlaying();
      c.step(250); c.seek(2000); c.step(50);
      return { playing, t: c.now() };
    """)
    assert got == {"playing": False, "t": 2050}


def test_unknown_speeds_are_ignored() -> None:
    got = run("""
      const c = make();
      const log = record(c, ['speed']);
      c.setSpeed(3); c.setSpeed(0); c.setSpeed('2'); c.setSpeed(4);
      return { speed: c.getSpeed(), log };
    """)
    assert got == {"speed": 4, "log": [["speed", {"speed": 4}]]}


def test_events_have_the_documented_payloads() -> None:
    got = run("""
      const c = make({ holds: [{ at_ms: 300, beat_id: 'op' }] });
      const log = record(c, ['tick', 'hold', 'pause', 'play']);
      c.play(); c.step(100); c.step(1000);
      c.release(); c.suspend('hidden');
      c.seek(50);
      return log;
    """)
    assert got == [
        ["play", {"reason": "play"}],
        ["tick", {"t_ms": 100}],
        ["tick", {"t_ms": 300}],
        ["hold", {"at_ms": 300, "beat_id": "op"}],
        ["pause", {"reason": "hold"}],
        ["play", {"reason": "play"}],
        ["pause", {"reason": "hidden"}],
        ["tick", {"t_ms": 50}],
    ]


def test_seek_clamps_and_does_not_change_playing() -> None:
    got = run("""
      const c = make({ duration_ms: 1000 });
      c.play();
      c.seek(-5); const low = c.now();
      c.seek(5000); const high = c.now();
      return { low, high, playing: c.isPlaying() };
    """)
    assert got == {"low": 0, "high": 1000, "playing": True}


def test_the_browser_loop_uses_animation_frames_and_caps_one_frame() -> None:
    got = run("""
      const asked = []; const queued = [];
      window.requestAnimationFrame = (fn) => { queued.push(fn); asked.push(1); return queued.length; };
      window.cancelAnimationFrame = () => {};
      const c = clock.create({ duration_ms: 10000, holds: [] });
      c.play();
      queued.shift()(1000);
      queued.shift()(1016);
      queued.shift()(9000);
      return { t: c.now(), frames: asked.length };
    """)
    assert got == {"t": 116, "frames": 4}


def test_destroy_is_final() -> None:
    got = run("""
      const c = make();
      const log = record(c, ['tick']);
      c.destroy(); c.destroy();
      c.play(); c.seek(500); c.step(100); c.suspend('hidden'); c.setSpeed(2);
      return { t: c.now(), playing: c.isPlaying(), speed: c.getSpeed(), log };
    """)
    assert got == {"t": 0, "playing": False, "speed": 1, "log": []}


def test_the_hidden_tab_and_the_observer_suspend_the_clock() -> None:
    got = run("""
      const element = document.createElement('div');
      const c = make({ watch: element });
      const log = record(c, ['pause', 'play']);
      c.play();
      IntersectionObserver.all[0].trigger(false);
      IntersectionObserver.all[0].trigger(true);
      document.hidden = true; document.dispatchEvent(new Event('visibilitychange'));
      document.hidden = false; document.dispatchEvent(new Event('visibilitychange'));
      c.destroy();
      document.hidden = true; document.dispatchEvent(new Event('visibilitychange'));
      return log;
    """)
    assert got == [
        ["play", {"reason": "play"}],
        ["pause", {"reason": "offscreen"}],
        ["play", {"reason": "offscreen"}],
        ["pause", {"reason": "hidden"}],
        ["play", {"reason": "hidden"}],
    ]


def test_the_module_uses_no_timer_functions() -> None:
    source = (STAGE_JS_DIR / "20-clock.js").read_text(encoding="utf-8")
    for banned in ("setTimeout", "setInterval", "Date.now", "innerHTML", "http:", "https:"):
        assert banned not in source
    assert re.search(r"requestAnimationFrame", source)
