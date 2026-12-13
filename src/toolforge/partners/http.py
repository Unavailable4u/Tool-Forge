"""One small HTTP transport for partner services: the standard library, HTTPS only (or loopback), no redirects, a size cap.

A redirect would send a bearer token to wherever the server points, and a partner that redirects is misconfigured, so none is followed.
HTTP errors are returned as a reply, not raised; a request that got no answer raises `PartnerUnavailable` with a fixed phrase (never the
response body, which is the partner's text). Tests pass a `JsonTransport` stand-in, so no test connects anywhere.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

MAX_RESPONSE_BYTES = 512 * 1024
# Many APIs turn away the library default (`Python-urllib/3.x`) with a 403, so a request says who it is.
USER_AGENT = "ToolForge (+https://github.com/Unavailable4u/Tool-Forge)"


class PartnerUnavailable(Exception):
    """The partner did not answer (refused, timed out, TLS failure, or a URL this transport will not use)."""


@dataclass(frozen=True)
class HttpReply:
    status: int
    body: bytes

    def json(self) -> Any:
        """The body as JSON, or `ValueError` when it is not."""
        return json.loads(self.body.decode("utf-8", errors="replace"))


class JsonTransport(Protocol):
    def request_json(
        self, method: str, url: str, headers: dict[str, str], payload: dict[str, Any] | None, timeout_s: float
    ) -> HttpReply: ...


def url_is_allowed(url: str) -> bool:
    """HTTPS, or plain HTTP to a loopback address (a local stand-in). Nothing else."""
    parts = urllib.parse.urlsplit(url)
    if not parts.hostname or parts.username or parts.password:
        return False
    if parts.scheme == "https":
        return True
    if parts.scheme != "http":
        return False
    if parts.hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(parts.hostname).is_loopback
    except ValueError:
        return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:  # type: ignore[override]
        return None


class UrllibJsonTransport:
    """The real transport."""

    def request_json(
        self, method: str, url: str, headers: dict[str, str], payload: dict[str, Any] | None, timeout_s: float
    ) -> HttpReply:
        if not url_is_allowed(url):
            raise PartnerUnavailable("url_not_allowed")
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        merged = {"Accept": "application/json", "User-Agent": USER_AGENT, **headers}
        if body is not None:
            merged["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=body, headers=merged, method=method)  # noqa: S310 (url_is_allowed checked the scheme)
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=timeout_s) as response:
                return HttpReply(response.status, response.read(MAX_RESPONSE_BYTES + 1)[:MAX_RESPONSE_BYTES])
        except urllib.error.HTTPError as exc:
            try:
                data = exc.read(MAX_RESPONSE_BYTES + 1)[:MAX_RESPONSE_BYTES]
            except (OSError, ValueError, http.client.HTTPException):
                data = b""
            return HttpReply(exc.code, data)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise PartnerUnavailable(type(exc).__name__) from exc
