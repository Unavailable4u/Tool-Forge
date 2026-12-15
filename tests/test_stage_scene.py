"""The scene renderer (`site/src/stage/js/30-scene.js`): it loads and checks the scene, then sets one state class per part from the state.

The scripts run in Node on the DOM stand-in of `tests/stage_helpers.py` (skipped when Node is missing). The stand-in's `DOMParser` ignores
its input and returns a fixed scene with every part id, so the real file `site/src/stage/assets/scene.svg` is checked in two ways: the ids the
renderer requires are all in it, and its shelf and gates have the hooks (`stg-slot`, `stg-glyph`) the renderer looks for.
"""

from __future__ import annotations

import json
import re
from typing import Any

from stage_helpers import ROOT, load_sample, run_stage_js

SCENE_JS = ROOT / "site" / "src" / "stage" / "js" / "30-scene.js"
SCENE_SVG = ROOT / "site" / "src" / "stage" / "assets" / "scene.svg"

PRELUDE = r"""
const scene = ToolForgeStage.scene;
const GATES = ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'];
const FIRST = ['is-idle', 'is-active', 'is-working', 'is-passed', 'is-failed', 'is-skipped', 'is-pending'];
const PART_NAMES = ['user', 'agent', 'wire', 'server', 'shelf', 'room', 'operator', 'ledger'];
const OK = (text) => () => Promise.resolve({ ok: true, text: () => Promise.resolve(text || '<svg/>') });
const SHAPES = { passed: 'M-12 1 l8 8 l16 -18', failed: 'M-10 -10 l20 20 M10 -10 l-20 20', skipped: 'M-12 -8 l9 8 l-9 8 M2 -8 l9 8 l-9 8' };

function gates(over) {
  const out = {};
  for (const id of GATES) out[id] = { state: 'pending', duration_ms: null, progress: 0, text: null, note: null };
  for (const [id, value] of Object.entries(over || {})) Object.assign(out[id], value);
  return out;
}
function state(over, parts) {
  const base = {};
  for (const name of PART_NAMES) base[name] = 'idle';
  return Object.assign({
    parts: Object.assign(base, parts || {}),
    gates: gates(),
    room: { open: false, network: 'none', decoys: 3, decoy_reads: 0, reads_shown: 0, audited: false, destroyed: false },
    shelf: [],
  }, over || {});
}
function fresh(address) {
  const container = document.createElement('div');
  document.body.appendChild(container);
  return { container, ctx: { config: { scene: address === undefined ? 'stage/scene.svg' : address }, sceneSvg: null } };
}
// The stand-in scene has no glyph groups and no shelf places, as the real one has: add them to the parsed scene, before it is imported.
const Real = DOMParser;
function furnish(doc) {
  const root = doc.documentElement;
  const make = (tag, cls) => { const node = doc.createElementNS(root.namespaceURI, tag); node.classList.add(cls); return node; };
  for (const id of GATES) root.querySelector('#stg-gate-' + id).appendChild(make('g', 'stg-glyph'));
  const shelf = root.querySelector('#stg-shelf');
  for (let n = 0; n < 3; n += 1) { const slot = make('rect', 'stg-outline'); slot.classList.add('stg-slot'); shelf.appendChild(slot); }
}
async function mounted() {
  globalThis.fetch = OK();
  globalThis.DOMParser = class { parseFromString(t, m) { const doc = new Real().parseFromString(t, m); furnish(doc); return doc; } };
  const made = fresh();
  const handle = scene.mount(made.container, made.ctx);
  await handle.ready;
  const at = (id) => made.ctx.sceneSvg.querySelector('#' + id);
  return Object.assign(made, { handle, at, classes: (id) => at(id).className.split(' ').filter(Boolean) });
}
"""


def run(script: str) -> Any:
    return run_stage_js(["30-scene.js"], PRELUDE + script)


# --- Loading --------------------------------------------------------------------------------------------------------------------


