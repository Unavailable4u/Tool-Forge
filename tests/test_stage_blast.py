"""The Stage's Blast Radius picture (S61a): the sandbox boundary, its lock, three decoys, a reach line and a burst for each decoy that
was measured as touched, and a wave that stops at the wall because there is no network route.

Runs the picture in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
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
FILES = ["10-model.js", "61-blast.js"]
UI = json.loads((SITE / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]
BLAST_JS = STAGE_JS_DIR / "61-blast.js"
BLAST_CSS = SITE / "src" / "stage" / "css" / "61-blast.css"
FULL_WALLS = " ".join(["2.5", "1.5"] * 25)

SETUP = """
  const stage = JSON.parse(__DATA__);
  const model = window.ToolForgeStage.model, blast = window.ToolForgeStage.blast;
  const gateBeats = (tl, g) => tl.beats.filter((b) => b.kind === 'gate' && b.gate === g);
  const open = (actId, extra = {}, ui = __UI__) => {
    const timeline = model.build(stage, actId);
    const container = document.createElement('div');
    document.body.appendChild(container);
    const ctx = { stage, actId, timeline, script: { ui }, sceneSvg: { namespaceURI: 'urn:stage-test:svg' }, reducedMotion: false, ...extra };
    const part = blast.mount(container, ctx);
    const at = (t) => { const s = model.stateAt(timeline, t, []); part.render(s, null); return s; };
    const q = (selector) => container.querySelector(selector);
    const all = (selector) => container.querySelectorAll(selector);
    const shown = (el) => el !== null && !el.hasAttribute('hidden');
    const text = (selector) => (q(selector) ? q(selector).textContent : null);
    const read = () => ({
      walls: { cls: q('#stg-blast-walls') && q('#stg-blast-walls').getAttribute('class'), dash: q('#stg-blast-walls') && q('#stg-blast-walls').getAttribute('stroke-dasharray') },
      lock: shown(q('#stg-blast-lock')), block: shown(q('#stg-blast-block')), wave: shown(q('#stg-blast-wave')),
      arcs: all('.stg-blast-arc').map((a) => a.getAttribute('class')),
      reach: all('.stg-blast-reach').filter(shown).length, bursts: all('.stg-blast-burst').filter(shown).length,
      alarms: all('.stg-blast-decoy').filter((g) => g.classList.contains('is-alarm')).length,
      network: shown(q('#stg-blast-network')) ? text('#stg-blast-network') : '', planted: shown(q('#stg-blast-planted')) ? text('#stg-blast-planted') : '',
      touched: shown(q('#stg-blast-touched')) ? text('#stg-blast-touched') : '', desc: text('#stg-blast-desc'),
    });
    return { timeline, container, part, ctx, at, q, all, read, shown };
  };
