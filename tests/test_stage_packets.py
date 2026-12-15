"""The wire motion (`site/src/stage/js/32-packets.js`): one packet whose place is a pure function of `state.wire`.

The scripts run in Node on the DOM stand-in of `tests/stage_helpers.py` (skipped when Node is missing). The stand-in's scene has a wire
group with `stg-wire-path`, and that path walks a straight line (`getTotalLength` is 100, `getPointAtLength` gives x = the distance, y = 0),
so the maths is checked without a browser. A test that needs another path replaces the two methods on that one element.
"""

from __future__ import annotations

import re
from typing import Any

from stage_helpers import ROOT, run_stage_js

PACKETS_JS = ROOT / "site" / "src" / "stage" / "js" / "32-packets.js"

PRELUDE = r"""
const packets = ToolForgeStage.packets;
// The stand-in parses nothing: its fixed scene has `stg-wire` holding `stg-wire-path`, and the root is what boot stores as `ctx.sceneSvg`.
function fresh(over) {
  const root = new DOMParser().parseFromString('', 'image/svg+xml').documentElement;
  const container = document.createElement('div');
  document.body.appendChild(container);
  const ctx = Object.assign({ sceneSvg: root, reducedMotion: false }, over || {});
  const handle = packets.mount(container, ctx);
  const wire = root.querySelector('#stg-wire');
  const find = () => wire.querySelector('.stg-packet');
  const where = () => {
    const m = /^translate\((\S+) (\S+)\)$/.exec(find().getAttribute('transform') || '');
    return m ? [Number(m[1]), Number(m[2])] : null;
  };
  return { root, container, ctx, handle, wire, path: root.querySelector('#stg-wire-path'), find, where };
}
const on = (dir, progress, tool) => ({ wire: { dir, tool: tool === undefined ? 'forge_find' : tool, progress } });
const dim = (made) => made.find().classList.contains('is-dim');
"""


def run(script: str) -> Any:
    return run_stage_js(["30-scene.js", "32-packets.js"], PRELUDE + script)


def test_the_packet_is_hidden_without_a_wire_state() -> None:
    out = run(
        """
        const made = fresh();
        const result = { atMount: dim(made) };
        made.handle.render(on('out', 0.5));
        result.moving = dim(made);
        made.handle.render({ wire: null });
        result.afterNull = dim(made);
        made.handle.render(on('back', 0.2));
        made.handle.render({});
        result.afterMissing = dim(made);
        made.handle.render(on('out', 0.5));
        made.handle.render(undefined);
        result.afterNothing = dim(made);
        result.count = made.wire.querySelectorAll('.stg-packet').length;
        return result;
        """
    )
    assert out == {
        "atMount": True,
        "moving": False,
        "afterNull": True,
        "afterMissing": True,
        "afterNothing": True,
        "count": 1,
    }


def test_progress_zero_and_one_are_the_two_ends_in_both_directions() -> None:
    out = run(
        """
        const made = fresh();
        const at = (dir, p) => { made.handle.render(on(dir, p)); return made.where(); };
        return { outStart: at('out', 0), outEnd: at('out', 1), backStart: at('back', 0), backEnd: at('back', 1) };
        """
    )
    # The stand-in path runs from x = 0 (the agent) to x = 100 (the server).
    assert out == {"outStart": [0, 0], "outEnd": [100, 0], "backStart": [100, 0], "backEnd": [0, 0]}


def test_back_direction_runs_the_path_in_reverse() -> None:
    out = run(
        """
        const made = fresh();
        const steps = [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1];
        const xs = (dir) => steps.map((p) => { made.handle.render(on(dir, p)); return made.where()[0]; });
        return { out: xs('out'), back: xs('back') };
        """
    )
    for sent, back in zip(out["out"], out["back"], strict=True):
        assert abs(sent + back - 100) <= 0.02  # the two directions mirror each other
    assert out["out"] == sorted(out["out"])
    assert out["back"] == sorted(out["back"], reverse=True)
    assert out["out"][0] == 0 and out["out"][-1] == 100


def test_the_same_state_gives_the_same_place() -> None:
    out = run(
        """
        const made = fresh();
        // A path that is not a straight line along x, so x and y both have to come out right.
        made.path.getTotalLength = () => 200;
        made.path.getPointAtLength = (d) => ({ x: 10 + d / 2, y: 20 + d / 4 });
        const other = fresh();
        const A = on('out', 0.4, 'forge_run');
        const B = on('back', 0.9, 'forge_submit');
        made.handle.render(A);
        const first = made.where();
        made.handle.render(B);
        const middle = made.where();
        made.handle.render(A);
        const again = made.where();
        // A second mount that never saw B gives the same transform for the same state.
        other.path.getTotalLength = made.path.getTotalLength;
        other.path.getPointAtLength = made.path.getPointAtLength;
        other.handle.render(A);
        return { first, middle, again, fresh: other.where(), label: made.find().querySelector('text').textContent };
        """
    )
    assert out["first"] == out["again"] == out["fresh"]
    assert out["middle"] != out["first"]
    assert out["label"] == "forge_run"
    assert out["first"][1] != 0  # y follows the path too