def test_mount_parses_the_scene_and_sets_sceneSvg() -> None:
    result = run(
        r"""
        const urls = [];
        globalThis.fetch = (url) => { urls.push(url); return OK()(); };
        const { container, ctx } = fresh();
        const handle = scene.mount(container, ctx);
        const before = ctx.sceneSvg;
        const root = await handle.ready;
        return {
          urls, before, same: root === ctx.sceneSvg, tag: ctx.sceneSvg.tagName, inside: container.contains(ctx.sceneSvg),
          ns: ctx.sceneSvg.namespaceURI, api: [typeof handle.render, typeof handle.destroy, typeof scene.el],
          parts: ctx.sceneSvg.querySelector('#stg-gate-G3') !== null, copied: ctx.sceneSvg.ownerDocument === document,
        };
        """
    )
    assert result["urls"] == ["stage/scene.svg"]
    assert result["before"] is None, "sceneSvg is set only when the scene is in the page"
    assert result["same"] and result["inside"] and result["parts"] and result["copied"]
    assert result["tag"] == "svg"
    assert result["ns"] == "urn:stage-test:svg"
    assert result["api"] == ["function", "function", "function"]


def test_a_parser_error_or_a_missing_id_fails() -> None:
    result = run(
        r"""
        const using = (change) => { globalThis.DOMParser = class { parseFromString(t, m) { const doc = new Real().parseFromString(t, m); change(doc); return doc; } }; };
        async function failure(setup, address, fetcher) {
          globalThis.fetch = fetcher || OK();
          globalThis.svgStub = undefined;
          globalThis.DOMParser = Real;
          setup();
          const { container, ctx } = fresh(address);
          const handle = scene.mount(container, ctx);
          try { await handle.ready; return { failed: false }; }
          catch (error) { return { failed: true, message: error.message, empty: container.childNodes.length === 0, svg: ctx.sceneSvg }; }
        }
        const ns = 'urn:stage-test:svg';
        return {
          parse: await failure(() => { globalThis.svgStub = { error: true }; }),
          shelf: await failure(() => { globalThis.svgStub = { omit: ['stg-shelf'] }; }),
          wire: await failure(() => { globalThis.svgStub = { omit: ['stg-wire'] }; }),
          script: await failure(() => using((doc) => doc.documentElement.appendChild(doc.createElementNS(ns, 'script')))),
          handler: await failure(() => using((doc) => { doc.documentElement.querySelector('#stg-user').attributes = [{ name: 'onclick' }]; })),
          root: await failure(() => using((doc) => { doc.documentElement = doc.createElementNS(ns, 'html'); })),
          status: await failure(() => {}, 'stage/scene.svg', () => Promise.resolve({ ok: false })),
          network: await failure(() => {}, 'stage/scene.svg', () => Promise.reject(new Error('offline'))),
          address: await failure(() => {}, ''),
          good: await failure(() => {}),
        };
        """
    )
    assert result["good"] == {"failed": False}
    expected = {
        "parse": "not valid SVG",
        "shelf": "stg-shelf",
        "wire": "stg-wire",
        "script": "a script",
        "handler": "an event handler",
        "root": "does not start with svg",
        "status": "did not load",
        "network": "offline",
        "address": "no address",
    }
    for name, fragment in expected.items():
        assert result[name]["failed"], name
        assert fragment in result[name]["message"], (name, result[name]["message"])
        assert result[name]["empty"] and result[name]["svg"] is None, (
            f"{name}: nothing may be left in the page"
        )


def test_every_id_the_renderer_requires_is_in_the_real_scene_file() -> None:
    text = SCENE_SVG.read_text(encoding="utf-8")
    ids = sorted(set(re.findall(r'\bid="(stg-[^"]+)"', text)))
    assert len(re.findall(r'class="stg-glyph"', text)) == 7
    assert len(re.findall(r'class="[^"]*\bstg-slot\b', text)) == 3
    result = run(
        r"""
        const ids = __IDS__;
        globalThis.DOMParser = class {
          parseFromString() {
            const doc = new Real().parseFromString('', '');
            const root = doc.createElementNS('urn:stage-test:svg', 'svg');
            for (const id of ids) { const node = doc.createElementNS('urn:stage-test:svg', 'g'); node.setAttribute('id', id); root.appendChild(node); }
            doc.documentElement = root;
            return doc;
          }
        };
        globalThis.fetch = OK();
        const { container, ctx } = fresh();
        const handle = scene.mount(container, ctx);
        try { await handle.ready; return { ok: true }; } catch (error) { return { ok: false, message: error.message }; }
        """.replace("__IDS__", json.dumps(ids))
    )
    assert result == {"ok": True}, result


# --- Drawing --------------------------------------------------------------------------------------------------------------------


