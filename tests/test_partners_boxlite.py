"""`BoxliteBackend` against a fake transport: the calls it makes, what it refuses, and that the key stays private. Nothing connects."""

from __future__ import annotations

import io
import json
import tarfile
import urllib.parse

import pytest

from toolforge.config import Settings
from toolforge.errors import ConfigError, SandboxError, SandboxUnavailable
from toolforge.partners import factory
from toolforge.partners.boxlite import PREPARE, BoxliteBackend
from toolforge.partners.http import HttpReply, PartnerUnavailable
from toolforge.partners.remote import RemoteRunner
from toolforge.sandbox.base import SandboxSpec

KEY = "blk_test_not_a_real_key"
SPEC = SandboxSpec(image="x", network="none")
BOX = "/v1/org1/boxes/bx_1"


def reply(status: int, data: object = None) -> HttpReply:
    return HttpReply(status, b"" if data is None else json.dumps(data).encode("utf-8"))


class Api:
    """A stand-in for the REST API. `calls` records (method, path, headers, body)."""

    def __init__(
        self, *, mode: str = "disabled", statuses: tuple[str, ...] = ("running",), probe: int = 0
    ) -> None:
        self.calls: list[tuple[str, str, dict[str, str], bytes | None]] = []
        self.mode = mode
        self.statuses = list(statuses)
        self.probe = probe
        self.result = {"exit_code": 0, "stdout": "2\n", "stderr": "", "stdout_truncated": False}
        self.exec_status = 200
        self.busy_deletes = 0
        self.fail: HttpReply | None = None

    def box(self) -> dict[str, object]:
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return {"box_id": "bx_1", "status": status, "network": {"outbound": {"mode": self.mode}}}

    def request(self, method, url, headers, body, timeout_s) -> HttpReply:
        parts = urllib.parse.urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        self.calls.append((method, path, headers, body))
        if self.fail is not None:
            return self.fail
        if path == "/v1/me":
            return reply(200, {"path_prefix": "org1"})
        if path.endswith("/exec"):
            if PREPARE in json.loads(body)["args"]:
                return reply(200, {"exit_code": self.probe, "stdout": "", "stderr": ""})
            return reply(self.exec_status, self.result)
        if method == "PUT":
            return reply(204)
        if method == "DELETE":
            self.busy_deletes -= 1
            return reply(409 if self.busy_deletes >= 0 else 204)
        return reply(201 if method == "POST" and path.endswith("/boxes") else 200, self.box())

    def commands(self) -> list[dict]:
        return [json.loads(body) for _, path, _, body in self.calls if path.endswith("/exec")]


def backend(api: Api) -> BoxliteBackend:
    return BoxliteBackend(KEY, base_url="https://example.invalid", transport=api, sleep=lambda _s: None)


def deleted(api: Api) -> bool:
    return any(method == "DELETE" and path == f"{BOX}?force=true" for method, path, _, _ in api.calls)


def test_create_asks_for_no_network_and_starts_the_box() -> None:
    api = Api(statuses=("configured", "configured", "running"))
    assert backend(api).create(memory_mb=128, timeout_s=900, label="t") == "bx_1"
    assert api.calls[0][:2] == ("GET", "/v1/me")
    method, path, headers, body = api.calls[1]
    assert (method, path) == ("POST", "/v1/org1/boxes")
    assert headers["Authorization"] == f"Bearer {KEY}"
    sent = json.loads(body)
    assert sent["network"] == {"outbound": {"mode": "disabled"}, "inbound": {"mode": "disabled"}}
    assert sent["memory_mib"] == 256 and sent["auto_stop"] == 600 and sent["auto_delete"] == 600
    assert api.calls[2][:2] == ("POST", f"{BOX}/start")
    assert "working_dir" not in api.commands()[0]  # /workspace does not exist yet


