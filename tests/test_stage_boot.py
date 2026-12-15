"""The stage boot (`site/src/stage/js/90-boot.js`): loading, mounting, the clock wiring, the `ctx` functions and the fallback.

The scripts run in Node (skipped without it) on the DOM stand-in of `tests/stage_helpers.py`, with stub parts, the illustrative
sample, and the real script and glossary files. The contract is `stage-guide/01-CONTRACTS.md` sections 4b and 6.
"""

from __future__ import annotations

import json
import re
from typing import Any

from stage_helpers import ROOT, STAGE_JS_DIR, load_sample, run_stage_js

FILES = ["10-model.js", "20-clock.js", "90-boot.js"]
BOOT = STAGE_JS_DIR / "90-boot.js"
SCRIPT = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))
GLOSSARY = json.loads((ROOT / "site" / "src" / "glossary.json").read_text(encoding="utf-8"))
NAMES = [
    "scene",
    "packets",
    "attack",
    "gates",
    "chat",
    "code",
    "ledger",
    "tamper",
    "operator",
    "blast",
    "session",
    "reuse",
    "controls",
    "narration",
]
# The mount order of contracts 4b, as `module>container`.
MOUNT_ORDER = [
    "scene>stg-scene",
    "packets>stg-scene",
    "attack>stg-scene",
    "gates>stg-gates",
    "chat>stg-pane-chat",
    "code>stg-pane-code",
    "ledger>stg-pane-ledger",
    "tamper>stg-pane-tamper",
    "operator>stg-pane-operator",
    "blast>stg-pane-blast",
    "session>stg-pane-session",
    "reuse>stg-pane-reuse",
    "controls>stg-controls",
    "narration>stg-pane-notes",
]
ADDRESSES = ["data/glossary.json", "data/stage.json", "data/stage_script.json"]

PRELUDE = """
const DATA = __DATA__;
const boot = window.ToolForgeStage.boot;
const NAMES = __NAMES__;
const CONFIG = { stage: 'data/stage.json', script: 'data/stage_script.json', scene: 'stage/scene.svg', glossary: 'data/glossary.json' };
const INSIDE = ['stg-status', 'stg-pane-chat', 'stg-scene', 'stg-gates', 'stg-pane-notes', 'stg-pane-ledger', 'stg-pane-blast',
  'stg-pane-code', 'stg-pane-operator', 'stg-pane-tamper', 'stg-pane-session', 'stg-pane-reuse', 'stg-controls', 'stg-live'];
const clone = () => JSON.parse(JSON.stringify(DATA));

// The page as the shell ships it: the frame and the fallback hidden, every container once. `omit` leaves containers out.
function page(omit = [], withFrame = true) {
  document.body.replaceChildren();
  const root = document.createElement('section');
  root.setAttribute('id', 'stage');
  root.setAttribute('data-stage', CONFIG.stage);
  root.setAttribute('data-script', CONFIG.script);
  root.setAttribute('data-scene', CONFIG.scene);
  root.setAttribute('data-glossary', CONFIG.glossary);
  document.body.appendChild(root);
  const made = {};
  const make = (id, parent, tag = 'div') => {
    const el = document.createElement(tag);
    el.setAttribute('id', id);
    parent.appendChild(el);
    made[id] = el;
    return el;
  };
  make('stg-label', root, 'p');
  make('stg-badge', root, 'p');
  make('stg-start', root, 'button');
  make('stg-fallback', root).hidden = true;
  if (withFrame) {
    const frame = make('stg-frame', root);
    frame.hidden = true;
    for (const id of INSIDE) if (!omit.includes(id)) make(id, frame);
  }
  return { root, made };
}

// `files` maps an address to a body; an Error rejects, `undefined` is a 404, 'bad-json' is a body that is not JSON.
function serve(files = {}) {
  const calls = [];
  const table = { 'data/stage.json': DATA.stage, 'data/stage_script.json': DATA.script, 'data/glossary.json': DATA.glossary, ...files };
  window.fetch = (address, options) => {
    calls.push([address, options]);
    const body = table[address];
    if (body instanceof Error) return Promise.reject(body);
    if (body === undefined) return Promise.resolve({ ok: false, status: 404, json: () => Promise.reject(new Error('not found')) });
    if (body === 'bad-json') return Promise.resolve({ ok: true, status: 200, json: () => Promise.reject(new SyntaxError('bad json')) });
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body) });
  };
  return calls;
}

// Stub parts. `over[name]` may set `render` (called first, may throw), `mountThrows` and `rejects` (the scene's `ready`).
function stubs(names = NAMES, over = {}) {
  for (const name of NAMES) delete window.ToolForgeStage[name];
  const log = { mounts: [], renders: [], destroys: [], calls: {} };
  for (const name of names) {
    const o = over[name] || {};
    window.ToolForgeStage[name] = {
      mount(container, ctx) {
        if (o.mountThrows) throw new Error('mount failed');
        log.mounts.push({ name, id: container.id, ctx, svg: ctx.sceneSvg });
        const handle = {
          render(state, prev) {
            log.calls[name] = (log.calls[name] || 0) + 1;
            if (o.render) o.render(state, prev, ctx);
            log.renders.push({ name, t: state.t_ms, beat: state.beat_index, waiting: state.operator.waiting, prev: prev ? prev.t_ms : null });
          },
          destroy() { log.destroys.push(name); },
        };
        if (name === 'scene') {
          handle.ready = o.rejects
            ? Promise.reject(new Error('the scene did not load'))
            : new Promise((resolve) => setTimeout(() => { ctx.sceneSvg = { stub: true }; resolve(); }, 5));
          handle.ready.catch(() => {});
        }
        return handle;
      },
    };
  }
  return log;
}

const lastRender = (log, name) => [...log.renders].reverse().find((r) => r.name === name);
"""


