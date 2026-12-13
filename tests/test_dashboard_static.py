"""The page: no way for server data to become markup or script, and the files are in the package."""

from __future__ import annotations

import re
from importlib import resources
from pathlib import Path

import pytest
from dashboard_helpers import make_dashboard

from toolforge.registry import Registry

STATIC = Path(str(resources.files("toolforge.dashboard") / "static"))
JS = (STATIC / "app.js").read_text(encoding="utf-8")
SCRIPTS = sorted(STATIC.glob("*.js"))  # every script the page loads, viz.js among them
HTML = (STATIC / "index.html").read_text(encoding="utf-8")

# Every way this file could turn a string into markup, a script or a navigation.
FORBIDDEN = [
    "innerHTML",
    "outerHTML",
    "insertAdjacentHTML",
    "document.write",
    "createContextualFragment",
    "DOMParser",
    "eval(",
    "new Function",
    'setTimeout("',
    "setTimeout('",
    'setInterval("',
    "importScripts",
    "location.href =",
    "location.assign",
    "localStorage",
    "document.cookie",
    "XMLHttpRequest",
    "postMessage",
    "window.open",
]


def code_only(text: str) -> str:
    """The script without // comments (the file's own header names the sinks it avoids)."""
    return "\n".join(re.sub(r"^\s*//.*$", "", line) for line in text.splitlines())


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
@pytest.mark.parametrize("sink", FORBIDDEN)
def test_the_script_has_no_html_or_code_sink(sink: str, script: Path) -> None:
    assert sink not in code_only(script.read_text(encoding="utf-8"))


def test_every_script_is_loaded_by_the_page_and_none_sets_a_style_attribute() -> None:
    assert [p.name for p in SCRIPTS] == ["app.js", "tour.js", "viz.js"]
    assert HTML.index('src="/static/viz.js"') < HTML.index('src="/static/app.js"'), "app.js uses window.Viz"
    tour = code_only((STATIC / "tour.js").read_text(encoding="utf-8"))
    assert HTML.index('src="/static/tour.js"') < HTML.index('src="/static/app.js"'), "app.js uses window.Tour"
    assert ".srcdoc" not in tour and "style:" not in tour and "'style'" not in tour
    assert "fetch(" not in tour, "the tour reads only through the api() it is handed"
    code = code_only((STATIC / "viz.js").read_text(encoding="utf-8"))
    assert ".srcdoc" not in code and "style:" not in code and "'style'" not in code
    assert "fetch(" not in code, "the pictures draw what they are given"


def test_the_only_change_to_the_content_security_policy_is_fonts_from_the_page_itself() -> None:
    from toolforge.dashboard.app import PAGE_CSP

    assert PAGE_CSP == (
        "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )


def test_the_only_markup_sink_is_a_sandboxed_frame() -> None:
    code = code_only(JS)
    assert code.count(".srcdoc") == 1
    assert "sandbox: ''" in code  # an empty sandbox attribute: no scripts, no same-origin
    assert re.search(r"allow-(scripts|same-origin|top-navigation|popups|forms)", code) is None


def test_the_page_has_no_inline_script_handler_or_remote_resource() -> None:
    lowered = HTML.lower()
    assert re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", lowered) == []  # every script tag has a src
    assert re.search(r"\son[a-z]+\s*=", lowered) is None  # no onclick= and friends
    assert "javascript:" not in lowered and "<style" not in lowered and "style=" not in lowered
    assert re.findall(r"(?:src|href)=\"(https?:)?//", HTML) == []
    assert 'src="/static/app.js"' in HTML and 'href="/static/style.css"' in HTML


def test_the_script_does_not_use_server_data_in_an_href_it_did_not_encode() -> None:
    for match in re.finditer(r"link\([^)]*\)|href: ?[^,}]+", code_only(JS)):
        text = match.group(0)
        if "'#/" in text:
            assert "enc(" in text or "'#/approvals/' +" in text or "'#/tools'" in text, text


def test_a_hash_is_the_only_thing_the_script_navigates_with() -> None:
    assert "location.hash" in JS and "javascript:" not in JS


def test_the_page_files_are_packaged_and_the_server_returns_them(tmp_path) -> None:
    with Registry(tmp_path / "home") as registry:
        _, client, _ = make_dashboard(tmp_path, registry)
        for name, kind in (
            ("app.js", "javascript"),
            ("tour.js", "javascript"),
            ("viz.js", "javascript"),
            ("style.css", "css"),
        ):
            res = client.get(f"/static/{name}")
            assert (
                res.status_code == 200
                and kind in res.headers["content-type"]
                and res.text == (STATIC / name).read_text()
            )
        page = client.get("/")
        assert (
            page.status_code == 200
            and page.headers["content-type"].startswith("text/html")
            and "ToolForge" in page.text
        )


FONTS = (
    "besley.woff2",
    "source-serif.woff2",
    "source-serif-italic.woff2",
    "plex-mono-400.woff2",
    "plex-mono-500.woff2",
    "plex-mono-600.woff2",
)


def test_the_typefaces_are_packaged_and_served_as_fonts_from_the_page_itself(tmp_path) -> None:
    with Registry(tmp_path / "home") as registry:
        _, client, _ = make_dashboard(tmp_path, registry)
        for name in FONTS:
            res = client.get(f"/static/{name}")
            assert res.status_code == 200 and res.headers["content-type"] == "font/woff2", name
            assert res.content == (STATIC / name).read_bytes() and res.content[:4] == b"wOF2", name
            assert res.headers["x-content-type-options"] == "nosniff"
        assert client.get("/static/not-a-font.woff2").status_code == 404


def test_the_stylesheet_can_load_nothing_but_those_font_files_and_an_inline_picture() -> None:
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "style.css").read_text(encoding="utf-8"), flags=re.S)
    assert "@import" not in css
    urls = re.findall(r"url\(\s*([^)]*?)\s*\)", css)
    fonts = [u.strip("\"'") for u in urls if not u.strip("\"'").startswith("data:image/svg+xml")]
    assert all(re.fullmatch(r"[\w-]+\.woff2", f) for f in fonts), (
        fonts
    )  # a bare file name: never a path or a host
    assert set(fonts) == set(FONTS), "every shipped font is declared, and every declared font is shipped"


def test_pyproject_ships_the_static_files() -> None:
    root = Path(__file__).resolve().parent.parent
    text = (root / "pyproject.toml").read_text()
    assert '"toolforge.dashboard" = ["static/*"]' in text and "fastapi==" in text


def test_nested_lists_of_nodes_are_flattened_all_the_way() -> None:
    # A view that returns a list of lists must not reach the page as "[object HTMLParagraphElement]". Found by driving the page in jsdom.
    code = code_only(JS)
    assert "kids.flat(Infinity)" in code and "nodes.flat(Infinity)" in code
    assert ".flat()" not in code


def test_the_phase_bar_is_sized_through_the_style_object_not_an_inline_attribute() -> None:
    """The page's policy refuses a `style` attribute, so a segment's width is set on `.style`, and the page never writes the attribute."""
    code = code_only(JS)
    assert code.count(".style.width") == 1
    assert "style:" not in code and "'style'" not in code and '"style"' not in code
    assert "function viewCall" in code and "'/calls/'" in code
