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

**One live thing.** `GET /demo/wellknown?q=` asks the Wellknown index (the Partners page's search box). The key is read from the settings of
this process and never leaves it: the reply holds the client's `status`, its `note` and the listings, as text. The query is capped
(`MAX_DEMO_QUERY`), a secret-shaped query is refused by the client before anything is sent, and an `Allowance` limits how often it may be
asked, for one caller and for everybody, because the index and its key are shared. Nothing is stored. Behind a proxy every caller can look
like one address, and then the two limits are the same limit; that is safe, only less fair.

**And one that runs something.** `POST /demo/second-opinion` runs a fixed tool's own tests again at Sandcovery, with BoxLite behind it
(`second_opinion.py`). It takes only the outage switch, as JSON, from a page of this server: the `Origin` header must be there and name
the same host as `Host`. `GET` on the same path says whether a run is possible and contacts nobody.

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
import time
import urllib.parse
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import anyio

from toolforge.config import Settings
from toolforge.dashboard.app import Dashboard, build_dashboard
from toolforge.errors import ConfigError
from toolforge.netguard import is_loopback, token_text
from toolforge.operators import VIEWER, OperatorStore, now_iso
from toolforge.partners.wellknown import WellknownClient
from toolforge.registry.backup import DB_NAME
from toolforge.showcase.delivery import shaped
from toolforge.showcase.second_opinion import (
    COOLDOWN_S,
    DAILY_CAP,
    DAY_S,
    LiveSecondOpinion,
)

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
WELLKNOWN_PATH = "/demo/wellknown"
SECOND_OPINION_PATH = "/demo/second-opinion"
MAX_BODY = 256  # `{"simulate_outage": false}` and some room
MAX_DEMO_QUERY = 120
DEMO_RESULTS = 5
# One caller may search this often, and all callers together this often, per window. The index and its key are shared.
PER_CALLER, OVERALL, WINDOW_S = 6, 30, 60.0
MAX_CALLERS = 2000
API_CSP = "default-src 'none'; sandbox; frame-ancestors 'none'"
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


class Allowance:
    """A sliding window: at most `per_caller` takes by one caller and `overall` by all, in `window_s` seconds. One thread uses it."""

    def __init__(
        self,
        per_caller: int = PER_CALLER,
        overall: int = OVERALL,
        window_s: float = WINDOW_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._per, self._all, self._window, self._clock = per_caller, overall, window_s, clock
        self._seen: dict[str, deque[float]] = {}
        self._together: deque[float] = deque()

    def take(self, caller: str) -> int | None:
        """None when allowed (and counted); else the whole seconds to wait."""
        now = self._clock()
        cutoff = now - self._window
        while self._together and self._together[0] <= cutoff:
            self._together.popleft()
        for key in [k for k, hits in self._seen.items() if not hits or hits[-1] <= cutoff]:
            # A caller who has been quiet for a window is forgotten, so the table cannot grow without end.
            del self._seen[key]
        mine = self._seen.get(caller)
        if mine is not None:
            while mine and mine[0] <= cutoff:
                mine.popleft()
        if len(self._together) >= self._all:
            return max(1, int(self._together[0] + self._window - now) + 1)
        if mine is not None and len(mine) >= self._per:
            return max(1, int(mine[0] + self._window - now) + 1)
        if mine is None:
            # Too many different callers at once: they share one slot rather than grow the table.
            if len(self._seen) >= MAX_CALLERS:
                caller = "*"
            mine = self._seen.setdefault(caller, deque())
        mine.append(now)
        self._together.append(now)
        return None

    def remaining(self) -> int:
        """How many more takes all callers together have in this window."""
        cutoff = self._clock() - self._window
        return max(0, self._all - sum(1 for at in self._together if at > cutoff))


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


def same_origin(headers: list[tuple[bytes, bytes]]) -> bool:
    """One `Origin` header, and it names the host this request was sent to. Stricter than the guard, which lets an absent one through."""
    hosts = [value for key, value in headers if key.lower() == b"host"]
    origins = [value for key, value in headers if key.lower() == b"origin"]
    if len(hosts) != 1 or len(origins) != 1:
        return False
    scheme, _, netloc = origins[0].decode("latin-1").strip().lower().partition("://")
    return scheme in ("http", "https") and netloc == hosts[0].decode("latin-1").strip().lower()


async def _read_body(receive: Any, limit: int) -> bytes | None:
    """The request body, or None when it is longer than `limit` or the client went away."""
    body = b""
    while True:
        message = await receive()
        if message.get("type") != "http.request":
            return None
        body += message.get("body", b"")
        if len(body) > limit:
            return None
        if not message.get("more_body"):
            return body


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

    def __init__(
        self,
        dashboard: Dashboard,
        site: Path,
        demo_token: str,
        *,
        wellknown: WellknownClient | None = None,
        allowance: Allowance | None = None,
        second_opinion: LiveSecondOpinion | None = None,
    ) -> None:
        self._dashboard = dashboard
        self._site = site.resolve()
        self._config = json.dumps({"token": demo_token, "role": VIEWER}).encode("utf-8")
        self._wellknown = wellknown
        self._allowance = allowance or Allowance()
        self._second_opinion = second_opinion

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
        if method == "GET" and path != "/healthz" and not path.startswith("/demo/"):
            is_file = not (path == "/api" or path.startswith("/api/"))
            send = shaped(send, scope.get("headers") or [], is_file=is_file)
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
        if path == SECOND_OPINION_PATH and self._second_opinion is not None:
            await self._check(self._second_opinion, scope, receive, send)
            return
        if method not in ("GET", "HEAD"):
            await _send(send, 405, b"method not allowed", "text/plain; charset=utf-8", {"Allow": "GET, HEAD"})
            return
        head = method == "HEAD"
        if path == "/demo/config":
            await _send(send, 200, self._config, "application/json", {"Cache-Control": "no-store"}, head=head)
            return
        if path == WELLKNOWN_PATH:
            await self._search(scope, send, head=head)
            return
        found = site_file(self._site, path)
        if found is None:
            await _send(send, 404, b"not found", "text/plain; charset=utf-8", {}, head=head)
            return
        headers = {"Cache-Control": "no-cache", "Content-Security-Policy": SITE_CSP}
        await _send(send, 200, found.read_bytes(), SITE_TYPES[found.suffix], headers, head=head)

    async def _check(self, live: LiveSecondOpinion, scope: dict, receive: Any, send: Any) -> None:
        """The live second opinion. `GET` says whether there is one to be had; `POST` runs it."""
        method = scope.get("method", "")
        head = method == "HEAD"

        async def reply(status: int, body: dict[str, Any], extra: dict[str, str] | None = None) -> None:
            raw = json.dumps(body, ensure_ascii=True).encode("utf-8")
            headers = {"Cache-Control": "no-store", "Content-Security-Policy": API_CSP, **(extra or {})}
            await _send(send, status, raw, "application/json", headers, head=head)

        async def refuse(status: int, note: str) -> None:
            await reply(status, {"source": "live", "status": "refused", "note": note})

        if method in ("GET", "HEAD"):
            await reply(200, live.info())
            return
        if method != "POST":
            await _send(
                send, 405, b"method not allowed", "text/plain; charset=utf-8", {"Allow": "GET, HEAD, POST"}
            )
            return
        headers = scope.get("headers") or []
        if not same_origin(headers):
            await refuse(403, "a run can only be started from this site's own page")
            return
        types = [value for key, value in headers if key.lower() == b"content-type"]
        if len(types) != 1 or types[0].split(b";")[0].strip().lower() != b"application/json":
            await refuse(415, "send JSON")
            return
        raw = await _read_body(receive, MAX_BODY)
        if raw is None:
            await refuse(413, "the request is too long")
            return
        try:
            asked = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError):
            asked = None
        # Nothing but the switch: a request that names a tool or carries code is refused, not quietly trimmed.
        if (
            not isinstance(asked, dict)
            or set(asked) - {"simulate_outage"}
            or not isinstance(asked.get("simulate_outage", False), bool)
        ):
            await refuse(400, 'the only thing to send is {"simulate_outage": true or false}')
            return
        outage = asked.get("simulate_outage", False)
        status, body, wait = live.start(outage)
        if body:
            extra = {"Retry-After": str(wait)} if wait is not None else None
            await reply(status, {"source": "live", **body}, extra)
            return
        await reply(200, {"source": "live", **await live.run(outage)})

    async def _search(self, scope: dict, send: Any, *, head: bool) -> None:
        """Ask Wellknown for one visitor. Always JSON: `status` says what happened, and the HTTP status only says whether to try again."""
        headers = {"Cache-Control": "no-store", "Content-Security-Policy": API_CSP}

        async def reply(status: int, body: dict[str, Any], extra: dict[str, str] | None = None) -> None:
            body = {"source": "live", "asked_at": now_iso(), "candidates": [], "note": None, **body}
            raw = json.dumps(body, ensure_ascii=True).encode("utf-8")
            await _send(send, status, raw, "application/json", {**headers, **(extra or {})}, head=head)

        try:
            asked = urllib.parse.parse_qs(
                (scope.get("query_string") or b"").decode("utf-8"), keep_blank_values=True, max_num_fields=8
            ).get("q", [])
        except (UnicodeDecodeError, ValueError):
            asked = []
        query = asked[0].strip() if len(asked) == 1 else ""
        if not query:
            await reply(400, {"status": "refused", "note": "type what you are looking for, once"})
            return
        if len(query) > MAX_DEMO_QUERY:
            await reply(
                400, {"status": "refused", "note": f"the query is longer than {MAX_DEMO_QUERY} characters"}
            )
            return
        if self._wellknown is None:
            await reply(
                200,
                {
                    "status": "not_configured",
                    "query": query,
                    "note": "this server has no Wellknown search configured (TOOLFORGE_WELLKNOWN_ENABLED and TOOLFORGE_WELLKNOWN_BASE_URL), so nothing was asked",
                },
            )
            return
        client = scope.get("client")
        wait = self._allowance.take(str(client[0]) if client else "-")
        if wait is not None:
            await reply(
                429,
                {
                    "status": "rate_limited",
                    "query": query,
                    "note": f"too many searches just now; try again in {wait} seconds",
                },
                {"Retry-After": str(wait)},
            )
            return
        found = await anyio.to_thread.run_sync(self._wellknown.search, query, DEMO_RESULTS)
        await reply(
            200,
            {
                "status": found.status,
                "query": query,
                "note": found.note,
                "candidates": [c.as_dict() for c in found.candidates],
            },
        )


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
    wellknown: WellknownClient | None = None,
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
    if wellknown is None and settings.wellknown_enabled and settings.wellknown_base_url.strip():
        # The key stays in this process; no reply carries it.
        wellknown = WellknownClient.from_settings(settings)
    live = LiveSecondOpinion(
        served,
        dashboard.registry,
        cooldown=Allowance(per_caller=1, overall=1, window_s=COOLDOWN_S),
        daily=Allowance(per_caller=DAILY_CAP, overall=DAILY_CAP, window_s=DAY_S),
    )
    return Showcase(
        ShowcaseApp(dashboard, site, token, wellknown=wellknown, second_opinion=live),
        dashboard,
        bind,
        port,
        source,
        has_data,
        token,
        workdir,
    )


__all__ = [
    "DEMO_OPERATOR",
    "MAX_DEMO_QUERY",
    "SECOND_OPINION_PATH",
    "WELLKNOWN_PATH",
    "Allowance",
    "SNAPSHOT_DIRS",
    "Showcase",
    "ShowcaseApp",
    "build_showcase",
    "public_host_name",
    "same_origin",
    "site_file",
    "snapshot",
]
