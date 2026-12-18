"""Hero loop and scroll motion (S81): the stamp that presses after step 2, and the cards that fade in as they scroll into view.

Both are polish. The tests read `site/src/styles.css`, `site/src/app.js` and the Stage's own files; no browser is needed (real scroll
behaviour is S84's job). They pin the rule that matters most: nothing is hidden unless the script marked it, and only with motion
allowed, so the page reads in full with scripts off, with reduced motion and in print.
"""

from __future__ import annotations

import re
from pathlib import Path

from site_helpers import SITE, build_dist, core_size

SRC = SITE / "src"
CSS = re.sub(r"/\*.*?\*/", "", (SRC / "styles.css").read_text(encoding="utf-8"), flags=re.S)
JS = (SRC / "app.js").read_text(encoding="utf-8")
NO_PREFERENCE = "@media (prefers-reduced-motion: no-preference)"
REDUCE = "@media (prefers-reduced-motion: reduce)"


def _split(css: str, header: str) -> tuple[str, str]:
    """The body of the block that starts with `header`, and the CSS with that whole block taken out."""
    start = css.index(header)
    opening = css.index("{", start)
    depth = 0
    for at in range(opening, len(css)):
        depth += {"{": 1, "}": -1}.get(css[at], 0)
        if depth == 0:
            return css[opening + 1 : at], css[:start] + css[at + 1 :]
    raise AssertionError(f"no end to {header}")


