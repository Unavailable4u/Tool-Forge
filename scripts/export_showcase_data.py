"""Export the data the public demo shows, from your own ToolForge data folder into `showcase-data/`, and refuse if it is not safe to publish.

    python scripts/export_showcase_data.py                         # ~/.toolforge (or TOOLFORGE_HOME) and ./runs  ->  ./showcase-data
    python scripts/export_showcase_data.py --home D --runs R --out O
    python scripts/export_showcase_data.py --replace               # an earlier export is in the way: replace it
    python scripts/export_showcase_data.py --check                 # look at ./showcase-data again (before a commit, and in CI)

Run it **on the machine where the real results are**: your registry, your second opinions from Sandcovery and BoxLite, and the attack and
benchmark runs. Nothing here is made up; the script only copies what ToolForge already wrote and says what it left out.

What goes in, and nothing else (an allow-list, the same one `toolforge.showcase` reads):

```
registry.sqlite3            a consistent copy made with SQLite's own backup call, then cleaned (see below)
blobs/<sha256>.tar.gz       the stored packages of the versions in the registry, each re-hashed while it is read
ledgers/<tool@version>/     the hash-chained ledgers and the stored Blast Radius report of those versions
corroboration/<ref>.json    the saved second opinions (Sandcovery, and BoxLite when it took over)
approvals/<id>.json         the readable copy of each approval request
runs/attacks, runs/bench    the newest Attack Lab result and the newest benchmark summary, one of each (see below)
MANIFEST.json               the SHA-256 and size of every file above, so `--check` notices any later change
```

**Not copied, ever:** `operators.json`, `keys/`, `.env`, session files, anything else in the folder.

**Cleaned in the registry copy** (the dashboard never shows these, and they are not yours to publish): the `sessions` table (a secret's hash,
owner and sandbox ids), the arguments kept in `regression_cases.input_json` (real call inputs; their hash and shape stay), and the
`calls.session_id` link. `--drop-demand` also empties `demand`, the search text agents typed. Deleted rows are really gone: the copy is
vacuumed with `secure_delete` on, and the test proves the text is not left in the file.

**Refuses to write anything** when the files about to be published hold a secret-shaped string (the scanner of gate G1), the value of any
`*KEY`/`*TOKEN`/`*SECRET`/`*PASSWORD` variable in your environment or in a `.env` file, or your home folder or user name in a path. Packages
are opened and every file in them is looked at too. A finding names the file and the kind, never the text. The files are not edited to make
a finding go away: a ledger is hash-chained, and a result that was changed by hand is not a result.

**Why one run per kind.** The dashboard shows the newest file by modification time. A git checkout and a Docker build give every file the
same time, so with several files "newest" would be a coin toss. One attack run and one benchmark summary are copied, the newest.

**Line endings.** `.json` and `.jsonl` are written with LF (Git is set to LF for them, and a CRLF file would change when committed, which
would break the manifest). A ledger's chain covers the events, not the line ends; the script checks that every chain that verified in your
data folder still verifies in the copy.

Exit status: 0 done, 1 refused or something is wrong, 2 bad command line. Proven by `tests/test_export_showcase_data.py`.
"""

from __future__ import annotations

import argparse
import contextlib
import getpass
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import tarfile
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from toolforge import __version__
from toolforge.errors import ToolForgeError
from toolforge.ledger import read_ledger, verify_chain
from toolforge.registry.backup import DB_NAME, classify
from toolforge.registry.db import MIGRATIONS
from toolforge.services.corroborate import STATUSES as OPINION_STATUSES
from toolforge.showcase.app import SNAPSHOT_DIRS
from toolforge.verify import secretscan

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "showcase-data"
FORMAT = 1
MANIFEST = "MANIFEST.json"
RUNS_DIR = "runs"
# Everything this script writes. `--replace` removes exactly these and leaves the rest (the folder's README) alone.
ENTRIES = (DB_NAME, *SNAPSHOT_DIRS, RUNS_DIR, MANIFEST)
KEEP_BESIDE = ("README.md",)

MIB = 1024 * 1024
MAX_FILE = 50 * MIB  # GitHub warns at 50 MB and refuses at 100 MB
MAX_RESULT = 2 * MIB  # the dashboard refuses to read a result file larger than this
MAX_LEDGER = 8 * MIB  # and a ledger larger than this (`toolforge.ledger.MAX_LEDGER_BYTES`)
MAX_BLOB_MEMBER = 8 * MIB
MAX_BLOB_MEMBERS = 2000
MAX_BLOB_TOTAL = 64 * MIB
CHUNK = MIB

