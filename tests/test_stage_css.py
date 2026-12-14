"""The Stage's style files (S22): the one new colour, two breakpoints, every state class, motion that can be switched off.

The rules are in `stage-guide/01-CONTRACTS.md` (sections 1 and 3) and `stage-guide/02-STYLE-AND-MOTION.md`.
"""

from __future__ import annotations

import re

from site_helpers import SITE
from test_site_html import _ratio, _themes

CSS_DIR = SITE / "src" / "stage" / "css"
FILES = ("00-tokens.css", "10-layout.css", "90-motion.css")
STATES = ("idle", "active", "working", "passed", "failed", "skipped", "pending", "dim", "open", "alarm")
LIGHT, DARK = "#24307a", "#a3b0ff"
THEME_SWITCHES = (':root[data-theme="dark"] #stage', ':root:not([data-theme="light"]) #stage')


def _text(name: str) -> str:
    return (CSS_DIR / name).read_text(encoding="utf-8")


def _rules(css: str) -> list[tuple[tuple[str, ...], str, str]]:
    """Every style rule as (the at-rules around it, its selector, its declarations)."""
    found: list[tuple[tuple[str, ...], str, str]] = []
    stack: list[tuple[str, list[str]]] = []
    pending = ""
    for token in re.split(r"([{};])", re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
        if token == "{":
            stack.append((" ".join(pending.split()), []))
            pending = ""
        elif token == ";":
            if stack:
                stack[-1][1].append(pending.strip())
            pending = ""
        elif token == "}":
            head, body = stack.pop()
            body.append(pending.strip())
            pending = ""
            if not head.startswith("@"):
                context = tuple(outer for outer, _ in stack)
                found.append((context, head, ";".join(part for part in body if part)))
        else:
            pending += token
    return found


def _all_rules() -> list[tuple[tuple[str, ...], str, str]]:
    return [rule for name in FILES for rule in _rules(_text(name))]


def _in_keyframes(context: tuple[str, ...]) -> bool:
    return any(outer.startswith("@keyframes") for outer in context)


def _indigo(selector: str) -> str:
    for _, head, body in _rules(_text("00-tokens.css")):
        found = re.search(r"--stg-indigo:\s*(#[0-9a-f]{6})", body)
        if head == selector and found:
            return found[1]
    raise AssertionError(f"no --stg-indigo under {selector}")


def test_indigo_meets_aa_in_every_theme() -> None:
    assert _indigo("#stage") == LIGHT
    for selector in (*THEME_SWITCHES, "#stage.room"):
        assert _indigo(selector) == DARK
    assert _rules(_text("00-tokens.css"))[-1][1] == "#stage.room", "the .room value must come last"
    themes = _themes()
    for surface in ("bg", "band", "surface"):
        assert _ratio(LIGHT, themes["light"][surface]) >= 4.5, f"light: {surface}"
    for theme in ("dark", "dark-by-system"):
        for surface in ("bg", "band", "surface", "room", "room-2", "room-3"):
            assert _ratio(DARK, themes[theme][surface]) >= 4.5, f"{theme}: {surface}"


def test_the_only_hex_values_are_the_indigo_lines() -> None:
    hexcolour = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})(?![\w-])")
    for name in FILES:
        for line in _text(name).splitlines():
            if hexcolour.search(line):
                assert name == "00-tokens.css" and "--stg-indigo" in line, f"{name}: {line}"


def test_no_url_import_or_external_font() -> None:
    for name in FILES:
        for banned in ("url(", "@import", "@font-face", "http:", "https:"):
            assert banned not in _text(name), f"{name} holds {banned}"


def test_every_keyframes_is_stopped_under_reduced_motion() -> None:
    names = [found for name in FILES for found in re.findall(r"@keyframes\s+([\w-]+)", _text(name))]
    assert names
    used: set[str] = set()
    for context, selector, body in _all_rules():
        if _in_keyframes(context):
            continue
        for name in names:
            if re.search(rf"animation[\w-]*:[^;]*(?<![\w-]){name}(?![\w-])", body):
                used.add(name)
                assert any("no-preference" in outer for outer in context), f"{selector} runs {name}"
    assert used == set(names), "a keyframe nothing uses"
    assert any(
        any("reduce" in outer for outer in context) and "animation: none" in body
        for context, _, body in _all_rules()
    )


def test_movement_uses_transform_and_opacity() -> None:
    for context, _, body in _all_rules():
        if not _in_keyframes(context):
            continue
        properties = {part.split(":", 1)[0].strip() for part in body.split(";") if ":" in part}
        assert not properties & {"width", "height", "top", "left"}, f"{context}: {properties}"


def test_the_layout_has_the_two_breakpoints() -> None:
    contexts = [outer for context, _, _ in _rules(_text("10-layout.css")) for outer in context]
    assert any("min-width: 1100px" in outer for outer in contexts)
    assert any("max-width: 759px" in outer for outer in contexts)


def test_every_state_class_has_a_rule() -> None:
    selectors = " ".join(selector for _, selector, _ in _all_rules())
    for state in STATES:
        assert re.search(rf"\.is-{state}(?![\w-])", selectors), f"no rule for is-{state}"


def test_selectors_stay_inside_the_stage() -> None:
    for context, selector, _ in _all_rules():
        if _in_keyframes(context):
            continue
        for one in selector.split(","):
            one = one.strip()
            inside = one.startswith(("#stage", "#stg-", ".stg-")) or one in THEME_SWITCHES
            assert inside, f"{one} can reach outside the stage"