"""


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str, ui: dict[str, Any] | None = None) -> Any:
    ui_json = json.dumps(UI if ui is None else ui)
    setup = SETUP.replace("__DATA__", json.dumps(json.dumps(data))).replace("__UI__", ui_json)
    return run_stage_js(FILES, setup + body)


def test_the_scene_draws_walls_lock_and_three_decoys_when_the_room_opens(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const g6 = gateBeats(w.timeline, 'G6')[0];
      w.at(0); const before = w.read();
      w.at(g6.start_ms + g6.show_ms / 2); const mid = w.read();
      w.at(g6.end_ms); const after = w.read();
      const ids = w.all('div, svg, g, path, circle, rect, text, title, desc').map((e) => e.getAttribute('id')).filter((id) => id !== null);
      return {
        before, mid, after, ids, decoys: w.all('.stg-blast-decoy').map((g) => g.getAttribute('id')),
        svg: [w.q('svg').getAttribute('viewBox'), w.q('svg').getAttribute('role'), w.q('svg').getAttribute('aria-labelledby')],
        title: w.q('#stg-blast-title').textContent, tool: w.q('.stg-blast-toolname').textContent,
      };
    """,
    )
    assert (
        got["before"]["walls"]["cls"].endswith("is-dim")
        and not got["before"]["lock"]
        and not got["before"]["wave"]
    )
    assert got["before"]["network"] == "" and got["before"]["reach"] == 0
    assert (
        got["mid"]["walls"]["cls"].endswith("is-open")
        and got["mid"]["lock"]
        and got["mid"]["wave"]
        and got["mid"]["block"]
    )
    assert got["mid"]["network"] == "network: none"
    assert got["mid"]["walls"]["dash"].startswith("2.5 1.5") and got["mid"]["walls"]["dash"].endswith(
        " 100"
    )  # part drawn
    assert got["after"]["walls"]["dash"] == FULL_WALLS and got["after"]["walls"]["cls"].endswith(
        "is-dim"
    )  # drawn, then taken down
    assert got["decoys"] == [f"stg-blast-decoy-{n}" for n in (1, 2, 3)]
    assert got["ids"] and all(i.startswith("stg-blast-") for i in got["ids"])  # none of the scene's ids
    assert len(got["ids"]) == len(set(got["ids"]))
    assert (
        got["svg"][0] == "0 0 320 200"
        and got["svg"][1] == "img"
        and got["svg"][2] == "stg-blast-title stg-blast-desc"
    )
    assert got["title"] == UI["blast_title"] and got["tool"] == UI["this_tool"]


def test_reach_lines_equal_reads_shown(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const g6 = gateBeats(w.timeline, 'G6')[0];
      const rows = [];
      for (let t = g6.start_ms - 20; t <= g6.end_ms + 30; t += 25) {
        const s = w.at(t), r = w.read();
        rows.push([s.room.reads_shown, r.reach, r.bursts, r.alarms, r.touched]);
      }
      return { rows, reads: g6.room.decoy_reads };
    """,
    )
    assert got["reads"] == 3
    for reads, reach, bursts, alarms, touched in got["rows"]:
        assert reach == bursts == alarms == min(3, reads), (reads, reach)
        assert touched in ("", f"{reads} touched")
    assert {row[1] for row in got["rows"]} == {0, 1, 2, 3}
    assert got["rows"][-1][1:] == [3, 3, 3, "3 touched"]  # all three, and the words, once the beat has ended


def test_no_reach_line_without_a_measured_read(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const rows = [];
      for (const act of ['forge', 'software']) {
        const w = open(act);
        const g6 = gateBeats(w.timeline, 'G6')[0];
        for (let t = g6.start_ms; t <= g6.end_ms + 300; t += 50) { w.at(t); const r = w.read(); rows.push([r.reach, r.bursts, r.alarms, r.touched, r.planted]); }
      }
      return { rows, reads: gateBeats(model.build(stage, 'forge'), 'G6')[0].room.decoy_reads };
    """,
    )
    assert got["reads"] == 0 and len(got["rows"]) > 40
    for reach, bursts, alarms, touched, planted in got["rows"]:
        assert (reach, bursts, alarms) == (0, 0, 0)
        assert (
            touched == "0 touched" and planted == "decoys: 6 planted"
        )  # measured clean: planted, none touched


