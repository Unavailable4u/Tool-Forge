"""The Partners page: recorded second opinions, and the one live thing the public demo does (a Wellknown search).

The search never connects anywhere here: a stand-in transport answers. What these tests protect is the promises of the page: the key stays on
the server, the status is the client's own and never a guess, a visitor cannot spend the shared allowance without limit, and everything a
partner wrote is data.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_showcase import PUBLIC, client_for, demo_headers, make_data, make_site

from toolforge.config import Settings
from toolforge.partners.http import HttpReply, PartnerUnavailable
from toolforge.partners.wellknown import WellknownClient
from toolforge.showcase.app import (
    MAX_DEMO_QUERY,
    WELLKNOWN_PATH,
    Allowance,
    Showcase,
    ShowcaseApp,
    build_showcase,
)

KEY = "wk-secret-key-0123456789abcdef"
SEARCH_URL = "https://index.example.org/api/search"
STATIC = Path(__file__).resolve().parents[1] / "src" / "toolforge" / "dashboard" / "static"

REPLY = {
    "results": [
        {
            "id": "ag_1",
            "name": "doc.page PDF Extraction",
            "kind": "mcp_server",
            "summary": "Extract PDFs to Markdown. <img src=x onerror=alert(1)>",
            "publisherName": "page.doc",
            "primaryEndpointUrl": "https://example.com/mcp",
            "status": "live",
            "claimVerified": True,
        },
        {
            "id": "ag_2",
            "name": "Script",
            "kind": "skill",
            "summary": "x",
            "primaryEndpointUrl": "javascript:alert(1)",
        },
    ]
}


class Stand:
    """A `JsonTransport` that remembers what it was sent and answers as scripted."""

    def __init__(self, reply: HttpReply | Exception) -> None:
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    def request_json(self, method, url, headers, payload, timeout_s) -> HttpReply:
        self.calls.append({"method": method, "url": url, "headers": headers})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def answer(body: Any, status: int = 200) -> HttpReply:
    return HttpReply(status, json.dumps(body).encode())


def build(tmp_path: Path, stand: Stand | None, **settings: Any) -> Showcase:
    client = WellknownClient(SEARCH_URL, KEY, transport=stand) if stand is not None else None
    return build_showcase(
        Settings(home=tmp_path / "unused-home", **settings),
        site=make_site(tmp_path),
        port=8080,
        data=make_data(tmp_path),
        wellknown=client,
    )


@pytest.fixture
def served(tmp_path: Path):
    stand = Stand(answer(REPLY))
    built = build(tmp_path, stand)
    yield built, stand
    built.close()


def search(client: TestClient, q: str, **extra: Any) -> Any:
    return client.get(WELLKNOWN_PATH, params={"q": q}, **extra)


# --- the live search -----------------------------------------------------------------------------------------------------------


def test_a_search_returns_what_the_index_listed_and_says_it_is_live(served) -> None:
    built, stand = served
    res = search(client_for(built), "pdf to text")
    body = res.json()
    assert res.status_code == 200 and res.headers["content-type"] == "application/json"
    assert body["status"] == "ok" and body["source"] == "live" and body["query"] == "pdf to text"
    assert [c["name"] for c in body["candidates"]] == ["doc.page PDF Extraction", "Script"]
    assert body["candidates"][0]["url"] == "https://example.com/mcp"
    assert body["candidates"][1]["url"] is None, "a javascript: address is never kept"
    assert "q=pdf+to+text" in stand.calls[0]["url"] and stand.calls[0]["url"].endswith("limit=5")


def test_the_key_goes_to_the_index_and_to_nobody_else(served) -> None:
    built, stand = served
    client = client_for(built)
    res = search(client, "pdf")
    assert stand.calls[0]["headers"] == {"Authorization": f"Bearer {KEY}"}
    assert KEY not in res.text and KEY not in json.dumps(dict(res.headers))
    assert KEY not in client.get("/demo/config").text
    assert KEY not in repr(built.app) and KEY not in repr(built)


@pytest.mark.parametrize(
    ("reply", "status"),
    [
        (PartnerUnavailable("timed out"), "unavailable"),
        (answer({}, status=401), "unavailable"),
        (answer({}, status=429), "unavailable"),
        (answer("not a list"), "bad_reply"),
    ],
)
def test_the_status_is_the_clients_own_and_never_a_guess(tmp_path: Path, reply: Any, status: str) -> None:
    built = build(tmp_path, Stand(reply))
    try:
        body = search(client_for(built), "pdf").json()
    finally:
        built.close()
    assert body["status"] == status and body["candidates"] == [] and body["note"]


def test_an_empty_answer_is_ok_with_nothing_listed(tmp_path: Path) -> None:
    built = build(tmp_path, Stand(answer({"results": []})))
    try:
        body = search(client_for(built), "zzzz").json()
    finally:
        built.close()
    assert body["status"] == "ok" and body["candidates"] == []


def test_without_a_search_url_it_says_nothing_was_asked(tmp_path: Path) -> None:
    built = build(tmp_path, None)  # nothing is switched on in the settings either
    try:
        res = search(client_for(built), "pdf")
    finally:
        built.close()
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "not_configured" and body["candidates"] == []
    assert "TOOLFORGE_WELLKNOWN_BASE_URL" in body["note"]


def test_a_client_is_made_from_the_settings_only_when_both_are_set(tmp_path: Path) -> None:
    on = Settings(
        home=tmp_path / "h", wellknown_enabled=True, wellknown_base_url=SEARCH_URL, wellknown_api_key=KEY
    )
    site, data = make_site(tmp_path), make_data(tmp_path)
    for settings, expect in ((on, True), (on.model_copy(update={"wellknown_enabled": False}), False)):
        built = build_showcase(settings, site=site, port=8080, data=data)
        try:
            assert (built.app._wellknown is not None) is expect
            assert KEY not in repr(built.app._wellknown)
        finally:
            built.close()


def test_a_secret_shaped_query_is_refused_before_anything_is_sent(served) -> None:
    built, stand = served
    body = search(client_for(built), "token AKIAIOSFODNN7EXAMPLE").json()
    assert body["status"] == "refused" and stand.calls == []
    assert "AKIAIOSFODNN7EXAMPLE" not in body["note"]


@pytest.mark.parametrize("q", ["", "   "])
def test_an_empty_query_is_refused(served, q: str) -> None:
    built, stand = served
    res = search(client_for(built), q)
    assert res.status_code == 400 and res.json()["status"] == "refused" and stand.calls == []


def test_a_long_query_is_refused_and_a_missing_or_repeated_one_too(served) -> None:
    built, stand = served
    client = client_for(built)
    long = search(client, "a" * (MAX_DEMO_QUERY + 1))
    assert long.status_code == 400 and long.json()["status"] == "refused"
    assert client.get(WELLKNOWN_PATH).status_code == 400
    assert client.get(WELLKNOWN_PATH + "?q=a&q=b").status_code == 400
    assert stand.calls == [], "none of those reached the index"
    assert search(client, "a" * MAX_DEMO_QUERY).status_code == 200
    assert client.get(WELLKNOWN_PATH + "?q=%ff%fe").status_code == 200  # bad UTF-8 is data, not a crash
    assert len(stand.calls) == 2


def test_only_a_read_is_accepted_and_nothing_is_cached(served) -> None:
    built, _ = served
    client = client_for(built)
    assert client.post(WELLKNOWN_PATH, json={"q": "x"}).status_code == 405
    res = search(client, "pdf")
    assert res.headers["cache-control"] == "no-store"
    assert "sandbox" in res.headers["content-security-policy"]
    assert client.head(WELLKNOWN_PATH + "?q=pdf").content == b""


def test_a_public_host_answers_its_own_name_only(tmp_path: Path) -> None:
    built = build(tmp_path, Stand(answer(REPLY)), showcase_public_host=PUBLIC)
    try:
        assert search(client_for(built, f"https://{PUBLIC}"), "pdf").status_code == 200
        assert search(client_for(built, "https://evil.example"), "pdf").status_code in (400, 403, 421)
        hostile = search(
            client_for(built, f"https://{PUBLIC}"), "pdf", headers={"Origin": "https://evil.example"}
        )
        assert hostile.status_code in (400, 403)
    finally:
        built.close()


# --- the allowance -------------------------------------------------------------------------------------------------------------


def test_one_caller_cannot_use_more_than_its_share() -> None:
    now = [0.0]
    allowance = Allowance(per_caller=3, overall=100, window_s=60, clock=lambda: now[0])
    assert [allowance.take("a") for _ in range(3)] == [None, None, None]
    wait = allowance.take("a")
    assert wait is not None and 1 <= wait <= 61
    assert allowance.take("b") is None, "another caller is not held back by the first"
    now[0] = 61.0
    assert allowance.take("a") is None, "the window moves on"


def test_all_callers_together_have_a_ceiling() -> None:
    now = [0.0]
    allowance = Allowance(per_caller=10, overall=4, window_s=60, clock=lambda: now[0])
    assert [allowance.take(str(i)) for i in range(4)] == [None] * 4
    assert allowance.take("new") is not None
    now[0] = 60.5
    assert allowance.take("new") is None


def test_a_refused_take_is_not_counted_and_old_callers_are_forgotten() -> None:
    now = [0.0]
    allowance = Allowance(per_caller=1, overall=100, window_s=10, clock=lambda: now[0])
    assert allowance.take("a") is None
    for _ in range(5):
        assert allowance.take("a") is not None  # asking again does not extend the wait
    now[0] = 10.5
    assert allowance.take("a") is None
    now[0] = 100.0
    allowance.take("b")
    assert set(allowance._seen) == {"b"}


def test_the_route_answers_429_with_a_wait_and_does_not_ask_the_index(tmp_path: Path) -> None:
    stand = Stand(answer(REPLY))
    built = build(tmp_path, stand)
    try:
        built.app._allowance = Allowance(per_caller=1, overall=10)
        client = client_for(built)
        assert search(client, "pdf").status_code == 200
        res = search(client, "pdf again")
        assert res.status_code == 429 and res.json()["status"] == "rate_limited"
        assert int(res.headers["retry-after"]) >= 1 and len(stand.calls) == 1
    finally:
        built.close()


# --- the recorded second opinions ----------------------------------------------------------------------------------------------


def test_the_recorded_second_opinions_are_listed_with_a_link_only_for_what_exists(tmp_path: Path) -> None:
    data = make_data(tmp_path)
    folder = data / "corroboration"
    (folder / "gone_tool@2.0.0.json").write_text(
        json.dumps(
            {
                "provider": "boxlite",
                "status": "agreed",
                "summary": "same result",
                "hints": ["sandcovery was tried first and did not check it: it could not be reached"],
                "checked_at": "2026-12-13T07:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    (folder / "broken@1.0.0.json").write_text("{not json", encoding="utf-8")
    (folder / "odd@1.0.0.json").write_text(json.dumps({"status": "maybe"}), encoding="utf-8")
    (folder / "not a ref.json").write_text(json.dumps({"status": "agreed"}), encoding="utf-8")
    built = build_showcase(Settings(home=tmp_path / "h"), site=make_site(tmp_path), port=8080, data=data)
    try:
        client = client_for(built)
        body = client.get("/api/second-opinions", headers=demo_headers(client)).json()
    finally:
        built.close()
    assert body["count"] == 2
    first, second = body["second_opinions"]
    assert (first["ref"], first["provider"], first["took_over_from"], first["in_registry"]) == (
        "gone_tool@2.0.0",
        "boxlite",
        "sandcovery",
        False,
    ), "newest first; the takeover is read from the saved hint"
    assert (second["ref"], second["took_over_from"], second["in_registry"]) == ("my_tool@0.1.0", None, True)


def test_the_list_needs_a_token_and_is_clean_text(tmp_path: Path) -> None:
    data = make_data(tmp_path)
    (data / "corroboration" / "my_tool@0.1.0.json").write_text(
        json.dumps(
            {
                "provider": "x" * 400,
                "status": "agreed",
                "summary": "\x1b[31mred\x1b[0m " + "y" * 900,
                "hints": ["h"] * 20,
                "checked_at": "now",
            }
        ),
        encoding="utf-8",
    )
    built = build_showcase(Settings(home=tmp_path / "h"), site=make_site(tmp_path), port=8080, data=data)
    try:
        client = client_for(built)
        assert client.get("/api/second-opinions").status_code == 401
        row = client.get("/api/second-opinions", headers=demo_headers(client)).json()["second_opinions"][0]
    finally:
        built.close()
    assert len(row["provider"]) <= 40 and len(row["summary"]) <= 300 and len(row["hints"]) <= 5
    assert "\x1b" not in json.dumps(row)


def test_a_data_folder_with_no_second_opinions_lists_none(tmp_path: Path) -> None:
    data = make_data(tmp_path)
    shutil.rmtree(data / "corroboration")
    built = build_showcase(Settings(home=tmp_path / "h"), site=make_site(tmp_path), port=8080, data=data)
    try:
        client = client_for(built)
        body = client.get("/api/second-opinions", headers=demo_headers(client)).json()
    finally:
        built.close()
    assert body == {"second_opinions": [], "count": 0}


# --- the page ------------------------------------------------------------------------------------------------------------------


def test_the_page_has_a_partners_link_and_a_route_for_it() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert re.search(r'href="#/partners" data-route="partners"', html)
    assert "section === 'partners'" in js and "async function viewPartners" in js


def test_the_page_labels_recorded_and_live_and_shows_an_address_as_text() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "badge('recorded'" in js and "badge('live'" in js
    listing = js[js.index("function listing(") : js.index("function searchResult(")]
    assert "href" not in listing and "link(" not in listing, "a third party's address is shown, never linked"
    assert "if (demo) parts.push(searchBox())" in js, (
        "the search box exists only where the server holds the key"
    )
    assert "/demo/wellknown?q=" in js and "credentials: 'omit'" in js


def test_the_page_limit_is_the_servers_limit() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert f"const MAX_SEARCH = {MAX_DEMO_QUERY};" in js


def test_the_showcase_app_takes_no_search_by_default(tmp_path: Path) -> None:
    built = build_showcase(
        Settings(home=tmp_path / "h"), site=make_site(tmp_path), port=8080, data=make_data(tmp_path)
    )
    try:
        assert isinstance(built.app, ShowcaseApp) and built.app._wellknown is None
    finally:
        built.close()