def _rules(css: str) -> list[tuple[str, str]]:
    """Every rule as (selector, body), including those inside an `@media` or `@keyframes` block."""
    return [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", css)]


def _function(name: str) -> str:
    start = JS.index(f"function {name}(")
    end = JS.find("\n  function ", start + 1)
    return JS[start : end if end != -1 else len(JS)]


def test_hiding_rules_exist_only_under_js_and_no_preference() -> None:
    inside, outside = _split(CSS, NO_PREFERENCE)
    hides = re.compile(r"opacity:\s*0\s*;")
    assert not [s for s, b in _rules(outside) if hides.search(b) and ".reveal" in s], (
        "a hiding rule outside no-preference"
    )
    hiding = [s for s, b in _rules(inside) if hides.search(b)]
    assert hiding, "the reveal hides nothing"
    for selector in hiding:
        assert selector.startswith(".js ") and ".reveal" in selector, selector
        assert ":not(.is-in)" in selector, "only an element not yet revealed is hidden"
    shown = [s for s, b in _rules(inside) if ".reveal.is-in" in s and "opacity: 1" in b]
    assert shown, "a revealed element is shown with the same selector family"


def test_reduced_motion_and_print_show_everything() -> None:
    for header in (REDUCE, "@media print"):
        body, _ = _split(CSS, header)
        rules = [b for s, b in _rules(body) if s == ".reveal"]
        assert rules, header
        for declaration in ("opacity: 1", "transform: none", "transition: none"):
            assert declaration in rules[0], (header, declaration)
    print_body, _ = _split(CSS, "@media print")
    assert any(s == ".stamp" and "animation: none" in b for s, b in _rules(print_body)), (
        "the stamp is printed in its place"
    )


def test_the_reveal_never_targets_a_bare_card_gate_or_feature() -> None:
    bare = re.compile(r"\.(?:card|gate|feature)(?![-\w])")
    for selector, body in _rules(CSS):
        if re.search(r"opacity:\s*0\s*;|translateY", body) and bare.search(selector):
            assert ".reveal" in selector, f"{selector} hides a bare class"
    inside, _ = _split(CSS, NO_PREFERENCE)
    for selector, _body in _rules(inside):
        if ".card" in selector or ".gate" in selector or ".feature" in selector:
            assert ".reveal" in selector, selector


def test_the_script_guards_the_observer_and_adds_the_marker_class() -> None:
    body = _function("setupReveal")
    assert '"IntersectionObserver" in window' in body
    assert body.index('"IntersectionObserver" in window') < body.index('classList.add("reveal")'), (
        "marked before the check"
    )
    assert 'classList.add("reveal")' in body and 'classList.add("is-in")' in body
    assert "unobserve" in body and "threshold: 0.15" in body and "intersectionRatio >= 0.15" in body
    assert "section.section .card, section.section .gate, section.section .feature" in body
    assert "setupReveal();" in _function("start")
    assert not re.search(
        r'class="[^"]*\breveal\b', " ".join(p.read_text(encoding="utf-8") for p in SRC.rglob("*.html"))
    ), "markup never carries the class; only the script marks an element"


def test_app_js_keeps_one_storage_key_and_no_banned_strings() -> None:
    assert re.findall(r'"(toolforge-[\w-]+)"', JS) == ["toolforge-theme"], "exactly one storage key"
    assert re.findall(r"localStorage\.(\w+)\((KEY\b[^)]*)\)", JS) == [
        ("getItem", "KEY"),
        ("setItem", "KEY, next"),
    ]
    assert JS.count("localStorage") == 2, "storage is read once and written once, both with KEY"
    reveal = _function("setupReveal")
    for banned in (
        "fetch(",
        "innerHTML",
        "insertAdjacentHTML",
        "setTimeout",
        "setInterval",
        "localStorage",
        "sessionStorage",
    ):
        assert banned not in reveal, banned
    for banned in (
        "fetch(",
        "innerHTML",
        "insertAdjacentHTML",
        "setInterval",
        "document.cookie",
        "XMLHttpRequest",
    ):
        assert banned not in JS, banned
    assert not re.search(r"https?:|//\w+\.\w+", JS), "no web address"
    # The two timers that were there before S81 only put a copy button's label back; nothing else may use one.
    copy = _function("setupCopy")
    assert JS.count("setTimeout") == copy.count("setTimeout") == 2


def test_the_hero_keyframes_use_only_opacity_and_transform_and_stop_under_reduced_motion() -> None:
    frames, rest = _split(CSS, "@keyframes stamp-press")
    assert set(re.findall(r"([\w-]+)\s*:", frames)) == {"opacity", "transform"}
    base = next(b for s, b in _rules(CSS) if s == ".stamp" and "rotate" in b)
    rotation = re.search(r"transform:\s*(rotate\([^)]*\))", base)[1]
    assert all(t.startswith(rotation) for t in re.findall(r"transform:\s*([^;]+);", frames)), (
        "the stamp keeps its tilt"
    )
    inside, outside = _split(rest, NO_PREFERENCE)
    uses = re.findall(r"animation:\s*stamp-press\s+(\S+)", inside)
    assert uses == ["8s"], "the stamp loops on the 8 s cycle of step-glow, inside no-preference"
    assert re.search(r"animation:\s*step-glow\s+8s", CSS)
    assert "stamp-press" not in outside, "a use outside no-preference would also move under reduced motion"
    assert (SRC / "partials" / "hero.html").read_text(encoding="utf-8").count('class="stamp"') == 1


def test_the_core_files_stay_under_their_limits(tmp_path: Path) -> None:
    dist = build_dist(tmp_path)
    assert (dist / "styles.css").stat().st_size < 40 * 1024
    assert (dist / "app.js").stat().st_size < 12 * 1024
    assert core_size(dist) < 400 * 1024


def test_the_stage_does_not_use_the_revealed_classes() -> None:
    revealed = {"card", "gate", "feature"}
    seen: list[str] = []
    for path in sorted((SRC / "stage").rglob("*")):
        if not path.is_file() or path.suffix not in {".js", ".css", ".svg", ".html"}:
            continue
        text = path.read_text(encoding="utf-8")
        tokens = [t for m in re.findall(r'class="([^"]*)"', text) for t in m.split()]
        tokens += [t for m in re.findall(r"className\s*=\s*\"([^\"]*)\"", text) for t in m.split()]
        tokens += [
            t for m in re.findall(r"classList\.\w+\(([^)]*)\)", text) for t in re.findall(r'"([^"]*)"', m)
        ]
        if path.suffix == ".css":
            tokens += re.findall(r"\.([A-Za-z_][\w-]*)", re.sub(r"/\*.*?\*/", "", text, flags=re.S))
        seen += [f"{path.name}: {t}" for t in tokens if t in revealed]
    assert not seen, seen