_SEGMENT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._@+-]{0,119}")
_LEDGER_FILE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._@+-]{0,110}\.jsonl?")
_REF = re.compile(r"[a-z0-9_]+@[0-9A-Za-z.+-]+")  # `toolforge.services.corroborate._SAFE_REF`
_SHA256 = re.compile(r"[0-9a-f]{64}")
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL", re.IGNORECASE)
_NOT_A_VALUE = ("_HEADER", "_FILE", "_PATH", "_URL", "_ENABLED", "_PROVIDER", "_NAME", "_DIR")
_MIN_SECRET = 8
# `/Users/<name>` and `C:\Users\<name>` are a person's machine; `/home/<name>` is, unless the name is one a container or sandbox uses.
_PERSONAL_PATH = re.compile(
    r"(?:(?<![A-Za-z0-9_])/Users/|(?<![A-Za-z0-9_])/home/|[A-Za-z]:\\{1,2}Users\\{1,2})([A-Za-z0-9._-]{2,64})",
    re.IGNORECASE,
)
_SHARED_NAMES = frozenset(
    {
        "user",
        "sandbox",
        "app",
        "runner",
        "node",
        "nobody",
        "ubuntu",
        "agent",
        "tool",
        "toolforge",
        "minilocker",
    }
    | {
        "appuser",
        "work",
        "workspace",
        "shared",
        "public",
        "default",
        "name",
        "username",
        "me",
        "you",
        "claude",
    }
)


class ExportError(Exception):
    """Something that stops the export. The message never holds the text of a secret."""


# --- what must not be published ---------------------------------------------------------------------------------------------


def _parse_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name = name.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name] = value
    return values


def secret_values(env: Mapping[str, str], env_files: Iterable[Path] = ()) -> list[str]:
    """The values of variables named like a secret, from the environment and from `.env` files. Short values are not secrets."""
    found: dict[str, str] = dict(env)
    for path in env_files:
        found.update(_parse_env_file(path))
    out = {
        value
        for name, value in found.items()
        if _SECRET_NAME.search(name)
        and not name.upper().endswith(_NOT_A_VALUE)
        and len(value) >= _MIN_SECRET
        and not value.isspace()
    }
    return sorted(out)


def personal_strings(*places: Path) -> list[str]:
    """Strings that name this machine's owner: the home folder, the folders being read and written, and the user name as a path part."""
    strings: set[str] = set()
    candidates = [Path.home(), *places]
    for place in candidates:
        for text in {str(place), str(place.resolve())}:
            if len(Path(text).parts) >= 3 or (os.name == "nt" and len(Path(text).parts) >= 2):
                strings.add(text)
    with contextlib.suppress(Exception):  # getpass raises a bare OSError or KeyError on some systems
        user = getpass.getuser()
        if len(user) >= 3 and user.lower() not in _SHARED_NAMES:
            strings |= {f"/home/{user}", f"/Users/{user}", f"C:\\Users\\{user}", f"C:\\\\Users\\\\{user}"}
    return sorted(strings)


@dataclass(frozen=True)
class Leak:
    """Where something that must not be published is. Deliberately has no field for the text."""

    kind: str
    file: str
    line: int = 0

    def text(self) -> str:
        return f"{self.file}{f' line {self.line}' if self.line else ''}: {self.kind}"


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def scan_text(text: str, where: str, secrets: list[str], personal: list[str]) -> list[Leak]:
    leaks: list[Leak] = []
    for value in secrets:
        for needle in {value, json.dumps(value)[1:-1]}:
            at = text.find(needle)
            if at >= 0:
                leaks.append(
                    Leak("holds the value of one of your secret variables", where, _line_of(text, at))
                )
                break
    folded = text.lower()
    for item in personal:
        at = folded.find(item.lower())
        if at >= 0:
            leaks.append(Leak("holds a path that names this machine's user", where, _line_of(text, at)))
            break
    for match in _PERSONAL_PATH.finditer(text):
        if match.group(1).lower() not in _SHARED_NAMES:
            leaks.append(
                Leak(
                    "holds a path that looks like a person's home folder",
                    where,
                    _line_of(text, match.start()),
                )
            )
            break
    leaks += [
        Leak(f"holds a secret-shaped string ({f.pattern})", where, f.line)
        for f in secretscan.scan(text, where)
    ]
    return leaks