def run(body: str) -> Any:
    data = json.dumps({"stage": load_sample(), "script": SCRIPT, "glossary": GLOSSARY})
    prelude = PRELUDE.replace("__DATA__", data).replace("__NAMES__", json.dumps(NAMES))
    return run_stage_js(FILES, prelude + body)


def test_boot_mounts_every_part_whose_container_and_module_exist() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const log = stubs();
      const handle = await boot.start(root);
      const ctx = handle.context();
      return {
        order: log.mounts.map((m) => m.name + '>' + m.id),
        svgAtMount: Object.fromEntries(log.mounts.map((m) => [m.name, m.svg !== null])),
        sameCtx: log.mounts.every((m) => m.ctx === ctx),
        firstRenders: log.renders.map((r) => [r.name, r.t, r.prev]),
        config: ctx.config,
        actId: ctx.actId,
        mode: ctx.mode,
        decided: [ctx.decided instanceof Set, ctx.decided.size],
        reducedMotion: ctx.reducedMotion,
        codeTool: ctx.codeTool,
        sceneSvg: ctx.sceneSvg,
        label: made['stg-label'].textContent,
        badge: made['stg-badge'].textContent,
        fallbackHidden: made['stg-fallback'].hidden,
        speed: ctx.clock.getSpeed(),
        duration: [ctx.timeline.duration_ms, ctx.clock.now()],
      };
    """)
    assert got["order"] == MOUNT_ORDER
    assert got["svgAtMount"]["scene"] is False
    assert got["svgAtMount"]["packets"] is True and got["svgAtMount"]["attack"] is True, (
        "the scene is awaited first"
    )
    assert got["sameCtx"] is True
    assert got["firstRenders"] == [[name, 0, None] for name in NAMES]
    assert got["config"] == {
        "stage": "data/stage.json",
        "script": "data/stage_script.json",
        "scene": "stage/scene.svg",
        "glossary": "data/glossary.json",
    }
    assert got["actId"] == "forge"
    assert got["mode"] == "simple"
    assert got["decided"] == [True, 0]
    assert got["reducedMotion"] is False and got["codeTool"] is None
    assert got["sceneSvg"] == {"stub": True}
    assert got["label"] == SCRIPT["ui"]["replay_label"]
    assert got["badge"] == load_sample()["badge"]
    assert got["fallbackHidden"] is True
    assert got["speed"] == 1
    assert got["duration"][0] > 0 and got["duration"][1] == 0


def test_a_missing_container_or_module_is_skipped_not_an_error() -> None:
    got = run("""
      const { root, made } = page(['stg-pane-ledger']);
      serve();
      const log = stubs(NAMES.filter((n) => n !== 'tamper'), { gates: { mountThrows: true } });
      window.ToolForgeStage.reuse = {};
      window.ToolForgeStage.session = { mount: 'not a function' };
      window.ToolForgeStage.narration = { mount() { return null; } };
      const handle = await boot.start(root);
      return {
        booted: handle !== null,
        mounted: log.mounts.map((m) => m.name),
        fallbackHidden: made['stg-fallback'].hidden,
        frameHidden: made['stg-frame'].hidden,
      };
    """)
    skipped = {"ledger", "tamper", "gates", "reuse", "session", "narration"}
    assert got["booted"] is True
    assert got["mounted"] == [n for n in NAMES if n not in skipped]
    assert got["fallbackHidden"] is True and got["frameHidden"] is False


def test_a_part_that_throws_in_render_is_disabled_and_the_rest_keep_rendering() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const log = stubs(NAMES, { chat: { render() { throw new Error('boom'); } } });
      const handle = await boot.start(root);
      const ctx = handle.context();
      ctx.clock.seek(3000);
      ctx.clock.seek(6000);
      ctx.clock.play();
      ctx.clock.step(100);
      return { chat: log.calls.chat, ledger: log.calls.ledger, scene: log.calls.scene, fallbackHidden: made['stg-fallback'].hidden,
               frameHidden: made['stg-frame'].hidden };
    """)
    assert got["chat"] == 1, "disabled after the first throw"
    assert got["ledger"] == got["scene"] == 4, "the first draw, two seeks and one step"
    assert got["fallbackHidden"] is True and got["frameHidden"] is False


