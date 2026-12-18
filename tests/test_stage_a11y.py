"""The Stage's accessibility pass (S82): names and states, one polite live region, the scene as one described image, focus and reading order,
contrast of the stage tokens in every theme, forced colours, focus ring and target sizes, and the reduced-motion path in JavaScript.

The Node tests mount the whole stage (every part, the committed `site/data/stage.json`, the real script and glossary) on the DOM stand-in
of `tests/stage_helpers.py`; they are skipped without Node. The static tests read the stage's files. What they check is what is written
here and nothing more: no conformance level is claimed, and a screen-reader and keyboard pass in a real browser is S84's job and the
owner's manual check.
"""

from __future__ import annotations

import json
import re
from typing import Any

from site_helpers import SITE
from stage_helpers import STAGE_JS_DIR, run_stage_js
from test_site_html import _ratio, _themes

CSS_DIR = SITE / "src" / "stage" / "css"
DATA = SITE / "data" / "stage.json"
SCRIPT = SITE / "src" / "stage_script.json"
GLOSSARY = SITE / "src" / "glossary.json"
PARTIAL = SITE / "src" / "partials" / "stage.html"
FILES = sorted(path.name for path in STAGE_JS_DIR.glob("*.js"))
EDITED = ["30-scene.js", "31-gates.js", "60-operator.js", "70-controls.js", "71-narration.js", "90-boot.js"]

PRELUDE = r"""
const DATA = { stage: JSON.parse(__STAGE__), script: JSON.parse(__SCRIPT__), glossary: JSON.parse(__GLOSSARY__) };
const CONFIG = { stage: 'data/stage.json', script: 'data/stage_script.json', scene: 'stage/scene.svg', glossary: 'data/glossary.json' };
const API = window.ToolForgeStage;
// The page as `partials/stage.html` ships it, in the same order.
const INSIDE = [['stg-status', 'p'], ['stg-pane-chat'], ['stg-scene'], ['stg-gates'], ['stg-pane-notes'], ['stg-pane-ledger'], ['stg-pane-blast'],
  ['stg-pane-code'], ['stg-pane-operator'], ['stg-pane-tamper'], ['stg-pane-session'], ['stg-pane-reuse'], ['stg-controls'], ['stg-live']];

function page() {
  document.body.replaceChildren();
  const root = document.createElement('section');
  root.setAttribute('id', 'stage');
  document.body.appendChild(root);
  const add = (id, parent, tag = 'div') => { const el = document.createElement(tag); el.setAttribute('id', id); parent.appendChild(el); return el; };
  add('stg-label', root, 'p'); add('stg-badge', root, 'p'); add('stg-start', root, 'button').textContent = 'Watch the replay';
  const fallback = add('stg-fallback', root); fallback.setAttribute('role', 'status'); fallback.hidden = true;
  const frame = add('stg-frame', root); frame.hidden = true;
  for (const [id, tag] of INSIDE) add(id, frame, tag);
  frame.querySelector('#stg-live').setAttribute('aria-live', 'polite');
  return root;
}

// Everything written to the live region, in order. The stand-in's text setter is replaced on this one element.
function watch(root, id) {
  const el = root.querySelector('#' + id);
  const log = [];
  let value = '';
  Object.defineProperty(el, 'textContent', { get() { return value; }, set(v) { value = String(v); log.push(value); }, configurable: true });
  return log;
}

async function stage(options = {}) {
  window.media = options.reduced ? { '(prefers-reduced-motion: reduce)': true } : {};
  window.fetch = () => Promise.resolve({ ok: true, text: () => Promise.resolve('<svg/>') });
  const root = page();
  const live = watch(root, 'stg-live');
  const handle = await API.boot.build(CONFIG, DATA, root);
  await new Promise((resolve) => setTimeout(resolve, 20));
  return { root, handle, live, ctx: handle ? handle.context() : null, all: (sel) => root.querySelectorAll(sel), one: (sel) => root.querySelector(sel) };
}
const wait = () => new Promise((resolve) => setTimeout(resolve, 30));
// Hidden, or inside something hidden: out of the reading order and the tab order.
const unseen = (el, root) => { for (let n = el; n && n !== root; n = n.parentNode) if (n.hidden) return true; return false; };
const nameOf = (el) => (el.getAttribute('aria-label') || el.textContent || '').trim();
"""


