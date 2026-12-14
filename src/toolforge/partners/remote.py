"""A `SandboxRunner` for a remote sandbox provider (Sandcovery, BoxLite Cloud, or any service that can create a box, write a file, run a command).

ToolForge's own runner (`MiniLockerRunner`) stays the one that runs tools for real: it is the only one that enforces an egress allowlist, plants
decoy credentials and writes the hash-chained ledger. This runner is a second opinion. It runs the package's own tests and examples (gate G3) in an
independent provider, so a tool is checked in two places that share no kernel, no image and no configuration.

The rule that keeps it honest: **it refuses what it cannot enforce.** A spec that asks for an egress allowlist, a brokered credential or decoys is
refused with `SandboxUnavailable`, and a spec that asks for no network is refused unless the backend says it provides none. Nothing is silently
weaker than what was asked. The audit it returns says `hardening` and `measured` were not measured by ToolForge, never that nothing happened.

A provider is a `RemoteBackend`: four calls and one flag. The vendor-specific code lives in the backend and nowhere else.
"""

from __future__ import annotations

import io
import posixpath
import tarfile
import threading
from typing import Protocol

from toolforge.errors import SandboxError, SandboxUnavailable
from toolforge.sandbox.base import (
    WORKSPACE,
    AuditSummary,
    ContextHandle,
    RunOutput,
    SandboxSpec,
    check_run_args,
    normalize_path,
)

MAX_THAW_BYTES = 32 * 1024 * 1024
NOT_MEASURED = "a remote sandbox: ToolForge did not measure its hardening, egress or file changes"


class RemoteBackend(Protocol):
    name: str
    no_network: bool  # True only when the provider documents that a box it creates has no outbound network

    def create(self, *, memory_mb: int, timeout_s: int, label: str) -> str: ...
    def write(self, box: str, path: str, data: bytes) -> None: ...
    def exec(self, box: str, argv: list[str], timeout_s: int, max_out: int) -> RunOutput: ...
    def destroy(self, box: str) -> None: ...


class RemoteHandle(ContextHandle):
    def __init__(self, backend: RemoteBackend, box: str, spec: SandboxSpec) -> None:
        self._backend = backend
        self._box = box
        self._spec = spec
        self._summary: AuditSummary | None = None
        self._dead = False

    def _usable(self) -> None:
        if self._summary is not None:
            raise SandboxError("the sandbox is closed", hint="open a new one")
        if self._dead:
            raise SandboxError("the sandbox was killed by a timeout", hint="open a new one")

    def put(self, path: str, data: bytes) -> None:
        self._usable()
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("data must be bytes")
        self._backend.write(self._box, normalize_path(path), bytes(data))

    def run(self, argv: list[str], timeout_s: int, max_out: int) -> RunOutput:
        self._usable()
        args = check_run_args(argv, timeout_s, max_out)
        result = self._backend.exec(self._box, args, timeout_s, max_out)
        if result.timed_out:
            self._dead = True  # a real container is gone after a timeout; so is this one
        return RunOutput(
            result.exit_code, result.stdout[:max_out], result.stderr[:65536], result.timed_out,
            result.truncated or len(result.stdout) > max_out,
        )  # fmt: skip

    def freeze(self) -> bytes:
        raise SandboxError(
            "a remote sandbox cannot be frozen", hint="session tools run only in the local MiniLocker sandbox"
        )

    def thaw(self, blob: bytes) -> None:
        """Unpack a gzipped tar of plain files into /workspace, one `put` per file. Anything else is refused."""
        self._usable()
        if not isinstance(blob, (bytes, bytearray)) or not blob:
            raise SandboxError("thaw needs the bytes that freeze returned")
        files: dict[str, bytes] = {}
        total = 0
        try:
            with tarfile.open(fileobj=io.BytesIO(bytes(blob)), mode="r:gz") as tar:
                for member in tar.getmembers():
                    name = posixpath.normpath(member.name)
                    if member.isdir():
                        continue
                    if not member.isreg() or name.startswith(("/", "..")):
                        raise SandboxError(
                            f"unsupported or unsafe entry in the snapshot: {member.name[:80]!r}"
                        )
                    total += member.size
                    if total > MAX_THAW_BYTES:
                        raise SandboxError("the snapshot is larger than a remote sandbox accepts")
                    extracted = tar.extractfile(member)
                    files[posixpath.join(WORKSPACE, name)] = extracted.read() if extracted else b""
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise SandboxError(f"could not restore the snapshot: {type(exc).__name__}") from exc
        for path, data in files.items():
            self._backend.write(self._box, path, data)

    def events(self) -> list[dict]:
        return []

    def close(self) -> AuditSummary:
        if self._summary is None:
            destroyed = True
            try:
                self._backend.destroy(self._box)
            except Exception:  # noqa: BLE001 (a provider's failure on cleanup is reported as destroyed=False, never raised)
                destroyed = False
            self._summary = AuditSummary(
                hardening={},
                measured={"incomplete": [NOT_MEASURED], "provider": self._backend.name},
                decoy_events=[],
                egress_attempts=[],
                ledger_path=None,
                destroyed=destroyed,
            )
        return self._summary


class RemoteRunner:
    """Opens boxes at a provider. Safe to use from several threads."""

    def __init__(self, backend: RemoteBackend, *, max_open: int = 2) -> None:
        self._backend = backend
        self._slots = threading.BoundedSemaphore(max_open)

    def open(self, spec: SandboxSpec) -> RemoteHandle:
        if not isinstance(spec, SandboxSpec):
            raise TypeError("open() takes a SandboxSpec")
        refused = self._refusal(spec)
        if refused:
            raise SandboxUnavailable(refused, hint="this run belongs in the local MiniLocker sandbox")
        if not self._slots.acquire(blocking=False):
            raise SandboxUnavailable("too many remote sandboxes are open", hint="try again in a moment")
        try:
            box = self._backend.create(memory_mb=spec.memory_mb, timeout_s=900, label=spec.label)
        except Exception as exc:
            self._slots.release()
            why = str(exc) if isinstance(exc, SandboxError) else type(exc).__name__
            raise SandboxUnavailable(f"{self._backend.name} could not open a sandbox ({why})") from exc
        handle = RemoteHandle(self._backend, box, spec)
        original_close = handle.close

        def close() -> AuditSummary:
            first = handle._summary is None
            summary = original_close()
            if first:
                self._slots.release()
            return summary

        handle.close = close  # type: ignore[method-assign]
        return handle

    def _refusal(self, spec: SandboxSpec) -> str | None:
        if spec.network != "none":
            return f"{self._backend.name} cannot enforce an egress allowlist, so a run that needs network is refused"
        if spec.broker:
            return f"{self._backend.name} has no credential broker, so a run that needs one is refused"
        if spec.decoys:
            return f"{self._backend.name} cannot plant or watch decoy credentials, so a containment run is refused"
        if not self._backend.no_network:
            return f"{self._backend.name} does not document a no-network box, so a run that asks for none is refused"
        return None
