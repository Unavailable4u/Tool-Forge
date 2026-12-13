"""`corroborate`: a tool's own tests re-run in a second sandbox, through the REAL in-sandbox harness (`tests/local_sandbox.py`, trusted code only).

The second "provider" here is the local stand-in, so no vendor is needed; what a real provider adds is covered by `RemoteRunner`'s own tests.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from local_sandbox import LocalRunner
from verify_helpers import valid_package

from toolforge.cli import main
from toolforge.config import Settings
from toolforge.errors import ConfigError, RegistryError, ToolForgeError
from toolforge.models.package import ToolPackage
from toolforge.partners import factory
from toolforge.partners.remote import RemoteRunner
from toolforge.registry import Registry
from toolforge.sandbox.base import RunOutput
from toolforge.services import corroborate as service

pytestmark = pytest.mark.skipif(os.name != "posix", reason="the harness runs in a Linux container")
EXAMPLES = Path(__file__).resolve().parent.parent / "examples" / "toolpacks"

BROKEN_TESTS = (
    "from tool import run\n\n\n"
    "def test_ok():\n    assert run({'text': 'a b'})['words'] == 2\n\n\n"
    "def test_broken():\n    assert run({'text': 'a b'})['words'] == 3\n\n\n"
    "def test_ok_too():\n    assert run({'text': ''})['words'] == 0\n"
)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(home=tmp_path / "home")


@pytest.fixture
def registry(settings: Settings):
    with Registry.from_settings(settings) as opened:
        yield opened


@pytest.fixture
def second():
    runner = LocalRunner()
    yield runner
    runner.cleanup()


def store(registry: Registry, package: ToolPackage):
    record = registry.add_version(package, created_by="test")
    registry.attach_blob(record.id, registry.blobs.put(package.to_tar()))
    return record


def test_a_good_tool_agrees_in_the_second_sandbox(settings, registry, second) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    result = service.corroborate(settings, registry, record.label, second, provider="stand-in")
    assert result.status == service.AGREED, result.summary
    assert result.ref == record.label and result.provider == "stand-in" and result.checked_at
    assert [s.network for s in second.specs] == ["none"] and not second.specs[0].decoys
    assert all(h.closed for h in second.handles)


def test_a_tool_whose_tests_fail_there_disagrees(settings, registry, second) -> None:
    record = store(registry, valid_package(tests=BROKEN_TESTS))
    result = service.corroborate(settings, registry, record.label, second, provider="stand-in")
    assert result.status == service.DISAGREED
    assert any("test_broken" in hint for hint in result.hints)


def test_the_name_alone_means_the_active_version_and_an_unknown_one_is_an_error(
    settings, registry, second
) -> None:
    store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    with pytest.raises(RegistryError):
        service.corroborate(settings, registry, "no_such_tool@1.0.0", second, provider="x")
    with pytest.raises(RegistryError):
        service.corroborate(settings, registry, "word_count", second, provider="x")  # none is active yet


def test_no_provider_means_skipped_and_never_agreed(settings, registry) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    result = service.corroborate(settings, registry, record.label, None, provider="none")
    assert result.status == service.SKIPPED and "nothing was checked" in result.summary


class NoNetworkUnknown:
    """A provider that does not say it can switch the network off."""

    name = "cautious"
    no_network = False

    def create(self, **kw) -> str:
        raise AssertionError("must not be reached")

    write = exec = destroy = create


def test_a_provider_that_cannot_honour_the_rules_is_skipped_not_passed(settings, registry) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    result = service.corroborate(
        settings, registry, record.label, RemoteRunner(NoNetworkUnknown()), provider="cautious"
    )  # type: ignore[arg-type]
    assert result.status == service.SKIPPED and "could not run it" in result.summary


class Dead:
    name = "dead"
    no_network = True

    def create(self, **kw) -> str:
        raise OSError("down")

    def write(self, *a) -> None: ...
    def exec(self, *a) -> RunOutput: ...  # type: ignore[empty-body]
    def destroy(self, *a) -> None: ...


def test_an_unreachable_provider_is_skipped(settings, registry) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    result = service.corroborate(settings, registry, record.label, RemoteRunner(Dead()), provider="dead")  # type: ignore[arg-type]
    assert result.status == service.SKIPPED


def test_the_backup_answers_when_the_first_provider_cannot(settings, registry, second) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    result = service.corroborate(
        settings, registry, record.label, RemoteRunner(Dead()), provider="dead", backup=("spare", second)
    )  # type: ignore[arg-type]
    assert result.status == service.AGREED and result.provider == "spare"
    assert result.hints[0].startswith("dead was tried first")


def test_the_backup_cannot_overrule_a_disagreement(settings, registry, second) -> None:
    record = store(registry, valid_package(tests=BROKEN_TESTS))
    backup = RemoteRunner(NoNetworkUnknown())  # type: ignore[arg-type]
    result = service.corroborate(
        settings, registry, record.label, second, provider="first", backup=("spare", backup)
    )
    assert result.status == service.DISAGREED and result.provider == "first"
    assert not any("tried first" in hint for hint in result.hints)


def test_when_both_providers_fail_nothing_was_checked(settings, registry) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    result = service.corroborate(
        settings,
        registry,
        record.label,
        RemoteRunner(Dead()),  # type: ignore[arg-type]
        provider="dead",
        backup=("spare", RemoteRunner(Dead())),  # type: ignore[arg-type]
    )
    assert result.status == service.SKIPPED and result.provider == "spare"


def test_the_backup_factory(monkeypatch) -> None:
    monkeypatch.setitem(factory.BACKENDS, "demo", lambda settings: NoNetworkUnknown())
    assert factory.make_backup_runner(Settings()) is None
    assert factory.make_backup_runner(Settings(remote_provider="demo", remote_backup_provider="Demo")) is None
    built = factory.make_backup_runner(Settings(remote_backup_provider="Demo"))
    assert built is not None and built[0] == "demo"


def test_it_never_changes_the_tool(settings, registry, second) -> None:
    record = store(registry, valid_package(tests=BROKEN_TESTS))
    before = registry.find_version(record.name, record.version)
    service.corroborate(settings, registry, record.label, second, provider="stand-in")
    after = registry.find_version(record.name, record.version)
    assert (after.status, after.code_sha, after.blob_sha) == (before.status, before.code_sha, before.blob_sha)


def test_a_result_is_saved_and_read_back_and_a_bad_reference_is_refused(settings) -> None:
    result = service.Corroboration(
        "my_tool@0.1.0", "p", service.AGREED, "ok", [], {"a": 1}, "2026-12-12T00:00:00Z"
    )
    path = service.save(settings, result)
    assert path.parent == Path(settings.home) / "corroboration"
    assert service.load(settings, "my_tool@0.1.0")["status"] == "agreed"
    assert service.load(settings, "other@1.0.0") is None
    assert service.load(settings, "../../etc/passwd") is None
    with pytest.raises(ToolForgeError):
        service.path_for(settings, "../x@1")
    path.write_text(json.dumps({"status": "great"}))
    assert service.load(settings, "my_tool@0.1.0") is None  # not one of the three words


def test_the_factory(monkeypatch) -> None:
    assert factory.make_remote_runner(Settings()) is None
    with pytest.raises(ConfigError) as caught:
        factory.make_remote_runner(Settings(remote_provider="nope"))
    assert "known providers" in str(caught.value.hint)
    monkeypatch.setitem(factory.BACKENDS, "demo", lambda settings: NoNetworkUnknown())
    assert isinstance(factory.make_remote_runner(Settings(remote_provider="Demo")), RemoteRunner)


def test_the_command_exits_2_when_nothing_was_checked(settings, registry, monkeypatch, capsys) -> None:
    record = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    monkeypatch.setenv("TOOLFORGE_HOME", str(settings.home))
    code = main(["corroborate", record.label, "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 2 and out["status"] == "skipped"
    assert service.load(settings, record.label)["status"] == "skipped"


def test_the_command_exits_0_on_agreement_and_1_on_disagreement(
    settings, registry, monkeypatch, capsys
) -> None:
    good = store(registry, ToolPackage.from_dir(EXAMPLES / "word_count"))
    bad = store(registry, valid_package(tests=BROKEN_TESTS))
    monkeypatch.setenv("TOOLFORGE_HOME", str(settings.home))
    runner = LocalRunner()
    monkeypatch.setattr("toolforge.cli_corroborate.make_remote_runner", lambda s: runner)
    try:
        assert main(["corroborate", good.label]) == 0
        assert "AGREED" in capsys.readouterr().out
        assert main(["corroborate", bad.label]) == 1
        assert "DISAGREED" in capsys.readouterr().out
    finally:
        runner.cleanup()