def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


def _scan_blob(path: Path, where: str, secrets: list[str], personal: list[str]) -> list[Leak]:
    """Open a stored package (a plain or a gzipped tar, whatever its name says) and look at every file in it."""
    leaks: list[Leak] = []
    total = count = 0
    try:
        with tarfile.open(path, mode="r:*") as tar:
            for member in tar:
                if not member.isreg():
                    continue
                count += 1
                total += member.size
                if count > MAX_BLOB_MEMBERS or total > MAX_BLOB_TOTAL or member.size > MAX_BLOB_MEMBER:
                    return [*leaks, Leak("is too large to look through, so it was not checked", where)]
                handle = tar.extractfile(member)
                if handle is None:
                    continue
                leaks += scan_text(_decode(handle.read()), f"{where}:{member.name[:80]}", secrets, personal)
    except (tarfile.TarError, OSError, EOFError, ValueError):
        return [*leaks, Leak("could not be opened as a package, so it was not checked", where)]
    return leaks


def _scan_database(path: Path, secrets: list[str], personal: list[str]) -> list[Leak]:
    where = path.name
    raw = path.read_bytes()
    leaks: list[Leak] = []
    for value in secrets:
        if value.encode("utf-8") in raw:
            leaks.append(Leak("holds the value of one of your secret variables", where))
    try:
        with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            tables = [
                r[0]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
            ]
            for table in tables:
                quoted = '"' + table.replace('"', '""') + '"'
                for number, row in enumerate(conn.execute(f"SELECT * FROM {quoted}"), start=1):  # noqa: S608 (a table name read from sqlite_master, quoted)
                    for leak in scan_text(
                        json.dumps(row, default=repr), f"{where} (table {table})", secrets, personal
                    ):
                        leaks.append(Leak(leak.kind, leak.file, number))
    except sqlite3.Error:
        leaks.append(Leak("could not be read as a registry, so it was not checked", where))
    return _unique(leaks)


def _unique(leaks: list[Leak]) -> list[Leak]:
    seen: set[tuple[str, str]] = set()
    out: list[Leak] = []
    for leak in leaks:
        key = (leak.kind, leak.file)
        if key not in seen:
            seen.add(key)
            out.append(leak)
    return out


def scan_tree(root: Path, secrets: list[str], personal: list[str]) -> list[Leak]:
    """Everything under `root` that is about to be published: look at every file, inside packages too."""
    leaks: list[Leak] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        where = path.relative_to(root).as_posix()
        if path.name == DB_NAME and path.parent == root:
            leaks += _scan_database(path, secrets, personal)
        elif path.name.endswith(".tar.gz"):
            leaks += _unique(_scan_blob(path, where, secrets, personal))
        elif path.stat().st_size > MAX_FILE:
            leaks.append(Leak("is too large to look through, so it was not checked", where))
        else:
            leaks += _unique(scan_text(_decode(path.read_bytes()), where, secrets, personal))
    return leaks


# --- copying ---------------------------------------------------------------------------------------------------------------


def read_plain(path: Path, limit: int) -> bytes:
    """The bytes of a plain file that is not a link and not larger than `limit`."""
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        raise ExportError(
            f"{path.name!r} could not be opened (it may be a link, or you may not be allowed to read it)"
        ) from None
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ExportError(f"{path.name!r} is not a plain file")
        if info.st_size > limit:
            raise ExportError(
                f"{path.name!r} is {info.st_size // MIB} MB, more than the {limit // MIB} MB this export carries"
            )
        return handle.read()


