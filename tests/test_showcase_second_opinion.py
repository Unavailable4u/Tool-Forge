"""The public demo's live second opinion: what a visitor can start, what they cannot choose, and what limits the spending.

No provider is contacted: `tests/local_sandbox.py` stands in for a partner's sandbox and runs the REAL in-sandbox harness on the committed
demo data (`showcase-data/`, this project's own code). The simulated outage goes through the real Sandcovery client, whose stand-in transport
is the thing under test.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from local_sandbox import LocalRunner
from test_showcase import PUBLIC, client_for, make_data, make_site

from toolforge.config import Settings
from toolforge.errors import ConfigError
from toolforge.partners.sandcovery import UrllibTransport
from toolforge.showcase.app import (
    MAX_BODY,
    SECOND_OPINION_PATH,
    Allowance,
    Showcase,
    build_showcase,
    same_origin,
)
from toolforge.showcase.second_opinion import DAILY_CAP, DEMO_TOOL, make_runners

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the harness runs in a Linux container")

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "showcase-data"
STATIC = ROOT / "src" / "toolforge" / "dashboard" / "static"
SANDCOVERY_KEY = "sk-sandcovery-0123456789abcdef"
BOXLITE_KEY = "blk-boxlite-0123456789abcdef"
ORIGIN = {"Origin": "http://127.0.0.1:8080"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("a test tried to reach a partner")

    monkeypatch.setattr(UrllibTransport, "request", refuse)


def build(tmp_path: Path, *, data: Path = DATA, **settings: Any) -> Showcase:
    return build_showcase(
        Settings(home=tmp_path / "unused-home", **settings),
        site=make_site(tmp_path),
        port=8080,
        data=data,
    )


class Partners:
    """Stands in for `make_runners`: local sandboxes where a partner's would be, and a record of what was asked."""

    def __init__(self) -> None:
        self.asked: list[bool] = []
        self.local = LocalRunner()

    def __call__(self, settings: Settings, simulate_outage: bool):
        self.asked.append(simulate_outage)
        first = make_runners(settings, True)[0] if simulate_outage else self.local
        return first, ("boxlite", self.local)


@pytest.fixture
def partners():
    stand = Partners()
    yield stand
    stand.local.cleanup()


@pytest.fixture
def served(tmp_path: Path, partners: Partners):
    built = build(tmp_path, sandcovery_api_key=SANDCOVERY_KEY, boxlite_api_key=BOXLITE_KEY)
    built.app._second_opinion._runners = partners
    yield built
    built.close()


def run(client: TestClient, body: Any = None, **extra: Any) -> Any:
    extra.setdefault("headers", ORIGIN)
    return client.post(SECOND_OPINION_PATH, json={} if body is None else body, **extra)


def digest(folder: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.glob("*.json"))}


# --- a run ---------------------------------------------------------------------------------------------------------------------


def test_the_page_is_told_what_would_run_and_nothing_runs(served: Showcase, partners: Partners) -> None:
    info = client_for(served).get(SECOND_OPINION_PATH).json()
    assert info["available"] and info["outage_available"] and not info["running"]
    assert info["tool"].startswith(DEMO_TOOL + "@")
    assert info["left_today"] == info["daily_cap"] == DAILY_CAP
    assert partners.asked == []


def test_a_run_checks_the_fixed_tool_and_saves_nothing(served: Showcase, partners: Partners) -> None:
    saved = served.dashboard.settings.home / "corroboration"
    before, source = digest(saved), digest(DATA / "corroboration")
    res = run(client_for(served))
    body = res.json()
    assert res.status_code == 200 and res.headers["cache-control"] == "no-store"
    assert body["status"] == "agreed", body
    assert body["source"] == "live" and body["provider"] == "sandcovery" and body["ref"].startswith(DEMO_TOOL)
    assert body["took_over_from"] is None and body["simulated_outage"] is False
    assert body["tests_passed"] == body["tests_ran"] > 0 and body["checked_at"]
    assert [s.network for s in partners.local.specs] == ["none"]
    assert digest(saved) == before and digest(DATA / "corroboration") == source


