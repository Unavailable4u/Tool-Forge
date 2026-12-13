"""`RemoteRunner`: it speaks the sandbox protocol, refuses what it cannot enforce and always destroys its box. No provider is contacted."""

from __future__ import annotations

import io
import tarfile

import pytest

from toolforge.errors import SandboxError, SandboxUnavailable
from toolforge.partners.remote import RemoteRunner
from toolforge.sandbox.base import RunOutput, SandboxSpec


class Memory:
    """A backend that keeps files in a dict and answers `exec` from a script."""

    def __init__(self, *, no_network: bool = True, fail_destroy: bool = False) -> None:
        self.name = "memory"
        self.no_network = no_network
        self.fail_destroy = fail_destroy
        self.files: dict[str, bytes] = {}
        self.created = 0
        self.destroyed: list[str] = []
        self.answer = RunOutput(0, b"ok", b"", False, False)

    def create(self, *, memory_mb: int, timeout_s: int, label: str) -> str:
        self.created += 1
        return f"box-{self.created}"

    def write(self, box: str, path: str, data: bytes) -> None:
        self.files[path] = data

    def exec(self, box: str, argv: list[str], timeout_s: int, max_out: int) -> RunOutput:
        return self.answer

    def destroy(self, box: str) -> None:
        if self.fail_destroy:
            raise RuntimeError("provider down")
        self.destroyed.append(box)


def spec(**kw) -> SandboxSpec:
    return SandboxSpec(image="x", network=kw.pop("network", "none"), **kw)


def gz(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def test_put_run_close_destroy_the_box() -> None:
    backend = Memory()
    with RemoteRunner(backend).open(spec()) as handle:
        handle.put("a.txt", b"hi")
        assert backend.files["/workspace/a.txt"] == b"hi"
        assert handle.run(["python", "-V"], 5, 100).stdout == b"ok"
    assert backend.destroyed == ["box-1"]


def test_it_refuses_what_it_cannot_enforce() -> None:
    runner = RemoteRunner(Memory())
    for bad in (spec(network=("pypi.org",)), spec(broker=("svc",)), spec(decoys=True)):
        with pytest.raises(SandboxUnavailable):
            runner.open(bad)
    with pytest.raises(
        SandboxUnavailable
    ):  # a provider that does not document a no-network box cannot honour "none"
        RemoteRunner(Memory(no_network=False)).open(spec())


def test_the_audit_says_not_measured_and_never_claims_nothing_happened() -> None:
    handle = RemoteRunner(Memory()).open(spec())
    audit = handle.close()
    assert audit.hardening == {} and audit.measured["incomplete"] and audit.destroyed is True
    assert audit.decoy_events == [] and audit.ledger_path is None


def test_a_failed_cleanup_is_reported_and_close_is_idempotent() -> None:
    backend = Memory(fail_destroy=True)
    handle = RemoteRunner(backend).open(spec())
    assert handle.close().destroyed is False
    assert handle.close() is handle.close()


def test_the_same_argument_rules_as_every_other_runner() -> None:
    with RemoteRunner(Memory()).open(spec()) as handle:
        with pytest.raises(ValueError):
            handle.put("/etc/passwd", b"x")
        with pytest.raises(ValueError):
            handle.run("python -V", 5, 100)  # type: ignore[arg-type]


def test_a_timeout_kills_the_handle() -> None:
    backend = Memory()
    backend.answer = RunOutput(-9, b"", b"", True, False)
    with RemoteRunner(backend).open(spec()) as handle:
        assert handle.run(["sleep", "9"], 1, 100).timed_out
        with pytest.raises(SandboxError):
            handle.run(["echo"], 1, 100)


def test_thaw_writes_plain_files_and_refuses_unsafe_ones() -> None:
    backend = Memory()
    with RemoteRunner(backend).open(spec()) as handle:
        handle.thaw(gz({"pkg/tool.py": b"print(1)"}))
        assert backend.files["/workspace/pkg/tool.py"] == b"print(1)"
        with pytest.raises(SandboxError):
            handle.thaw(gz({"../evil": b"x"}))
        with pytest.raises(SandboxError):
            handle.thaw(b"not a tar")
        with pytest.raises(SandboxError):
            handle.freeze()


def test_a_closed_box_frees_its_slot() -> None:
    runner = RemoteRunner(Memory(), max_open=1)
    first = runner.open(spec())
    with pytest.raises(SandboxUnavailable):
        runner.open(spec())
    first.close()
    runner.open(spec()).close()
