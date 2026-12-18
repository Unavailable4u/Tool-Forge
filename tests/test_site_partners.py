"""The landing page leads with the partners: where they sit on the page, what each card claims, and that every claim has something behind it."""

from __future__ import annotations

import json
import re

import pytest
from site_helpers import REPO, ROOT, build_dist, script

PARTNERS = ("Wellknown", "Sandcovery", "BoxLite")


@pytest.fixture(scope="module")
def plain(tmp_path_factory: pytest.TempPathFactory) -> str:
    return (build_dist(tmp_path_factory.mktemp("partners")) / "index.html").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def beside(tmp_path_factory: pytest.TempPathFactory) -> str:
    out = tmp_path_factory.mktemp("beside") / "dist"
    script("build_site").build(out, repo_url=REPO, dashboard_url="dashboard", social=False)
    return (out / "index.html").read_text(encoding="utf-8")


def section(html: str, ident: str) -> str:
    return re.search(rf'<section id="{ident}".*?</section>', html, re.S)[0]


def test_the_partners_come_after_the_hero_and_the_stage_and_the_tour_follows(plain: str) -> None:
    order = re.findall(r'<section id="(\w+)"', plain)
    assert order[:6] == ["top", "stage", "partners", "tour", "gates", "oversight"]


def test_the_hero_names_the_three_partners_and_leads_to_them(plain: str) -> None:
    hero = section(plain, "top")
    for name in PARTNERS:
        assert name in hero
    assert 'href="#partners"' in hero and 'href="#tour"' in hero and 'href="#quickstart"' in hero


def test_each_partner_card_says_when_it_runs_what_you_get_and_the_proof(plain: str) -> None:
    cards = re.findall(r'<li class="card">(.*?)</li>', section(plain, "partners"), re.S)
    assert len(cards) == 3
    for card, name in zip(cards, PARTNERS, strict=True):
        assert f"<h3>{name}</h3>" in card
        for label in ("When it runs.", "What you get.", "Proof."):
            assert f"<strong>{label}</strong>" in card, (name, label)


def test_the_pipeline_runs_in_the_order_the_partners_are_used(plain: str) -> None:
    pipe = re.search(r'<ol class="pipe".*?</ol>', section(plain, "partners"), re.S)[0]
    names = [re.sub(r"<[^>]+>", "", n) for n in re.findall(r'<span class="pipe-name">(.*?)</span>', pipe)]
    assert names == [
        "Need",
        "Wellknown search",
        "Forge",
        "Local gates",
        "Sandcovery",
        "A person approves",
        "Reuse",
    ]
    assert pipe.index("BoxLite") > pipe.index("Sandcovery")
    assert pipe.count("pipe-tag") == 2, "a partner step says so in words, not only in colour"


def test_the_code_links_point_at_files_that_exist(plain: str) -> None:
    links = re.findall(
        rf'href="{re.escape(REPO)}/blob/main/([^"]+)"',
        section(plain, "partners") + section(plain, "oversight"),
    )
    assert {
        "src/toolforge/partners/wellknown.py",
        "src/toolforge/partners/sandcovery.py",
        "src/toolforge/partners/boxlite.py",
    } <= set(links)
    for path in links:
        assert (ROOT / path).is_file(), path


def test_the_recorded_second_opinion_on_the_page_is_the_one_in_the_demo_data(plain: str) -> None:
    """The Sandcovery card names a tool and a result. They must be what the committed demo data holds."""
    claim = re.search(
        r"Recorded on 13 December 2026 for <code>(\S+?)</code>: agreed", section(plain, "partners")
    )
    assert claim
    record = json.loads(
        (ROOT / "showcase-data" / "corroboration" / f"{claim[1]}.json").read_text(encoding="utf-8")
    )
    assert (record["provider"], record["status"], record["ref"]) == ("sandcovery", "agreed", claim[1])
    assert record["checked_at"].startswith("2026-12-13")


def test_the_page_does_not_claim_more_than_the_readme_says_was_run(plain: str) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Sandcovery agreed" in readme and "BoxLite Cloud took over and agreed" in readme
    text = re.sub(r"<[^>]+>", " ", section(plain, "partners"))
    assert "BoxLite took over and agreed" in re.sub(r"\s+", " ", text)
    assert "simulated outage" in text
    for banned in ("guarantee", "certified", "verified by"):
        assert banned not in text.lower()


def test_the_partners_are_never_said_to_approve_anything(plain: str) -> None:
    text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", section(plain, "partners")))
    assert "none of them can approve a tool" in text
    assert "A person approves" in text


def test_the_oversight_section_keeps_the_four_promises_of_the_readme(plain: str) -> None:
    block = section(plain, "oversight")
    for word in ("Consent", "Transparency", "Honest uncertainty", "Accountability", "Human+Tech Week"):
        assert word in block


def test_the_menu_leads_with_watch_then_the_partners(plain: str, beside: str) -> None:
    def menu(html: str) -> list[str]:
        nav = re.search(r'<nav id="site-nav".*?</nav>', html, re.S)[0]
        return re.findall(r'<a href="([^"]+)"', nav)

    assert menu(plain) == ["#stage", "#partners", "#tour", "#idea", "#oversight", "#proof", "#quickstart"]
    assert menu(beside) == [
        "#stage",
        "#partners",
        "#tour",
        "dashboard",
        "#idea",
        "#oversight",
        "#proof",
        "#quickstart",
    ]


def test_dashboard_links_exist_only_beside_a_dashboard(plain: str, beside: str) -> None:
    assert "dashboard" not in re.findall(r'href="(dashboard[^"]*)"', plain)
    assert not re.findall(r'href="dashboard', plain)
    assert 'href="dashboard#/versions/csv_summary/1.0.4"' in beside
    assert beside.count("Open the live dashboard") == 1


def test_the_repeated_partner_paragraphs_were_not_left_behind(plain: str) -> None:
    assert 'id="built"' not in plain
    assert "A second opinion from another sandbox" not in plain
    assert "Look before you build" not in plain
