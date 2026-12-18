"""The Stage's scaffold: off by default, a separate budget, a small quiet loader and the static rules every later patch must keep.

Most of these tests read the sources under `site/src/stage/`, which are empty at first, so they pass until a patch adds a file
that breaks a rule. The rules are in `stage-guide/01-CONTRACTS.md` (sections 1, 3, 6 and 7).
"""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path

import pytest
from site_helpers import SITE, Page, build_dist, core_size, script, stage_size

SRC = SITE / "src"
JS_DIR = SRC / "stage" / "js"
CSS_DIR = SRC / "stage" / "css"
ASSET_DIR = SRC / "stage" / "assets"

CONTAINERS = (
    "stg-frame",
    "stg-label",
    "stg-badge",
    "stg-status",
    "stg-start",
    "stg-fallback",
    "stg-live",
    "stg-scene",
    "stg-gates",
    "stg-controls",
    "stg-pane-chat",
    "stg-pane-code",
    "stg-pane-ledger",
    "stg-pane-operator",
    "stg-pane-blast",
    "stg-pane-tamper",
    "stg-pane-session",
    "stg-pane-reuse",
    "stg-pane-notes",
)
SVG_PARTS = (
    "stg-user",
    "stg-agent",
    "stg-wire",
    "stg-wire-path",
    "stg-server",
    *(f"stg-gate-G{n}" for n in range(1, 8)),
    "stg-room",
    *(f"stg-decoy-{n}" for n in range(1, 4)),
    "stg-shelf",
    "stg-operator",
    "stg-ledger",
    "stg-stamp",
)
BANNED = (
    r"innerHTML",
    r"outerHTML",
    r"insertAdjacentHTML",
    r"document\.write",
    r"\beval\s*\(",
    r"\bnew\s+Function\b",
    r"\bsetTimeout\s*\(\s*[\"'`]",
    r"Math\.random",
    r"Date\.now",
    r"navigator\.sendBeacon",
    r"XMLHttpRequest",
    r"WebSocket",
    r"EventSource",
    r"document\.cookie",
    r"http://",
    r"https://",
)
STORAGE_KEYS = {"toolforge-tour-mode", "toolforge-stage-speed", "toolforge-stage-pause-operator"}
FETCH_FILES = {"90-boot.js", "30-scene.js"}
STAGE_JS_BUDGET = 400 * 1024
STAGE_CSS_BUDGET = 100 * 1024
STAGE_DATA_BUDGET = 150 * 1024
LOADER_BUDGET = 2500
CORE_BUDGET = 400 * 1024
STAGE_BUDGET = 800 * 1024


def _files(folder: Path, suffix: str) -> list[Path]:
    return sorted(folder.glob(f"*{suffix}"))


