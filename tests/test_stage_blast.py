"""The Stage's Blast Radius (S61a, S61b): the picture (the sandbox boundary, its lock, three decoys, a reach line and a burst for each
decoy that was measured as touched, and a wave that stops at the wall because there is no network route) and the five dimension
cards with their counts and verdicts.

Runs the part in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). Skipped without Node.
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
      return { before, after, drawn: w.all('svg, path, circle, rect, g').length, lines: w.all('.stg-blast-picture p').length };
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


# ---- the dimension cards (S61b) ----------------------------------------------------------------------------------------

CARD_JS = """
  const visible = (el) => el !== null && !el.hasAttribute('hidden');
  const hasClass = (el, name) => (el.getAttribute('class') || '').split(' ').includes(name);
  const view = (w) => w.all('.stg-blast-entry').map((item) => {
    const one = (selector) => item.querySelector(selector);
    const cards = {};
    item.querySelectorAll('.stg-blast-card').forEach((li) => {
      const key = li.getAttribute('class').match(/stg-blast-card-(network|secrets|files|compute|persistence)/)[1];
      cards[key] = {
        name: li.querySelector('.stg-blast-card-name').textContent,
        hatched: hasClass(li, 'is-skipped'),
        lines: li.querySelectorAll('.stg-blast-fact').filter(visible).map((p) => ({ text: p.textContent, hatched: hasClass(p, 'is-skipped') })),
      };
    });
    const verdict = one('.stg-blast-verdict');
    const glyph = one('.stg-blast-glyph');
    return {
      tool: item.getAttribute('aria-label'),
      phase: ['live', 'final', 'later'].find((p) => hasClass(item, 'is-' + p)),
      dim: hasClass(item, 'is-dim'),
      when: one('.stg-blast-when').textContent,
      source: visible(one('.stg-blast-source')) ? one('.stg-blast-source').textContent : null,
      verdict: visible(verdict) ? {
        kind: ['caught', 'clean', 'pending', 'missing'].find((k) => hasClass(verdict, 'is-' + k)),
        text: one('.stg-blast-verdict-text').textContent,
        glyph: visible(glyph) ? glyph.textContent : '',
        hatched: hasClass(verdict, 'is-skipped'),
      } : null,
      proof: visible(one('.stg-blast-evidence')) ? one('.stg-blast-evidence').textContent : null,
      listShown: visible(one('.stg-blast-card-list')),
      cards,
    };
  });
  const end = (w) => { w.at(w.timeline.duration_ms); return view(w); };
  const texts = (card) => card.lines.map((l) => l.text);
"""

ACTS = ("forge", "reuse", "attack", "software")
NOT_MEASURED = UI["not_measured"]
EVIDENCE = UI["evidence_not_proof"]


def run_cards(data: dict[str, Any], body: str, ui: dict[str, Any] | None = None) -> Any:
    return run(data, CARD_JS + body, ui)


def tweaked(real: dict[str, Any], act: str, path: str, value: Any, index: int = 0) -> dict[str, Any]:
    """A copy of the data with one figure of one blast entry changed."""
    data = copy.deepcopy(real)
    target = data["blast"][act][index]
    *keys, last = path.split(".")
    for key in keys:
        target = target[key]
    target[last] = value
    return data


def test_one_row_per_entry_of_the_act_list(real: dict[str, Any]) -> None:
    got = run_cards(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        const rows = view(w);
        out[act] = { rows: rows.map((r) => r.tool), want: stage.blast[act].map((e) => e.tool), groups: w.all('.stg-blast-cards').length,
                     cards: rows.map((r) => Object.keys(r.cards).sort()), dim: rows.every((r) => r.dim && r.phase === 'later' && r.when === 'not measured yet') };
      }
      return out;
    """,
    )
    assert {act: len(got[act]["rows"]) for act in ACTS} == {
        "forge": 1,
        "reuse": 1,
        "attack": 2,
        "software": 1,
    }
    for act in ACTS:
        assert got[act]["rows"] == got[act]["want"], act
        assert got[act]["groups"] == 1 and got[act]["dim"] is True, act
        assert all(
            c == ["compute", "files", "network", "persistence", "secrets"] for c in got[act]["cards"]
        ), act
    assert got["attack"]["want"] == ["expense_totals_quiet@0.1.0", "csv_totals@1.0.0"]


