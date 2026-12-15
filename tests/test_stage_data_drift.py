"""The committed Stage data (`site/data/stage.json`) against the builder, the schema and the build.

The file is made by `python scripts/build_stage_data.py` from the committed recording and committed with it. The site build only copies
it (the showcase image has no `demo/`), so these tests are what keep it honest: it must equal the builder's output, follow the schema,
stay small and carry no address, no secret shape and no template braces. Proven here.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from site_helpers import build_dist, script
from stage_helpers import ROOT, validate

from toolforge.verify import secretscan

COMMITTED = ROOT / "site" / "data" / "stage.json"
RECORDING = ROOT / "demo" / "recordings" / "main"
WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"
BUILDER = ROOT / "scripts" / "build_stage_data.py"
MAX_BYTES = 150 * 1024
ADDRESS = re.compile(r"(?i)https?:|\bwww\.|\b[a-z0-9-]+\.(?:com|org|net|io|dev)\b")


def strings(node: Any, path: str = "$") -> list[tuple[str, str]]:
    """Every string in the document with its JSON path, keys included."""
    if isinstance(node, str):
        return [(path, node)]
    if isinstance(node, dict):
        found = []
        for key, value in node.items():
            found += [(f"{path}.{key}<key>", key)] + strings(value, f"{path}.{key}")
        return found
    if isinstance(node, list):
        return [pair for i, item in enumerate(node) for pair in strings(item, f"{path}[{i}]")]
    return []


def test_the_committed_stage_json_equals_the_builder_output(tmp_path: Path) -> None:
    if not RECORDING.is_dir():
        pytest.skip("demo/recordings/main is not present (the showcase image does not copy demo/)")
    out = tmp_path / "stage.json"
    assert script("build_stage_data").main(["--out", str(out)]) == 0
    assert COMMITTED.is_file(), "site/data/stage.json is missing: run python scripts/build_stage_data.py"
    assert COMMITTED.read_bytes() == out.read_bytes(), (
        "site/data/stage.json differs from what the builder makes from the committed recording: "
        "run python scripts/build_stage_data.py and commit the result"
    )


def test_the_committed_stage_json_validates_and_is_small() -> None:
    data = json.loads(COMMITTED.read_text(encoding="utf-8"))
    validate(data)
    assert data["source"] == "recording"
    assert COMMITTED.stat().st_size <= MAX_BYTES


def test_the_committed_stage_json_has_no_double_braces_no_address_and_no_secret_shape() -> None:
    text = COMMITTED.read_text(encoding="utf-8")
    # The build refuses a page with an opening `{{` (a placeholder). A closing `}}` is ordinary JSON text in the recorded task.
    assert "{{" not in text, "template braces"
    found = strings(json.loads(text))
    assert found
    for path, value in found:
        assert not ADDRESS.search(value), f"{path} holds a web address"
        # `scan` never returns the matched text, so a failure here does not print the secret.
        findings = secretscan.scan(value, "stage.json")
        assert not findings, f"{path} has a secret shape: {findings}"


def test_the_build_copies_the_file_and_never_regenerates_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = tmp_path / "site-copy"
    shutil.copytree(ROOT / "site", clone, ignore=shutil.ignore_patterns("dist", "__pycache__"))
    # The Docker build has no `demo/` and no builder to call: make any import of them fail, as it would there.
    for name in ("build_stage_data", "stage_transcripts", "stage_blast", "demo"):
        monkeypatch.setitem(sys.modules, name, None)
    dist = build_dist(tmp_path, with_stage=True, site=clone)
    assert (dist / "data" / "stage.json").read_bytes() == COMMITTED.read_bytes()
    # A file that is not the builder's output is copied as it is, so the build cannot be remaking it.
    marker = b'{"copied": "as it is {{ not a template }}"}\n'
    (clone / "data" / "stage.json").write_bytes(marker)
    dist = build_dist(tmp_path, name="marked", with_stage=True, site=clone)
    assert (dist / "data" / "stage.json").read_bytes() == marker
    source = (ROOT / "scripts" / "build_site.py").read_text(encoding="utf-8")
    assert not re.search(
        r"^\s*(?:from|import)\s+(?:build_stage_data|stage_transcripts|stage_blast|demo)\b", source, re.M
    )


def test_the_build_says_how_to_make_a_missing_file(tmp_path: Path) -> None:
    clone = tmp_path / "site-copy"
    shutil.copytree(ROOT / "site", clone, ignore=shutil.ignore_patterns("dist", "__pycache__"))
    (clone / "data" / "stage.json").unlink()
    with pytest.raises(script("build_site").SiteError, match=r"python scripts/build_stage_data\.py"):
        build_dist(tmp_path, with_stage=True, site=clone)


def test_illustrative_fallback_and_missing_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    builder = script("build_stage_data")
    monkeypatch.setattr(builder, "DEFAULT_RECORDING", tmp_path / "no-recording")
    out = tmp_path / "fallback.json"
    assert builder.main(["--out", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    validate(data)
    assert data["source"] == "illustrative"
    assert "no recording found" in capsys.readouterr().err
    # The flag asks for the sample outright, with or without a recording.
    flagged = tmp_path / "flagged.json"
    assert builder.main(["--illustrative", "--out", str(flagged)]) == 0
    assert json.loads(flagged.read_text(encoding="utf-8"))["source"] == "illustrative"
    # A directory that was named and is missing is an error, never a quiet fallback.
    missing = tmp_path / "missing"
    refused = tmp_path / "refused.json"
    assert builder.main([str(missing), "--out", str(refused)]) == 1
    assert "no recording directory" in capsys.readouterr().err
    assert not refused.exists()
    done = subprocess.run(  # noqa: S603 (this interpreter, the repository's own script and a path under tmp_path)
        [sys.executable, str(BUILDER), str(missing), "--out", str(refused)],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert done.returncode == 1
    assert not refused.exists()


def test_the_workflow_paths_include_the_builder_and_the_recording() -> None:
    text = WORKFLOW.read_text(encoding="utf-8")
    block = re.search(r"^    paths:\n((?:      .*\n)+)", text, re.M)
    assert block, "no `paths:` list under `push:`"
    paths = set(re.findall(r'^\s*- "([^"]+)"', block[1], re.M))
    expected = {
        "site/**",
        "scripts/build_stage_data.py",
        "scripts/stage_transcripts.py",
        "scripts/stage_blast.py",
        "demo/**",
        "site/stage.schema.json",
    }
    assert expected <= paths, expected - paths
    for path in expected - {"site/**", "demo/**"}:
        assert (ROOT / path).is_file(), path
