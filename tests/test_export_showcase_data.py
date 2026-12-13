"""`scripts/export_showcase_data.py`: what it copies, what it cleans, what it refuses to publish, and that the showcase can serve the result.

Every secret-shaped value here is assembled at run time (see `tests/test_secretscan.py` for why), and the data is made by ToolForge's own
code (the real submission pipeline, ledger, second-opinion writer and Attack Lab writer), not typed by hand.
"""

from __future__ import annotations

import io
import json
import os
import sqlite3
import tarfile
from pathlib import Path
from typing import Any

import pytest
from dashboard_helpers import NETWORK, submit
from fastapi.testclient import TestClient
from site_helpers import ROOT, sample_runs, script

from toolforge.config import Settings
from toolforge.ledger import ToolforgeLedger, read_ledger, verify_chain, version_ledger_dir
from toolforge.registry import Registry
from toolforge.services.corroborate import Corroboration, save
from toolforge.showcase.app import build_showcase

ex: Any = script("export_showcase_data")
PORT = 8080
BASE = f"http://127.0.0.1:{PORT}"
LABEL = "my_tool@0.1.0"
NO_ENV: dict[str, str] = {}


def fake_secret() -> str:
    return "tf" + "_live_" + "Zq8Lm3Xv9Rk2Tn7Wb4Yc6Hd1Fg5Js0Pa"


def make_home(tmp_path: Path, *, sessions: bool = True) -> Path:
    """A data folder as a developer's own: two tools, a ledger, a second opinion, a waiting approval, and files that must stay behind."""
    home = tmp_path / "home"
    settings = Settings(home=home)
    with Registry.from_settings(settings) as registry:
        submit(settings, registry)
        submit(settings, registry, name="net_tool", permissions=NETWORK)
    ledger = ToolforgeLedger(version_ledger_dir(home, LABEL) / "verify-1.jsonl", "task-1")
    ledger.append("forge", "gate_started", {"gate": "g3"})
    ledger.append("forge", "gate_finished", {"gate": "g3", "status": "passed"})
    (version_ledger_dir(home, LABEL) / "blast-radius.json").write_text('{"summary": {}}\n', encoding="utf-8")
    save(
        settings,
        Corroboration(
            LABEL, "sandcovery", "agreed", "tests passed there too", checked_at="2030-01-01T00:00:00Z"
        ),
    )
    save(
        settings,
        Corroboration(
            "net_tool@0.1.0",
            "boxlite",
            "agreed",
            "same",
            ["sandcovery was tried first"],
            checked_at="2030-01-01T00:00:01Z",
        ),
    )
    # What must stay behind.
    (home / "operators.json").write_text('{"operators": []}', encoding="utf-8")
    (home / "keys").mkdir()
    (home / "keys" / "signing.key").write_text("PRIVATE", encoding="utf-8")
    (home / ".env").write_text("TOOLFORGE_SANDCOVERY_API_KEY=not-a-real-value-12345\n", encoding="utf-8")
    (home / "blobs" / ("0" * 64 + ".tar.gz")).write_bytes(b"an orphan nobody lists")
    (home / "ledgers" / "old_tool@9.9.9").mkdir(parents=True)
    (home / "ledgers" / "old_tool@9.9.9" / "verify-1.jsonl").write_text("{}\n", encoding="utf-8")
    with sqlite3.connect(home / "registry.sqlite3") as db:
        if sessions:
            db.execute(
                "INSERT INTO sessions (public_id, secret_sha256, version_id, label, state, owner, opened_at, last_used_at, "
                "expires_at, hard_expires_at, heartbeat_at) VALUES ('sess-owner-1', 'abc', 1, ?, 'closed', 'SESSION-OWNER-X', 1, 1, 1, 1, 1)",
                (LABEL,),
            )
        db.execute(
            "INSERT INTO regression_cases (name, version_id, error_class, shape_json, input_json, input_sha256, created_at) "
            "VALUES ('my_tool', 1, 'ValueError', '{}', '{\"private\": \"CAPTURED-INPUT-X\"}', 'h', '2030-01-01T00:00:00.000Z')"
        )
        db.execute("UPDATE calls SET session_id = NULL")
    return home


def run_export(tmp_path: Path, home: Path, **kwargs: Any) -> tuple[Any, Path]:
    out = tmp_path / "showcase-data"
    summary = ex.export(home, out, tmp_path / "runs", env=kwargs.pop("env", NO_ENV), **kwargs)
    return summary, out