def test_bad_data_shows_the_fallback() -> None:
    got = run("""
      const cases = {
        'no acts': (d) => { delete d.stage.acts; },
        'empty acts': (d) => { d.stage.acts = []; },
        'wrong schema': (d) => { d.stage.schema = 2; },
        'empty beats': (d) => { d.stage.acts[0].beats = []; },
        'beats not a list': (d) => { d.stage.acts[1].beats = {}; },
        'act without id': (d) => { delete d.stage.acts[0].id; },
        'stage is a list': (d) => { d.stage = []; },
        'no script': (d) => { d.script = null; },
        'script without ui': (d) => { delete d.script.ui; },
        'script without keys': (d) => { delete d.script.keys; },
        'no replay label': (d) => { delete d.script.ui.replay_label; },
        'no glossary': (d) => { d.glossary = null; },
      };
      const out = {};
      for (const [name, mutate] of Object.entries(cases)) {
        const { root, made } = page();
        const log = stubs();
        const data = clone();
        mutate(data);
        const result = await boot.build(CONFIG, data, root);
        const fallback = made['stg-fallback'];
        out[name] = {
          result,
          fallbackHidden: fallback.hidden,
          frameHidden: made['stg-frame'].hidden,
          startHidden: made['stg-start'].hidden,
          mounts: log.mounts.length,
          link: fallback.querySelector('a[href="#tour"]') !== null,
          text: fallback.textContent,
          label: made['stg-label'].textContent,
        };
      }
      const { root: bare, made: bareMade } = page([], false);
      stubs();
      out['no frame'] = { result: await boot.build(CONFIG, clone(), bare), fallbackHidden: bareMade['stg-fallback'].hidden,
                          link: bareMade['stg-fallback'].querySelector('a[href="#tour"]') !== null };
      return out;
    """)
    own = SCRIPT["ui"]["fallback"]
    for name, case in got.items():
        assert case["result"] is None, name
        assert case["fallbackHidden"] is False, name
        assert case["link"] is True, name
        if name == "no frame":
            continue
        assert case["frameHidden"] is True and case["startHidden"] is True, name
        assert case["mounts"] == 0, name
        assert case["label"] == "", f"{name}: the replay label is written only for a stage that is shown"
        if name in {"no script", "script without ui", "script without keys", "no replay label"}:
            expected_own = name in {"script without keys", "no replay label"}
            assert case["text"].startswith(own) is expected_own, name
            assert case["text"].strip() != "" and "tour" in case["text"].lower(), name
        else:
            assert case["text"].startswith(own), (
                f"{name}: the script's own sentence is used when the script loaded"
            )


