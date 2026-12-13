"""One logo: the dashboard's mark, wherever ToolForge shows one."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote

import pytest

ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = "src/toolforge/dashboard/static/index.html"
# The hexagon, the anvil cut out of it and the line where the hammer lands.
SHAPES = (
    "M31 16 23.5 29h-15L1 16 8.5 3h15z",
    "M7 11h18v4c-4 0-6 2-6 4v2h3v3H10v-3h3v-2c0-2-2-4-6-4z",
    "M9 8h14",
)
COPIES = (
    DASHBOARD,
    "docs/assets/logo.svg",
    "docs/assets/logo-dark.svg",
    "docs/assets/cover.svg",
    "site/src/assets/logo.svg",
    "site/src/assets/favicon.svg",
)


@pytest.mark.parametrize("path", COPIES)
def test_every_copy_is_the_same_mark(path: str) -> None:
    text = (ROOT / path).read_text(encoding="utf-8")
    for shape in SHAPES:
        assert shape in text, (path, shape)


def test_the_dashboards_tab_icon_is_the_mark_too() -> None:
    text = (ROOT / DASHBOARD).read_text(encoding="utf-8")
    icon = next(line for line in text.splitlines() if 'rel="icon"' in line)
    for shape in SHAPES:
        assert shape in unquote(icon), shape


def test_the_readme_shows_it() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/assets/logo.svg" in text and "docs/assets/logo-dark.svg" in text
    assert "logo.jpg" not in text and not (ROOT / "docs/assets/logo.jpg").exists()
