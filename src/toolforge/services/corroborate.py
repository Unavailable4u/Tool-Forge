"""The second opinion: re-run a registered tool's own tests (gate G3) in a sandbox that is not the one that verified it.

A tool is first checked by ToolForge's local gates. `corroborate` checks it again, in a provider that shares no kernel, image or configuration
with the first, and writes down whether the two **agreed**. It never changes a tool's status: it is evidence for the operator, shown next to the
approval, not a gate that can promote or reject.

Its result is one of three words, and the third is not a pass:

* `agreed`      the provider ran the tool's tests and examples and they passed.
* `disagreed`   they ran and something failed there. Look before approving.
* `skipped`     they did not run (no provider, the provider refused the run, or it was unreachable). Nothing was checked.

Mutation testing is switched off here (`mutants_per_tool=0`): it opens a sandbox many times and a provider bills by the second.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from toolforge.config import Settings
from toolforge.errors import RegistryError, SandboxError, SandboxUnavailable, ToolForgeError
from toolforge.models.package import ToolPackage
from toolforge.operators import now_iso
from toolforge.registry import Registry, VersionRecord
from toolforge.sandbox.base import SandboxRunner
from toolforge.services.runner import read_packed_file, repack_blob
from toolforge.verify.g3_selftest import SelfTestGate
from toolforge.verify.pipeline import GateContext

AGREED, DISAGREED, SKIPPED = "agreed", "disagreed", "skipped"
STATUSES = (AGREED, DISAGREED, SKIPPED)
BUDGET_S = 300
DIRECTORY = "corroboration"
_SAFE_REF = re.compile(r"^[a-z0-9_]+@[0-9A-Za-z.+-]+$")


@dataclass(frozen=True)
class Corroboration:
    ref: str
    provider: str
    status: str
    summary: str
    hints: list[str] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    checked_at: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "provider": self.provider,
            "status": self.status,
            "summary": self.summary,
            "hints": self.hints,
            "metrics": self.metrics,
            "checked_at": self.checked_at,
        }


def _skipped(ref: str, provider: str, why: str) -> Corroboration:
    return Corroboration(ref, provider, SKIPPED, why, checked_at=now_iso())


def resolve(registry: Registry, ref: str) -> VersionRecord:
    """`name@version`, or `name` for its active version."""
    name, _, version = ref.strip().partition("@")
    record = registry.find_version(name, version) if version else registry.active_version(name)
    if record is None:
        hint = "give name@version" if not version else "see `toolforge registry list`"
        raise RegistryError(f"no such tool version: {ref!r}", code="not_found", hint=hint)
    return record


def package_of(registry: Registry, record: VersionRecord) -> tuple[ToolPackage, bytes]:
    """The stored package, rebuilt from its blob (the blob is the source of truth), and the blob itself."""
    if record.blob_sha is None:
        raise RegistryError(f"{record.label} has no stored package yet", code="no_blob")
    blob = registry.blobs.get(record.blob_sha)
    packed, names = repack_blob(blob)
    files = {name: read_packed_file(packed, name) for name in names if name != "manifest.json"}
    return ToolPackage.from_submission({"manifest": record.manifest, "files": files}), blob


def corroborate(
    settings: Settings,
    registry: Registry,
    ref: str,
    runner: SandboxRunner | None,
    *,
    provider: str,
    backup: tuple[str, SandboxRunner] | None = None,
) -> Corroboration:
    """Ask `provider`; ask the backup only if nothing was checked. An `agreed` or `disagreed` answer is final."""
    first = _attempt(settings, registry, ref, runner, provider)
    if first.status != SKIPPED or backup is None:
        return first
    name, backup_runner = backup
    second = _attempt(settings, registry, ref, backup_runner, name)
    note = f"{provider} was tried first and did not check it: {first.summary}"
    return replace(second, hints=[note, *second.hints])


def _attempt(
    settings: Settings, registry: Registry, ref: str, runner: SandboxRunner | None, provider: str
) -> Corroboration:
    record = resolve(registry, ref)
    if runner is None:
        return _skipped(record.label, provider, "no remote provider is configured, so nothing was checked")
    package, blob = package_of(registry, record)
    context = GateContext(
        package=package,
        settings=settings.model_copy(update={"mutants_per_tool": 0, "min_mutation_score": 0.0}),
        runner=runner,
        registry=None,
        version=None,
        label=f"corroborate:{record.label}",
        deadline=time.monotonic() + BUDGET_S,
        blob=blob,
        blob_sha=record.blob_sha,
        original_sha=package.code_sha,
    )
    try:
        result = SelfTestGate().run(context)
    except (SandboxUnavailable, SandboxError) as exc:
        return _skipped(record.label, provider, f"the provider could not run it: {exc}")
    status = {"passed": AGREED, "failed": DISAGREED}.get(result.status, SKIPPED)
    return Corroboration(
        record.label, provider, status, result.summary, list(result.hints), dict(result.metrics), now_iso()
    )


def path_for(settings: Settings, ref: str) -> Path:
    if not _SAFE_REF.fullmatch(ref):
        raise ToolForgeError(f"not a tool version reference: {ref!r}")
    return Path(settings.home) / DIRECTORY / f"{ref}.json"


def save(settings: Settings, result: Corroboration) -> Path:
    target = path_for(settings, result.ref)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(result.as_dict(), indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8"
    )
    return target


def load(settings: Settings, ref: str) -> dict[str, Any] | None:
    """The saved result for `name@version`, or None when there is none or it cannot be read."""
    try:
        data = json.loads(path_for(settings, ref).read_text(encoding="utf-8"))
    except (OSError, ValueError, ToolForgeError):
        return None
    return data if isinstance(data, dict) and data.get("status") in STATUSES else None
