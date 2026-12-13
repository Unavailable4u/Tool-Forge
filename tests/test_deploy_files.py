"""The files that deploy the public demo: deploy/showcase.Dockerfile, deploy/showcase-entrypoint.sh, render.yaml and .dockerignore.

None of this needs Docker or a Render account. The image itself is not built here; these tests check that what the Dockerfile copies is
sent to the build, that nothing secret is baked in, and that the entrypoint finds the host name the server insists on.
"""

from __future__ import annotations

import fnmatch
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = ROOT / "deploy" / "showcase.Dockerfile"
ENTRYPOINT = ROOT / "deploy" / "showcase-entrypoint.sh"
RENDER = ROOT / "render.yaml"
SECRET_NAME = re.compile(r"(KEY|TOKEN|SECRET|PASSWORD)", re.I)


def instructions() -> list[str]:
    """The Dockerfile's instructions, comments dropped and continuation lines joined."""
    joined = re.sub(r"\\\n\s*", " ", DOCKERFILE.read_text(encoding="utf-8"))
    return [
        line.strip() for line in joined.splitlines() if line.strip() and not line.lstrip().startswith("#")
    ]


def copied_sources() -> list[str]:
    sources: list[str] = []
    for line in instructions():
        if line.startswith("COPY ") and "--from" not in line:
            parts = line.split()[1:]
            sources += [p.removeprefix("./") for p in parts[:-1]]
    return sources


def docker_ignores(path: str, rules: list[str]) -> bool:
    """Whether a `.dockerignore` leaves `path` out of the build context. Patterns match from the top of the context; the last match wins."""
    ignored = False
    parts = path.split("/")
    for rule in rules:
        negate = rule.startswith("!")
        pattern = rule.removeprefix("!").rstrip("/")
        if any(fnmatch.fnmatch("/".join(parts[:n]), pattern) for n in range(1, len(parts) + 1)):
            ignored = not negate
    return ignored


def ignore_rules() -> list[str]:
    lines = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.startswith("#")]


def test_every_path_the_image_copies_reaches_the_build() -> None:
    rules = ignore_rules()
    sources = copied_sources()
    assert {
        "src",
        "scripts",
        "site",
        "docs",
        "showcase-data",
        ".env.example",
        "deploy/requirements.lock",
    } <= set(sources)
    for source in sources:
        assert (ROOT / source).exists(), f"{source} is copied but does not exist"
        assert not docker_ignores(source, rules), f"{source} is copied but .dockerignore leaves it out"
    # The files inside the folders, which a pattern such as `runs` could still hide.
    for inside in (
        "site/site.json",
        "docs/KNOWN_LIMITATIONS.md",
        "showcase-data/registry.sqlite3",
        "showcase-data/MANIFEST.json",
    ):
        assert (ROOT / inside).is_file()
        assert not docker_ignores(inside, rules), inside


def test_the_demo_data_runs_folder_is_not_hidden_by_the_runs_pattern() -> None:
    runs = sorted((ROOT / "showcase-data" / "runs").rglob("*.json"))
    assert runs, "showcase-data/runs holds no stored result"
    rules = ignore_rules()
    assert docker_ignores("runs/attacks/x.json", rules)  # a developer's own results stay out
    for found in runs:
        assert not docker_ignores(found.relative_to(ROOT).as_posix(), rules)


def test_the_build_context_still_keeps_secrets_out() -> None:
    rules = ignore_rules()
    for secret in (".env", ".env.local", ".git/config", ".venv/bin/python", ".toolforge/operators.json"):
        assert docker_ignores(secret, rules), secret
    assert not docker_ignores(".env.example", rules)


def test_the_image_runs_unprivileged_and_builds_a_release_site() -> None:
    lines = instructions()
    assert "USER 10001:10001" in lines
    assert lines.index("USER 10001:10001") > max(
        i for i, line in enumerate(lines) if line.startswith(("COPY", "RUN"))
    )
    build = next(line for line in lines if "scripts/build_site.py" in line)
    assert "--release" in build and "--dashboard-url dashboard" in build and '--repo-url "$REPO_URL"' in build
    arg = next(line for line in lines if line.startswith("ARG REPO_URL="))
    assert re.fullmatch(r"ARG REPO_URL=https://github\.com/[\w.-]+/[\w.-]+", arg) and "OWNER" not in arg
    assert 'ENTRYPOINT ["/usr/local/bin/showcase-entrypoint"]' in lines