def test_a_failed_fetch_shows_the_fallback() -> None:
    got = run("""
      const cases = {
        'stage offline': { 'data/stage.json': new Error('offline') },
        'stage 404': { 'data/stage.json': undefined },
        'stage not json': { 'data/stage.json': 'bad-json' },
        'script 404': { 'data/stage_script.json': undefined },
        'glossary 404': { 'data/glossary.json': undefined },
        'everything offline': { 'data/stage.json': new Error('x'), 'data/stage_script.json': new Error('x'), 'data/glossary.json': new Error('x') },
      };
      const out = {};
      for (const [name, files] of Object.entries(cases)) {
        const { root, made } = page();
        const calls = serve(files);
        const log = stubs();
        const result = await boot.start(root);
        out[name] = { result, fallbackHidden: made['stg-fallback'].hidden, frameHidden: made['stg-frame'].hidden,
                      startHidden: made['stg-start'].hidden, mounts: log.mounts.length, text: made['stg-fallback'].textContent,
                      addresses: calls.map((c) => c[0]).sort(), options: calls.map((c) => JSON.stringify(c[1])) };
      }
      const { root } = page();
      root.removeAttribute('data-stage');
      const calls = serve();
      stubs();
      out['no address'] = { result: await boot.start(root), addresses: calls.map((c) => c[0]).sort() };
      return out;
    """)
    for name, case in got.items():
        assert case["result"] is None, name
    for name, case in got.items():
        if name == "no address":
            assert case["addresses"] == ["data/glossary.json", "data/stage_script.json"]
            continue
        assert (
            case["fallbackHidden"] is False and case["frameHidden"] is True and case["startHidden"] is True
        ), name
        assert case["mounts"] == 0, name
        assert case["addresses"] == ADDRESSES, f"{name}: only the three files named by the page are requested"
        assert set(case["options"]) == {'{"credentials":"omit"}'}, name
    assert got["stage 404"]["text"].startswith(SCRIPT["ui"]["fallback"])
    assert not got["script 404"]["text"].startswith(SCRIPT["ui"]["fallback"])