def run(script: str) -> Any:
    prelude = (
        PRELUDE.replace("__STAGE__", json.dumps(DATA.read_text(encoding="utf-8")))
        .replace("__SCRIPT__", json.dumps(SCRIPT.read_text(encoding="utf-8")))
        .replace("__GLOSSARY__", json.dumps(GLOSSARY.read_text(encoding="utf-8")))
    )
    return run_stage_js(FILES, prelude + script)


# --- Names, states and the live region ------------------------------------------------------------------------------------------


def test_every_interactive_element_has_a_name_and_the_right_state_attribute() -> None:
    result = run(
        r"""
        const s = await stage();
        const found = new Set();
        for (const sel of ['button', 'input', 'a', '[role=tab]', '[tabindex]']) s.all(sel).forEach((el) => found.add(el));
        const rows = [...found].map((el) => ({
          tag: el.tagName.toLowerCase(), cls: el.className, role: el.getAttribute('role'), name: nameOf(el), type: el.getAttribute('type'),
          pressed: el.getAttribute('aria-pressed'), selected: el.getAttribute('aria-selected'), disabled: el.getAttribute('aria-disabled'),
          expanded: el.getAttribute('aria-expanded'), controls: el.getAttribute('aria-controls'), valuetext: el.getAttribute('aria-valuetext'),
          controlled: el.getAttribute('aria-controls') ? s.root.querySelector('#' + el.getAttribute('aria-controls')) !== null : null,
          tabindex: el.getAttribute('tabindex'), hidden: unseen(el, s.root),
        }));
        return { mounted: !!s.ctx, rows };
        """
    )
    assert result["mounted"]
    rows = [row for row in result["rows"] if not row["hidden"]]
    assert len(rows) >= 15, "the audit must reach the controls, the tabs and the panes"
    for row in rows:
        assert row["name"], f"an unnamed {row['tag']} .{row['cls']}"
        classes = row["cls"].split()
        if row["role"] == "tab":
            assert row["selected"] in ("true", "false"), f"tab {row['name']} has no aria-selected"
        if "stg-play" in classes:
            assert row["pressed"] in ("true", "false") and row["disabled"] in ("true", "false")
        if "stg-back" in classes or "stg-next" in classes:
            assert row["disabled"] in ("true", "false"), f"{row['name']} has no aria-disabled"
        if "stg-speed" in classes or "stg-notes-mode-btn" in classes:
            assert row["pressed"] in ("true", "false"), f"{row['name']} has no aria-pressed"
        if "stg-slider" in classes:
            assert row["valuetext"], "the scrubber has no aria-valuetext"
        if "stg-term" in classes:
            assert row["expanded"] in ("true", "false") and row["controls"] and row["controlled"]
    seen = {name for row in rows for name in row["cls"].split()}
    assert {"stg-play", "stg-back", "stg-next", "stg-restart", "stg-slider", "stg-notes-mode-btn"} <= seen


def test_there_is_one_polite_region_and_every_log_is_aria_live_off() -> None:
    result = run(
        r"""
        const s = await stage();
        const live = [];
        const walk = (el) => { for (const c of el.children) { if (c.getAttribute('aria-live') || ['status', 'alert', 'log'].includes(c.getAttribute('role'))) live.push(c); walk(c); } };
        walk(s.root);
        return live.map((el) => ({ id: el.id, cls: el.className, role: el.getAttribute('role'), live: el.getAttribute('aria-live'), hidden: unseen(el, s.root) }));
        """
    )
    polite = [r for r in result if r["live"] == "polite"]
    assert [r["id"] for r in polite] == ["stg-live"]
    logs = [r for r in result if r["role"] == "log"]
    assert len(logs) >= 2 and all(r["live"] == "off" for r in logs), logs
    assert not [r for r in result if r["role"] == "alert"], "nothing may be an alert"
    # Two `role=status` elements exist and both start hidden: the written fallback (H9) and the tamper lab's answer to the visitor's own click.
    statuses = [r for r in result if r["role"] == "status"]
    assert {r["id"] or r["cls"] for r in statuses} == {"stg-fallback", "stg-tamper-status"}
    assert all(r["hidden"] for r in statuses)
    partial = PARTIAL.read_text(encoding="utf-8")
    assert partial.count("aria-live=") == 1 and 'id="stg-live" aria-live="polite"' in partial
    assert len(re.findall(r'role="status"', partial)) == 1


