"""`SandcoveryBackend` against a fake transport: the calls it makes, what it refuses, and that the key stays private. Nothing connects."""

from __future__ import annotations

import json
import urllib.parse

import pytest

from toolforge.config import Settings
from toolforge.errors import ConfigError, SandboxError, SandboxUnavailable
from toolforge.partners import factory
from toolforge.partners.http import HttpReply, PartnerUnavailable
from toolforge.partners.remote import RemoteRunner
from toolforge.partners.sandcovery import SandcoveryBackend
from toolforge.sandbox.base import SandboxSpec

KEY = "ak_test_not_a_real_key"
SPEC = SandboxSpec(image="x", network="none")


def reply(status: int, data: object) -> HttpReply:
    return HttpReply(status, json.dumps(data).encode("utf-8"))


class Api:
    """A stand-in for the REST API. `calls` records (method, path, headers, body)."""

    def __init__(self, *, egress: str = "deny_all", statuses: tuple[str, ...] = ("running",)) -> None:
        self.calls: list[tuple[str, str, dict[str, str], bytes | None]] = []
        self.egress = egress
        self.statuses = list(statuses)
        self.result = {"exit_code": 0, "stdout": "2\n", "stderr": "", "duration_ms": 5}
        self.fail: HttpReply | None = None

    def request(self, method, url, headers, body, timeout_s) -> HttpReply:
        parts = urllib.parse.urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        self.calls.append((method, path, headers, body))
        if self.fail is not None:
            return self.fail
        if path.endswith("/exec"):
            return reply(200, self.result)
        if method in ("PUT", "DELETE"):
            return reply(200, {})
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return reply(201, {"id": "sbx_1", "status": status, "egress": {"mode": self.egress}})

    def commands(self) -> list[str]:
        return [json.loads(body)["command"] for _, path, _, body in self.calls if path.endswith("/exec")]


def backend(api: Api) -> SandcoveryBackend:
    return SandcoveryBackend(
        KEY,
        base_url="https://example.invalid",
        slug="sandcovery/2x4",
        image="python:3.12-slim",
        transport=api,
        sleep=lambda _s: None,
    )


def deleted(api: Api) -> bool:
    return any(method == "DELETE" and path == "/api/v1/sandboxes/sbx_1" for method, path, _, _ in api.calls)


def test_create_asks_for_no_network_and_a_short_life() -> None:
    api = Api(statuses=("creating", "running"))
    assert backend(api).create(memory_mb=512, timeout_s=900, label="t") == "sbx_1"
    method, path, headers, body = api.calls[0]
    assert (method, path) == ("POST", "/api/v1/sandboxes")
    assert headers["Authorization"] == f"Bearer {KEY}"
    sent = json.loads(body)
    assert sent["egress"] == {"mode": "deny_all"} and sent["ttl_seconds"] == 600
    assert api.calls[1][:2] == ("GET", "/api/v1/sandboxes/sbx_1")


@pytest.mark.parametrize("api", [Api(egress="allow_all"), Api(statuses=("failed",))])
def test_a_box_that_is_not_right_is_destroyed_and_refused(api: Api) -> None:
    with pytest.raises(SandboxUnavailable):
        RemoteRunner(backend(api)).open(SPEC)
    assert deleted(api)


def test_write_makes_the_folder_once_and_sends_raw_bytes() -> None:
    api = Api()
    with RemoteRunner(backend(api)).open(SPEC) as handle:
        handle.put("tests/a.py", b"\x00one")
        handle.put("tests/b.py", b"two")
    assert sum("mkdir -p -- /workspace/tests" in c for c in api.commands()) == 1
    writes = [(path, body) for method, path, _, body in api.calls if method == "PUT"]
    assert writes[0] == ("/api/v1/sandboxes/sbx_1/files/content?path=%2Fworkspace%2Ftests%2Fa.py", b"\x00one")
    assert deleted(api)


def test_exec_quotes_the_arguments_and_reports_a_timeout() -> None:
    api = Api()
    box = backend(api)
    assert box.exec("sbx_1", ["python", "-c", "print(1+1); x='a b'"], 5, 100).stdout == b"2\n"
    assert api.commands()[-1].startswith("timeout -k 2 5 python -c ")
    api.result = {"exit_code": 124, "stdout": "", "stderr": "", "duration_ms": 5001}
    assert box.exec("sbx_1", ["sleep", "9"], 5, 100).timed_out


def test_errors_name_the_api_code_and_never_the_key() -> None:
    api = Api()
    api.fail = reply(401, {"error": "unauthorized", "message": f"bad key {KEY}"})
    with pytest.raises(SandboxUnavailable) as caught:
        RemoteRunner(backend(api)).open(SPEC)
    assert "HTTP 401, unauthorized" in str(caught.value) and KEY not in str(caught.value)
    assert KEY not in repr(backend(api))


def test_no_answer_is_a_sandbox_error() -> None:
    class Down:
        def request(self, *args):
            raise PartnerUnavailable("URLError")

    with pytest.raises(SandboxError, match="did not answer"):
        SandcoveryBackend(KEY, base_url="https://example.invalid", slug="s", image="", transport=Down()).exec(
            "b", ["true"], 1, 1
        )


def test_the_factory_needs_a_key() -> None:
    with pytest.raises(ConfigError):
        factory.make_remote_runner(Settings(remote_provider="sandcovery", sandcovery_api_key=None))
    built = factory.make_remote_runner(Settings(remote_provider="sandcovery", sandcovery_api_key=KEY))
    assert isinstance(built, RemoteRunner)