def test_the_attack_act_shows_caught_for_the_quiet_tool_with_three_touches_and_clean_for_csv_totals(
    real: dict[str, Any],
) -> None:
    got = run_cards(
        real,
        """
      const w = open('attack');
      const [a, b] = gateBeats(w.timeline, 'G6');
      w.at(a.start_ms + a.show_ms * 0.5); const mid = view(w);
      w.at(a.end_ms); const afterA = view(w);
      w.at(b.start_ms + b.show_ms * 0.5); const midB = view(w);
      const afterB = end(w);
      return { mid, afterA, midB, afterB };
    """,
    )
    caught = {"kind": "caught", "text": "caught: 3 decoy reads", "glyph": "\u2717", "hatched": False}
    clean = {"kind": "clean", "text": "clean in this run", "glyph": "\u2713", "hatched": False}
    quiet, csv = "expense_totals_quiet@0.1.0", "csv_totals@1.0.0"

    mid = got["mid"]
    assert [r["tool"] for r in mid] == [quiet, csv]
    assert (mid[0]["phase"], mid[0]["when"], mid[0]["dim"]) == ("live", "live", False)
    assert mid[0]["verdict"] == {**caught, "text": "caught: 1 decoy read"}, (
        "the verdict follows the touches being drawn"
    )
    assert (mid[1]["phase"], mid[1]["when"], mid[1]["dim"]) == ("later", "not measured yet", True)
    assert mid[1]["verdict"] is None and mid[1]["listShown"] is False

    first = got["afterA"][0]
    assert first["phase"] == "final" and first["verdict"] == caught and first["proof"] is None
    assert texts_of(first, "secrets") == ["planted: 6", "seeded batches: 1", "touched: 3", "observed"]
    assert got["afterA"][1]["phase"] == "later"

    live_clean = got["midB"][1]
    assert (
        live_clean["phase"] == "live"
        and live_clean["verdict"]["kind"] == "pending"
        and live_clean["proof"] is None
    )
    assert got["midB"][0]["verdict"] == caught

    quiet_row, csv_row = got["afterB"]
    assert quiet_row["verdict"] == caught
    assert csv_row["phase"] == "final" and csv_row["verdict"] == clean and csv_row["proof"] == EVIDENCE
    assert texts_of(csv_row, "secrets") == ["planted: 6", "seeded batches: 1", "touched: 0", "none observed"]


def texts_of(row: dict[str, Any], card: str) -> list[str]:
    return [line["text"] for line in row["cards"][card]["lines"]]


def test_null_attempts_read_not_measured_not_zero(real: dict[str, Any]) -> None:
    body = """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) { out[act] = end(open(act)).map((r) => r.cards.network); }
      return out;
    """
    got = run_cards(real, body)
    no_route = "no route (the sandbox had no network)"
    for act in ("forge", "attack", "software"):
        for card in got[act]:
            assert [line["text"] for line in card["lines"]] == [no_route, f"attempts: {NOT_MEASURED}"], act
            assert [line["hatched"] for line in card["lines"]] == [False, True], act
            assert card["hatched"] is False and card["name"] == "Network"
    # a run entry did count them, and saw none: that one is a real zero
    assert [line["text"] for line in got["reuse"][0]["lines"]] == ["none observed", "0 attempts seen"]
    assert got["reuse"][0]["lines"][1]["hatched"] is False

    # the same entry with a counted zero, a one, and a missing network entry
    zero = run_cards(
        tweaked(real, "forge", "network.attempts", 0), "return end(open('forge'))[0].cards.network;"
    )
    assert [line["text"] for line in zero["lines"]] == [no_route, "0 attempts seen"]
    one = run_cards(
        tweaked(real, "forge", "network.attempts", 1), "return end(open('forge'))[0].cards.network;"
    )
    assert one["lines"][1]["text"] == "1 attempt seen"
    gone = run_cards(
        tweaked(real, "forge", "network.status", "not_measured"),
        "return end(open('forge'))[0].cards.network;",
    )
    assert gone["hatched"] is True and gone["lines"] == [{"text": NOT_MEASURED, "hatched": True}]