def test_a_scene_that_fails_to_load_gives_up_without_leaving_a_half_built_stage() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const log = stubs(NAMES, { scene: { rejects: true } });
      const result = await boot.start(root);
      const ctx = log.mounts[0].ctx;
      ctx.clock.seek(100);
      return { result, mounted: log.mounts.map((m) => m.name), destroyed: log.destroys, clockStopped: ctx.clock.now() === 0,
               fallbackHidden: made['stg-fallback'].hidden, frameHidden: made['stg-frame'].hidden, label: made['stg-label'].textContent };
    """)
    assert got["result"] is None
    assert got["mounted"] == ["scene"] and got["destroyed"] == ["scene"]
    assert got["clockStopped"] is True, "the clock is destroyed"
    assert got["fallbackHidden"] is False and got["frameHidden"] is True and got["label"] == ""


def test_set_act_destroys_and_remounts_all_parts_with_a_new_context() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const log = stubs();
      const handle = await boot.start(root);
      const first = handle.context();
      first.showCode('sqlite_query@1.0.0');
      first.clock.setSpeed(2);
      first.decided.add('left-over');
      const oldClock = first.clock;
      const rendersBefore = log.renders.length;
      const mountsBefore = log.mounts.length;
      const result = await first.setAct('reuse');
      const second = handle.context();
      const out = {
        returned: result === handle,
        distinct: second !== first && second.clock !== oldClock && second.timeline !== first.timeline && second.decided !== first.decided,
        act: [first.actId, second.actId, second.timeline.act_id],
        remounted: log.mounts.slice(mountsBefore).map((m) => m.name),
        remountedWithNew: log.mounts.slice(mountsBefore).every((m) => m.ctx === second),
        destroyed: log.destroys.slice(),
        decided: second.decided.size,
        codeTool: second.codeTool,
        speed: second.clock.getSpeed(),
        pane: made['stg-frame'].getAttribute('data-pane'),
        frameHidden: made['stg-frame'].hidden,
        firstRenderAfter: log.renders.slice(rendersBefore).map((r) => [r.name, r.t, r.prev]).slice(0, 2),
      };
      // The old context and its clock do nothing any more.
      const before = log.renders.length;
      oldClock.seek(100);
      first.showPane('blast');
      first.setMode('technical');
      first.decide('x');
      out.stale = { renders: log.renders.length - before, pane: made['stg-frame'].getAttribute('data-pane'), mode: second.mode,
                    again: await first.setAct('attack') };
      // An unknown act, or a non-string, changes nothing.
      const mounts = log.mounts.length;
      await second.setAct('no-such-act');
      await second.setAct(2);
      out.unknownMounts = log.mounts.length - mounts;
      return out;
    """)
    assert got["returned"] is True and got["distinct"] is True
    assert got["act"] == ["forge", "reuse", "reuse"]
    assert got["remounted"] == NAMES
    assert got["remountedWithNew"] is True
    assert got["destroyed"] == list(reversed(NAMES)), (
        "every part is destroyed once, in the reverse order of mounting"
    )
    assert got["decided"] == 0 and got["codeTool"] is None
    assert got["speed"] == 2, "the visitor's speed survives the change of act"
    assert got["pane"] == "code", "a pane the visitor picked stays picked"
    assert got["frameHidden"] is False
    assert got["firstRenderAfter"] == [["scene", 0, None], ["packets", 0, None]]
    assert got["stale"] == {"renders": 0, "pane": "code", "mode": "simple", "again": None}
    assert got["unknownMounts"] == 0