def test_reduced_motion_shows_the_packet_at_the_end_without_travel() -> None:
    out = run(
        """
        const made = fresh({ reducedMotion: true });
        const seen = [];
        for (const w of [on('out', 0, 'forge_run'), on('out', 0.5, 'forge_run'), on('out', 1, 'forge_run'), on('back', 0.3, 'forge_run'), on('back', 1, 'forge_run')]) {
          made.handle.render(w);
          seen.push({ at: made.where(), dim: dim(made), label: made.find().querySelector('text').textContent });
        }
        made.handle.render({ wire: null });
        return { seen, hiddenAfter: dim(made) };
        """
    )
    assert all(one == {"at": [100, 0], "dim": False, "label": "forge_run"} for one in out["seen"])
    assert out["hiddenAfter"] is True


def test_the_label_is_text() -> None:
    out = run(
        """
        const made = fresh();
        const markup = '<img src=x onerror=alert(1)>&amp;';
        made.handle.render(on('out', 0.5, markup));
        const packet = made.find();
        const text = packet.querySelector('text');
        const shown = { label: text.textContent, children: text.children.length, parts: packet.children.map((c) => c.tagName) };
        // A tool name that is not a string shows nothing; it is not turned into text.
        made.handle.render(on('out', 0.5, 42));
        shown.notAString = text.textContent;
        shown.markup = markup;
        return shown;
        """
    )
    assert out["label"] == out["markup"]  # the markup is shown as it is, as text
    assert out["children"] == 0
    assert out["parts"] == ["rect", "text"]
    assert out["notAString"] == ""


def test_the_source_uses_no_timers_and_no_namespace_address() -> None:
    source = PACKETS_JS.read_text(encoding="utf-8")
    for banned in (
        r"setTimeout",
        r"setInterval",
        r"requestAnimationFrame",
        r"createElementNS",
        r"namespaceURI",
        r"https?:",
        r"w3\.org",
        r"innerHTML",
        r"insertAdjacentHTML",
        r"setAttribute\(\s*[\"']style[\"']",
        r"#[0-9a-fA-F]{3,8}\b",
    ):
        assert re.search(banned, source) is None, banned


def test_easing_is_the_motion_table_curve_and_never_runs_backwards() -> None:
    out = run(
        """
        const e = packets.ease;
        const samples = [];
        for (let i = 0; i <= 100; i += 1) samples.push(e(i / 100));
        return { zero: e(0), half: e(0.5), one: e(1), samples, bad: [e(NaN), e(-3), e(7), e('x')] };
        """
    )
    assert out["zero"] == 0 and out["one"] == 1
    assert 0.9 < out["half"] < 1  # the curve starts fast and settles: well past halfway at the half
    assert out["samples"] == sorted(out["samples"])
    assert out["bad"] == [0, 0, 1, 0]


def test_the_path_length_is_read_once_and_a_missing_scene_is_left_alone() -> None:
    out = run(
        """
        const root = new DOMParser().parseFromString('', 'image/svg+xml').documentElement;
        let lengths = 0;
        root.querySelector('#stg-wire-path').getTotalLength = () => { lengths += 1; return 100; };
        const handle = packets.mount(document.createElement('div'), { sceneSvg: root, reducedMotion: false });
        for (let i = 0; i <= 10; i += 1) handle.render(on('out', i / 10));
        const result = { lengths };
        // Without a scene, or without a container, there is nothing to draw on and nothing throws.
        for (const ctx of [{ sceneSvg: null }, null]) {
          const none = packets.mount(document.createElement('div'), ctx);
          none.render(on('out', 0.5));
          none.destroy();
        }
        const lost = packets.mount(null, { sceneSvg: root });
        lost.render(on('out', 0.5));
        lost.destroy();
        result.packetsOnWire = root.querySelectorAll('.stg-packet').length;
        // destroy takes the packet out of the wire, and a render after it does nothing.
        handle.destroy();
        handle.render(on('out', 0.5));
        result.afterDestroy = root.querySelectorAll('.stg-packet').length;
        return result;
        """
    )
    assert out == {"lengths": 1, "packetsOnWire": 1, "afterDestroy": 0}
