"""How the public demo sends an answer: gzip for text, and an ETag for files, so that a visit does not download the same bytes again.

The demo usually runs on a small free host far from its visitor, where bytes and round trips are what a page costs. The operator dashboard
(`toolforge.dashboard`) keeps its `no-store` on everything; only this server changes that, and only for files anyone may have anyway.

* **Files** (the website, the dashboard page and `/static/*`) carry an ETag. A browser asks again each time (`no-cache`) and gets an empty
  304 while the file is unchanged, so a new deploy shows at once. Fonts are kept for a week without asking.
* **API answers** are compressed and otherwise untouched: they stay `no-store`.
* The live event stream, and anything that is not a 200, pass through as they are.
"""

from __future__ import annotations

import functools
import gzip
import hashlib
from collections.abc import Awaitable, Callable
from typing import Any

Send = Callable[[dict[str, Any]], Awaitable[None]]
Headers = list[tuple[bytes, bytes]]

FONT_CACHE = b"public, max-age=604800"
REVALIDATE = b"no-cache"
MIN_GZIP = 1024  # below this the gzip framing costs about what it saves
_COMPRESSIBLE = ("text/", "application/json", "image/svg+xml")


@functools.lru_cache(maxsize=64)
def _pack_file(body: bytes) -> bytes:
    """The files are few and do not change while the server runs, so each is compressed once."""
    return gzip.compress(body, compresslevel=9, mtime=0)


def _values(headers: Headers, name: bytes) -> list[str]:
    return [value.decode("latin-1") for key, value in headers if key.lower() == name]


def accepts_gzip(headers: Headers) -> bool:
    for part in ",".join(_values(headers, b"accept-encoding")).lower().split(","):
        coding, _, parameter = part.partition(";")
        if coding.strip() == "gzip":
            return parameter.replace(" ", "") not in ("q=0", "q=0.0", "q=0.00", "q=0.000")
    return False


def _matches(headers: Headers, etag: str) -> bool:
    asked = ",".join(_values(headers, b"if-none-match"))
    return any(tag.strip().removeprefix("W/") == etag.removeprefix("W/") for tag in asked.split(","))


async def _finish(send: Send, request: Headers, start: dict[str, Any], body: bytes, *, is_file: bool) -> None:
    status = start["status"]
    headers = [(k.lower(), v) for k, v in start.get("headers", []) if k.lower() != b"content-length"]
    kind = ",".join(_values(headers, b"content-type"))
    if is_file:
        etag = f'W/"{hashlib.sha256(body).hexdigest()[:24]}"'
        headers = [(k, v) for k, v in headers if k != b"cache-control"]
        headers.append((b"cache-control", FONT_CACHE if kind.startswith("font/") else REVALIDATE))
        headers.append((b"etag", etag.encode("ascii")))
    compressible = kind.startswith(_COMPRESSIBLE)
    if compressible:
        headers.append((b"vary", b"Accept-Encoding"))
    if is_file and _matches(request, etag):
        status, body = 304, b""
    else:
        if compressible and len(body) >= MIN_GZIP and accepts_gzip(request):
            body = _pack_file(body) if is_file else gzip.compress(body, compresslevel=5, mtime=0)
            headers.append((b"content-encoding", b"gzip"))
        headers.append((b"content-length", str(len(body)).encode("ascii")))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def shaped(send: Send, request: Headers, *, is_file: bool) -> Send:
    """A `send` for the answer to one GET request that compresses it and, for a file, lets the browser keep it."""
    start: dict[str, Any] | None = None
    chunks: list[bytes] = []

    async def wrapped(message: dict[str, Any]) -> None:
        nonlocal start
        if message["type"] == "http.response.start":
            kind = ",".join(_values(message.get("headers", []), b"content-type"))
            if message["status"] == 200 and not kind.startswith("text/event-stream"):
                start = message  # held until the whole body is here
                return
        if start is None or message["type"] != "http.response.body":
            await send(message)
            return
        chunks.append(message.get("body", b""))
        if not message.get("more_body"):
            await _finish(send, request, start, b"".join(chunks), is_file=is_file)

    return wrapped


__all__ = ["accepts_gzip", "shaped"]