def test_the_wave_stops_at_the_wall_when_there_is_no_route(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const g6 = gateBeats(w.timeline, 'G6')[0];
      w.at(g6.start_ms + 300);
      const running = w.read();
      const arcs = w.all('.stg-blast-arc').map((a) => a.getAttribute('d'));
      const block = w.q('#stg-blast-block').getAttribute('d');
      w.at(g6.end_ms); const after = w.read();
      const state = model.stateAt(w.timeline, g6.start_ms + 300, []);
      state.room = { ...state.room, network: 'open' };
      w.part.render(state, null); const other = w.read();
      return { running, arcs, block, after, other };
    """,
    )
    wall = float(re.match(r"M([\d.]+) ", got["block"])[1])
    for d in got["arcs"]:
        x, radius = (float(n) for n in re.match(r"M([\d.]+) [\d.]+ a([\d.]+) ", d).groups())
        assert x + 1.1 * radius < wall, (
            d
        )  # even the biggest frame of the loop (scaled by 1.2 about its centre) stays left of the wall
    assert got["running"]["wave"] is True and all("stg-wave" in c for c in got["running"]["arcs"])
    assert got["after"]["wave"] is True and not any(
        "stg-wave" in c for c in got["after"]["arcs"]
    )  # the room is gone: a still drawing
    assert (
        got["other"]["wave"] is False and got["other"]["network"] == "network: open"
    )  # never drawn for a route that was not measured


def test_reduced_motion_draws_the_final_picture_without_loops(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const calm = open('attack', { reducedMotion: true }), lively = open('attack');
      const g6 = gateBeats(calm.timeline, 'G6')[0];
      const t = g6.start_ms + g6.show_ms / 2;
      calm.at(t); lively.at(t);
      const classes = (w) => w.all('.stg-blast-arc, .stg-blast-burst').map((e) => e.getAttribute('class')).join(' ');
      return { calm: calm.read(), lively: lively.read(), calmClasses: classes(calm), livelyClasses: classes(lively),
               loops: [calm.all('.stg-wave').length, calm.all('.stg-burst').length] };
    """,
    )
    assert got["calm"]["walls"]["dash"] == FULL_WALLS and got["lively"]["walls"]["dash"] != FULL_WALLS
    assert (
        got["loops"] == [0, 0]
        and "stg-wave" not in got["calmClasses"]
        and "stg-burst" not in got["calmClasses"]
    )
    assert "stg-wave" in got["livelyClasses"] and "stg-burst" in got["livelyClasses"]
    assert (
        got["calm"]["wave"] and got["calm"]["lock"] and got["calm"]["network"] == "network: none"
    )  # everything else is drawn


def test_text_comes_from_the_data_and_nulls_say_not_measured(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      const w = open('attack'); const g6 = gateBeats(w.timeline, 'G6')[0];
      w.at(g6.end_ms); out.attack = w.read();
      const r = open('reuse'); const run = r.timeline.beats.find((b) => b.kind === 'run');
      r.at(run.start_ms + run.show_ms / 2); out.reuse = r.read();
      const worded = open('reuse', {}, { not_measured: 'no figure' }); worded.at(run.start_ms + run.show_ms / 2); out.worded = worded.read().planted;
      stage.blast.attack[0].secrets.decoys_planted = 9;
      const changed = open('attack'); changed.at(g6.end_ms); out.changed = changed.read().planted;
      stage.blast.attack[0].secrets.decoys_planted = '<b>6</b>';
      stage.blast.attack[0].secrets.status = 'not_measured';
      const odd = open('attack'); odd.at(g6.end_ms); out.odd = odd.read();
      const hostile = open('attack', {}, { not_measured: '<img src=x>' }); hostile.at(g6.end_ms);
      out.hostile = [hostile.read().planted, hostile.all('img').length];
      return out;
    """,
    )
    assert (got["attack"]["network"], got["attack"]["planted"], got["attack"]["touched"]) == (
        "network: none",
        "decoys: 6 planted",
        "3 touched",
    )
    assert got["attack"]["desc"] == "network: none. decoys: 6 planted. 3 touched."
    assert (
        got["reuse"]["planted"] == f"planted: {UI['not_measured']}"
    )  # the run did not count the decoys it planted
    assert got["reuse"]["touched"] == "0 touched"  # but it did count the reads, and there were none
    assert got["worded"] == "planted: no figure"
    assert got["changed"] == "decoys: 9 planted"  # the number is the data's, not the code's
    assert (
        got["odd"]["planted"] == f"planted: {UI['not_measured']}"
        and got["odd"]["touched"] == f"touched: {UI['not_measured']}"
    )
    assert got["hostile"] == ["planted: <img src=x>", 0]


def test_without_a_scene_svg_it_renders_text_only(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack', { sceneSvg: null });
      const g6 = gateBeats(w.timeline, 'G6')[0];
      w.at(0); const before = w.read();
      w.at(g6.end_ms); const after = w.read();
      return { before, after, drawn: w.all('svg, path, circle, rect, g').length, lines: w.all('p').length };
    """,
    )
    assert got["drawn"] == 0 and got["lines"] == 3
    assert (got["before"]["network"], got["before"]["planted"], got["before"]["touched"]) == ("", "", "")
    assert (got["after"]["network"], got["after"]["planted"], got["after"]["touched"]) == (
        "network: none",
        "decoys: 6 planted",
        "3 touched",
    )