def put(stage: Path, relative: str, data: bytes) -> None:
    target = stage.joinpath(*relative.split("/"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def lf(relative: str, data: bytes) -> bytes:
    """`.json` and `.jsonl` with LF line ends (see the module's note on line endings)."""
    return data.replace(b"\r\n", b"\n") if relative.endswith((".json", ".jsonl")) else data


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return (
        conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone()
        is not None
    )


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')}


def copy_registry(source: Path, target: Path, *, drop_demand: bool) -> dict[str, int]:
    """SQLite's own copy of the registry, cleaned, vacuumed and closed. Returns how many rows were cleaned, by table."""
    cleaned: dict[str, int] = {}
    try:
        with contextlib.closing(
            sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        ) as src:
            with contextlib.closing(sqlite3.connect(target, isolation_level=None)) as dst:
                src.backup(dst)
                dst.execute("PRAGMA journal_mode = DELETE")
                dst.execute(
                    "PRAGMA secure_delete = ON"
                )  # a deleted row's bytes are overwritten, not left in a free page
                if _table_exists(dst, "sessions"):
                    cleaned["sessions"] = dst.execute("DELETE FROM sessions").rowcount
                if _table_exists(dst, "regression_cases") and "input_json" in _columns(
                    dst, "regression_cases"
                ):
                    cleaned["regression_cases"] = dst.execute(
                        "UPDATE regression_cases SET input_json = NULL WHERE input_json IS NOT NULL"
                    ).rowcount
                if _table_exists(dst, "calls") and "session_id" in _columns(dst, "calls"):
                    cleaned["calls"] = dst.execute(
                        "UPDATE calls SET session_id = NULL WHERE session_id IS NOT NULL"
                    ).rowcount
                if drop_demand and _table_exists(dst, "demand"):
                    cleaned["demand"] = dst.execute("DELETE FROM demand").rowcount
                dst.execute("VACUUM")
                if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ExportError("the copy of the registry failed SQLite's integrity check")
    except sqlite3.Error as exc:
        raise ExportError(
            f"the registry could not be copied ({type(exc).__name__}); is another process holding a long write, "
            "or is the folder read-only?"
        ) from None
    return cleaned


def _newest(base: Path, patterns: tuple[str, ...]) -> Path | None:
    found: list[tuple[float, str, Path]] = []
    for pattern in patterns:
        try:
            for path in base.glob(pattern):
                if path.is_file() and not path.is_symlink():
                    found.append((path.stat().st_mtime, path.as_posix(), path))
        except OSError:
            continue
    return max(found)[2] if found else None


@dataclass
class Summary:
    tools: int = 0
    versions: int = 0
    blobs: int = 0
    ledgers: int = 0
    chains_checked: int = 0
    reports: int = 0
    opinions: dict[str, int] = field(default_factory=dict)
    approvals: int = 0
    attacks: str | None = None
    bench: str | None = None
    people: list[str] = field(default_factory=list)
    cleaned: dict[str, int] = field(default_factory=dict)
    files: int = 0
    bytes: int = 0
    notes: list[str] = field(default_factory=list)


def _chain_ok(path: Path) -> bool | None:
    """True or False for a ledger file, None when it holds no events (or MiniLocker is not there to ask)."""
    try:
        events, _problem = read_ledger(path)
        return verify_chain(events)[0] if events else None
    except ToolForgeError:
        return None


def _copy_ledgers(home: Path, stage: Path, labels: list[str], summary: Summary) -> None:
    skipped = 0
    for label in labels:
        folder = home / "ledgers" / label
        if not _SEGMENT.fullmatch(label) or not folder.is_dir() or folder.is_symlink():
            continue
        for current, dirs, names in os.walk(folder, followlinks=False):
            dirs.sort()
            relative = Path(current).relative_to(home / "ledgers")
            if len(relative.parts) > 3 or not all(_SEGMENT.fullmatch(part) for part in relative.parts):
                skipped += len(names)
                dirs.clear()
                continue
            for name in sorted(names):
                path = Path(current) / name
                if not _LEDGER_FILE.fullmatch(name) or path.is_symlink():
                    skipped += 1
                    continue
                member = f"ledgers/{(relative / name).as_posix()}"
                data = lf(member, read_plain(path, MAX_LEDGER if name.endswith(".jsonl") else MAX_RESULT))
                put(stage, member, data)
                if name.endswith(".jsonl"):
                    summary.ledgers += 1
                    before = _chain_ok(path)
                    after = _chain_ok(stage.joinpath(*member.split("/")))
                    if before and not after:
                        raise ExportError(
                            f"the ledger {member} verified in your data folder but not in the copy"
                        )
                    summary.chains_checked += 1 if after else 0
                elif name == "blast-radius.json":
                    summary.reports += 1
    if skipped:
        summary.notes.append(
            f"{skipped} file(s) in the ledger folders are not of a shape the dashboard reads and were left out"
        )


def _copy_opinions(home: Path, stage: Path, labels: list[str], summary: Summary) -> None:
    for label in labels:
        path = home / "corroboration" / f"{label}.json"
        if not _REF.fullmatch(label) or not path.is_file() or path.is_symlink():
            continue
        data = lf(path.name, read_plain(path, MAX_RESULT))
        try:
            document = json.loads(data)
        except ValueError:
            raise ExportError(f"corroboration/{path.name} is not JSON") from None
        status = document.get("status") if isinstance(document, dict) else None
        if status not in OPINION_STATUSES:
            raise ExportError(
                f"corroboration/{path.name} is not a saved second opinion (its status is not one of {OPINION_STATUSES})"
            )
        put(stage, f"corroboration/{path.name}", data)
        summary.opinions[status] = summary.opinions.get(status, 0) + 1


def _copy_approvals(home: Path, stage: Path, ids: list[int], summary: Summary) -> None:
    for approval_id in ids:
        path = home / "approvals" / f"{approval_id}.json"
        if path.is_file() and not path.is_symlink():
            put(stage, f"approvals/{path.name}", lf(path.name, read_plain(path, MAX_RESULT)))
            summary.approvals += 1


def _copy_runs(runs: Path, stage: Path, summary: Summary) -> None:
    for kind, patterns in (("attacks", ("*.json", "*/*.json")), ("bench", ("*/summary.json",))):
        newest = _newest(runs / kind, patterns)
        if newest is None:
            summary.notes.append(f"no {kind} result under {runs / kind}; the dashboard will say so")
            continue
        relative = f"{RUNS_DIR}/{kind}/{newest.relative_to(runs / kind).as_posix()}"
        data = lf(relative, read_plain(newest, MAX_RESULT))
        try:
            document = json.loads(data)
        except ValueError:
            raise ExportError(f"the newest {kind} result ({newest.name}) is not JSON") from None
        if not isinstance(document, dict):
            raise ExportError(f"the newest {kind} result ({newest.name}) is not a JSON object")
        put(stage, relative, data)
        setattr(summary, kind, newest.relative_to(runs / kind).as_posix())


# --- the manifest and the check ----------------------------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def _listed(root: Path) -> list[Path]:
    """The files of the folder that the export owns, sorted."""
    files: list[Path] = []
    for name in ENTRIES:
        if name == MANIFEST:
            continue
        path = root / name
        if path.is_file():
            files.append(path)
        elif path.is_dir():
            files += [p for p in path.rglob("*") if p.is_file() or p.is_symlink()]
    return sorted(files)


def write_manifest(root: Path, summary: Summary) -> None:
    files = {
        p.relative_to(root).as_posix(): {"size": p.stat().st_size, "sha256": _sha256(p)}
        for p in _listed(root)
    }
    summary.files, summary.bytes = len(files), sum(v["size"] for v in files.values())
    document = {
        "format": FORMAT,
        "toolforge_version": __version__,
        "exported_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tools": summary.tools,
        "versions": summary.versions,
        "second_opinions": summary.opinions,
        "attack_result": summary.attacks,
        "bench_result": summary.bench,
        "files": files,
    }
    (root / MANIFEST).write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def check(root: Path, secrets: list[str] | None = None, personal: list[str] | None = None) -> list[str]:
    """What is wrong with an exported folder, as sentences. An empty list means it is what the export wrote and it is safe to publish."""
    manifest_path = root / MANIFEST
    if not manifest_path.is_file():
        return [f"{root.name}/{MANIFEST} is missing: this folder was not written by the export script"]
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        listed = manifest["files"]
        if manifest["format"] != FORMAT or not isinstance(listed, dict):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        return [f"{MANIFEST} cannot be read, or is not a format {FORMAT} manifest"]
    problems: list[str] = []
    for name, entry in sorted(listed.items()):
        path = root.joinpath(*name.split("/"))
        if not path.is_file() or path.is_symlink():
            problems.append(f"{name} is listed in the manifest but missing")
        elif path.stat().st_size != entry.get("size") or _sha256(path) != entry.get("sha256"):
            problems.append(f"{name} is not what the export wrote (its size or SHA-256 changed)")
    present = {p.relative_to(root).as_posix() for p in _listed(root)}
    problems += [f"{name} is here but not in the manifest" for name in sorted(present - set(listed))]
    stray = [p.name for p in root.iterdir() if p.name not in ENTRIES and p.name not in KEEP_BESIDE]
    problems += [f"{name} does not belong in the data folder" for name in sorted(stray)]
    database = root / DB_NAME
    if database.is_file():
        problems += _check_registry(database)
    leaks = scan_tree(root, secret_values(os.environ) if secrets is None else secrets, personal or [])
    problems += [f"{leak.text()}" for leak in leaks]
    return problems


def _check_registry(path: Path) -> list[str]:
    problems: list[str] = []
    try:
        with contextlib.closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                problems.append("the registry failed SQLite's integrity check")
            version = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] or 0
            if version > max(m.version for m in MIGRATIONS):
                problems.append(
                    f"the registry is at schema version {version}, newer than this ToolForge knows"
                )
            if (
                _table_exists(conn, "sessions")
                and conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            ):
                problems.append("the registry still holds session rows")
            if (
                _table_exists(conn, "regression_cases")
                and conn.execute(
                    "SELECT COUNT(*) FROM regression_cases WHERE input_json IS NOT NULL"
                ).fetchone()[0]
            ):
                problems.append("the registry still holds stored call inputs")
    except sqlite3.Error:
        problems.append("the registry cannot be opened")
    return problems


# --- the export ------------------------------------------------------------------------------------------------------------


def export(
    home: Path,
    out: Path,
    runs: Path,
    *,
    env: Mapping[str, str] | None = None,
    env_files: Iterable[Path] = (),
    replace: bool = False,
    drop_demand: bool = False,
    allow_missing_blobs: bool = False,
) -> Summary:
    """Write `out`. Raises `ExportError` and leaves `out` as it was when anything is wrong or anything must not be published."""
    home, out = home.expanduser(), out.expanduser()
    database = home / DB_NAME
    if not database.is_file() or database.is_symlink():
        raise ExportError(f"there is no registry in {home.name!r}: no {DB_NAME}")
    if out.is_symlink():
        raise ExportError("the output folder is a link")
    if out.resolve() == home.resolve() or home.resolve() in out.resolve().parents:
        raise ExportError("the output folder is inside the data folder it copies")
    present = [name for name in ENTRIES if (out / name).exists() or (out / name).is_symlink()]
    if present and not replace:
        raise ExportError(
            f"{out.name!r} already holds an export ({', '.join(present[:3])}); pass --replace to replace it"
        )

    secrets = secret_values(os.environ if env is None else env, [*env_files, home / ".env"])
    personal = personal_strings(home, out.resolve().parent, runs)
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".export-", dir=out.parent))
    summary = Summary()
    try:
        summary.cleaned = copy_registry(database, stage / DB_NAME, drop_demand=drop_demand)
        with contextlib.closing(
            sqlite3.connect((stage / DB_NAME).resolve().as_uri() + "?mode=ro", uri=True)
        ) as conn:
            versions = conn.execute("SELECT name, version, blob_sha FROM versions ORDER BY id").fetchall()
            ids = [int(r[0]) for r in conn.execute("SELECT id FROM approvals ORDER BY id")]
            summary.people = sorted(
                {r[0] for r in conn.execute("SELECT decided_by FROM approvals WHERE decided_by IS NOT NULL")}
            )
            summary.tools = conn.execute("SELECT COUNT(*) FROM tools").fetchone()[0]
        summary.versions = len(versions)
        labels = [f"{name}@{version}" for name, version, _ in versions]

        missing: list[str] = []
        for sha in sorted({b for _, _, b in versions if b}):
            source = home / "blobs" / f"{sha}.tar.gz"
            if not _SHA256.fullmatch(sha) or classify(f"blobs/{sha}.tar.gz") != "blob":
                raise ExportError("the registry names a package that is not a SHA-256")
            if not source.is_file() or source.is_symlink():
                missing.append(sha[:12])
                continue
            data = read_plain(source, MAX_FILE)
            if hashlib.sha256(data).hexdigest() != sha:
                raise ExportError(f"the package {sha[:12]} is damaged: its content does not match its name")
            put(stage, f"blobs/{sha}.tar.gz", data)
            summary.blobs += 1
        if missing and not allow_missing_blobs:
            raise ExportError(
                f"{len(missing)} stored package(s) the registry lists are not in {home.name!r} ({', '.join(missing[:4])}); "
                "the demo would show tools it cannot open. Fix that, or pass --allow-missing-blobs"
            )
        if missing:
            summary.notes.append(f"{len(missing)} listed package(s) are missing and were left out")

        _copy_ledgers(home, stage, labels, summary)
        _copy_opinions(home, stage, labels, summary)
        _copy_approvals(home, stage, ids, summary)
        _copy_runs(runs.expanduser(), stage, summary)

        leaks = scan_tree(stage, secrets, personal)
        if leaks:
            shown = "\n".join(f"  - {leak.text()}" for leak in leaks[:25])
            more = f"\n  ... and {len(leaks) - 25} more" if len(leaks) > 25 else ""
            raise ExportError(
                f"nothing was written: {len(leaks)} thing(s) must not be published\n{shown}{more}\n"
                "The files were not edited. Remove the cause in your own data (or leave that tool out), then run it again."
            )
        write_manifest(stage, summary)
        problems = check(stage, secrets, personal)
        if problems:
            raise ExportError("the export did not verify: " + "; ".join(problems[:5]))

        out.mkdir(parents=True, exist_ok=True)
        for name in ENTRIES:
            old = out / name
            if old.is_dir() and not old.is_symlink():
                shutil.rmtree(old)
            elif old.exists() or old.is_symlink():
                old.unlink()
        for name in sorted(os.listdir(stage)):
            os.replace(stage / name, out / name)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return summary