def test_speak_ignores_repeats_and_the_policy_speaks_operator_act_and_end_but_never_a_ledger_row() -> None:
    result = run(
        r"""
        const s = await stage();
        const ctx = s.ctx;
        const ui = DATA.script.ui;
        const out = {};
        s.live.length = 0;
        ctx.speak('one'); ctx.speak('one'); ctx.speak('two'); ctx.speak('one');
        out.repeats = s.live.slice();

        // the operator wait, spoken once when it begins
        s.live.length = 0;
        const hold = ctx.timeline.holds[0];
        const beat = ctx.timeline.byId[hold.beat_id];
        ctx.clock.seek(beat.start_ms + 1);
        ctx.clock.seek(hold.at_ms + 5);
        ctx.clock.seek(hold.at_ms + 40);
        out.operator = { log: s.live.slice(), hint: ui.promote_hint, waiting: API.model.stateAt(ctx.timeline, ctx.clock.now(), []).operator.waiting };

        // an act change, then the end of that act
        s.live.length = 0;
        const tab = s.all('.stg-tab').filter((t) => t.getAttribute('data-id') === 'reuse')[0];
        tab.click();
        await wait();
        const next = s.handle.context();
        out.act = { log: s.live.slice(), want: ui.controls.act_n.replace('{n}', '2').replace('{title}', next.stage.acts.filter((a) => a.id === 'reuse')[0].title) };
        s.live.length = 0;
        next.clock.play();
        next.clock.step(next.timeline.duration_ms + 1000);
        out.end = s.live.slice();

        // what the log may never hold: a ledger row, a chat bubble or a time
        const labels = new Set(next.stage.events.map((e) => e.label));
        const texts = new Set();
        next.stage.acts.forEach((a) => a.beats.forEach((b) => { if (b.text) texts.add(b.text); }));
        const heard = [...out.operator.log, ...out.act.log, ...out.end];
        out.forbidden = heard.filter((t) => labels.has(t) || texts.has(t) || /^\d+:\d\d$/.test(t));
        out.heard = heard.length;
        return out;
        """
    )
    assert result["repeats"] == ["one", "two", "one"], (
        "a repeat of the last text is ignored; the newest text wins"
    )
    assert result["operator"]["waiting"] is True
    hint = result["operator"]["hint"]
    assert result["operator"]["log"].count(hint) == 1, "the operator wait is spoken once, when it begins"
    assert result["act"]["want"] in result["act"]["log"]
    assert result["end"][-1] == "Ended"
    assert result["forbidden"] == []
    assert result["heard"] > 3


# --- The picture ----------------------------------------------------------------------------------------------------------------


def test_the_scene_root_is_an_image_with_title_and_description_and_the_description_follows_the_beat() -> None:
    result = run(
        r"""
        const s = await stage();
        const ctx = s.ctx;
        const svg = ctx.sceneSvg;
        const count = { desc: 0, title: 0 };
        for (const key of ['desc', 'title']) {
          const el = svg.querySelector('#stg-' + key);
          let value = el.textContent;
          Object.defineProperty(el, 'textContent', { get() { return value; }, set(v) { value = String(v); count[key] += 1; }, configurable: true });
        }
        const at = (ms) => { ctx.clock.seek(ms); return { desc: svg.querySelector('#stg-desc').textContent, title: svg.querySelector('#stg-title').textContent }; };
        const beats = ctx.timeline.beats;
        const first = at(beats[2].start_ms + 50);
        const second = at(beats[6].start_ms + 50);
        const writes = { desc: count.desc, title: count.title };
        at(beats[6].start_ms + 50); // the same beat again: nothing changes, so nothing is written
        const unchanged = count.desc === writes.desc && count.title === writes.title;
        const expected = API.narration.textFor(ctx, API.model.stateAt(ctx.timeline, ctx.clock.now(), []), ctx.mode);
        API.narration = undefined; // without the narration module the description is simply left as it was
        const survived = (() => { try { at(beats[8].start_ms + 50); return true; } catch (error) { return false; } })();
        return {
          role: svg.getAttribute('role'), labelled: svg.getAttribute('aria-labelledby'), first, second, unchanged, expected, survived,
          n: beats.length, stillSecond: svg.querySelector('#stg-desc').textContent === second.desc,
        };
        """
    )
    assert result["role"] == "img" and result["labelled"] == "stg-title stg-desc"
    assert result["first"]["desc"] and result["first"]["desc"] != result["second"]["desc"]
    assert result["second"]["desc"] == result["expected"]
    assert result["first"]["title"].endswith("Beat 3 of " + str(result["n"]))
    assert result["second"]["title"].endswith("Beat 7 of " + str(result["n"]))
    assert result["unchanged"] and result["survived"] and result["stillSecond"]


