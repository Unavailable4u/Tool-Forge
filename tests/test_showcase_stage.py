"""The Stage on the public demo server (S86): the real built site, served by the real showcase app, without Docker.

What it checks is what a visitor's browser meets: each stage file has the right type, a second visit costs a 304, text is gzipped and
decodes to the same bytes, nothing is cached for long (the files are not hash named, so a stale `stage.js` next to a new `stage.json`
would look broken), and no path leaves the site folder. The image itself and the real host are checked by hand (`done/S86.md`).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from site_helpers import ROOT, build_dist
from test_showcase import PORT, client_for, make_data

from toolforge.config import Settings
from toolforge.showcase.app import SITE_CSP, SITE_TYPES, build_showcase, site_file

HTML = "text/html; charset=utf-8"
JS = "text/javascript; charset=utf-8"
CSS = "text/css; charset=utf-8"
SVG = "image/svg+xml"
JSON = "application/json"
STAGE_FILES = {
    "/stage-loader.js": JS,
    "/stage/stage.js": JS,
    "/stage/stage.css": CSS,
    "/stage/scene.svg": SVG,
    "/data/stage.json": JSON,
    "/data/stage_script.json": JSON,
}
SENTINEL = "OUTSIDE-THE-SITE-FOLDER"


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory):
    tmp = tmp_path_factory.mktemp("stage_showcase")
    dist = build_dist(tmp)
    (tmp / "outside.txt").write_text(SENTINEL, encoding="utf-8")  # next to the site folder, not in it
    showcase = build_showcase(Settings(home=tmp / "unused-home"), site=dist, port=PORT, data=make_data(tmp))
    yield client_for(showcase), dist
    showcase.close()


def test_the_stage_files_are_served_with_the_right_types(served: tuple[TestClient, Path]) -> None:
    client, dist = served
    for path, kind in STAGE_FILES.items():
        res = client.get(path)
        assert res.status_code == 200, path
        assert res.headers["content-type"] == kind, path
        assert res.headers["x-content-type-options"] == "nosniff", path
        assert res.content == (dist / path.lstrip("/")).read_bytes(), path
    page = client.get("/")
    assert page.status_code == 200 and page.headers["content-type"] == HTML
    assert 'id="stage"' in page.text  # the stage is part of the page the server sends
    assert client.get("/dashboard").status_code == 200  # the dashboard is still there beside it


def test_the_page_carries_the_content_security_policy_header(served: tuple[TestClient, Path]) -> None:
    client, _ = served
    assert client.get("/").headers["content-security-policy"] == SITE_CSP
    for path in ("/stage/stage.js", "/data/stage.json"):
        assert client.get(path).headers["content-security-policy"] == SITE_CSP, path
    assert "default-src 'self'" in SITE_CSP and "frame-ancestors 'none'" in SITE_CSP
    assert not re.search(
        r"unsafe|https?:|\*", SITE_CSP
    )  # the stage asks for the site's own files and nothing else


def test_a_second_visit_gets_a_304_for_the_stage_files(served: tuple[TestClient, Path]) -> None:
    client, _ = served
    for path in STAGE_FILES:
        first = client.get(path)
        etag = first.headers["etag"]
        assert first.headers["cache-control"] == "no-cache", path
        again = client.get(path, headers={"If-None-Match": etag})
        assert again.status_code == 304 and again.content == b"", path
        assert again.headers["etag"] == etag, path
        changed = client.get(path, headers={"If-None-Match": 'W/"another"'})
        assert changed.status_code == 200 and changed.content == first.content, path


def test_the_stage_files_are_gzipped_and_decode_to_the_same_bytes(served: tuple[TestClient, Path]) -> None:
    client, dist = served
    for path in STAGE_FILES:
        original = (dist / path.lstrip("/")).read_bytes()
        packed = client.get(path, headers={"Accept-Encoding": "gzip"})
        plain = client.get(path, headers={"Accept-Encoding": "identity"})
        assert plain.headers.get("content-encoding") is None and plain.content == original, path
        assert int(plain.headers["content-length"]) == len(original), path
        assert packed.content == original, path  # the client unpacks it
        if len(original) >= 1024:  # below that the server sends it as it is
            assert (
                packed.headers["content-encoding"] == "gzip" and packed.headers["vary"] == "Accept-Encoding"
            ), path
            assert int(packed.headers["content-length"]) < len(original), path
    big = client.get("/data/stage.json", headers={"Accept-Encoding": "gzip"})
    assert int(big.headers["content-length"]) < len(big.content) / 2  # the recording is mostly repeated text


def test_healthz_answers_with_a_foreign_host(served: tuple[TestClient, Path]) -> None:
    client, _ = served
    stranger = TestClient(client.app, base_url="http://evil.example", raise_server_exceptions=False)
    health = stranger.get("/healthz")
    assert health.status_code == 200 and health.text == "ok" and health.headers["cache-control"] == "no-store"
    for path in (
        "/",
        "/stage/stage.js",
        "/data/stage.json",
        "/dashboard",
    ):  # the only exempt path is /healthz
        assert stranger.get(path).status_code == 403, path
    assert client.get("/healthz").text == "ok" and client.get("/").status_code == 200


@pytest.mark.parametrize(
    "path",
    [
        "/stage/../outside.txt",
        "/stage/%2e%2e/%2e%2e/outside.txt",
        "/stage/..%2f..%2foutside.txt",
        "/stage/%2e%2e%2f%2e%2e%2foutside.txt",
        "/data/..%2f..%2foutside.txt",
        "/stage/%5c..%5c..%5coutside.txt",
        "/stage/./../../outside.txt",
        "/stage/%00.js",
        "/stage/",
        "/data/",
        "/stage/.hidden.js",
    ],
)
def test_paths_cannot_leave_the_site_folder(served: tuple[TestClient, Path], path: str) -> None:
    client, dist = served
    res = client.get(path)
    assert res.status_code == 404 and SENTINEL not in res.text, path


def test_the_file_finder_refuses_every_way_out_of_the_site_folder(served: tuple[TestClient, Path]) -> None:
    _, dist = served
    root = dist.resolve()
    for path in (
        "/stage/../outside.txt",
        "/../outside.txt",
        "/stage/../../outside.txt",
        "/stage/./../../outside.txt",
        "/stage/\\..\\..\\outside.txt",
        "/stage/\x00.js",
        "/stage/.hidden.js",
        "/stage/",
    ):
        assert site_file(root, path) is None, path
    assert (
        site_file(root, "/stage/stage.js") == root / "stage" / "stage.js"
    )  # and it does find what is inside


def test_no_long_caching_and_data_stays_no_cache(served: tuple[TestClient, Path]) -> None:
    client, dist = served
    files = [p for p in dist.rglob("*") if p.is_file() and p.suffix in SITE_TYPES]
    assert len(files) > 10
    for file in files:
        relative = "/" + file.relative_to(dist).as_posix()
        header = client.get(relative).headers["cache-control"]
        if file.suffix == ".woff2":
            assert header == "public, max-age=604800", relative  # the one thing the server already keeps
        else:
            assert header == "no-cache", relative  # asked again each time, answered by a 304
    for path in STAGE_FILES:
        assert "max-age" not in client.get(path).headers["cache-control"], path
    assert "max-age" not in client.get("/").headers["cache-control"]


def test_the_stage_is_reached_by_relative_addresses_so_a_pages_sub_path_works(
    served: tuple[TestClient, Path],
) -> None:
    client, dist = served
    page = client.get("/").text
    section = re.search(r'<section[^>]*id="stage"[^>]*>', page)
    assert section, "the built page has no #stage section"
    found = dict(re.findall(r'data-(css|js|stage|script|scene|glossary)="([^"]*)"', section.group(0)))
    assert set(found) == {"css", "js", "stage", "script", "scene", "glossary"}
    for name, address in found.items():
        # GitHub Pages serves a project site under /<repository>/, so a path that starts with a slash would miss it
        assert address and not address.startswith("/") and "://" not in address, (name, address)
        assert (dist / address).is_file(), (name, address)
    assert re.search(r'src="stage-loader\.js"', page)


def test_the_dockerfile_and_the_pages_workflow_keep_the_stage_on() -> None:
    dockerfile = (ROOT / "deploy" / "showcase.Dockerfile").read_text(encoding="utf-8")
    lines = [line for line in dockerfile.splitlines() if not line.lstrip().startswith("#")]
    code = "\n".join(lines)
    assert not [
        line for line in lines if re.match(r"\s*(COPY|ADD)\b.*\bdemo\b", line)
    ]  # the image has no demo folder
    assert "--no-stage" not in code and "scripts/build_site.py --release" in code
    assert re.search(r"COPY site \./site", code) and re.search(r"COPY scripts \./scripts", code)
    ignored = [line.strip() for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()]
    assert not [line for line in ignored if re.match(r"/?site(/|/data|/data/.*|/src.*)?$|.*stage.*", line)]
    workflow = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "--no-stage" not in workflow and "python scripts/build_site.py --release" in workflow
    assert "healthCheckPath: /healthz" in (ROOT / "render.yaml").read_text(encoding="utf-8")