@pytest.mark.parametrize(
    "api",
    [Api(mode="enabled"), Api(mode=""), Api(probe=3), Api(probe=4), Api(statuses=("failed",))],
    ids=["network-on", "network-unsaid", "network-reachable", "old-python", "did-not-start"],
)
def test_a_box_that_is_not_right_is_destroyed_and_refused(api: Api) -> None:
    with pytest.raises(SandboxUnavailable):
        RemoteRunner(backend(api)).open(SPEC)
    assert deleted(api)


def test_write_uploads_a_one_file_tar_into_a_folder_made_once() -> None:
    api = Api()
    with RemoteRunner(backend(api)).open(SPEC) as handle:
        handle.put("tests/a.py", b"\x00one")
        handle.put("tests/b.py", b"two")
    assert sum(c["args"][-4:] == ["mkdir", "-p", "--", "/workspace/tests"] for c in api.commands()) == 1
    path, headers, body = [(p, h, b) for m, p, h, b in api.calls if m == "PUT"][0]
    assert path == f"{BOX}/files?path=%2Fworkspace%2Ftests"
    assert headers["Content-Type"] == "application/x-tar"
    with tarfile.open(fileobj=io.BytesIO(body)) as tar:
        assert tar.getnames() == ["a.py"]
        assert tar.extractfile("a.py").read() == b"\x00one"
    assert deleted(api)


def test_exec_is_synchronous_and_reports_both_kinds_of_timeout() -> None:
    api = Api()
    box = backend(api)
    assert box.exec("bx_1", ["python", "-c", "print(1+1)"], 5, 100).stdout == b"2\n"
    sent = api.commands()[-1]
    assert sent["command"] == "timeout" and sent["args"] == ["-k", "2", "5", "python", "-c", "print(1+1)"]
    assert sent["sync"] is True and sent["timeout_seconds"] == 15 and sent["working_dir"] == "/workspace"
    api.result = {"exit_code": 124, "stdout": "", "stderr": ""}
    assert box.exec("bx_1", ["sleep", "9"], 5, 100).timed_out
    api.exec_status, api.result = 408, {"error": {"code": "timeout"}}
    assert box.exec("bx_1", ["sleep", "9"], 5, 100).timed_out


def test_long_output_is_cut_and_marked() -> None:
    api = Api()
    api.result = {"exit_code": 0, "stdout": "abcdef", "stderr": "", "stdout_truncated": False}
    out = backend(api).exec("bx_1", ["true"], 5, 3)
    assert out.stdout == b"abc" and out.truncated


def test_an_asynchronous_answer_is_not_taken_for_a_result() -> None:
    api = Api()
    api.exec_status, api.result = 201, {"execution_id": "e1"}
    with pytest.raises(SandboxError, match="synchronous"):
        backend(api).exec("bx_1", ["true"], 5, 100)


def test_destroy_asks_again_while_the_box_is_busy() -> None:
    api = Api()
    api.busy_deletes = 2
    backend(api).destroy("bx_1")
    assert sum(method == "DELETE" for method, *_ in api.calls) == 3


def test_errors_name_the_api_code_and_never_the_key() -> None:
    api = Api()
    api.fail = reply(403, {"error": {"code": "insufficient_balance", "message": f"key {KEY}"}})
    with pytest.raises(SandboxUnavailable) as caught:
        RemoteRunner(backend(api)).open(SPEC)
    assert "HTTP 403, insufficient_balance" in str(caught.value) and KEY not in str(caught.value)
    assert KEY not in repr(backend(api))


def test_no_answer_is_a_sandbox_error() -> None:
    class Down:
        def request(self, *args):
            raise PartnerUnavailable("URLError")

    with pytest.raises(SandboxError, match="did not answer"):
        BoxliteBackend(KEY, transport=Down()).exec("b", ["true"], 1, 1)


def test_the_factory_needs_a_key() -> None:
    with pytest.raises(ConfigError):
        factory.make_remote_runner(Settings(remote_provider="boxlite", boxlite_api_key=None))
    built = factory.make_remote_runner(Settings(remote_provider="boxlite", boxlite_api_key=KEY))
    assert isinstance(built, RemoteRunner)