def test_no_positive_tabindex_and_no_css_reordering_in_the_stage() -> None:
    result = run(
        r"""
        const s = await stage();
        const values = s.all('[tabindex]').map((el) => el.getAttribute('tabindex'));
        const inScene = s.ctx.sceneSvg.querySelectorAll('[tabindex]').length;
        return { values, inScene, tabLists: s.all('[role=tablist]').map((list) => list.querySelectorAll('[role=tab]').map((t) => t.getAttribute('tabindex'))) };
        """
    )
    assert result["inScene"] == 0
    assert set(result["values"]) <= {"0", "-1"}
    assert result["tabLists"], "the tab lists were not reached"
    for tabs in result["tabLists"]:
        assert tabs.count("0") == 1 and set(tabs) <= {"0", "-1"}, f"a tab list is not roving: {tabs}"
    for path in STAGE_JS_DIR.glob("*.js"):
        source = path.read_text(encoding="utf-8")
        for value in re.findall(r'["\']tabindex["\']\s*,\s*["\']?(-?\d+)', source, re.I):
            assert value in ("0", "-1"), f"{path.name}: tabindex {value}"
        for value in re.findall(r"\.tabIndex\s*=\s*(-?\d+)", source):
            assert value in ("0", "-1"), f"{path.name}: tabIndex {value}"
    # `10-layout.css` (S22) lifts the scene and the gates with `order` on a phone. These are the only reorderings left, and they are listed in
    # done/S82.md for S83; `95-a11y.css` puts the controls last. No other file may reorder, and nothing may use a `-reverse` direction.
    allowed = {"10-layout.css": {"order: 1;", "order: 2;", "order: 3;"}, "95-a11y.css": {"order: 4;"}}
    for path in CSS_DIR.glob("*.css"):
        text = path.read_text(encoding="utf-8")
        assert "-reverse" not in text, path.name
        found = {line.strip() for line in text.splitlines() if re.match(r"\s*order\s*:", line)}
        assert found <= allowed.get(path.name, set()), f"{path.name} reorders: {found}"
    partial = PARTIAL.read_text(encoding="utf-8")
    ids = re.findall(r'<(?:div|p) id="(stg-[a-z-]+)"', partial.split('<div id="stg-frame"', 1)[1])
    assert ids == [
        "stg-status",
        "stg-pane-chat",
        "stg-scene",
        "stg-gates",
        "stg-pane-notes",
        "stg-pane-ledger",
        "stg-pane-blast",
        "stg-pane-code",
        "stg-pane-operator",
        "stg-pane-tamper",
        "stg-pane-session",
        "stg-pane-reuse",
        "stg-controls",
        "stg-live",
    ]


# --- Contrast -------------------------------------------------------------------------------------------------------------------


def _block(css: str, selector: str) -> str:
    start = css.index(selector + " {")
    return css[css.index("{", start) + 1 : css.index("}", start)]


def _declared(block: str) -> dict[str, str]:
    return {name: value.strip() for name, value in re.findall(r"--([\w-]+):\s*([^;]+);", block)}


def _resolve(name: str, tables: list[dict[str, str]], depth: int = 0) -> str:
    for table in reversed(tables):
        if name in table:
            value = table[name]
            match = re.fullmatch(r"var\(--([\w-]+)\)", value)
            if match and depth < 8:
                return _resolve(match.group(1), tables, depth + 1)
            return value
    raise KeyError(name)


def _contexts() -> dict[str, dict[str, str]]:
    """Every stage token resolved to a hex value in four places: the light theme, the dark theme, and a `.room` band in each of them."""
    site = (SITE / "src" / "styles.css").read_text(encoding="utf-8")
    tokens = (CSS_DIR / "00-tokens.css").read_text(encoding="utf-8")
    stage = _declared(_block(tokens, "#stage"))
    room = _declared(site[site.index(".room,\n.site-footer {") :].split("}", 1)[0])
    themes = _themes()
    indigo = {"light": "#24307a", "dark": "#a3b0ff"}
    assert (
        stage["stg-indigo"] == indigo["light"]
        and _declared(_block(tokens, ':root[data-theme="dark"] #stage'))["stg-indigo"] == indigo["dark"]
    )
    assert _declared(_block(tokens, "#stage.room"))["stg-indigo"] == indigo["dark"]
    out: dict[str, dict[str, str]] = {}
    for theme in ("light", "dark"):
        base = dict(themes[theme])
        for place, extra in (("page", {}), ("room", room)):
            tables = [base, extra, {**stage, "stg-indigo": indigo["dark" if place == "room" else theme]}]
            names = {*base, *extra, *stage}
            out[f"{theme}/{place}"] = {
                n: _resolve(n, tables) for n in names if not _resolve(n, tables).startswith("var(")
            }
    return out