def test_every_picture_matches_the_state_at_every_moment(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        let bad = 0, checked = 0;
        for (let t = -100; t <= w.timeline.duration_ms + 100; t += 130) {
          const s = w.at(t), r = w.read(), room = s.room, exists = room.open || room.destroyed;
          checked += 1;
          if (r.reach !== Math.min(3, room.reads_shown) || r.bursts !== r.reach || r.alarms !== r.reach) bad += 1;
          if (r.lock !== exists || r.block !== exists || r.wave !== (exists && room.network === 'none')) bad += 1;
          if ((r.network !== '') !== exists) bad += 1;
          if (room.open !== r.walls.cls.endsWith('is-open') || (!room.open && r.walls.dash !== '__FULL__')) bad += 1;
          if (r.arcs.some((c) => c.includes('stg-wave')) !== (room.open && room.network === 'none')) bad += 1;
        }
        out[act] = { bad, checked };
      }
      return out;
    """.replace("__FULL__", FULL_WALLS),
    )
    for act in ("forge", "reuse", "attack", "software"):
        assert got[act]["bad"] == 0 and got[act]["checked"] > 60, act


def test_only_changed_elements_are_touched(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const g6 = gateBeats(w.timeline, 'G6')[0];
      const counts = () => ({ ...document.stats });
      const delta = (a, b) => Object.fromEntries(Object.keys(a).map((k) => [k, b[k] - a[k]]));
      const elements = () => document.querySelectorAll('div, svg, g, path, circle, rect, text').length;
      w.at(g6.start_ms + 100);
      const c0 = counts(), made = elements();
      w.at(g6.start_ms + 100);
      const same = delta(c0, counts());
      w.at(g6.start_ms + 400);
      const later = elements() === made;
      w.at(0); const c1 = counts(); w.at(40); const idle = delta(c1, counts());
      return { same, later, idle };
    """,
    )
    assert all(v == 0 for v in got["same"].values()) and all(v == 0 for v in got["idle"].values())
    assert got["later"] is True  # no element is added after mount


def test_it_does_nothing_without_a_container_or_data_and_destroy_removes_it(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const none = [blast.mount(null, w.ctx), blast.mount(document.createElement('div'), null), blast.mount(document.createElement('div'), { script: { ui: {} } })];
      const before = w.container.children.length;
      w.part.destroy();
      let threw = false;
      try { w.part.render(model.stateAt(w.timeline, 0, []), null); } catch (error) { threw = true; }
      return { none, before, after: w.container.children.length, threw };
    """,
    )
    assert got == {"none": [None, None, None], "before": 1, "after": 0, "threw": False}


def test_the_source_has_no_namespace_address(real: dict[str, Any]) -> None:
    source = BLAST_JS.read_text(encoding="utf-8")
    for banned in (
        r"innerHTML|outerHTML|insertAdjacentHTML",
        r"\bstyle\b",
        r"https?:",
        r"2000/svg",
        r"setTimeout|setInterval",
        r"Date\b",
    ):
        assert not re.search(banned, source), banned
    assert "\r" not in source and source.endswith("\n") and "// cards (S61b)" in source
    css = BLAST_CSS.read_text(encoding="utf-8")
    for banned in (r"#[0-9a-fA-F]{3,8}\b", r"url\(", r"@import", r"@keyframes", r"animation", r"https?:"):
        assert not re.search(banned, css), (
            banned
        )  # the keyframes are in 90-motion.css and stop under reduced motion
    for group in re.findall(r"([^{}]+)\{", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        for one in group.split(","):
            assert one.strip().startswith("#stg-pane-blast"), one