def test_a_simulated_outage_is_taken_over_by_boxlite_and_labelled(
    served: Showcase, partners: Partners
) -> None:
    body = run(client_for(served), {"simulate_outage": True}).json()
    assert body["status"] == "agreed", body
    assert body["provider"] == "boxlite" and body["took_over_from"] == "sandcovery"
    assert body["simulated_outage"] is True
    assert body["hints"][0].startswith("sandcovery was tried first and did not check it")
    assert "simulated outage" in body["hints"][0]


def test_the_keys_are_in_no_reply(served: Showcase) -> None:
    client = client_for(served)
    replies = [client.get(SECOND_OPINION_PATH), run(client, {"simulate_outage": True}), run(client)]
    for res in replies:
        for key in (SANDCOVERY_KEY, BOXLITE_KEY):
            assert key not in res.text and key not in json.dumps(dict(res.headers))
    assert SANDCOVERY_KEY not in repr(served.app._second_opinion)


# --- what a visitor cannot do ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"tool": "other_tool"},
        {"simulate_outage": True, "code": "import os"},
        {"simulate_outage": "yes"},
        {"simulate_outage": 1},
        [],
        "x",
    ],
)
def test_only_the_switch_is_accepted(served: Showcase, partners: Partners, body: Any) -> None:
    res = run(client_for(served), body)
    assert res.status_code == 400 and res.json()["status"] == "refused"
    assert partners.asked == []


def test_it_takes_json_and_little_of_it(served: Showcase, partners: Partners) -> None:
    client = client_for(served)
    form = client.post(SECOND_OPINION_PATH, content=b"{}", headers={**ORIGIN, "Content-Type": "text/plain"})
    assert form.status_code == 415
    sent = {**ORIGIN, "Content-Type": "application/json"}
    assert client.post(SECOND_OPINION_PATH, content=b"{not json", headers=sent).status_code == 400
    assert client.post(SECOND_OPINION_PATH, content=b"[" * 200, headers=sent).status_code == 400
    assert client.post(SECOND_OPINION_PATH, content=b" " * (MAX_BODY + 1), headers=sent).status_code == 413
    for method in ("PUT", "DELETE", "PATCH", "OPTIONS"):
        assert client.request(method, SECOND_OPINION_PATH, headers=ORIGIN).status_code == 405, method
    assert partners.asked == []


@pytest.mark.parametrize(
    "origin",
    [None, "null", "https://evil.example", "http://localhost:3000", "http://127.0.0.1:9999"],
)
def test_a_run_starts_only_from_this_sites_own_page(
    served: Showcase, partners: Partners, origin: str | None
) -> None:
    res = run(client_for(served), headers={"Origin": origin} if origin else {})
    assert res.status_code == 403
    assert partners.asked == []


def test_a_public_host_takes_its_own_https_page(tmp_path: Path, partners: Partners) -> None:
    built = build(tmp_path, showcase_public_host=PUBLIC, sandcovery_api_key=SANDCOVERY_KEY)
    built.app._second_opinion._runners = partners
    try:
        client = client_for(built, f"https://{PUBLIC}")
        assert run(client, headers={"Origin": "http://127.0.0.1:8080"}).status_code == 403
        assert run(client, headers={"Origin": f"https://{PUBLIC}"}).json()["status"] == "agreed"
    finally:
        built.close()


def test_same_origin_wants_exactly_one_header_of_each() -> None:
    host, origin = (b"host", b"a.example"), (b"origin", b"https://a.example")
    assert same_origin([host, origin])
    assert not same_origin([host, origin, origin])
    assert not same_origin([origin])
    assert not same_origin([host, (b"origin", b"a.example")])


# --- the limits -----------------------------------------------------------------------------------------------------------------


def test_a_second_click_inside_the_cooldown_is_refused(served: Showcase, partners: Partners) -> None:
    client = client_for(served)
    assert run(client).status_code == 200
    res = run(client, {"simulate_outage": True})
    assert res.status_code == 429 and res.json()["status"] == "rate_limited"
    assert int(res.headers["retry-after"]) >= 1 and partners.asked == [False]


def test_one_run_at_a_time(served: Showcase, partners: Partners) -> None:
    live = served.app._second_opinion
    assert live.start(False) == (200, {}, None)  # a run that has not ended
    res = run(client_for(served))
    assert res.status_code == 409 and res.json()["status"] == "busy"
    assert client_for(served).get(SECOND_OPINION_PATH).json()["running"] is True
    assert partners.asked == []