TEXT = ["stg-ink", "stg-dim", "stg-pass", "stg-fail", "stg-warn", "stg-indigo", "stg-accent"]
OUTLINE = ["stg-indigo", "stg-pass", "stg-fail", "stg-warn"]


def test_text_tokens_meet_4_5_to_1_and_outline_tokens_3_to_1_in_every_theme_and_in_room() -> None:
    for place, tokens in _contexts().items():
        surfaces = ["stg-surface", "band", "bg"] + (
            ["room", "room-2", "room-3"] if place.endswith("room") else []
        )
        for surface in surfaces:
            background = tokens[surface]
            for name in TEXT:
                ratio = _ratio(tokens[name], background)
                assert ratio >= 4.5, f"{place}: {name} on {surface} is {ratio:.2f}:1 (needs 4.5)"
            for name in OUTLINE:
                ratio = _ratio(tokens[name], background)
                assert ratio >= 3.0, f"{place}: outline {name} on {surface} is {ratio:.2f}:1 (needs 3)"
    tokens = (CSS_DIR / "00-tokens.css").read_text(encoding="utf-8")
    assert re.findall(r"#[0-9a-fA-F]{3,8}\b", tokens) == ["#24307a", "#a3b0ff", "#a3b0ff", "#a3b0ff"], (
        "only the indigo lines hold a hex value"
    )


# --- Forced colours, focus ring and targets -------------------------------------------------------------------------------------


def _media(css: str, query: str) -> str:
    start = css.index(query)
    depth, at = 0, css.index("{", start)
    for index in range(at, len(css)):
        depth += {"{": 1, "}": -1}.get(css[index], 0)
        if depth == 0:
            return css[at + 1 : index]
    raise AssertionError(query)


