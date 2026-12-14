"""The public demo server: what a visitor can reach, what they cannot change, and what is never published."""

from __future__ import annotations

import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from dashboard_helpers import NETWORK, make_dashboard, submit
from fastapi.testclient import TestClient
from operators_helpers import fill, mutating_routes
from site_helpers import build_dist, parse, script

from toolforge.config import Settings
from toolforge.errors import ConfigError
from toolforge.operators import OperatorStore
from toolforge.registry import Registry
from toolforge.showcase.__main__ import choose_port
from toolforge.showcase.app import Showcase, build_showcase, public_host_name, snapshot

PORT = 8080
BASE = f"http://127.0.0.1:{PORT}"
PUBLIC = "demo.example.org"


def make_data(tmp_path: Path) -> Path:
    """A data folder as a developer's own: a registry with a waiting approval, and files that must never leave it."""
    data = tmp_path / "data"
    settings = Settings(home=data)
    with Registry.from_settings(settings) as registry:
        submit(settings, registry)
        submit(settings, registry, name="net_tool", permissions=NETWORK)
    OperatorStore(data).add("owner", "admin")
    (data / "keys").mkdir()
    (data / "keys" / "signing.key").write_text("PRIVATE", encoding="utf-8")
    (data / ".env").write_text("TOOLFORGE_DASHBOARD_TOKEN=secret", encoding="utf-8")
    (data / "corroboration").mkdir()
    (data / "corroboration" / "my_tool@0.1.0.json").write_text(
        json.dumps(
            {"provider": "sandcovery", "status": "agreed", "summary": "same result", "checked_at": "x"}
        ),
        encoding="utf-8",
    )
    return data