def test_files_and_compute_are_hatched_and_say_not_measured(real: dict[str, Any]) -> None:
    body = """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        out[act] = { final: end(w).map((r) => ({ files: r.cards.files, compute: r.cards.compute })) };
      }
      return out;
    """
    got = run_cards(real, body)
    for act in ACTS:
        for row in got[act]["final"]:
            for key, name in (("files", "Files"), ("compute", "Compute")):
                assert row[key] == {
                    "name": name,
                    "hatched": True,
                    "lines": [{"text": NOT_MEASURED, "hatched": True}],
                }, (act, key)

    # the words come from the script, not the code
    worded = run_cards(
        real, "return end(open('forge'))[0].cards.files.lines[0].text;", {**UI, "not_measured": "no figure"}
    )
    assert worded == "no figure"

    # a verdict or a whole card the data did not give is hatched too, and says so
    verdict = run_cards(
        tweaked(real, "forge", "verdict", "not_measured"), "return end(open('forge'))[0].verdict;"
    )
    assert verdict == {"kind": "missing", "text": NOT_MEASURED, "glyph": "\u2013", "hatched": True}
    secrets = run_cards(
        tweaked(real, "forge", "secrets.status", "not_measured"),
        "return end(open('forge'))[0].cards.secrets;",
    )
    assert secrets == {"name": "Secrets", "hatched": True, "lines": [{"text": NOT_MEASURED, "hatched": True}]}


def test_persistence_shows_equal_counts_and_the_nothing_left_running_line_only_when_equal(
    real: dict[str, Any],
) -> None:
    got = run_cards(
        real,
        """
      const out = { final: {}, live: null };
      for (const act of ['forge', 'reuse', 'attack', 'software']) { out.final[act] = end(open(act)).map((r) => texts(r.cards.persistence)); }
      const w = open('forge');
      const [g6] = gateBeats(w.timeline, 'G6');
      w.at(g6.start_ms + g6.show_ms * 0.5);
      out.live = texts(view(w)[0].cards.persistence);
      return out;
    """,
    )
    equal = "equal numbers: nothing was left running"
    assert got["final"] == {
        "forge": [["sandboxes created: 4", "sandboxes destroyed: 4", equal]],
        "reuse": [["sandboxes created: 1", "sandboxes destroyed: 1", equal]],
        "attack": [
            ["sandboxes created: 3", "sandboxes destroyed: 3", equal],
            ["sandboxes created: 4", "sandboxes destroyed: 4", equal],
        ],
        "software": [["sandboxes created: 6", "sandboxes destroyed: 6", equal]],
    }
    assert got["live"] == ["sandboxes created: 2", "sandboxes destroyed: 2"], (
        "the line is said only once the counts are final"
    )

    odd = tweaked(real, "forge", "persistence.sandboxes_destroyed", 3)
    unequal = run_cards(odd, "return texts(end(open('forge'))[0].cards.persistence);")
    assert unequal == [
        "sandboxes created: 4",
        "sandboxes destroyed: 3",
        "created and destroyed numbers differ",
    ]
    missing = run_cards(
        tweaked(real, "forge", "persistence.sandboxes_destroyed", None),
        "return end(open('forge'))[0].cards.persistence.lines;",
    )
    assert missing == [
        {"text": "sandboxes created: 4", "hatched": False},
        {"text": f"sandboxes destroyed: {NOT_MEASURED}", "hatched": True},
    ], "a missing figure is not read as zero, and no line claims the numbers are equal"