def _rules(block: str) -> list[tuple[str, dict[str, str]]]:
    return [
        (selector.strip(), {k.strip(): v.strip() for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+);", body)})
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", block)
    ]


SYSTEM = {"CanvasText", "Canvas", "Highlight", "ButtonText", "GrayText", "LinkText"}
SHAPE_WORDS = {"none", "solid", "dashed", "dotted", "double"}
COLOUR_PROPERTIES = {
    "color",
    "background",
    "background-color",
    "border",
    "border-color",
    "outline",
    "outline-color",
    "fill",
    "stroke",
}


def test_forced_colours_block_uses_system_colours_only_and_keeps_state_shapes() -> None:
    css = (CSS_DIR / "95-a11y.css").read_text(encoding="utf-8")
    block = _media(css, "@media (forced-colors: active)")
    assert "forced-color-adjust" not in css
    for pattern in (r"#[0-9a-fA-F]{3,8}\b", r"\brgba?\(", r"\bhsla?\(", r"var\(", r"url\("):
        assert not re.search(pattern, block), pattern
    rules = _rules(block)
    for selector, declarations in rules:
        for prop, value in declarations.items():
            if prop in COLOUR_PROPERTIES:
                words = [w for w in re.split(r"\s+", value) if re.fullmatch(r"[A-Za-z]+", w)]
                assert set(words) <= SYSTEM | SHAPE_WORDS | {"important"}, f"{selector} {prop}: {value}"
    joined = {s: " ".join(f"{k}:{v}" for k, v in d.items()) for s, d in rules}

    def shape(state: str, kind: str) -> str:
        picked = [
            text for s, text in joined.items() if f".is-{state}" in s and (":not(g)" in s) == (kind == "html")
        ]
        assert picked, f"no forced-colours rule for {state} ({kind})"
        return " ".join(picked)

    assert "dashed" in shape("working", "html") and "stroke-dasharray:6 4" in shape("working", "svg")
    assert "solid" in shape("passed", "html") and "stroke-dasharray:none" in shape("passed", "svg")
    assert "double" in shape("failed", "html") and "stroke-width:5" in shape("failed", "svg")
    assert "dotted" in shape("skipped", "html") and "stroke-dasharray:1 4" in shape("skipped", "svg")
    assert "outline:2px solid Highlight" in joined["#stage :focus-visible"]


def test_focus_ring_and_minimum_target_sizes_are_declared() -> None:
    css = (CSS_DIR / "95-a11y.css").read_text(encoding="utf-8")
    top = re.sub(r"@media[^{]*\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", "", css)
    rules = dict(_rules(top))
    ring = rules["#stage :focus-visible"]
    assert re.fullmatch(r"2px solid var\(--stg-[\w-]+\)", ring["outline"]) and re.fullmatch(
        r"\d+px", ring["outline-offset"]
    )
    targets = next(
        d for s, d in _rules(top) if "button" in s and "summary" in s and "input" in s and '[role="tab"]' in s
    )
    assert targets["min-block-size"] == "24px" and targets["min-inline-size"] == "24px"
    transport = next(d for s, d in _rules(top) if "stg-play" in s)
    names = {name for s, _ in _rules(top) if "stg-play" in s for name in re.findall(r"\.(stg-[a-z]+)", s)}
    assert {"stg-back", "stg-play", "stg-next", "stg-restart"} <= names
    assert transport["min-block-size"] == "44px" and transport["min-inline-size"] == "44px"
    assert not re.search(
        r":hover\s*\{[^}]*(content|display)\s*:",
        "".join(p.read_text(encoding="utf-8") for p in CSS_DIR.glob("*.css")),
    ), "no information may appear on hover alone"


# --- Reduced motion, in JavaScript ----------------------------------------------------------------------------------------------


def test_reduced_motion_schedules_no_frames_and_next_applies_a_whole_beat() -> None:
    result = run(
        r"""
        let frames = 0;
        Object.defineProperty(window, 'requestAnimationFrame', { value: () => { frames += 1; return frames; }, configurable: true, writable: true });
        const s = await stage({ reduced: true });
        const ctx = s.ctx;
        const play = s.one('.stg-play');
        const out = { reduced: ctx.reducedMotion, disabled: play.getAttribute('aria-disabled'), pressed: play.getAttribute('aria-pressed') };
        play.click();
        ctx.clock.play();
        out.playing = ctx.clock.isPlaying();
        const beats = ctx.timeline.beats;
        const before = ctx.clock.now();
        s.one('.stg-next').click();
        const t = ctx.clock.now();
        const index = API.model.beatIndexAt(ctx.timeline, t - 1);
        out.next = { from: before, to: t, endOfBeat: beats[0].end_ms, beat: index, shown: API.model.stateAt(ctx.timeline, t, []).beat_index };
        s.one('.stg-next').click();
        out.second = ctx.clock.now() === beats[1].end_ms;
        s.one('.stg-back').click();
        out.back = ctx.clock.now() === beats[0].end_ms;
        out.frames = frames;
        out.hint = !s.one('.stg-reduced-hint').hidden;
        return out;
        """
    )
    assert result["reduced"] is True
    assert result["disabled"] == "true" and result["pressed"] == "false"
    assert result["playing"] is False, "Play does nothing under reduced motion"
    assert result["frames"] == 0, "no frame may be scheduled under reduced motion"
    assert result["next"]["to"] == result["next"]["endOfBeat"] and result["next"]["beat"] == 0
    assert result["second"] and result["back"] and result["hint"]


# --- The edited files -----------------------------------------------------------------------------------------------------------


def test_the_edited_files_still_set_text_only_with_textcontent_and_use_no_timers() -> None:
    for name in EDITED:
        source = (STAGE_JS_DIR / name).read_text(encoding="utf-8")
        for banned in (
            "innerHTML",
            "outerHTML",
            "insertAdjacentHTML",
            "document.write",
            "http://",
            "https://",
            "Date.now",
            "Math.random",
        ):
            assert banned not in source, f"{name}: {banned}"
        assert not re.search(r"\bset(Timeout|Interval)\s*\(", source), f"{name}: a timer"
        assert not re.search(r"\brequestAnimationFrame\s*\(", source), f"{name}: schedules a frame"
    for name in ("30-scene.js", "60-operator.js", "70-controls.js", "90-boot.js"):
        assert "ctx.speak(" in (STAGE_JS_DIR / name).read_text(encoding="utf-8") or name == "30-scene.js"
    boot = (STAGE_JS_DIR / "90-boot.js").read_text(encoding="utf-8")
    assert "stg-desc" in boot and "textContent" in boot
    assert 'role", "img"' in (STAGE_JS_DIR / "30-scene.js").read_text(encoding="utf-8")