def test_each_part_has_exactly_one_state_class() -> None:
    result = run(
        r"""
        const m = await mounted();
        const sequence = [
          state(),
          state({}, { agent: 'active', wire: 'active' }),
          state({ gates: gates({ G1: { state: 'working', progress: 0.4 } }) }, { agent: 'done', wire: 'done', server: 'active' }),
          state({ gates: gates({ G1: { state: 'passed' }, G2: { state: 'failed' }, G3: { state: 'skipped' } }), room: { open: true, reads_shown: 1 } }, { room: 'active', server: 'done' }),
          state({ gates: gates({ G1: { state: 'bogus' } }) }, { user: 'nonsense' }),
          state(),
        ];
        const ids = [...PART_NAMES.map((n) => 'stg-' + n), ...GATES.map((g) => 'stg-gate-' + g)];
        const bad = [];
        sequence.forEach((s, step) => {
          m.handle.render(s, null);
          for (const id of ids) {
            const names = m.classes(id);
            const first = names.filter((c) => FIRST.includes(c));
            if (first.length !== 1 || names.includes('is-done')) bad.push([step, id, names]);
          }
        });
        return { bad, agent: m.classes('stg-agent'), user: m.classes('stg-user'), g1: m.classes('stg-gate-G1') };
        """
    )
    assert result["bad"] == []
    assert result["agent"] == ["is-idle"] and result["user"] == ["is-idle"]
    assert result["g1"] == ["is-pending"], "a state the scene does not know is pending"


def test_a_part_that_is_done_looks_like_one_that_is_idle_and_active_is_marked() -> None:
    result = run(
        r"""
        const m = await mounted();
        m.handle.render(state({}, { agent: 'active', server: 'done' }), null);
        return { agent: m.classes('stg-agent'), server: m.classes('stg-server'), user: m.classes('stg-user') };
        """
    )
    assert result == {"agent": ["is-active"], "server": ["is-idle"], "user": ["is-idle"]}


def test_gate_classes_follow_the_state() -> None:
    result = run(
        r"""
        const m = await mounted();
        const names = ['pending', 'working', 'passed', 'failed', 'skipped'];
        const seen = {};
        for (const [i, word] of names.entries()) {
          const over = {};
          GATES.slice(0, 5).forEach((g, k) => { over[g] = { state: names[(i + k) % 5], progress: 0.5 }; });
          m.handle.render(state({ gates: gates(over) }), null);
          seen[word] = GATES.slice(0, 5).map((g) => ({
            cls: m.classes('stg-gate-' + g).filter((c) => FIRST.includes(c)),
            progress: m.at('stg-gate-' + g).style.getPropertyValue('--stg-progress'),
            title: m.at('stg-gate-' + g).querySelector('title').textContent,
          }));
        }
        return seen;
        """
    )
    words = ["pending", "working", "passed", "failed", "skipped"]
    for step, word in enumerate(words):
        for k, entry in enumerate(result[word]):
            expected = words[(step + k) % 5]
            assert entry["cls"] == [f"is-{expected}"]
            assert entry["progress"] == ("0.500" if expected == "working" else ""), (
                "only a working gate has a progress"
            )
            assert entry["title"] == f"G{k + 1}: {expected}"


def test_the_room_opens_and_the_shelf_fills_its_places() -> None:
    result = run(
        r"""
        const m = await mounted();
        const slots = () => m.at('stg-shelf').querySelectorAll('.stg-slot').map((s) => s.classList.contains('is-active'));
        const out = {};
        m.handle.render(state({ room: { open: true, reads_shown: 0 }, shelf: [{ tool: null, status: 'empty' }] }, { room: 'active' }), null);
        out.open = m.classes('stg-room'); out.empty = slots();
        m.handle.render(state({ shelf: [{ tool: null, status: 'found' }] }), null);
        out.closed = m.classes('stg-room'); out.found = slots();
        m.handle.render(state({ shelf: [{ tool: null, status: 'empty' }, { tool: 'a@1.0.0', status: 'promoted' }, { tool: 'b@1.0.0', status: 'promoted' }] }), null);
        out.two = slots();
        m.handle.render(state({ shelf: [1, 2, 3, 4, 5].map((n) => ({ tool: null, status: 'promoted' })) }), null);
        out.many = slots();
        return out;
        """
    )
    assert result["open"] == ["is-active", "is-open"] and result["closed"] == ["is-idle"]
    assert result["empty"] == [False, False, False]
    assert result["found"] == [True, False, False]
    assert result["two"] == [True, True, False]
    assert result["many"] == [True, True, True]