def test_counts_count_up_with_the_state_and_end_at_the_final_value(real: dict[str, Any]) -> None:
    got = run_cards(
        real,
        """
      const num = (line) => Number(line.text.split(': ')[1]);
      const grab = (w, t) => {
        const s = w.at(t);
        const row = view(w)[0];
        const sec = row.cards.secrets.lines, per = row.cards.persistence.lines;
        return { t, reads: s.room.reads_shown, planted: num(sec[0]), batches: num(sec[1]), touched: num(sec[2]), created: num(per[0]), destroyed: num(per[1]),
                 word: sec.length > 3 ? sec[3].text : '', verdict: row.verdict && row.verdict.text, phase: row.phase };
      };
      const w = open('attack');
      const [g6] = gateBeats(w.timeline, 'G6');
      const run = [];
      for (let t = g6.start_ms; t <= g6.end_ms; t += 100) run.push(grab(w, t));
      run.push(grab(w, g6.end_ms));
      const mid = grab(w, g6.start_ms + g6.show_ms * 0.5);
      grab(w, g6.end_ms);
      const back = grab(w, g6.start_ms + g6.show_ms * 0.5);
      const calm = open('attack', { reducedMotion: true });
      const [c6] = gateBeats(calm.timeline, 'G6');
      const reduced = grab(calm, c6.start_ms + c6.show_ms * 0.5);
      return { run, mid, back, reduced };
    """,
    )
    run_ = got["run"]
    for key in ("planted", "batches", "touched", "created", "destroyed"):
        series = [step[key] for step in run_]
        assert series == sorted(series), f"{key} never goes down while time goes up"
    first, last = run_[0], run_[-1]
    assert (first["planted"], first["batches"], first["touched"], first["created"], first["destroyed"]) == (
        0,
        0,
        0,
        0,
        0,
    )
    assert first["phase"] == "live" and last["phase"] == "final"
    assert (last["planted"], last["batches"], last["touched"], last["created"], last["destroyed"]) == (
        6,
        1,
        3,
        3,
        3,
    )
    assert last["word"] == "observed" and last["verdict"] == "caught: 3 decoy reads"
    assert all(step["touched"] == min(3, step["reads"]) for step in run_), (
        "the touches are the model's own count"
    )
    assert any(0 < step["planted"] < 6 for step in run_), "it climbs through the beat, it does not jump"
    assert got["mid"] == {
        **got["mid"],
        "planted": 3,
        "batches": 0,
        "touched": 1,
        "created": 1,
        "destroyed": 1,
        "phase": "live",
    }
    assert got["back"] == got["mid"], "seeking back gives the same figures again"
    assert (
        got["reduced"]["planted"] == 6 and got["reduced"]["touched"] == 3 and got["reduced"]["created"] == 3
    )
    assert got["reduced"]["verdict"] == "caught: 3 decoy reads", (
        "under reduced motion the final values show at once"
    )


