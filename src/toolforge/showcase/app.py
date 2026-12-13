"""One server for a public demo: the website at `/`, the dashboard at `/dashboard`, read-only and already signed in.

**What a visitor can do.** Read. At start-up a `viewer` operator is made and its token is handed to the page by `GET /demo/config`, so
nobody types anything. That token is public on purpose: a viewer is refused on every route that changes anything (`require_admin`,
enumerated in `tests/test_dashboard_operators.py`). The server refuses to start when `TOOLFORGE_DASHBOARD_TOKEN` is set, because that
token is an admin's.

**What is published.** The dashboard never reads the data folder directly. At start-up the registry, the package blobs, the ledgers, the
second opinions and the approval files are copied into a temporary home, and only that copy is served. `operators.json`, signing keys and
anything else in the folder are not copied. The copy is removed on exit. Publishing (a non-loopback address or a public host name) needs
the data folder to be named, so a developer's own `~/.toolforge` is never put online by default.

**Recorded data.** Overdue approval requests are not auto-denied here: the page shows the state that was recorded.

`Host` and `Origin` are checked on every route by the dashboard's `NetGuard`, except `/healthz`, which a hosting platform calls with a
`Host` of its own choosing and which says only `ok`.
"""

from __future__ import annotations

import contextlib
import json
import re
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from toolforge.config import Settings
from toolforge.dashboard.app import Dashboard, build_dashboard
from toolforge.errors import ConfigError
from toolforge.netguard import is_loopback, token_text
from toolforge.operators import VIEWER, OperatorStore
from toolforge.registry.backup import DB_NAME

DEMO_OPERATOR = "demo-visitor"
# Everything the dashboard reads besides the database. An allow-list: what is not named here is never published.
SNAPSHOT_DIRS = ("blobs", "ledgers", "corroboration", "approvals")
SITE_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".woff2": "font/woff2",
    ".txt": "text/plain; charset=utf-8",
}
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
}
# The page carries the same policy in a <meta> tag; `frame-ancestors` only works as a header.
SITE_CSP = "default-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
_HOST_NAME = re.compile(r"[a-z0-9]([a-z0-9.-]{0,251}[a-z0-9])?(:\d{1,5})?")


def public_host_name(value: str) -> str:
    """`https://demo.example.org/` and `demo.example.org` both become `demo.example.org`. Empty stays empty."""
    text = value.strip().lower().removeprefix("https://").rstrip("/")
    if text and not _HOST_NAME.fullmatch(text):
        raise ConfigError(
            "TOOLFORGE_SHOWCASE_PUBLIC_HOST must be a host name such as demo.example.org, without a path",
            hint="copy the host from the address your hosting service gave you",
        )
    return text


def _skip_links(folder: str, names: list[str]) -> list[str]:
    return [name for name in names if (Path(folder) / name).is_symlink()]


def snapshot(data: Path, home: Path) -> bool:
    """Copy what the dashboard reads from `data` into `home`. Returns False when `data` holds no registry."""
    home.mkdir(parents=True, exist_ok=True)
    database = data / DB_NAME
    found = database.is_file() and not database.is_symlink()
    if found:
        try:  # SQLite's own copy, so a registry that is in use is copied consistently
            with (
                contextlib.closing(
                    sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
                ) as source,
                contextlib.closing(sqlite3.connect(home / DB_NAME)) as target,
            ):
                source.backup(target)
        except (
            sqlite3.OperationalError
        ):  # a read-only folder, where SQLite cannot make the files a WAL database wants
            for suffix in ("", "-wal", "-shm"):
                part = data / (DB_NAME + suffix)
                if part.is_file():
                    shutil.copyfile(part, home / part.name)
    for name in SNAPSHOT_DIRS:
        folder = data / name
        if folder.is_dir() and not folder.is_symlink():
            shutil.copytree(folder, home / name, ignore=_skip_links)
    return found


def site_file(root: Path, path: str) -> Path | None:
    """The file of the built website that `path` names, or None. `root` must be resolved. Nothing outside it is ever returned."""
    parts = [part for part in path.split("/") if part]
    if any(part.startswith(".") or "\\" in part or "\x00" in part for part in parts):
        return None
    target = root.joinpath(*parts)
    try:
        if target.is_dir():
            target = target / "index.html"
        real = target.resolve(strict=True)
    except (OSError, ValueError):
        return None
    if not real.is_relative_to(root) or not real.is_file() or real.suffix not in SITE_TYPES:
        return None
    return real


async def _send(
    send: Any, status: int, body: bytes, content_type: str, headers: dict[str, str], *, head: bool = False
) -> None:
    out = {"content-type": content_type, "content-length": str(len(body)), **SECURITY_HEADERS, **headers}
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in out.items()],
        }
    )
    await send({"type": "http.response.body", "body": b"" if head else body})