def test_decide_releases_the_hold_and_rerenders() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const log = stubs();
      const handle = await boot.start(root);
      const ctx = handle.context();
      const hold = ctx.timeline.holds[0];
      ctx.clock.seek(hold.at_ms);
      ctx.clock.play();
      const status = () => made['stg-status'].textContent;
      const waiting = { render: lastRender(log, 'operator').waiting, status: status(), playing: ctx.clock.isPlaying(), t: ctx.clock.now() };
      const before = log.renders.length;
      ctx.decide('no-such-beat');
      ctx.decide(ctx.timeline.beats[0].id);
      ctx.decide(7);
      const ignored = { renders: log.renders.length - before, decided: ctx.decided.size };
      ctx.decide(hold.beat_id);
      const after = { render: lastRender(log, 'operator').waiting, status: status(), playing: ctx.clock.isPlaying(),
                      decided: ctx.decided.has(hold.beat_id), renders: log.renders.length - before };
      ctx.clock.step(50);
      const moved = ctx.clock.now() - hold.at_ms;
      // Going back makes the operator wait again; a seek forwards does not.
      ctx.clock.seek(hold.at_ms + 500);
      const forwards = ctx.decided.has(hold.beat_id);
      ctx.clock.seek(hold.at_ms - 1000);
      const backwards = ctx.decided.size;
      ctx.clock.seek(hold.at_ms);
      const again = { render: lastRender(log, 'operator').waiting, status: status() };
      return { hold, waiting, ignored, after, moved, forwards, backwards, again };
    """)
    assert got["waiting"]["render"] is True and got["waiting"]["status"] == "Waiting for the operator"
    assert got["waiting"]["playing"] is False and got["waiting"]["t"] == got["hold"]["at_ms"]
    assert got["ignored"] == {"renders": 0, "decided": 0}
    assert got["after"] == {
        "render": False,
        "status": "Playing",
        "playing": True,
        "decided": True,
        "renders": len(NAMES),
    }
    assert got["moved"] == 50
    assert got["forwards"] is True and got["backwards"] == 0
    assert got["again"] == {"render": True, "status": "Waiting for the operator"}


def test_show_pane_sets_data_pane_for_known_names_only_and_show_code_sets_the_tool() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const log = stubs();
      const handle = await boot.start(root);
      const ctx = handle.context();
      const frame = made['stg-frame'];
      const pane = () => frame.getAttribute('data-pane');
      const start = { pane: pane(), codeTool: ctx.codeTool };
      const seen = {};
      for (const name of ['ledger', 'blast', 'code', 'operator', 'tamper', 'session', 'reuse']) { ctx.showPane(name); seen[name] = pane(); }
      const rendersAfterKnown = log.renders.length;
      for (const bad of ['chat', 'nope', '', null, undefined, 7, {}, ['code'], 'Code', 'ledger ']) ctx.showPane(bad);
      const ignored = { pane: pane(), renders: log.renders.length - rendersAfterKnown };
      ctx.showPane('reuse');
      const same = log.renders.length - rendersAfterKnown;
      const before = log.renders.length;
      ctx.showCode('sqlite_query@1.0.0');
      const shown = { pane: pane(), tool: ctx.codeTool, renders: log.renders.length - before };
      ctx.showCode('csv_totals@1.0.0');
      const second = { pane: pane(), tool: ctx.codeTool };
      for (const bad of ['', null, 12, {}]) ctx.showCode(bad);
      const badTool = ctx.codeTool;
      ctx.restart();
      return { start, seen, ignored, same, shown, second, badTool, restarted: { tool: ctx.codeTool, t: ctx.clock.now() } };
    """)
    assert got["start"] == {"pane": None, "codeTool": None}
    assert got["seen"] == {
        n: n for n in ["ledger", "blast", "code", "operator", "tamper", "session", "reuse"]
    }
    assert got["ignored"] == {"pane": "reuse", "renders": 0}
    assert got["same"] == 0, "choosing the pane that is already shown changes nothing"
    assert got["shown"] == {"pane": "code", "tool": "sqlite_query@1.0.0", "renders": len(NAMES)}
    assert got["second"] == {"pane": "code", "tool": "csv_totals@1.0.0"}
    assert got["badTool"] == "csv_totals@1.0.0"
    assert got["restarted"] == {"tool": None, "t": 0}