def test_decoys_light_up_as_reads_are_shown() -> None:
    result = run(
        r"""
        const m = await mounted();
        const out = [];
        for (const shown of [0, 1, 2, 3, 1, 0]) {
          m.handle.render(state({ room: { open: true, reads_shown: shown } }), null);
          out.push([1, 2, 3].map((n) => m.at('stg-decoy-' + n).classList.contains('is-alarm')));
        }
        return out;
        """
    )
    assert result == [
        [False, False, False],
        [True, False, False],
        [True, True, False],
        [True, True, True],
        [True, False, False],
        [False, False, False],
    ]


def test_glyphs_are_made_with_the_scene_namespace() -> None:
    result = run(
        r"""
        const m = await mounted();
        m.handle.render(state({ gates: gates({ G1: { state: 'passed' }, G2: { state: 'failed' }, G3: { state: 'skipped' }, G4: { state: 'working', progress: 0.2 } }) }), null);
        const glyph = (g) => m.at('stg-gate-' + g).querySelector('.stg-glyph');
        const paths = (g) => glyph(g).children.map((p) => ({ tag: p.tagName, ns: p.namespaceURI, d: p.getAttribute('d') }));
        const out = { g1: paths('G1'), g2: paths('G2'), g3: paths('G3'), g4: paths('G4'), g5: paths('G5') };
        out.title = m.at('stg-gate-G1').querySelector('title').namespaceURI;
        out.titleFirst = m.at('stg-gate-G1').children[0].tagName;
        m.handle.render(state(), null);
        out.cleared = GATES.map((g) => glyph(g).childNodes.length);
        const made = scene.el(m.ctx, 'circle', { r: 4, cx: null });
        out.el = { ns: made.namespaceURI, r: made.getAttribute('r'), cx: made.hasAttribute('cx') };
        out.ns = m.ctx.sceneSvg.namespaceURI;
        return out;
        """
    )
    ns = result["ns"]
    for gate, kind in (("g1", "passed"), ("g2", "failed"), ("g3", "skipped")):
        shape = {
            "passed": "M-12 1 l8 8 l16 -18",
            "failed": "M-10 -10 l20 20 M10 -10 l-20 20",
            "skipped": "M-12 -8 l9 8 l-9 8 M2 -8 l9 8 l-9 8",
        }
        assert result[gate] == [{"tag": "path", "ns": ns, "d": shape[kind]}]
    assert result["g4"] == [] and result["g5"] == [], "a working or pending gate has no glyph"
    assert result["title"] == ns and result["titleFirst"] == "title"
    assert result["cleared"] == [0] * 7
    assert result["el"] == {"ns": ns, "r": "4", "cx": False}


def test_el_refuses_a_style_attribute_an_event_handler_and_an_unloaded_scene() -> None:
    result = run(
        r"""
        const m = await mounted();
        const tries = {};
        for (const attrs of [{ style: 'x' }, { onclick: 'x' }, { onLoad: 'x' }]) {
          try { scene.el(m.ctx, 'g', attrs); tries[Object.keys(attrs)[0]] = 'made'; } catch (error) { tries[Object.keys(attrs)[0]] = error.message; }
        }
        try { scene.el({ sceneSvg: null }, 'g'); tries.none = 'made'; } catch (error) { tries.none = error.message; }
        return tries;
        """
    )
    assert "R2" in result["style"] and "R2" in result["onclick"] and "R2" in result["onLoad"]
    assert "not loaded" in result["none"]


def test_unchanged_values_do_not_touch_the_dom() -> None:
    result = run(
        r"""
        const m = await mounted();
        const busy = state({
          gates: gates({ G1: { state: 'passed' }, G2: { state: 'failed' }, G3: { state: 'skipped' }, G4: { state: 'working', progress: 0.37 } }),
          room: { open: true, reads_shown: 2 },
          shelf: [{ tool: 'a@1.0.0', status: 'promoted' }],
        }, { agent: 'active', server: 'done', room: 'active' });
        m.handle.render(busy, null);
        const count = () => JSON.stringify(document.stats);
        const first = count();
        m.handle.render(busy, busy);
        m.handle.render(JSON.parse(JSON.stringify(busy)), busy);
        return { same: count() === first, first, after: count(), attributes: document.stats.attributes };
        """
    )
    assert result["same"], (result["first"], result["after"])
    assert result["attributes"] > 0