def report(summary: Summary, out: Path) -> str:
    lines = [
        f"wrote {out}: {summary.files} files, {summary.bytes / MIB:.2f} MB",
        f"  registry: {summary.tools} tools, {summary.versions} versions, {summary.blobs} stored packages",
        f"  ledgers: {summary.ledgers} files ({summary.chains_checked} hash chains verified in the copy), {summary.reports} Blast Radius reports",
        f"  approvals: {summary.approvals} requests; second opinions: "
        + (", ".join(f"{n} {s}" for s, n in sorted(summary.opinions.items())) or "none"),
        f"  attack result: {summary.attacks or 'none'}; benchmark result: {summary.bench or 'none'}",
    ]
    if summary.cleaned:
        lines.append(
            "  cleaned in the registry copy: "
            + ", ".join(f"{t} ({n} rows)" for t, n in sorted(summary.cleaned.items()))
        )
    if summary.people:
        lines.append(
            "  names that appear as the person who decided an approval (they will be public): "
            + ", ".join(summary.people)
        )
    lines += [f"  note: {note}" for note in summary.notes]
    if not summary.opinions:
        lines.append(
            "  note: no second opinions were found. Run `toolforge corroborate <tool>` first if the demo should show one."
        )
    lines.append(
        f"next: python scripts/export_showcase_data.py --check --out {out}   then   git add {out.name}"
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from toolforge.config import Settings

    parser = argparse.ArgumentParser(
        description="Export the data the public demo shows. See the top of this file."
    )
    parser.add_argument(
        "--home", type=Path, help="your ToolForge data folder (default: TOOLFORGE_HOME, else ~/.toolforge)"
    )
    parser.add_argument(
        "--runs",
        type=Path,
        default=ROOT / "runs",
        help="where `toolforge attacks` and `python -m bench` wrote (default: ./runs)",
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help="the folder to write (default: ./showcase-data)"
    )
    parser.add_argument("--replace", action="store_true", help="replace an earlier export in --out")
    parser.add_argument(
        "--drop-demand", action="store_true", help="also leave out what agents searched for and did not find"
    )
    parser.add_argument(
        "--allow-missing-blobs",
        action="store_true",
        help="carry on when a listed package is not in the data folder",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="check --out again (hashes, cleaned tables, secrets) and write nothing",
    )
    args = parser.parse_args(argv)
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8", errors="replace")

    try:
        if args.check:
            files = [ROOT / ".env"]
            problems = check(
                args.out, secret_values(os.environ, files), personal_strings(args.out.resolve().parent)
            )
            if problems:
                print(
                    f"{args.out} is NOT safe to publish as it is:\n" + "\n".join(f"  - {p}" for p in problems)
                )
                return 1
            print(
                f"{args.out}: every file is what the export wrote, and nothing that must not be published was found"
            )
            return 0
        home = args.home if args.home is not None else Settings().home
        summary = export(
            home,
            args.out,
            args.runs,
            env_files=[ROOT / ".env"],
            replace=args.replace,
            drop_demand=args.drop_demand,
            allow_missing_blobs=args.allow_missing_blobs,
        )
    except ExportError as exc:
        print(f"export refused: {exc}", file=sys.stderr)
        return 1
    print(report(summary, args.out))
    return 0


__all__ = [
    "ExportError",
    "Leak",
    "Summary",
    "check",
    "export",
    "main",
    "personal_strings",
    "scan_tree",
    "secret_values",
]


if __name__ == "__main__":
    sys.exit(main())
