"""The Stage's scene file (S30a): every part id of the contract once, plain self-contained drawing, small.

The ids are in `stage-guide/01-CONTRACTS.md` section 3.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections import Counter

from site_helpers import SITE

SCENE = SITE / "src" / "stage" / "assets" / "scene.svg"
XMLNS = 'xmlns="http://www.w3.org/2000/svg"'
PART_IDS = (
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
CONTAINER_IDS = ("stg-frame", "stg-scene", "stg-gates", "stg-controls", "stg-live")


def _text() -> str:
    return SCENE.read_text(encoding="utf-8")


def _root() -> ET.Element:
    return ET.fromstring(_text())  # noqa: S314 (a file of this repository, not input from anyone)


def _name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _ids() -> list[str]:
    return [element.attrib["id"] for element in _root().iter() if "id" in element.attrib]


def test_every_contract_id_exists_exactly_once() -> None:
    counts = Counter(_ids())
    for part in PART_IDS:
        assert counts[part] == 1, f"{part} appears {counts[part]} times"
    assert not [name for name, count in counts.items() if count > 1], "duplicate id"


def test_it_has_a_title_and_a_description() -> None:
    root = _root()
    assert root.attrib["viewBox"] == "0 0 800 520"
    assert root.attrib["role"] == "img"
    children = {_name(child.tag): child for child in root}
    assert children["title"].attrib["id"] == "stg-title"
    assert children["desc"].attrib["id"] == "stg-desc"
    assert (children["title"].text or "").strip()
    assert (children["desc"].text or "").strip()


def test_it_has_no_script_style_href_url_image_or_address() -> None:
    text = _text()
    assert text.count(XMLNS) == 1
    rest = text.replace(XMLNS, "")
    for banned in ("<script", "<style", "style=", "href", "url(", "xlink", "<image", "<foreignObject"):
        assert banned not in rest, f"the scene holds {banned}"
    assert "http:" not in rest and "https:" not in rest
    for element in _root().iter():
        assert _name(element.tag) not in {"script", "style", "image", "foreignObject"}
        assert "tabindex" not in element.attrib


def test_it_is_at_most_40_kb() -> None:
    assert SCENE.stat().st_size <= 40 * 1024


def test_no_container_id_is_used_inside_the_svg() -> None:
    used = set(_ids())
    assert not [name for name in used if name.startswith("stg-pane-")]
    assert used.isdisjoint(CONTAINER_IDS)


def test_the_wire_path_is_a_single_path_with_a_d_attribute() -> None:
    wire = next(element for element in _root().iter() if element.attrib.get("id") == "stg-wire")
    paths = [element for element in wire.iter() if _name(element.tag) == "path"]
    assert len(paths) == 1
    assert paths[0].attrib["id"] == "stg-wire-path"
    assert paths[0].attrib["d"].strip()


def test_it_parses_as_well_formed_xml() -> None:
    assert _name(_root().tag) == "svg"
