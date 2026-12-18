"""The Stage as part of the page (S80): it is built by default, follows the hero, has a menu entry and a hero button, and its shell works
without script. `--no-stage` builds the old page. The rules are in `stage-guide/01-CONTRACTS.md` (sections 1, 3 and 6).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from site_helpers import REPO, SITE, Page, build_dist, parse, script

build_site = script("build_site")
tour = script("build_tour_data")
SCRIPT = json.loads((SITE / "src" / "stage_script.json").read_text(encoding="utf-8"))
OLD_FILES = {
    "app.js",
    "assets/favicon.svg",
    "data/evidence.json",
    "data/glossary.json",
    "data/results.json",
    "data/tour.json",
    "data/tour_captions.json",
    "index.html",
    "styles.css",
    "tour.css",
    "tour.js",
}
DATA_ATTRIBUTES = ("data-css", "data-js", "data-stage", "data-script", "data-scene", "data-glossary")


@pytest.fixture(scope="module")
def staged(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_dist(tmp_path_factory.mktemp("page"))


@pytest.fixture(scope="module")
def old(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return build_dist(tmp_path_factory.mktemp("old"), with_stage=False)


def html_of(dist: Path) -> str:
    return (dist / "index.html").read_text(encoding="utf-8")


def stage_section(dist: Path) -> str:
    found = re.search(r'<section id="stage".*?</section>', html_of(dist), re.S)
    assert found, "no #stage section"
    return found[0]


def hero_of(html: str) -> str:
    return html[html.index('id="top"') : html.index('id="partners"')]


def test_the_stage_follows_the_hero_in_the_default_build(staged: Path) -> None:
    sections = re.findall(r'<section id="(\w+)"', html_of(staged))
    assert sections[:3] == ["top", "stage", "partners"]
    assert sections.count("stage") == 1


def test_the_menu_has_watch_first_and_the_hero_has_both_links(staged: Path) -> None:
    html = html_of(staged)
    nav = re.search(r'<nav id="site-nav".*?</nav>', html, re.S)[0]
    entries = re.findall(r'<li><a href="([^"]+)">([^<]+)</a></li>', nav)
    assert entries[0] == ("#stage", "Watch")
    assert [h for h, _ in entries[1:3]] == ["#partners", "#tour"]
    hero = hero_of(html)
    assert 'href="#stage">Watch an agent work</a>' in hero
    assert 'href="#tour">Take the 2-minute tour</a>' in hero
    assert 'href="#quickstart"' in hero
    assert hero.index('href="#stage"') < hero.index('href="#tour"') < hero.index('href="#quickstart"')
    # with no dashboard button the stage button is the primary one and the tour link is not
    assert 'class="btn btn-primary" href="#stage"' in hero
    assert 'class="btn" href="#tour"' in hero


def test_the_dashboard_keeps_the_primary_look_when_there_is_one(tmp_path: Path) -> None:
    build_site.build(
        tmp_path / "d",
        repo_url=REPO,
        dashboard_url="dashboard",
        social=False,
        environ={},
        git_remote=lambda: None,
    )
    hero = hero_of(html_of(tmp_path / "d"))
    assert 'class="btn btn-primary" href="dashboard"' in hero
    assert 'class="btn" href="#stage"' in hero and 'class="btn" href="#tour"' in hero
    assert hero.index('href="dashboard"') < hero.index('href="#stage"') < hero.index('href="#tour"')


def test_the_tour_heading_is_renamed_and_its_twelve_steps_are_intact(staged: Path) -> None:
    html = html_of(staged)
    assert '<h2 id="tour-title">Read it step by step</h2>' in html
    assert "The tour: one tool, start to finish" not in html
    section = re.search(r'<section id="tour".*?</section>', html, re.S)[0]
    assert 'aria-labelledby="tour-title"' in section
    written = re.search(r'<ol class="[^"]*tour-list">(.*?)</ol>', section, re.S)[1]
    steps = re.findall(r'data-tour-step="(\w+)"', written)
    assert steps == list(tour.STEP_IDS) and len(steps) == len(tour.STEP_IDS) == 12


def test_a_build_without_the_stage_is_the_old_page(old: Path) -> None:
    html = html_of(old)
    assert 'id="stage"' not in html and "{{" not in html
    assert "stage-loader.js" not in html
    hero = hero_of(html)
    assert 'href="#stage"' not in hero and 'href="#tour"' in hero
    assert 'class="btn btn-primary" href="#tour"' in hero, (
        "with no dashboard and no stage the tour is the primary button"
    )
    nav = re.search(r'<nav id="site-nav".*?</nav>', html, re.S)[0]
    assert "#stage" not in nav and nav.index("#partners") < nav.index("#tour")
    names = {
        p.relative_to(old).as_posix() for p in old.rglob("*") if p.is_file() and not p.name.endswith(".woff2")
    }
    assert {n for n in names if not n.startswith("fonts/")} == OLD_FILES, "the dist list is the old one"
    # the only difference from the page before the stage is the tour's new heading
    assert '<h2 id="tour-title">Read it step by step</h2>' in html


def test_the_old_build_alias_and_the_new_flag_agree(tmp_path: Path) -> None:
    assert build_site.main(["--dist", str(tmp_path / "a"), "--repo-url", REPO]) == 0
    assert build_site.main(["--dist", str(tmp_path / "b"), "--repo-url", REPO, "--with-stage"]) == 0
    assert build_site.main(["--dist", str(tmp_path / "c"), "--repo-url", REPO, "--no-stage"]) == 0
    assert (tmp_path / "a" / "index.html").read_bytes() == (tmp_path / "b" / "index.html").read_bytes()
    assert (tmp_path / "a" / "data" / "stage.json").is_file()
    assert not (tmp_path / "c" / "data" / "stage.json").exists()
    with pytest.raises(SystemExit):
        build_site.main(["--dist", str(tmp_path / "d"), "--repo-url", REPO, "--no-stage", "--with-stage"])


def test_the_shell_is_inert_without_script(staged: Path) -> None:
    section = stage_section(staged)
    assert re.search(r'<div id="stg-frame" hidden>', section)
    assert re.search(r'<div id="stg-fallback"[^>]*\bhidden\b', section)
    noscript = re.search(r"<noscript>(.*?)</noscript>", section, re.S)
    assert noscript and 'href="#tour"' in noscript[1]
    fallback = re.search(r'<div id="stg-fallback".*?</div>', section, re.S)[0]
    assert 'href="#tour"' in fallback
    assert "style=" not in section and "<script" not in section
    assert not re.search(r"\son[a-z]+=", section)
    assert not re.search(r"\{\{|\}\}", section)


def test_the_data_attributes_name_files_the_build_ships(staged: Path) -> None:
    opening = re.search(r'<section id="stage"[^>]*>', html_of(staged))[0]
    for name in DATA_ATTRIBUTES:
        address = re.search(rf'\b{name}="([^"]+)"', opening)
        assert address, name
        assert (staged / address[1]).is_file(), f"{name}={address[1]} is not shipped"
    assert re.search(r'\bdata-blob="([^"]+)"', opening)[1] == f"{REPO}/blob/main/"
    assert (staged / "stage-loader.js").is_file()


def test_the_shell_label_equals_the_script_label(staged: Path) -> None:
    label = re.search(r'<p id="stg-label">(.*?)</p>', stage_section(staged), re.S)[1]
    shipped = json.loads((staged / "data" / "stage_script.json").read_text(encoding="utf-8"))
    assert label.replace("&#x27;", "'") == shipped["ui"]["replay_label"] == SCRIPT["ui"]["replay_label"]
    assert re.search(r'<p id="stg-badge"></p>', stage_section(staged))


def test_the_page_loads_only_the_three_scripts(staged: Path) -> None:
    sources = re.findall(r'<script\b[^>]*\bsrc="([^"]+)"', html_of(staged))
    assert sources == ["app.js", "tour.js", "stage-loader.js"]
    assert not re.search(r"<script(?![^>]*\bsrc=)", html_of(staged)), "an inline script"


def test_the_stage_has_no_nested_section_and_every_button_is_typed_and_named(staged: Path) -> None:
    section = stage_section(staged)
    assert section.count("<section") == 1
    for opening, body in re.findall(r"<button\b([^>]*)>(.*?)</button>", section, re.S):
        assert 'type="button"' in opening
        assert re.sub(r"<[^>]+>", "", body).strip() or "aria-label=" in opening
    assert re.search(
        r'<button type="button" class="btn btn-primary" id="stg-start">Watch the replay</button>', section
    )
    # the summary is plain: short sentences and none of the words the stage never uses
    summary = re.search(r'<p class="summary">(.*?)</p>', section, re.S)[1]
    for sentence in re.split(r"(?<=[.!?])\s+", summary):
        assert len(sentence.split()) <= 20, sentence
    assert not re.search(r"\b(safe|secure)\b", summary, re.I)


def test_every_container_is_in_reading_order_and_the_page_parses(staged: Path) -> None:
    page: Page = parse(staged / "index.html")
    assert not page.errors
    order = [i for i in page.ids if i.startswith("stg-")]
    assert order == [
        "stg-label",
        "stg-badge",
        "stg-start",
        "stg-fallback",
        "stg-frame",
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
    assert re.search(r'<div id="stg-live" aria-live="polite">', stage_section(staged))