def test_a_changed_progress_changes_only_the_progress() -> None:
    result = run(
        r"""
        const m = await mounted();
        const work = (p) => state({ gates: gates({ G3: { state: 'working', progress: p } }) });
        m.handle.render(work(0.2), null);
        const before = document.stats.attributes;
        m.handle.render(work(0.6), null);
        return { delta: document.stats.attributes - before, value: m.at('stg-gate-G3').style.getPropertyValue('--stg-progress'), clamped: (m.handle.render(work(7), null), m.at('stg-gate-G3').style.getPropertyValue('--stg-progress')) };
        """
    )
    assert result == {"delta": 1, "value": "0.600", "clamped": "1.000"}


def test_destroy_removes_the_scene_and_a_late_scene_is_not_added() -> None:
    result = run(
        r"""
        const m = await mounted();
        m.handle.destroy();
        const after = { inside: m.container.childNodes.length, sceneSvg: m.ctx.sceneSvg };
        m.handle.render(state(), null); // nothing to draw on, and no error
        const late = fresh();
        let release;
        globalThis.fetch = () => new Promise((resolve) => { release = () => resolve({ ok: true, text: () => Promise.resolve('<svg/>') }); });
        const handle = scene.mount(late.container, late.ctx);
        handle.destroy();
        release();
        const value = await handle.ready;
        return { after, late: { value, inside: late.container.childNodes.length, sceneSvg: late.ctx.sceneSvg } };
        """
    )
    assert result["after"] == {"inside": 0, "sceneSvg": None}
    assert result["late"] == {"value": None, "inside": 0, "sceneSvg": None}


def test_mount_without_a_container_or_context_rejects() -> None:
    result = run(
        r"""
        const out = [];
        for (const args of [[null, {}], [document.createElement('div'), null]]) {
          const handle = scene.mount(...args);
          try { await handle.ready; out.push('resolved'); } catch (error) { out.push(error.message); }
          handle.destroy();
        }
        return out;
        """
    )
    assert all("needs a container and a context" in message for message in result)


def test_every_state_of_the_sample_draws_one_class_per_part() -> None:
    script = (
        r"""
        const stage = __STAGE__;
        const model = ToolForgeStage.model;
        const bad = [];
        let drawn = 0;
        const seen = new Set();
        for (const act of stage.acts) {
          const m = await mounted();
          const timeline = model.build(stage, act.id);
          const decided = timeline.holds.map((h) => h.beat_id);
          const ids = [...PART_NAMES.map((n) => 'stg-' + n), ...GATES.map((g) => 'stg-gate-' + g)];
          let previous = null;
          for (let t = 0; t <= timeline.duration_ms + 300; t += 150) {
            const s = model.stateAt(timeline, t, decided);
            m.handle.render(s, previous);
            previous = s;
            drawn += 1;
            for (const id of ids) {
              const names = m.classes(id);
              names.forEach((c) => seen.add(c));
              if (names.filter((c) => FIRST.includes(c)).length !== 1) bad.push([act.id, t, id, names]);
            }
            for (const g of GATES) {
              const word = s.gates[g].state;
              if (!m.classes('stg-gate-' + g).includes('is-' + word)) bad.push([act.id, t, g, word]);
            }
          }
        }
        return { bad: bad.slice(0, 5), drawn, seen: [...seen].sort() };
        """
    ).replace("__STAGE__", json.dumps(load_sample()))
    result = run_stage_js(["10-model.js", "30-scene.js"], PRELUDE + script)
    assert result["bad"] == []
    assert result["drawn"] > 100
    assert "is-done" not in result["seen"]
    assert {
        "is-passed",
        "is-failed",
        "is-skipped",
        "is-working",
        "is-pending",
        "is-active",
        "is-open",
    } <= set(result["seen"])


# --- The source -----------------------------------------------------------------------------------------------------------------


def test_the_source_has_no_namespace_address_and_no_innerhtml() -> None:
    text = SCENE_JS.read_text(encoding="utf-8")
    for banned in (
        "http://",
        "https://",
        "www.w3.org",
        "innerHTML",
        "outerHTML",
        "insertAdjacentHTML",
        "setAttribute('style'",
        'setAttribute("style"',
    ):
        assert banned not in text, banned
    assert "namespaceURI" in text and "createElementNS" in text
    assert re.search(r"\bfetch\s*\(\s*address\s*\)", text), "the address of the scene is held in a variable"
    assert "\r" not in text
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", text), "no colour is written in a script"