def make_site(tmp_path: Path) -> Path:
    site = tmp_path / "site"
    (site / "assets").mkdir(parents=True)
    (site / "index.html").write_text("<!doctype html><title>landing</title>", encoding="utf-8")
    (site / "assets" / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (site / ".hidden.txt").write_text("no", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("no", encoding="utf-8")
    return site


def make_showcase(tmp_path: Path, *, data: Path | None = None, **settings: Any) -> Showcase:
    return build_showcase(
        Settings(home=tmp_path / "unused-home", **settings),
        site=make_site(tmp_path),
        port=PORT,
        data=data if data is not None else make_data(tmp_path),
    )


@pytest.fixture
def showcase(tmp_path: Path):
    built = make_showcase(tmp_path)
    yield built
    built.close()


def client_for(showcase: Showcase, base: str = BASE) -> TestClient:
    return TestClient(showcase.app, base_url=base, raise_server_exceptions=False)


def demo_headers(client: TestClient) -> dict[str, str]:
    config = client.get("/demo/config").json()
    assert config["role"] == "viewer"
    return {"Authorization": f"Bearer {config['token']}"}


def test_the_landing_page_and_the_dashboard_share_one_server(showcase: Showcase) -> None:
    client = client_for(showcase)
    assert "landing" in client.get("/").text
    for path in ("/dashboard", "/dashboard/"):
        page = client.get(path)
        assert page.status_code == 200 and 'id="demo-banner"' in page.text, path
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/assets/favicon.svg").headers["content-type"] == "image/svg+xml"
    head = client.head("/")
    assert head.status_code == 200 and head.content == b""


def test_a_visitor_types_nothing_and_reads_recorded_data(showcase: Showcase) -> None:
    client = client_for(showcase)
    assert client.get("/api/tools").status_code == 401  # the data still needs the token the page fetches
    headers = demo_headers(client)
    names = {t["name"] for t in client.get("/api/tools", headers=headers).json()["tools"]}
    assert names == {"my_tool", "net_tool"}
    opinion = client.get("/api/versions/my_tool/0.1.0", headers=headers).json()["second_opinion"]
    assert opinion["status"] == "agreed" and opinion["provider"] == "sandcovery"
    assert client.get("/api/meta", headers=headers).json()["operator"]["role"] == "viewer"


def test_the_demo_token_changes_nothing(showcase: Showcase) -> None:
    client = client_for(showcase)
    headers = demo_headers(client)
    routes = mutating_routes(showcase.dashboard.app)
    assert len(routes) >= 6
    for route in routes:
        for method in sorted(set(route.methods) - {"HEAD", "OPTIONS"}):
            res = client.request(
                method, fill(route.path), json={"reason": "x", "decision": "approve"}, headers=headers
            )
            assert res.status_code == 403, (method, route.path, res.status_code)
    for path in ("/", "/demo/config", "/assets/favicon.svg"):
        assert client.post(path, json={}).status_code == 405, path
    assert client.get("/metrics", headers=headers).status_code == 404


def test_an_overdue_approval_stays_as_it_was_recorded(tmp_path: Path) -> None:
    data = make_data(tmp_path)
    with sqlite3.connect(data / "registry.sqlite3") as db:
        (document,) = db.execute("SELECT requested_json FROM approvals").fetchone()
        requested = {**json.loads(document), "expires_at": "2000-01-01T00:00:00.000Z"}
        db.execute("UPDATE approvals SET requested_json = ?", (json.dumps(requested),))
    db.close()
    showcase = make_showcase(tmp_path, data=data)
    client = client_for(showcase)
    rows = client.get("/api/approvals", headers=demo_headers(client)).json()["approvals"]
    showcase.close()
    assert [row["status"] for row in rows] == ["pending"]


def test_only_what_the_dashboard_reads_is_copied_and_the_source_is_not_touched(tmp_path: Path) -> None:
    data = make_data(tmp_path)
    before = (data / "operators.json").read_bytes()
    home = tmp_path / "copy"
    assert snapshot(data, home) is True
    copied = {p.name for p in home.iterdir() if not p.name.endswith(("-wal", "-shm"))}
    assert copied <= {"registry.sqlite3", "blobs", "ledgers", "corroboration", "approvals"}
    assert {"registry.sqlite3", "blobs", "corroboration"} <= copied
    showcase = make_showcase(tmp_path, data=data)
    served = showcase.dashboard.settings.home
    assert served != data and not (served / "keys").exists()
    assert [o.name for o in OperatorStore(served).operators()] == ["demo-visitor"]
    showcase.close()
    assert not served.exists(), "the temporary copy is removed"
    assert (data / "operators.json").read_bytes() == before


def test_an_empty_data_folder_still_starts_and_says_so(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    showcase = make_showcase(tmp_path, data=tmp_path / "empty")
    assert showcase.has_data is False
    showcase.close()


@pytest.mark.parametrize(
    "path",
    [
        "/../outside.txt",
        "/%2e%2e/outside.txt",
        "/assets/..%2f..%2foutside.txt",
        "/.hidden.txt",
        "/assets/%5c..%5coutside.txt",
        "/nothing",
    ],
)
def test_nothing_outside_the_website_is_served(showcase: Showcase, path: str) -> None:
    res = client_for(showcase).get(path)
    assert res.status_code == 404 and res.text in ("not found", ""), path


def test_an_admin_token_in_the_environment_stops_the_server(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="TOOLFORGE_DASHBOARD_TOKEN"):
        make_showcase(tmp_path, dashboard_token="an-admin-token")


def test_publishing_needs_the_data_folder_to_be_named(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path / "home", showcase_public_host=PUBLIC)
    with pytest.raises(ConfigError, match="named"):
        build_showcase(settings, site=make_site(tmp_path), port=PORT)


def test_listening_beyond_this_machine_needs_a_public_host_name(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="public host"):
        build_showcase(
            Settings(home=tmp_path / "h"),
            site=make_site(tmp_path),
            port=PORT,
            host="0.0.0.0",  # noqa: S104 (refused)
            data=tmp_path,
        )


def test_a_missing_website_is_named(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not built"):
        build_showcase(Settings(home=tmp_path / "h"), site=tmp_path / "nowhere", port=PORT)


def test_a_public_host_answers_its_own_name_and_no_other(tmp_path: Path) -> None:
    showcase = make_showcase(tmp_path, showcase_public_host=f"https://{PUBLIC}/")
    assert showcase.host == "0.0.0.0"  # noqa: S104 (compared, never bound here)
    client = client_for(showcase, f"https://{PUBLIC}")
    headers = demo_headers(client)
    assert client.get("/dashboard").status_code == 200
    assert client.get("/api/tools", headers={**headers, "Origin": f"https://{PUBLIC}"}).status_code == 200
    assert client.get("/demo/config", headers={"Origin": "https://evil.example"}).status_code == 403
    stranger = client_for(showcase, "http://evil.example")
    for path in ("/", "/demo/config", "/dashboard", "/api/tools"):
        assert stranger.get(path, headers=headers).status_code == 403, path
    assert stranger.get("/healthz").text == "ok"  # a hosting platform's own check
    showcase.close()


@pytest.mark.parametrize("bad", ["a host", "demo.example.org/path", "http://demo.example.org", "-x", "a@b"])
def test_a_public_host_is_a_host_name(bad: str) -> None:
    with pytest.raises(ConfigError):
        public_host_name(bad)


def test_the_port_comes_from_the_flag_then_the_platform() -> None:
    assert choose_port(9000, "10000") == 9000
    assert choose_port(None, "10000") == 10000
    assert choose_port(None, None) == choose_port(None, "") == 8080
    for bad in ("0", "70000", "web"):
        with pytest.raises(ConfigError):
            choose_port(None, bad)


def test_the_token_is_not_logged_or_shown(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    showcase = make_showcase(tmp_path)
    client = client_for(showcase)
    client.get("/api/tools", headers=demo_headers(client))
    client.get("/api/tools", headers={"Authorization": "Bearer wrong"})
    shown = repr(showcase) + repr(showcase.app) + caplog.text
    showcase.close()
    assert showcase.token not in shown


def test_the_landing_page_has_the_dashboard_button_only_when_asked(tmp_path: Path) -> None:
    plain = build_dist(tmp_path, name="plain")
    assert "dashboard" not in [a["href"] for a in parse(plain / "index.html").links]
    out = tmp_path / "beside"
    script("build_site").build(
        out, repo_url="https://github.com/example-owner/toolforge", dashboard_url="dashboard", social=False
    )
    page = parse(out / "index.html")
    assert "dashboard" in [a["href"] for a in page.links] and page.errors == []
    assert "Open the live dashboard" in (out / "index.html").read_text(encoding="utf-8")


def test_a_normal_dashboard_says_there_is_no_demo(tmp_path: Path) -> None:
    with Registry(tmp_path / "home") as registry:
        _, client, _ = make_dashboard(tmp_path, registry)
        res = client.get("/demo/config")
    assert res.status_code == 204 and res.content == b""


def test_a_second_visit_downloads_no_file_again(showcase: Showcase) -> None:
    client = client_for(showcase)
    for path in ("/", "/dashboard", "/static/app.js", "/assets/favicon.svg"):
        first = client.get(path)
        assert first.headers["cache-control"] == "no-cache", path
        again = client.get(path, headers={"If-None-Match": first.headers["etag"]})
        assert again.status_code == 304 and again.content == b"", path
        assert client.get(path, headers={"If-None-Match": 'W/"old"'}).content == first.content, path
    font = client.get("/static/besley.woff2")
    assert (
        font.headers["cache-control"] == "public, max-age=604800" and "content-encoding" not in font.headers
    )


def test_text_is_compressed_for_a_browser_that_asks_and_api_answers_are_never_kept(
    showcase: Showcase,
) -> None:
    client = client_for(showcase)
    packed = client.get("/static/app.js", headers={"Accept-Encoding": "gzip"})
    plain = client.get("/static/app.js", headers={"Accept-Encoding": "identity"})
    assert packed.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
    assert int(packed.headers["content-length"]) < int(plain.headers["content-length"]) / 2
    assert packed.content == plain.content  # the client unpacks it
    assert packed.headers["vary"] == "Accept-Encoding"
    api = client.get("/api/meta", headers={**demo_headers(client), "Accept-Encoding": "gzip"})
    assert api.headers["cache-control"] == "no-store" and "etag" not in api.headers
    assert client.get("/demo/config").headers["cache-control"] == "no-store"