def test_the_daily_cap_counts_every_start_and_the_window_moves_on(served: Showcase) -> None:
    now = [0.0]
    live = served.app._second_opinion
    live._cooldown = Allowance(per_caller=1, overall=1, window_s=1, clock=lambda: now[0])
    live._daily = Allowance(per_caller=2, overall=2, window_s=100, clock=lambda: now[0])
    client = client_for(served)
    for expected_left in (1, 0):
        assert run(client).status_code == 200
        assert client.get(SECOND_OPINION_PATH).json()["left_today"] == expected_left
        now[0] += 2
    res = run(client)
    assert res.status_code == 429 and "24 hours" in res.json()["note"]
    assert client.get(SECOND_OPINION_PATH).json()["running"] is False
    now[0] = 101.0
    assert run(client).status_code == 200


@pytest.mark.parametrize(
    ("error", "shown"),
    [
        (ConfigError("unknown remote provider"), "unknown remote provider"),
        (RuntimeError(f"boom {SANDCOVERY_KEY}"), "the run failed on this server"),
    ],
)
def test_a_run_that_breaks_says_so_and_frees_the_slot(served: Showcase, error: Exception, shown: str) -> None:
    def broken(_settings: Settings, _outage: bool):
        raise error

    served.app._second_opinion._runners = broken
    res = run(client_for(served))
    assert res.json()["status"] == "error" and shown in res.json()["note"]
    assert SANDCOVERY_KEY not in res.text
    assert client_for(served).get(SECOND_OPINION_PATH).json()["running"] is False


# --- a server that cannot do it ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("keys", [{}, {"boxlite_api_key": BOXLITE_KEY}])
def test_without_a_sandcovery_key_nothing_is_offered(tmp_path: Path, keys: dict[str, str]) -> None:
    built = build(tmp_path, **keys)
    try:
        client = client_for(built)
        info = client.get(SECOND_OPINION_PATH).json()
        assert info["available"] is False and info["outage_available"] is False
        assert "TOOLFORGE_SANDCOVERY_API_KEY" in info["note"]
        body = run(client).json()
        assert body["status"] == "not_configured" and "provider" not in body
    finally:
        built.close()


def test_without_a_boxlite_key_the_outage_is_not_offered(tmp_path: Path) -> None:
    built = build(tmp_path, sandcovery_api_key=SANDCOVERY_KEY)
    try:
        client = client_for(built)
        info = client.get(SECOND_OPINION_PATH).json()
        assert info["available"] is True and info["outage_available"] is False
        assert run(client, {"simulate_outage": True}).json()["status"] == "not_configured"
        assert client.get(SECOND_OPINION_PATH).json()["left_today"] == DAILY_CAP, "a refusal costs nothing"
    finally:
        built.close()


def test_without_the_tool_nothing_is_offered(tmp_path: Path) -> None:
    built = build(tmp_path, data=make_data(tmp_path), sandcovery_api_key=SANDCOVERY_KEY)
    try:
        info = client_for(built).get(SECOND_OPINION_PATH).json()
        assert info["available"] is False and info["tool"] is None and DEMO_TOOL in info["note"]
    finally:
        built.close()


def test_the_real_runners_are_sandcovery_then_boxlite(tmp_path: Path) -> None:
    settings = Settings(
        home=tmp_path,
        sandcovery_api_key=SANDCOVERY_KEY,
        boxlite_api_key=BOXLITE_KEY,
        remote_provider="boxlite",  # what the operator set does not reorder the demo
    )
    first, backup = make_runners(settings, False)
    assert first._backend.name == "sandcovery" and backup[0] == "boxlite" == backup[1]._backend.name
    alone, none = make_runners(settings.model_copy(update={"boxlite_api_key": None}), False)
    assert alone._backend.name == "sandcovery" and none is None


# --- the page -------------------------------------------------------------------------------------------------------------------


def test_the_button_exists_only_on_the_demo_and_sends_only_the_switch() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "if (demo) parts.push(liveRun());" in js
    assert "JSON.stringify({ simulate_outage: outage.checked })" in js
    assert "referrerPolicy: 'same-origin'" in js, "or a browser may send Origin: null, which is refused"
    assert "badge('simulated outage'" in js and "Not saved" in js