def test_the_frame_is_unhidden_only_after_the_first_successful_render() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      const seen = [];
      stubs(NAMES, { chat: { render() { seen.push({ frameHidden: made['stg-frame'].hidden, startHidden: made['stg-start'].hidden,
                                                    label: made['stg-label'].textContent, badge: made['stg-badge'].textContent }); } } });
      const before = { frameHidden: made['stg-frame'].hidden, startHidden: made['stg-start'].hidden };
      const handle = await boot.start(root);
      return { before, seen, after: { frameHidden: made['stg-frame'].hidden, startHidden: made['stg-start'].hidden,
                                      label: made['stg-label'].textContent, badge: made['stg-badge'].textContent, booted: handle !== null } };
    """)
    assert got["before"] == {"frameHidden": True, "startHidden": False}
    assert got["seen"][0] == {"frameHidden": True, "startHidden": False, "label": "", "badge": ""}
    assert got["after"]["frameHidden"] is False and got["after"]["startHidden"] is True
    assert got["after"]["label"] == SCRIPT["ui"]["replay_label"] and got["after"]["booted"] is True
    assert got["after"]["badge"] == load_sample()["badge"]


def test_blocked_storage_does_not_break_boot() -> None:
    got = run("""
      window.blockStorage = true;
      const { root } = page();
      serve();
      stubs();
      const handle = await boot.start(root);
      const ctx = handle.context();
      const out = { booted: handle !== null, start: ctx.mode };
      ctx.setMode('technical');
      out.set = ctx.mode;
      ctx.setMode('loud');
      out.bad = ctx.mode;
      await ctx.setAct('reuse');
      out.kept = handle.context().mode;
      window.blockStorage = false;
      localStorage.setItem('toolforge-tour-mode', 'technical');
      const next = page();
      stubs();
      const again = await boot.start(next.root);
      out.read = again.context().mode;
      again.context().setMode('simple');
      out.saved = localStorage.getItem('toolforge-tour-mode');
      return out;
    """)
    assert got == {
        "booted": True,
        "start": "simple",
        "set": "technical",
        "bad": "technical",
        "kept": "technical",
        "read": "technical",
        "saved": "simple",
    }


def test_the_act_can_be_named_in_the_hash_and_nothing_else_is_taken_from_it() -> None:
    got = run("""
      const out = {};
      for (const hash of ['#stage-1', '#stage-2', '#stage-3', '#stage-4', '#stage-0', '#stage-5', '#stage-12', '#stage-3x', '#stage-3<b>',
                          '#tour', '#stage', 'stage-3', '', '#STAGE-3']) {
        window.location = { hash };
        const { root } = page();
        serve();
        stubs();
        const handle = await boot.start(root);
        out[hash] = handle.context().actId;
      }
      window.location = { get hash() { throw new Error('no location'); } };
      const { root } = page();
      stubs();
      out['throws'] = (await boot.start(root)).context().actId;
      return out;
    """)
    first = "forge"
    assert got == {
        "#stage-1": "forge",
        "#stage-2": "reuse",
        "#stage-3": "attack",
        "#stage-4": "software",
        "#stage-0": first,
        "#stage-5": first,
        "#stage-12": first,
        "#stage-3x": first,
        "#stage-3<b>": first,
        "#tour": first,
        "#stage": first,
        "stage-3": first,
        "": first,
        "#STAGE-3": first,
        "throws": first,
    }


def test_the_status_line_follows_the_clock() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      stubs();
      const handle = await boot.start(root);
      const ctx = handle.context();
      const c = ctx.clock;
      const status = () => made['stg-status'].textContent;
      const out = [['start', status()]];
      c.play(); out.push(['play', status()]);
      c.pause(); out.push(['pause', status()]);
      c.play(); c.step(100); out.push(['step', status()]);
      document.hidden = true; document.dispatchEvent(new Event('visibilitychange')); out.push(['hidden', status()]);
      document.hidden = false; document.dispatchEvent(new Event('visibilitychange')); out.push(['visible', status()]);
      const watcher = IntersectionObserver.all[0];
      watcher.trigger(false); out.push(['offscreen', status()]);
      watcher.trigger(true); out.push(['onscreen', status()]);
      c.suspend('scrub'); out.push(['scrub', status()]);
      c.resume('scrub'); out.push(['scrubbed', status()]);
      c.seek(ctx.timeline.duration_ms); out.push(['end', status()]);
      c.seek(0); out.push(['restart', status()]);
      return out;
    """)
    assert got == [
        ["start", "Paused"],
        ["play", "Playing"],
        ["pause", "Paused"],
        ["step", "Playing"],
        ["hidden", "Paused (tab hidden)"],
        ["visible", "Playing"],
        ["offscreen", "Paused (scrolled out of view)"],
        ["onscreen", "Playing"],
        ["scrub", "Paused"],
        ["scrubbed", "Playing"],
        ["end", "Ended"],
        ["restart", "Playing"],
    ]