def tree(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def test_only_what_the_demo_reads_is_copied(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    summary, out = run_export(tmp_path, home)
    names = tree(out)
    assert {
        "registry.sqlite3",
        "MANIFEST.json",
        f"ledgers/{LABEL}/verify-1.jsonl",
        f"ledgers/{LABEL}/blast-radius.json",
    } <= names
    assert {f"corroboration/{LABEL}.json", "corroboration/net_tool@0.1.0.json", "approvals/1.json"} <= names
    assert (
        len([n for n in names if n.startswith("blobs/")]) == 2
    )  # the two registered packages, not the orphan
    assert not any(
        n.startswith(("keys", "ledgers/old_tool")) or n.endswith(("operators.json", ".env")) for n in names
    )
    assert (summary.tools, summary.versions, summary.blobs, summary.ledgers, summary.approvals) == (
        2,
        2,
        2,
        1,
        1,
    )
    assert summary.opinions == {"agreed": 2} and summary.chains_checked == 1
    assert ex.check(out, [], []) == []


def test_the_source_is_not_touched(tmp_path: Path) -> None:
    home = make_home(tmp_path)

    def state() -> dict[
        Path, bytes
    ]:  # SQLite rewrites its `-shm` index whenever anything reads the database; that is not data
        return {p: p.read_bytes() for p in home.rglob("*") if p.is_file() and not p.name.endswith("-shm")}

    before = state()
    run_export(tmp_path, home)
    assert state() == before


def test_private_rows_are_gone_from_the_file_not_only_from_the_tables(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    summary, out = run_export(tmp_path, home)
    raw = (out / "registry.sqlite3").read_bytes()
    assert b"SESSION-OWNER-X" not in raw and b"CAPTURED-INPUT-X" not in raw
    with sqlite3.connect(out / "registry.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
        assert (
            db.execute("SELECT COUNT(*) FROM regression_cases WHERE input_json IS NOT NULL").fetchone()[0]
            == 0
        )
        assert (
            db.execute("SELECT COUNT(*) FROM regression_cases").fetchone()[0] == 1
        )  # the case stays, its input does not
        assert db.execute("SELECT COUNT(*) FROM versions").fetchone()[0] == 2
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert not list(out.glob("registry.sqlite3-*"))
    assert summary.cleaned["sessions"] == 1 and summary.cleaned["regression_cases"] == 1


def test_demand_is_kept_unless_asked(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    with sqlite3.connect(home / "registry.sqlite3") as db:
        db.execute(
            "INSERT INTO demand (key, query, count, first_seen, last_seen, best_confidence) VALUES ('k', 'parse a csv file', 2, 'a', 'b', 'none')"
        )
    _, kept = run_export(tmp_path, home)
    with sqlite3.connect(kept / "registry.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM demand").fetchone()[0] == 1
    other = tmp_path / "other"
    ex.export(home, other, tmp_path / "runs", env=NO_ENV, drop_demand=True)
    with sqlite3.connect(other / "registry.sqlite3") as db:
        assert db.execute("SELECT COUNT(*) FROM demand").fetchone()[0] == 0


def test_a_ledger_copy_is_byte_for_byte_and_its_chain_still_verifies(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    _, out = run_export(tmp_path, home)
    source = version_ledger_dir(home, LABEL) / "verify-1.jsonl"
    copy = out / "ledgers" / LABEL / "verify-1.jsonl"
    assert copy.read_bytes() == source.read_bytes()
    events, problem = read_ledger(copy)
    assert problem is None and verify_chain(events)[0] is True


def test_crlf_ledgers_are_written_with_lf_and_still_verify(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    path = version_ledger_dir(home, LABEL) / "verify-1.jsonl"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert verify_chain(read_ledger(path)[0])[0] is True  # a chain written on Windows, as the reader sees it
    _, out = run_export(tmp_path, home)
    data = (out / "ledgers" / LABEL / "verify-1.jsonl").read_bytes()
    assert b"\r" not in data
    assert verify_chain(read_ledger(out / "ledgers" / LABEL / "verify-1.jsonl")[0])[0] is True


def test_the_newest_attack_and_bench_result_are_copied_one_each(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    runs = sample_runs(tmp_path)
    out = tmp_path / "showcase-data"
    summary = ex.export(home, out, runs, env=NO_ENV)
    names = tree(out)
    assert summary.attacks and summary.bench
    assert sum(n.startswith("runs/attacks/") for n in names) == 1
    assert sum(n.startswith("runs/bench/") and n.endswith("summary.json") for n in names) == 1


def test_a_known_secret_value_stops_the_export_and_is_never_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    home = make_home(tmp_path)
    secret = fake_secret()
    path = version_ledger_dir(home, LABEL) / "blast-radius.json"
    path.write_text(json.dumps({"note": f"saw {secret} in output"}), encoding="utf-8")
    out = tmp_path / "showcase-data"
    with pytest.raises(ex.ExportError) as caught:
        ex.export(home, out, tmp_path / "runs", env={"SOME_SERVICE_API_KEY": secret})
    assert secret not in str(caught.value) and "blast-radius.json" in str(caught.value)
    assert not out.exists() and not [p for p in tmp_path.iterdir() if p.name.startswith(".export-")]


def test_a_secret_shaped_string_in_a_second_opinion_stops_the_export(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    token = "ghp" + "_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bD1fH3jL5"
    save(Settings(home=home), Corroboration(LABEL, "sandcovery", "agreed", f"header was {token}"))
    with pytest.raises(ex.ExportError, match="secret-shaped"):
        run_export(tmp_path, home)


def test_a_secret_inside_a_stored_package_is_found(tmp_path: Path) -> None:
    secret = fake_secret()
    home = make_home(tmp_path)
    blob = next((home / "blobs").glob("6*.tar.gz"), None) or next(
        p for p in (home / "blobs").iterdir() if p.name[0] != "0"
    )
    root = tmp_path / "pack"
    root.mkdir()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        data = f"KEY = '{secret}'\n".encode()
        info = tarfile.TarInfo("tool.py")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    (root / "blobs").mkdir()
    (root / "blobs" / blob.name).write_bytes(buffer.getvalue())
    leaks = ex.scan_tree(root, [secret], [])
    assert {leak.file for leak in leaks} == {f"blobs/{blob.name}:tool.py"}
    assert all(secret not in leak.text() for leak in leaks)


def test_the_value_of_a_secret_in_your_env_file_is_found(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    secret = fake_secret()
    env_file = tmp_path / "project.env"
    env_file.write_text(
        f'TOOLFORGE_BOXLITE_API_KEY="{secret}"\nTOOLFORGE_WELLKNOWN_ENABLED=true\n', encoding="utf-8"
    )
    assert ex.secret_values({}, [env_file]) == [secret]
    save(Settings(home=home), Corroboration(LABEL, "boxlite", "agreed", f"echo {secret}"))
    with pytest.raises(ex.ExportError, match="secret variables"):
        run_export(tmp_path, home, env_files=[env_file])


def test_short_and_non_secret_variables_are_not_treated_as_secrets() -> None:
    env = {
        "TOOLFORGE_WELLKNOWN_KEY_HEADER": "X-API-Key-Header-Name",
        "TOOLFORGE_WELLKNOWN_ENABLED": "true",
        "SOME_TOKEN": "short",
        "TOOLFORGE_REMOTE_PROVIDER": "sandcovery-provider",
        "PATH": "/usr/bin:/bin:/usr/local/bin",
        "MY_API_KEY": fake_secret(),
    }
    assert ex.secret_values(env) == [fake_secret()]


def test_a_path_naming_the_user_stops_the_export(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    path = version_ledger_dir(home, LABEL) / "blast-radius.json"
    path.write_text(json.dumps({"file": "/Users/jane-doe/work/tool.py"}), encoding="utf-8")
    with pytest.raises(ex.ExportError, match="home folder"):
        run_export(tmp_path, home)
    path.write_text(json.dumps({"file": "C:\\Users\\Jane\\work"}), encoding="utf-8")
    with pytest.raises(ex.ExportError, match="home folder"):
        run_export(tmp_path, home)
    path.write_text(json.dumps({"file": "/home/sandbox/work and /home/user/x"}), encoding="utf-8")
    run_export(tmp_path, home)  # a container's own user names are not a person


def test_this_machines_home_folder_is_found_wherever_it_is(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    mine = str(home)  # the folder being read is a path that names this machine
    path = version_ledger_dir(home, LABEL) / "blast-radius.json"
    path.write_text(json.dumps({"source": mine}), encoding="utf-8")
    with pytest.raises(ex.ExportError, match="names this machine's user"):
        run_export(tmp_path, home)


def test_a_damaged_package_stops_the_export(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    blob = next(p for p in (home / "blobs").iterdir() if p.name[0] != "0")
    blob.write_bytes(blob.read_bytes() + b"x")
    with pytest.raises(ex.ExportError, match="damaged"):
        run_export(tmp_path, home)


def test_a_missing_package_stops_the_export_unless_allowed(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    next(p for p in (home / "blobs").iterdir() if p.name[0] != "0").unlink()
    with pytest.raises(ex.ExportError, match="not in"):
        run_export(tmp_path, home)
    summary, _ = run_export(tmp_path, home, allow_missing_blobs=True)
    assert summary.blobs == 1 and any("missing" in note for note in summary.notes)


def test_a_second_opinion_that_is_not_one_is_refused(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    (home / "corroboration" / f"{LABEL}.json").write_text('{"status": "great"}', encoding="utf-8")
    with pytest.raises(ex.ExportError, match="second opinion"):
        run_export(tmp_path, home)


def test_an_earlier_export_is_never_overwritten_by_accident(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    _, out = run_export(tmp_path, home)
    (out / "README.md").write_text("mine", encoding="utf-8")
    with pytest.raises(ex.ExportError, match="--replace"):
        run_export(tmp_path, home)
    assert (out / "README.md").read_text(encoding="utf-8") == "mine"
    run_export(tmp_path, home, replace=True)
    assert (out / "README.md").read_text(
        encoding="utf-8"
    ) == "mine"  # what the script does not own is left alone
    assert ex.check(out, [], []) == []


def test_a_failed_export_leaves_an_earlier_one_as_it_was(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    _, out = run_export(tmp_path, home)
    before = {p: p.read_bytes() for p in out.rglob("*") if p.is_file()}
    save(
        Settings(home=home),
        Corroboration(
            LABEL, "boxlite", "agreed", "x " + "ghp" + "_" + "aB3dE5gH7jK9mN1pQ3sT5vW7yZ9bD1fH3jL5"
        ),
    )
    with pytest.raises(ex.ExportError):
        run_export(tmp_path, home, replace=True)
    assert {p: p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_the_output_may_not_be_inside_the_data_folder(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    with pytest.raises(ex.ExportError, match="inside"):
        ex.export(home, home / "showcase-data", tmp_path / "runs", env=NO_ENV)


def test_there_must_be_a_registry(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()
    with pytest.raises(ex.ExportError, match="no registry"):
        run_export(tmp_path, tmp_path / "empty")


# --- check ------------------------------------------------------------------------------------------------------------------


def test_check_notices_a_changed_added_or_removed_file(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    _, out = run_export(tmp_path, home)
    opinion = out / "corroboration" / f"{LABEL}.json"
    original = opinion.read_bytes()
    opinion.write_bytes(original.replace(b"agreed", b"disagreed"))
    assert any("is not what the export wrote" in p for p in ex.check(out, [], []))
    opinion.write_bytes(original)
    (out / "approvals" / "99.json").write_text("{}", encoding="utf-8")
    assert any("not in the manifest" in p for p in ex.check(out, [], []))
    (out / "approvals" / "99.json").unlink()
    (out / "notes.txt").write_text("x", encoding="utf-8")
    assert any("does not belong" in p for p in ex.check(out, [], []))
    (out / "notes.txt").unlink()
    (out / "approvals" / "1.json").unlink()
    assert any("missing" in p for p in ex.check(out, [], []))


def test_check_looks_for_the_secrets_it_is_given_in_everything_published(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    _, out = run_export(tmp_path, home)
    assert ex.check(out, [fake_secret()], []) == []
    problems = ex.check(out, ["tests passed there too"], [])  # a value that is in a second opinion
    assert any("secret variables" in p and "corroboration/" in p for p in problems)
    assert not any("tests passed there too" in p for p in problems)  # said where, never what


def test_check_says_when_there_is_no_manifest(tmp_path: Path) -> None:
    (tmp_path / "d").mkdir()
    assert "MANIFEST.json is missing" in ex.check(tmp_path / "d", [], [])[0]


def test_check_notices_a_registry_that_was_not_cleaned(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    _, out = run_export(tmp_path, home)
    problems = ex._check_registry(out / "registry.sqlite3")
    assert problems == []
    with sqlite3.connect(out / "registry.sqlite3") as db:
        db.execute(
            "INSERT INTO sessions (public_id, secret_sha256, version_id, label, state, owner, opened_at, last_used_at, expires_at, hard_expires_at, heartbeat_at) "
            "VALUES ('s', 'x', 1, 'l', 'closed', 'o', 1, 1, 1, 1, 1)"
        )
    assert ex._check_registry(out / "registry.sqlite3") == ["the registry still holds session rows"]


# --- the command line -------------------------------------------------------------------------------------------------------


def test_the_command_line_exports_and_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    home = make_home(tmp_path)
    out = tmp_path / "showcase-data"
    for name in list(os.environ):
        if ex._SECRET_NAME.search(name):
            monkeypatch.delenv(name)
    code = ex.main(["--home", str(home), "--out", str(out), "--runs", str(tmp_path / "runs")])
    printed = capsys.readouterr().out
    assert code == 0 and "2 tools, 2 versions" in printed and "next:" in printed
    assert ex.main(["--check", "--out", str(out)]) == 0
    assert ex.main(["--home", str(home), "--out", str(out), "--runs", str(tmp_path / "runs")]) == 1
    assert "export refused" in capsys.readouterr().err
    (out / "approvals" / "1.json").write_text("{}", encoding="utf-8")
    assert ex.main(["--check", "--out", str(out)]) == 1


# --- the point of it all: the showcase serves it ----------------------------------------------------------------------------


def test_the_showcase_serves_the_export_and_keeps_the_approval_waiting(tmp_path: Path) -> None:
    home = make_home(tmp_path)
    runs = sample_runs(tmp_path)
    out = tmp_path / "showcase-data"
    ex.export(home, out, runs, env=NO_ENV)
    with sqlite3.connect(
        out / "registry.sqlite3"
    ) as db:  # long overdue, as a recording made a while ago would be
        (document,) = db.execute("SELECT requested_json FROM approvals").fetchone()
        db.execute(
            "UPDATE approvals SET requested_json = ?",
            (json.dumps({**json.loads(document), "expires_at": "2000-01-01T00:00:00.000Z"}),),
        )
    site = tmp_path / "site"
    site.mkdir()
    (site / "index.html").write_text("<!doctype html><title>landing</title>", encoding="utf-8")
    showcase = build_showcase(Settings(home=tmp_path / "unused"), site=site, port=PORT, data=out)
    try:
        client = TestClient(showcase.app, base_url=BASE, raise_server_exceptions=False)
        headers = {"Authorization": f"Bearer {client.get('/demo/config').json()['token']}"}
        assert {t["name"] for t in client.get("/api/tools", headers=headers).json()["tools"]} == {
            "my_tool",
            "net_tool",
        }
        version = client.get("/api/versions/my_tool/0.1.0", headers=headers).json()
        assert (
            version["second_opinion"]["status"] == "agreed"
            and version["second_opinion"]["provider"] == "sandcovery"
        )
        net = client.get("/api/versions/net_tool/0.1.0", headers=headers).json()
        assert net["second_opinion"]["provider"] == "boxlite"
        assert [a["status"] for a in client.get("/api/approvals", headers=headers).json()["approvals"]] == [
            "pending"
        ]
        chain = client.get("/api/ledger/my_tool/0.1.0/verify", headers=headers).json()
        assert chain["measured"] is True and [f["chain_ok"] for f in chain["files"]] == [True]
        assert client.get("/api/attacks", headers=headers).json()["available"] is True
        assert client.get("/api/bench", headers=headers).json()["available"] is True
    finally:
        showcase.close()


# --- the data that is committed ---------------------------------------------------------------------------------------------


COMMITTED = ROOT / "showcase-data"


@pytest.mark.skipif(
    not (COMMITTED / "MANIFEST.json").is_file(),
    reason="no showcase-data/ has been exported and committed yet",
)
def test_the_committed_demo_data_is_what_the_export_wrote_and_is_safe_to_publish() -> None:
    assert ex.check(COMMITTED) == []


def test_the_data_folder_is_not_swallowed_by_gitignore() -> None:
    import subprocess

    probe = "showcase-data/runs/attacks/attacks-20300101T000000Z.json"
    result = subprocess.run(  # noqa: S603 (fixed argument list in a test, no shell)
        ["git", "-C", str(ROOT), "check-ignore", "-q", probe],  # noqa: S607 (the developer's own tool, found on PATH)
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.returncode not in (0, 1):
        pytest.skip("not a git checkout")
    assert result.returncode == 1, "`runs/` in .gitignore hides showcase-data/runs/ too"
