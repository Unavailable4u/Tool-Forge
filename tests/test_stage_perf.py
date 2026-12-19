"""The Stage on a phone and what it costs (S83): the mobile stylesheet, the caps of the panes, and bounds on how much work the whole stage
does for one tick, one frame and one boot.

The Node tests mount the whole stage (every part, the committed `site/data/stage.json`, the real script and glossary) on the DOM stand-in
of `tests/stage_helpers.py`; they are skipped without Node. The stand-in counts its own work (nodes made and removed, attributes and text
written), not a real browser's layout or paint cost, so these tests catch a part that rewrites everything on every tick; real timing and
real scrolling on a phone are S84's browser check and the owner's manual check.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

import pytest
from site_helpers import SITE
from stage_helpers import STAGE_JS_DIR, run_stage_js

CSS_DIR = SITE / "src" / "stage" / "css"
MOBILE = CSS_DIR / "96-mobile.css"
DATA = SITE / "data" / "stage.json"
SCRIPT = SITE / "src" / "stage_script.json"
GLOSSARY = SITE / "src" / "glossary.json"
FILES = sorted(path.name for path in STAGE_JS_DIR.glob("*.js"))
ACTS = ["forge", "reuse", "attack", "software"]

# The most nodes the frame may hold at the end of any act, on the stand-in. Measured on 2026-12-19 (see done/S83.md): forge 809, reuse 492,
# attack 976, software 968. The cap is the largest of the four times 1.3, rounded up: ceil(976 * 1.3) = 1269.
FRAME_CAP = 1269
LARGEST_MEASURED = 976
# The most nodes made or removed and attributes or text written by the whole stage for one tick that stays inside a beat and brings no
# new event. A part that is over this on its own gets a named entry in OVER_BUDGET (its measured value); none is.
TICK_BUDGET = 40
OVER_BUDGET: dict[str, int] = {}

PRELUDE = r"""
const DATA = { stage: JSON.parse(__STAGE__), script: JSON.parse(__SCRIPT__), glossary: JSON.parse(__GLOSSARY__) };
const CONFIG = { stage: 'data/stage.json', script: 'data/stage_script.json', scene: 'stage/scene.svg', glossary: 'data/glossary.json' };
const API = window.ToolForgeStage;
const ACTS = __ACTS__;
const PARTS = ['scene', 'packets', 'attack', 'gates', 'chat', 'code', 'ledger', 'tamper', 'operator', 'blast', 'session', 'reuse', 'controls', 'narration'];
const INSIDE = [['stg-status', 'p'], ['stg-pane-chat'], ['stg-scene'], ['stg-gates'], ['stg-pane-notes'], ['stg-pane-ledger'], ['stg-pane-blast'],
  ['stg-pane-code'], ['stg-pane-operator'], ['stg-pane-tamper'], ['stg-pane-session'], ['stg-pane-reuse'], ['stg-controls'], ['stg-live']];

// The page as `partials/stage.html` ships it, with the address attributes the loader reads.
function page() {
  document.body.replaceChildren();
  const root = document.createElement('section');
  root.setAttribute('id', 'stage');
  for (const [name, value] of Object.entries({ 'data-stage': CONFIG.stage, 'data-script': CONFIG.script, 'data-scene': CONFIG.scene, 'data-glossary': CONFIG.glossary })) {
    root.setAttribute(name, value);
  }
  document.body.appendChild(root);
  const add = (id, parent, tag = 'div') => { const el = document.createElement(tag); el.setAttribute('id', id); parent.appendChild(el); return el; };
  add('stg-label', root, 'p'); add('stg-badge', root, 'p'); add('stg-start', root, 'button').textContent = 'Watch the replay';
  add('stg-fallback', root).hidden = true;
  const frame = add('stg-frame', root); frame.hidden = true;
  for (const [id, tag] of INSIDE) add(id, frame, tag);
  return root;
}