def test_the_image_holds_no_secret_and_does_not_pull_in_the_sandbox() -> None:
    lines = instructions()
    for line in lines:
        if line.startswith(("ENV", "ARG")):
            for name in re.findall(r"\b([A-Z][A-Z0-9_]*)=", line):
                assert not SECRET_NAME.search(name) or name.startswith("PIP_"), f"{line!r} sets {name}"
    assert not any(".env " in line.replace(".env.example", "") for line in lines if line.startswith("COPY"))
    assert not any(line.startswith("COPY") and "third_party" in line for line in lines)
    env = next(
        line
        for line in lines
        if line.startswith("ENV TOOLFORGE_SHOWCASE_DATA") or "TOOLFORGE_SHOWCASE_DATA=" in line
    )
    assert "TOOLFORGE_SHOWCASE_DATA=/app/showcase-data" in env


def test_the_blueprint_builds_this_dockerfile_and_stores_no_secret() -> None:
    text = RENDER.read_text(encoding="utf-8")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert re.search(r"^\s+runtime: docker$", code, re.M)
    path = re.search(r"^\s+dockerfilePath: (\S+)$", code, re.M)
    assert path and (ROOT / path[1]).is_file() and path[1].endswith("deploy/showcase.Dockerfile")
    assert re.search(r"^\s+dockerContext: \.$", code, re.M)
    assert re.search(r"^\s+healthCheckPath: /healthz$", code, re.M)
    assert not re.search(r"^\s+(value|sync|generateValue):", code, re.M), (
        "the blueprint sets or asks for no value"
    )
    assert not SECRET_NAME.search(code.replace("healthCheckPath", ""))
    assert "TOOLFORGE_DASHBOARD_TOKEN" not in code


needs_sh = pytest.mark.skipif(shutil.which("sh") is None, reason="no POSIX shell")


def run_entrypoint(
    tmp_path: Path, environment: dict[str, str], *args: str
) -> subprocess.CompletedProcess[str]:
    """Run the entrypoint with a `python` that only reports what it was given."""
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    python = fake / "python"
    python.write_text(
        '#!/bin/sh\necho "host=$TOOLFORGE_SHOWCASE_PUBLIC_HOST"\necho "args=$*"\n', encoding="utf-8"
    )
    python.chmod(python.stat().st_mode | stat.S_IXUSR)
    env = {"PATH": f"{fake}:/usr/bin:/bin", **environment}
    return subprocess.run(  # noqa: S603 (a fixed script of this repository)
        ["sh", str(ENTRYPOINT), *args],  # noqa: S607
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=20,
    )


@needs_sh
def test_the_entrypoint_uses_the_host_that_was_set(tmp_path: Path) -> None:
    done = run_entrypoint(
        tmp_path,
        {"TOOLFORGE_SHOWCASE_PUBLIC_HOST": "demo.example.org", "RENDER_EXTERNAL_HOSTNAME": "x.onrender.com"},
        "--port",
        "1",
    )
    assert done.returncode == 0
    assert "host=demo.example.org" in done.stdout and "args=-m toolforge.showcase --port 1" in done.stdout


@needs_sh
def test_the_entrypoint_falls_back_to_the_render_host(tmp_path: Path) -> None:
    done = run_entrypoint(tmp_path, {"RENDER_EXTERNAL_HOSTNAME": "toolforge-showcase.onrender.com"})
    assert done.returncode == 0
    assert "host=toolforge-showcase.onrender.com" in done.stdout


@needs_sh
def test_the_entrypoint_stops_and_says_why_without_a_host(tmp_path: Path) -> None:
    done = run_entrypoint(tmp_path, {"TOOLFORGE_SHOWCASE_PUBLIC_HOST": ""})
    assert done.returncode == 2
    assert "TOOLFORGE_SHOWCASE_PUBLIC_HOST" in done.stderr and "host=" not in done.stdout


def test_the_entrypoint_is_executable_in_git_or_made_so_by_the_image() -> None:
    assert "chmod 0755 /usr/local/bin/showcase-entrypoint" in DOCKERFILE.read_text(encoding="utf-8")
    assert ENTRYPOINT.read_text(encoding="utf-8").startswith("#!/bin/sh\n")
    assert b"\r\n" not in ENTRYPOINT.read_bytes(), "a Windows line ending would stop the script from starting"


def test_the_deploy_guide_names_the_files_and_the_serverless_reason() -> None:
    text = (ROOT / "docs" / "DEPLOY_SHOWCASE.md").read_text(encoding="utf-8")
    for name in (
        "deploy/showcase.Dockerfile",
        "render.yaml",
        "TOOLFORGE_SHOWCASE_PUBLIC_HOST",
        "/healthz",
        "Vercel",
    ):
        assert name in text or name.split("/")[-1] in text, name
    assert "DEPLOY_SHOWCASE.md" in (ROOT / "docs" / "dashboard.md").read_text(encoding="utf-8")