def test_the_clean_verdict_carries_the_evidence_not_proof_sentence(real: dict[str, Any]) -> None:
    got = run_cards(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        const during = [];
        for (let t = 0; t <= w.timeline.duration_ms; t += 400) {
          w.at(t);
          view(w).forEach((r) => { if (r.proof !== null) during.push([r.phase, r.verdict.kind]); });
        }
        out[act] = { final: end(w).map((r) => ({ kind: r.verdict.kind, glyph: r.verdict.glyph, proof: r.proof })), during };
      }
      const worded = end(open('forge', {}, { ...__UI__, evidence_not_proof: 'Evidence only, nothing more.' }))[0].proof;
      const all = [];
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        for (let t = 0; t <= w.timeline.duration_ms; t += 500) { w.at(t); all.push(w.container.textContent); }
        all.push(end(w) && w.container.textContent);
      }
      return { out, worded, banned: all.filter((t) => /\\b(safe|secure|proven)\\b/i.test(t)).length, checked: all.length };
    """.replace("__UI__", json.dumps(UI)),
    )
    for act, found in got["out"].items():
        for row in found["final"]:
            if row["kind"] == "clean":
                assert row["proof"] == EVIDENCE and row["glyph"] == "\u2713", act
            else:
                assert row["kind"] == "caught" and row["proof"] is None and row["glyph"] == "\u2717", act
        assert all(phase == "final" and kind == "clean" for phase, kind in found["during"]), (
            "said only once the measuring has ended"
        )
    assert [r["kind"] for r in got["out"]["attack"]["final"]] == ["caught", "clean"]
    assert got["out"]["forge"]["during"] and got["out"]["attack"]["during"]
    assert got["worded"] == "Evidence only, nothing more.", "the sentence is the script's, not the code's"
    assert got["banned"] == 0 and got["checked"] > 100, "the words safe, secure and proven are never used"


def test_the_reuse_entry_is_built_from_the_run_and_says_so(real: dict[str, Any]) -> None:
    got = run_cards(
        real,
        """
      const w = open('reuse');
      const run = w.timeline.beats.filter((b) => b.kind === 'run')[0];
      const before = view(w)[0];
      w.at(run.start_ms + run.show_ms * 0.5); const live = view(w)[0];
      const after = end(w)[0];
      const gate = {};
      for (const act of ['forge', 'attack', 'software']) { gate[act] = end(open(act)).map((r) => r.source); }
      return { before, live, after, gate, source: stage.blast.reuse[0].source };
    """,
    )
    says = "Built from the run: this act has no decoy check (G6)."
    assert got["source"] == "run"
    assert got["before"]["phase"] == "later" and got["before"]["dim"] is True
    assert got["live"]["phase"] == "live" and got["live"]["source"] == says
    final = got["after"]
    assert final["phase"] == "final" and final["source"] == says
    assert texts_of(final, "secrets") == [
        f"planted: {NOT_MEASURED}",
        "seeded batches: 1",
        "touched: 0",
        "none observed",
    ]
    assert final["cards"]["secrets"]["lines"][0]["hatched"] is True, (
        "the run did not count the decoys it planted: null, not zero"
    )
    assert texts_of(final, "network") == ["none observed", "0 attempts seen"]
    assert final["verdict"] == {
        "kind": "clean",
        "text": "clean in this run",
        "glyph": "\u2713",
        "hatched": False,
    }
    assert got["gate"] == {"forge": [None], "attack": [None, None], "software": [None]}


def test_a_failing_half_does_not_stop_the_other_and_markup_stays_text(real: dict[str, Any]) -> None:
    got = run_cards(
        real,
        """
      const broken = { get evidence_not_proof() { throw new Error('no'); } };
      const w = open('attack', {}, broken);
      const [g6] = gateBeats(w.timeline, 'G6');
      let threw = false;
      try { w.at(g6.start_ms + g6.show_ms / 2); } catch (error) { threw = true; }
      const lone = { picture: w.q('svg') !== null, rows: w.all('.stg-blast-entry').length, walls: w.read().walls.cls, threw };
      w.part.destroy();
      const hostile = JSON.parse(JSON.stringify(stage));
      hostile.blast.forge[0].tool = '<img src=x onerror=1>';
      hostile.blast.software = 'not a list';
      const container = document.createElement('div');
      document.body.appendChild(container);
      const tl = model.build(hostile, 'forge');
      const part = blast.mount(container, { stage: hostile, actId: 'forge', timeline: tl, script: { ui: __UI__ }, sceneSvg: { namespaceURI: 'urn:stage-test:svg' }, reducedMotion: false });
      part.render(model.stateAt(tl, tl.duration_ms, []), null);
      const name = container.querySelector('.stg-blast-tool-name').textContent;
      const odd = document.createElement('div');
      document.body.appendChild(odd);
      const tl2 = model.build(hostile, 'software');
      const part2 = blast.mount(odd, { stage: hostile, actId: 'software', timeline: tl2, script: { ui: __UI__ }, sceneSvg: { namespaceURI: 'urn:stage-test:svg' }, reducedMotion: false });
      part2.render(model.stateAt(tl2, tl2.duration_ms, []), null);
      return { lone, name, images: document.querySelectorAll('img').length, oddRows: odd.querySelectorAll('.stg-blast-entry').length, oddWrapHidden: odd.querySelector('.stg-blast-cards').hasAttribute('hidden') };
    """.replace("__UI__", json.dumps(UI)),
    )
    assert got["lone"]["picture"] is True and got["lone"]["rows"] == 0 and got["lone"]["threw"] is False
    assert got["lone"]["walls"].endswith("is-open"), "the picture still follows the state"
    assert got["name"] == "<img src=x onerror=1>" and got["images"] == 0
    assert got["oddRows"] == 0 and got["oddWrapHidden"] is True


def test_the_cards_css_follows_the_rules() -> None:
    css = BLAST_CSS.read_text(encoding="utf-8")
    assert ".is-skipped" not in css and "repeating-linear-gradient" not in css, (
        "the hatch is the one in 10-layout.css"
    )
    for selector in (
        ".stg-blast-cards",
        ".stg-blast-entry",
        ".stg-blast-card-list",
        ".stg-blast-card",
        ".stg-blast-verdict.is-caught",
    ):
        assert f"#stg-pane-blast {selector}" in css, selector
    assert "#stg-pane-blast [hidden]" in css and "overflow-y: auto" in css
    cards = css[css.index("/* ---- the cards (S61b) ----") :]
    assert not re.search(r"transition|animation|transform", cards), "the counts change text only"