class ShowcaseApp:
    """Route a request to the dashboard or to the website. A pure ASGI app."""

    def __init__(self, dashboard: Dashboard, site: Path, demo_token: str) -> None:
        self._dashboard = dashboard
        self._site = site.resolve()
        self._config = json.dumps({"token": demo_token, "role": VIEWER}).encode("utf-8")

    def __repr__(self) -> str:
        return "ShowcaseApp()"

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        guarded = self._dashboard.guarded
        kind = scope.get("type")
        if kind == "lifespan":
            await guarded(scope, receive, send)
            return
        if kind != "http":
            if kind == "websocket":
                await send({"type": "websocket.close", "code": 1008})
            return
        path, method = scope.get("path", ""), scope.get("method", "")
        if path == "/healthz":
            await _send(
                send,
                200,
                b"ok",
                "text/plain; charset=utf-8",
                {"Cache-Control": "no-store"},
                head=method == "HEAD",
            )
            return
        if path == "/api" or path.startswith(("/api/", "/static/")):
            await guarded(scope, receive, send)
            return
        if path in ("/dashboard", "/dashboard/"):
            await guarded({**scope, "path": "/", "raw_path": b"/"}, receive, send)
            return
        # "/" asks for no token, so this is the guard's `Host` and `Origin` check alone.
        refused = guarded.evaluate(scope.get("headers") or [], "/")
        if refused:
            await _send(send, refused, b"", "text/plain; charset=utf-8", {})
            return
        if method not in ("GET", "HEAD"):
            await _send(send, 405, b"method not allowed", "text/plain; charset=utf-8", {"Allow": "GET, HEAD"})
            return
        head = method == "HEAD"
        if path == "/demo/config":
            await _send(send, 200, self._config, "application/json", {"Cache-Control": "no-store"}, head=head)
            return
        found = site_file(self._site, path)
        if found is None:
            await _send(send, 404, b"not found", "text/plain; charset=utf-8", {}, head=head)
            return
        headers = {"Cache-Control": "no-cache", "Content-Security-Policy": SITE_CSP}
        await _send(send, 200, found.read_bytes(), SITE_TYPES[found.suffix], headers, head=head)


@dataclass
class Showcase:
    """The app to serve and what it owns. `close()` closes the registry and removes the temporary copy of the data."""

    app: ShowcaseApp
    dashboard: Dashboard
    host: str
    port: int
    data: Path
    has_data: bool
    token: str = field(repr=False)
    _workdir: tempfile.TemporaryDirectory[str] = field(repr=False)

    def close(self) -> None:
        self.dashboard.close()
        self._workdir.cleanup()


def build_showcase(
    settings: Settings,
    *,
    site: Path,
    port: int,
    host: str | None = None,
    data: Path | None = None,
    runs_dir: Path | None = None,
) -> Showcase:
    """Build the showcase. Raises `ConfigError`, before anything listens, for a setup that would publish more than a read-only demo."""
    if token_text(settings.dashboard_token) is not None:
        raise ConfigError(
            "TOOLFORGE_DASHBOARD_TOKEN is set. It is an admin token, and the showcase hands its token to every visitor",
            hint="unset it for this process (check .env too); the showcase makes its own read-only token",
        )
    public = public_host_name(settings.showcase_public_host)
    bind = host or ("0.0.0.0" if public else "127.0.0.1")  # noqa: S104 (only when a public host name says it is meant)
    named = data if data is not None else settings.showcase_data
    exposed = bool(public) or not is_loopback(bind)
    if not is_loopback(bind) and not public:
        raise ConfigError(
            f"the showcase would listen on {bind} with no public host name, so it would refuse every visitor",
            hint="set TOOLFORGE_SHOWCASE_PUBLIC_HOST to the host name visitors use",
        )
    if exposed and named is None:
        raise ConfigError(
            "a public showcase needs its data folder named, so that your own registry is never published by default",
            hint="set TOOLFORGE_SHOWCASE_DATA or pass --data",
        )
    source = (named if named is not None else settings.home).expanduser()
    if named is not None and not source.is_dir():
        raise ConfigError(f"the showcase data folder {source.name!r} does not exist", hint="check --data")
    if not (site / "index.html").is_file():
        raise ConfigError(
            "the website is not built",
            hint="run `python scripts/build_site.py --dashboard-url dashboard` first, or pass --site",
        )

    workdir = tempfile.TemporaryDirectory(prefix="toolforge-showcase-")
    try:
        home = Path(workdir.name) / "home"
        has_data = snapshot(source, home)
        _, token = OperatorStore(home).add(DEMO_OPERATOR, VIEWER)
        served = settings.model_copy(
            update={
                "home": home,
                "dashboard_host": bind,
                "dashboard_port": port,
                "dashboard_allowed_hosts": [*settings.dashboard_allowed_hosts, *([public] if public else [])],
                "dashboard_allowed_origins": [
                    *settings.dashboard_allowed_origins,
                    *([f"https://{public}"] if public else []),
                ],
            }
        )
        runs = runs_dir if runs_dir is not None else source / "runs"
        if runs_dir is None and not runs.is_dir() and not exposed:
            runs = Path("runs")  # where `toolforge attacks` writes for a developer in the repository
        dashboard = build_dashboard(served, runs_dir=runs, expire_approvals=False)
    except BaseException:
        workdir.cleanup()
        raise
    return Showcase(
        ShowcaseApp(dashboard, site, token), dashboard, bind, port, source, has_data, token, workdir
    )


__all__ = [
    "DEMO_OPERATOR",
    "SNAPSHOT_DIRS",
    "Showcase",
    "ShowcaseApp",
    "build_showcase",
    "public_host_name",
    "site_file",
    "snapshot",
]