def _tree(dist: Path) -> dict[str, str]:
    return {
        p.relative_to(dist).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(dist.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def stage_data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A stand-in for `site/data/stage.json`, which a later patch writes. Tool code may hold `{{`, so it must pass the build."""
    path = tmp_path_factory.mktemp("stage-data") / "stage.json"
    path.write_text('{"schema": 1, "stand_in": "{{not a placeholder}}"}\n', encoding="utf-8", newline="\n")
    return path


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_dist(tmp_path_factory.mktemp("plain"), with_stage=False)


@pytest.fixture(scope="module")
def staged(tmp_path_factory: pytest.TempPathFactory, stage_data: Path) -> Path:
    return build_dist(tmp_path_factory.mktemp("staged"), with_stage=True, stage_data=stage_data)


# --- The flag ---------------------------------------------------------------------------------------------------------------


def test_the_default_build_is_byte_identical(tmp_path: Path, plain: Path) -> None:
    """A build without the stage equals a build of a copy of `site/` that has no stage placeholders and no stage files."""
    clone = tmp_path / "site-copy"
    shutil.copytree(SITE, clone, ignore=shutil.ignore_patterns("dist", "__pycache__"))
    index = clone / "src" / "index.html"
    text = index.read_text(encoding="utf-8")
    assert text.count("{{stage_section}}") == 1
    assert text.count("{{stage_script}}") == 1
    index.write_text(
        text.replace("{{stage_section}}", "").replace("{{stage_script}}", ""), encoding="utf-8", newline="\n"
    )
    (clone / "src" / "stage-loader.js").unlink()
    (clone / "src" / "partials" / "stage.html").unlink()
    shutil.rmtree(clone / "src" / "stage")
    for leftover in (clone / "src" / "stage_script.json", clone / "data" / "stage.json"):
        leftover.unlink(missing_ok=True)
    reference = build_dist(tmp_path, name="reference", site=clone, with_stage=False)
    assert _tree(plain) == _tree(reference)


def test_the_flag_adds_exactly_the_stage_files(plain: Path, staged: Path) -> None:
    before, after = _tree(plain), _tree(staged)
    expected = {"stage-loader.js", "stage/stage.css", "stage/stage.js", "data/stage.json"}
    if (SRC / "stage_script.json").is_file():
        expected.add("data/stage_script.json")
    expected |= {f"stage/{p.name}" for p in ASSET_DIR.iterdir() if p.is_file() and p.name != ".gitkeep"}
    assert set(after) - set(before) == expected
    assert set(before) <= set(after)
    assert before["index.html"] != after["index.html"]
    assert {k for k in before if k != "index.html" and before[k] != after[k]} == set()


def test_the_flag_needs_the_stage_data(tmp_path: Path) -> None:
    with pytest.raises(script("build_site").SiteError, match="Stage data file"):
        build_dist(tmp_path, with_stage=True, stage_data=tmp_path / "missing.json")


def test_the_stage_data_is_copied_as_it_is(staged: Path, stage_data: Path) -> None:
    assert (staged / "data" / "stage.json").read_bytes() == stage_data.read_bytes()


# --- Budgets ----------------------------------------------------------------------------------------------------------------


def test_the_core_stays_under_400_kb_and_the_stage_under_800_kb(staged: Path) -> None:
    assert core_size(staged) < CORE_BUDGET, f"core {core_size(staged) // 1024} KB"
    assert stage_size(staged) < STAGE_BUDGET, f"stage {stage_size(staged) // 1024} KB"
    assert (staged / "stage" / "stage.js").stat().st_size < STAGE_JS_BUDGET
    assert (staged / "stage" / "stage.css").stat().st_size < STAGE_CSS_BUDGET
    assert (staged / "data" / "stage.json").stat().st_size < STAGE_DATA_BUDGET
    assert (SRC / "partials" / "stage.html").stat().st_size < 12 * 1024


def test_the_loader_is_small_and_quiet() -> None:
    loader = (SRC / "stage-loader.js").read_text(encoding="utf-8")
    assert len(loader.encode("utf-8")) <= LOADER_BUDGET
    assert "fetch(" not in loader
    assert "localStorage" not in loader
    assert "http" not in loader


# --- The page ---------------------------------------------------------------------------------------------------------------


def test_every_container_id_exists_once(staged: Path) -> None:
    page = Page((staged / "index.html").read_text(encoding="utf-8"))
    assert not page.errors
    for name in CONTAINERS:
        assert page.ids.count(name) == 1, f"{name} appears {page.ids.count(name)} times"
    assert set(CONTAINERS).isdisjoint(SVG_PARTS)
    assert set(SVG_PARTS).isdisjoint(page.ids), "a scene part id is also an id on the page"
    scene = ASSET_DIR / "scene.svg"
    if scene.is_file():
        used = set(re.findall(r'\bid="([^"]+)"', scene.read_text(encoding="utf-8")))
        assert used.isdisjoint(CONTAINERS)
    assert "stage" in page.ids
    assert 'id="stg-frame" hidden' in (staged / "index.html").read_text(encoding="utf-8")


def test_the_shell_carries_the_loader_attributes_and_no_inline_code(staged: Path) -> None:
    html = (staged / "index.html").read_text(encoding="utf-8")
    shell = re.search(r'<section id="stage".*?</section>', html, re.S)
    assert shell, "no #stage section"
    text = shell[0]
    for attribute, value in (
        ("data-css", "stage/stage.css"),
        ("data-js", "stage/stage.js"),
        ("data-stage", "data/stage.json"),
        ("data-script", "data/stage_script.json"),
        ("data-scene", "stage/scene.svg"),
        ("data-glossary", "data/glossary.json"),
    ):
        assert f'{attribute}="{value}"' in text
    assert 'href="#tour"' in text
    assert "<script" not in text and "style=" not in text
    assert not re.search(r"\son[a-z]+=", text)
    assert '<script src="stage-loader.js" defer></script>' in html


# --- Rules for the stage's own sources (they hold nothing yet) -----------------------------------------------------------


def test_banned_strings_are_absent_from_stage_js() -> None:
    for path in _files(JS_DIR, ".js"):
        text = path.read_text(encoding="utf-8")
        for pattern in BANNED:
            assert not re.search(pattern, text), f"{path.name} holds {pattern}"


def test_fetch_is_only_in_boot_and_scene() -> None:
    for path in _files(JS_DIR, ".js"):
        for call in re.finditer(r"\bfetch\s*\(\s*(\S?)", path.read_text(encoding="utf-8")):
            assert path.name in FETCH_FILES, f"fetch( in {path.name}"
            assert call[1] not in {"", '"', "'", "`"}, (
                f"{path.name}: the first argument of fetch( must be a variable"
            )


def test_stage_css_has_no_url_import_or_hex_outside_the_indigo_lines() -> None:
    hexcolour = re.compile(r"#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{4}|[0-9a-fA-F]{3})(?![\w-])")
    for path in _files(CSS_DIR, ".css"):
        text = path.read_text(encoding="utf-8")
        assert "url(" not in text, f"{path.name} holds url("
        assert "@import" not in text, f"{path.name} holds @import"
        for number, line in enumerate(text.splitlines(), start=1):
            if hexcolour.search(line):
                allowed = path.name == "00-tokens.css" and "--stg-indigo" in line
                assert allowed, f"{path.name}:{number} holds a hex colour"


def test_only_the_allowed_storage_keys() -> None:
    keys = re.compile(
        r"""(?:localStorage|sessionStorage)\s*(?:\.\s*(?:getItem|setItem|removeItem)\s*\(|\[)\s*(["'`])(.*?)\1"""
    )
    for path in [*_files(JS_DIR, ".js"), SRC / "stage-loader.js"]:
        text = path.read_text(encoding="utf-8")
        assert "sessionStorage" not in text, f"{path.name} uses sessionStorage"
        for found in keys.finditer(text):
            assert found[2] in STORAGE_KEYS, f"{path.name}: storage key {found[2]!r} is not allowed"