def test_reduced_motion_reaches_the_clock_and_nothing_autoplays() -> None:
    got = run("""
      window.media = { '(prefers-reduced-motion: reduce)': true };
      const { root, made } = page();
      serve();
      stubs();
      const handle = await boot.start(root);
      const ctx = handle.context();
      ctx.clock.play();
      const out = { reduced: ctx.reducedMotion, playing: ctx.clock.isPlaying(), status: made['stg-status'].textContent };
      ctx.clock.step(500);
      out.stepped = ctx.clock.now();
      return out;
    """)
    assert got == {"reduced": True, "playing": False, "status": "Paused", "stepped": 500}


def test_speak_writes_the_live_region_with_text_only() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      stubs();
      const ctx = (await boot.start(root)).context();
      const live = made['stg-live'];
      ctx.speak('The gate passed.');
      const said = live.textContent;
      const nodes = live.childNodes.map((n) => n.constructor.name);
      ctx.speak(42);
      return { said, nodes, cleared: live.textContent };
    """)
    assert got == {"said": "The gate passed.", "nodes": ["Text_"], "cleared": ""}


def test_a_part_that_asks_for_a_redraw_while_rendering_cannot_loop_forever() -> None:
    got = run("""
      const { root, made } = page();
      serve();
      let toggles = 0;
      const log = stubs(NAMES, {
        operator: { render(state, prev, ctx) { if (state.operator.waiting) ctx.showPane('operator'); } },
        chat: { render(state, prev, ctx) { if (state.t_ms > 0) { toggles += 1; ctx.setMode(toggles % 2 ? 'technical' : 'simple'); } } },
      });
      const handle = await boot.start(root);
      const ctx = handle.context();
      const hold = ctx.timeline.holds[0];
      const start = log.calls.scene;
      ctx.clock.seek(hold.at_ms);
      const pane = made['stg-frame'].getAttribute('data-pane');
      const calls = log.calls.scene - start;
      ctx.clock.seek(hold.at_ms + 1);
      return { pane, calls, afterToggle: log.calls.scene - start };
    """)
    assert got["pane"] == "operator", "a pane asked for during a render is shown"
    assert 1 < got["calls"] <= 4, (
        "one more pass at most for each request, never a nested one and never without end"
    )
    assert got["afterToggle"] <= 8


# --- Rules on the source -----------------------------------------------------------------------------------------------


def test_every_fetch_address_comes_from_the_config_object() -> None:
    text = BOOT.read_text(encoding="utf-8")
    calls = list(re.finditer(r"\bfetch\s*\(\s*(\S?)", text))
    assert calls, "boot is the file that loads the data"
    for call in calls:
        assert call[1] not in {"", '"', "'", "`"}, "the first argument of a fetch call must be a variable"
        assert re.match(r"[A-Za-z_]", call[1])
    assert not re.search(r"""["'`][^"'`\n]*\.(?:json|svg)["'`]""", text), (
        "no data address is written in the file"
    )
    assert "data-stage" in text and "data-script" in text and "data-scene" in text and "data-glossary" in text


def test_text_is_only_set_with_textcontent() -> None:
    text = BOOT.read_text(encoding="utf-8")
    for pattern in (
        r"innerHTML",
        r"outerHTML",
        r"insertAdjacentHTML",
        r"document\.write",
        r"\beval\s*\(",
        r"\bnew\s+Function\b",
        r"""setAttribute\(\s*["']style["']""",
        r"\.style\b",
    ):
        assert not re.search(pattern, text), pattern
    assert "textContent" in text
    assert not re.search(r"https?://", text)