// The network, as the stand-in cannot reach one: the three data files as JSON and the scene as text. Every address is recorded.
function serve() {
  const calls = [];
  const bodies = { [CONFIG.stage]: DATA.stage, [CONFIG.script]: DATA.script, [CONFIG.glossary]: DATA.glossary };
  window.fetch = (address) => {
    calls.push(address);
    const body = bodies[address];
    return Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(body), text: () => Promise.resolve('<svg/>') });
  };
  return calls;
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 30));
const count = (el) => el.children.reduce((n, child) => n + 1 + count(child), 0);
async function started() {
  const calls = serve();
  const root = page();
  const handle = await API.boot.start(root);
  await settle();
  return { root, handle, calls, frame: root.querySelector('#stg-frame') };
}
// Take every operator hold and go to the end of the act. The part under test is drawn by the boot's own tick.
async function endOf(s, act) {
  await s.handle.context().setAct(act);
  await settle();
  const ctx = s.handle.context();
  ctx.timeline.holds.forEach((hold) => ctx.decide(hold.beat_id));
  ctx.clock.pause();
  ctx.clock.seek(ctx.timeline.duration_ms);
  return ctx;
}
"""

MEASURE = r"""
const out = { acts: {} };
const cost = {};
let measuring = false;
for (const name of PARTS) {
  const real = API[name].mount;
  API[name].mount = (container, ctx) => {
    const handle = real(container, ctx);
    if (handle && typeof handle.render === 'function') {
      const render = handle.render;
      handle.render = (...args) => {
        const before = { ...document.stats };
        const result = render.apply(handle, args);
        if (measuring) {
          const spent = ['created', 'removed', 'attributes', 'text'].reduce((n, k) => n + document.stats[k] - before[k], 0);
          cost[name] = (cost[name] || 0) + spent;
        }
        return result;
      };
    }
    return handle;
  };
}
const s = await started();
const spend = (stats, before) => ['created', 'removed', 'attributes', 'text'].reduce((n, k) => n + stats[k] - before[k], 0);
for (const act of ACTS) {
  const ctx = await endOf(s, act);
  const frame = s.frame;
  const state = API.model.stateAt(ctx.timeline, ctx.timeline.duration_ms, [...ctx.decided]);
  const entry = {
    elements: count(frame),
    chat_entries: frame.querySelectorAll('#stg-pane-chat li').length,
    chat_state: state.chat.length,
    events: state.ledger.count,
    ledger_rows: frame.querySelectorAll('.stg-ledger-row').length,
    tamper_blocks: frame.querySelectorAll('.stg-tamper-block').length,
    session_frames: frame.querySelectorAll('.stg-sess-frame').length,
    ticks: [],
  };
  // One tick inside a beat: the window must not change the beat or bring a new event, so only the steady cost is measured.
  const beats = ctx.timeline.beats;
  const key = (t) => { const st = API.model.stateAt(ctx.timeline, t, [...ctx.decided]); return JSON.stringify([st.beat_index, st.ledger.count]); };
  for (let i = 0; i < beats.length; i++) {
    const b = beats[i];
    const mid = b.start_ms + Math.floor((b.end_ms - b.start_ms) / 2);
    if (b.end_ms - mid < 400 || key(mid) !== key(mid + 160)) continue;
    ctx.clock.seek(mid);
    for (const k of Object.keys(cost)) delete cost[k];
    let total = 0, worst = 0;
    measuring = true;
    for (let n = 0; n < 10; n++) {
      const before = { ...document.stats };
      ctx.clock.step(16);
      const spent = spend(document.stats, before);
      total += spent; worst = Math.max(worst, spent);
    }
    measuring = false;
    entry.ticks.push({ kind: b.kind, beat: b.id, per_tick_worst: worst, per_tick_mean: total / 10, parts: { ...cost } });
  }
  out.acts[act] = entry;
}
return out;
"""


def _run(script: str) -> Any:
    prelude = (
        PRELUDE.replace("__STAGE__", json.dumps(DATA.read_text(encoding="utf-8")))
        .replace("__SCRIPT__", json.dumps(SCRIPT.read_text(encoding="utf-8")))
        .replace("__GLOSSARY__", json.dumps(GLOSSARY.read_text(encoding="utf-8")))
        .replace("__ACTS__", json.dumps(ACTS))
    )
    return run_stage_js(FILES, prelude + script)


@pytest.fixture(scope="module")
def measured() -> dict[str, Any]:
    return _run(MEASURE)


# --- The mobile stylesheet --------------------------------------------------------------------------------------------------------


def _top_level(css: str) -> list[tuple[str, str]]:
    """The top-level blocks of a stylesheet as (header, body), comments removed."""
    text = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    blocks: list[tuple[str, str]] = []
    depth = 0
    start = 0
    header = ""
    for at, char in enumerate(text):
        if char == "{":
            if depth == 0:
                header = text[start:at].strip()
                start = at + 1
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                blocks.append((header, text[start:at]))
                start = at + 1
    assert depth == 0 and not text[start:].strip(), "unbalanced braces or text outside a block"
    return blocks


def _rules(body: str) -> list[tuple[str, str]]:
    return [(selector.strip(), block) for selector, block in re.findall(r"([^{}]+)\{([^{}]*)\}", body)]


def _stage_css() -> str:
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted(CSS_DIR.glob("*.css")))


def test_every_rule_in_the_mobile_file_is_inside_a_phone_or_touch_query() -> None:
    blocks = _top_level(MOBILE.read_text(encoding="utf-8"))
    assert [header for header, _ in blocks] == ["@media (max-width: 759px)", "@media (hover: none)"]
    for header, body in blocks:
        assert _rules(body), header


def test_the_mobile_file_has_no_url_only_tokens_and_selectors_inside_the_stage() -> None:
    text = MOBILE.read_text(encoding="utf-8")
    body = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    assert "url(" not in body and "@import" not in body
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b(?![\w-])", re.sub(r"#stg-[\w-]+|#stage\b", "", body)), (
        "a hex colour"
    )
    assert not re.search(r"\b(?:rgb|rgba|hsl|hsla)\(", body), "a colour function"
    for _header, block in _top_level(text):
        for selector, declarations in _rules(block):
            for one in selector.split(","):
                assert one.strip().startswith(("#stage", "#stg-", ".stg-")), (
                    f"{one.strip()} can reach outside the stage"
                )
            for value in re.findall(
                r"(?:color|background(?:-color)?|border(?:-[a-z]+)*)\s*:\s*([^;]+);", declarations
            ):
                assert (
                    "var(--stg-" in value
                    or value.strip() in {"transparent", "none"}
                    or re.match(r"^\d", value.strip())
                    or "solid" in value
                ), value
    assert "position: fixed" not in body


def test_the_scene_is_sticky_at_42svh_with_a_vh_fallback_and_the_transport_is_docked_not_fixed() -> None:
    layout = (CSS_DIR / "10-layout.css").read_text(encoding="utf-8")
    phone = next(body for header, body in _top_level(layout) if header == "@media (max-width: 759px)")
    scene = next(block for selector, block in _rules(phone) if selector == "#stg-scene")
    controls = next(block for selector, block in _rules(phone) if selector == "#stg-controls")
    assert "position: sticky" in scene and "position: sticky" in controls, (
        "S22 makes both sticky; this patch finishes them"
    )

    mobile = {header: body for header, body in _top_level(MOBILE.read_text(encoding="utf-8"))}[
        "@media (max-width: 759px)"
    ]
    mine = next(block for selector, block in _rules(mobile) if selector == "#stg-scene")
    assert mine.index("height: 42vh;") < mine.index("height: 42svh;"), (
        "vh first, svh after it, so a browser without svh keeps vh"
    )
    assert "top: var(--stg-header-h)" in mine
    assert re.search(r"--stg-header-h:\s*[\d.]+rem;", mobile)
    docked = next(block for selector, block in _rules(mobile) if selector == "#stg-controls")
    assert "inset-block-end: 0;" in docked and "padding-block-end: env(safe-area-inset-bottom);" in docked
    assert "position: fixed" not in _stage_css(), "a fixed transport would float over every other section"
    site = re.sub(r"/\*.*?\*/", "", (SITE / "src" / "styles.css").read_text(encoding="utf-8"), flags=re.S)
    header_rule = next(block for selector, block in _rules(site) if selector == ".site-header")
    assert "position: sticky" in header_rule and "top: 0" in header_rule, (
        "the scene offset assumes a sticky site header"
    )


def test_long_content_scrolls_inside_its_own_box() -> None:
    mobile = {header: body for header, body in _top_level(MOBILE.read_text(encoding="utf-8"))}[
        "@media (max-width: 759px)"
    ]
    rules = dict(_rules(mobile))
    for selector in ("#stg-pane-session .stg-sess-scroll", "#stg-pane-code .stg-code-body"):
        assert "overflow-x: auto;" in rules[selector] and "max-width: 100%;" in rules[selector], selector
    assert not re.search(r"overflow(?:-x)?:\s*hidden", rules["#stg-frame"]), (
        "hiding a sideways overflow does not fix it"
    )
    assert "min-width: 0;" in rules["#stg-frame > *"] and "overflow-wrap: anywhere;" in rules["#stg-frame"]
    assert (
        "overflow-wrap: anywhere;"
        in rules[next(s for s in rules if s.startswith("#stg-pane-chat .stg-chat-tool"))]
    )
    touch = {header: body for header, body in _top_level(MOBILE.read_text(encoding="utf-8"))}[
        "@media (hover: none)"
    ]
    sizes = [int(n) for n in re.findall(r"min-(?:block|inline)-size:\s*(\d+)px", touch)]
    assert sizes and min(sizes) >= 48, "the touch targets are never lowered below S82's 44 px"
    assert not re.search(r":hover", MOBILE.read_text(encoding="utf-8")), "nothing waits for a hover"


# --- The caps, on the real data ---------------------------------------------------------------------------------------------------


def test_the_ledger_shows_at_most_60_rows_and_the_attack_act_ends_at_60(measured: dict[str, Any]) -> None:
    assert measured["acts"]["attack"]["events"] == 65 or measured["acts"]["attack"]["events"] > 60
    assert measured["acts"]["attack"]["ledger_rows"] == 60
    assert all(act["ledger_rows"] <= 60 for act in measured["acts"].values())
    note = _run(
        r"""
        const s = await started();
        const ctx = await endOf(s, 'attack');
        const more = s.frame.querySelector('.stg-ledger-more');
        return { text: more ? more.textContent : null, hidden: more ? more.hidden : null };
        """
    )
    assert note["text"] and note["hidden"] is False, "a cap that engages says there is more"


def test_the_code_viewer_shows_120_lines_then_all_on_request() -> None:
    got = _run(
        r"""
        const s = await started();
        const ctx = await endOf(s, 'forge');
        ctx.showCode('sqlite_query@1.0.0');
        const lines = () => s.frame.querySelectorAll('#stg-pane-code .line').length;
        const more = s.frame.querySelector('#stg-pane-code .stg-code-more');
        const out = { collapsed: lines(), hidden: more.hidden, label: more.textContent };
        more.click();
        out.open = lines();
        return out;
        """
    )
    total = len(
        json.loads(DATA.read_text(encoding="utf-8"))["code"]["sqlite_query@1.0.0"]["files"][0]["text"]
        .rstrip("\n")
        .split("\n")
    )
    assert total > 120
    assert (
        got["collapsed"] == 120
        and got["hidden"] is False
        and str(total) in got["label"]
        and got["open"] == total
    )


def test_the_tamper_lab_has_at_most_8_blocks_and_the_session_strip_at_most_12_frames(
    measured: dict[str, Any],
) -> None:
    assert all(act["tamper_blocks"] <= 8 for act in measured["acts"].values())
    assert measured["acts"]["attack"]["tamper_blocks"] == 8, (
        "the cap is what stops a longer ledger, so it engages here"
    )
    assert measured["acts"]["software"]["session_frames"] == 6
    assert all(act["session_frames"] <= 12 for act in measured["acts"].values())
    runaway = _run(
        r"""
        const container = document.createElement('div');
        document.body.appendChild(container);
        const beats = [{ index: 0, id: 's0', kind: 'session', phase: 'opened' }];
        for (let i = 1; i <= 40; i++) beats.push({ index: i, id: 's' + i, kind: 'session', phase: 'step', step: i, facts: {} });
        const part = API.session.mount(container, { timeline: { beats }, stage: { events: [] }, script: { ui: {}, keys: {} }, mode: 'simple' });
        part.render({ beat_index: 40 });
        return container.querySelectorAll('.stg-sess-frame').length;
        """
    )
    assert runaway == 12, "40 steps are drawn as the last 12"


def test_chat_stays_under_40_entries_in_every_act(measured: dict[str, Any]) -> None:
    for act, figures in measured["acts"].items():
        assert figures["chat_entries"] < 40, act


# --- The whole frame and one tick ---------------------------------------------------------------------------------------------------


def test_the_largest_end_state_is_under_the_frame_cap(measured: dict[str, Any]) -> None:
    counts = {act: figures["elements"] for act, figures in measured["acts"].items()}
    assert sorted(counts) == sorted(ACTS)
    largest = max(counts.values())
    assert largest <= FRAME_CAP, counts
    assert FRAME_CAP == math.ceil(LARGEST_MEASURED * 1.3)
    assert largest <= LARGEST_MEASURED * 1.05, (
        f"the stage grew past what the cap was measured on: {counts}; measure again and move the cap"
    )


def test_one_tick_inside_a_beat_changes_at_most_forty_nodes_or_attributes(measured: dict[str, Any]) -> None:
    ticks = [tick for figures in measured["acts"].values() for tick in figures["ticks"]]
    assert len(ticks) >= 20, "the sample must reach every kind of beat"
    assert {t["kind"] for t in ticks} >= {"say", "call", "gate"}
    for tick in ticks:
        parts = tick["parts"]
        excused = sum(min(parts.get(name, 0), 0) for name in OVER_BUDGET)
        assert tick["per_tick_worst"] - excused <= TICK_BUDGET, tick
        for name, spent in parts.items():
            if name not in OVER_BUDGET:
                assert spent / 10 <= TICK_BUDGET, (name, tick)
    for name, value in OVER_BUDGET.items():
        assert value > TICK_BUDGET, f"{name} is no longer over budget: remove its exception"


def test_no_frame_is_requested_while_paused_suspended_or_ended() -> None:
    got = _run(
        r"""
        const pending = new Map();
        let requested = 0, next = 0;
        window.requestAnimationFrame = (fn) => { requested += 1; pending.set(++next, fn); return next; };
        window.cancelAnimationFrame = (id) => { pending.delete(id); };
        let now = 0;
        const flush = (times = 5) => { for (let i = 0; i < times; i++) { const run = [...pending]; pending.clear(); now += 16; run.forEach(([, fn]) => fn(now)); } };
        const s = await started();
        const ctx = await endOf(s, 'reuse');
        const out = {};
        ctx.clock.seek(2000);

        let before = requested;
        flush(); out.pausedRequests = requested - before; out.pausedPending = pending.size;

        ctx.clock.play(); flush(3);
        out.playingRequests = requested - before; out.moved = ctx.clock.now() > 2000;

        before = requested;
        ctx.clock.suspend('offscreen'); flush(); out.suspendedRequests = requested - before; out.suspendedPending = pending.size;
        ctx.clock.resume('offscreen'); flush(2);

        ctx.clock.seek(ctx.timeline.duration_ms - 150);
        flush(20);
        out.ended = ctx.clock.now() >= ctx.timeline.duration_ms; out.playing = ctx.clock.isPlaying();
        before = requested;
        flush(20); out.endedRequests = requested - before; out.endedPending = pending.size;
        return out;
        """
    )
    assert got["pausedRequests"] == 0 and got["pausedPending"] == 0
    assert got["playingRequests"] > 0 and got["moved"] is True, "the check can see a running loop"
    assert got["suspendedRequests"] == 0 and got["suspendedPending"] == 0
    assert got["ended"] is True and got["playing"] is False
    assert got["endedRequests"] == 0 and got["endedPending"] == 0


def test_boot_fetches_exactly_four_files_and_creates_the_clock_with_watch() -> None:
    got = _run(
        r"""
        const made = [];
        const create = API.clock.create;
        API.clock.create = (options) => { made.push({ watch: options.watch ? options.watch.getAttribute('id') : null, manual: !!options.manual }); return create(options); };
        const s = await started();
        return { calls: s.calls, made, mounted: !!s.handle.context() };
        """
    )
    assert got["mounted"]
    assert sorted(got["calls"]) == sorted(
        ["data/stage.json", "data/stage_script.json", "data/glossary.json", "stage/scene.svg"]
    )
    assert len(got["calls"]) == 4 and len(set(got["calls"])) == 4
    assert got["made"] == [{"watch": "stage", "manual": False}], "the stage pauses itself off screen"
