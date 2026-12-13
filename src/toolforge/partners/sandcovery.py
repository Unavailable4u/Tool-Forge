"""`SandcoveryBackend`: a `RemoteBackend` on Sandcovery's REST API, for the second opinion (`toolforge corroborate`).

The calls and field names follow the official `sandcovery` Python SDK (0.44.0). The SDK is not a dependency: four HTTP calls need only the
standard library. A box is created with egress `deny_all`, and a box whose reply does not confirm that policy is destroyed and refused,
so `no_network` is never taken on trust. The API key travels only in the `Authorization` header and appears in no error text.
"""

from __future__ import annotations

import json
import posixpath
import shlex
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any, Protocol

from toolforge.errors import SandboxError, brief
from toolforge.partners.http import USER_AGENT, HttpReply, PartnerUnavailable, _NoRedirect, url_is_allowed
from toolforge.sandbox.base import WORKSPACE, RunOutput

BASE_URL = "https://www.sandcovery.com"
# A test report may hold 8 MiB of output, and JSON escaping makes the reply larger than the output it carries.
MAX_REPLY_BYTES = 24 * 1024 * 1024
MIN_TTL_S, MAX_TTL_S = 60, 600  # a box removes itself after ten minutes even if this process dies
CREATE_TIMEOUT_S = 180
CALL_TIMEOUT_S = 60
EXEC_MARGIN_S = 30
POLL_S, MAX_POLLS = 2.0, 60

# Makes /workspace writable for whoever the box's user is, and fails early when the image cannot run the harness.
PREPARE = (
    f"{{ mkdir -p {WORKSPACE}/.tf 2>/dev/null && test -w {WORKSPACE}/.tf; }} || "
    f'{{ sudo -n mkdir -p {WORKSPACE}/.tf && sudo -n chown -R "$(id -u)" {WORKSPACE}; }}; '
    f"test -w {WORKSPACE}/.tf && python -c 'import sys; sys.exit(sys.version_info < (3, 11))'"
)


class Transport(Protocol):
    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout_s: float
    ) -> HttpReply: ...


class UrllibTransport:
    """Raw bytes in and out (a file upload is not JSON), with the same URL and redirect rules as the other partners."""

    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout_s: float
    ) -> HttpReply:
        if not url_is_allowed(url):
            raise PartnerUnavailable("url_not_allowed")
        request = urllib.request.Request(url, data=body, headers=headers, method=method)  # noqa: S310 (url_is_allowed checked the scheme)
        opener = urllib.request.build_opener(_NoRedirect)
        try:
            with opener.open(request, timeout=timeout_s) as response:
                return HttpReply(response.status, response.read(MAX_REPLY_BYTES + 1))
        except urllib.error.HTTPError as exc:
            try:
                data = exc.read(64 * 1024)
            except (OSError, ValueError):
                data = b""
            return HttpReply(exc.code, data)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            raise PartnerUnavailable(type(exc).__name__) from exc


def _error_code(reply: HttpReply) -> str:
    """The API's short error word (`unsupported`, `no_provider_available`, ...), never its free text."""
    try:
        code = reply.json().get("error")
    except (ValueError, AttributeError):
        return ""
    ok = isinstance(code, str) and 0 < len(code) <= 40 and code.replace("_", "").isalnum()
    return code if ok else ""


class SandcoveryBackend:
    name = "sandcovery"
    no_network = True  # asked for on every create, and checked in the reply

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str,
        slug: str,
        image: str,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._key = api_key
        self._base = (base_url or BASE_URL).rstrip("/")
        self._slug = slug
        self._image = image
        self._transport = transport or UrllibTransport()
        self._sleep = sleep
        self._folders: dict[str, set[str]] = {}

    def __repr__(self) -> str:
        return f"SandcoveryBackend(slug={self._slug!r})"

    # -- the four calls ---------------------------------------------------------------------------------------------------
    def create(self, *, memory_mb: int, timeout_s: int, label: str) -> str:
        """A running box with no outbound network. Its size comes from the slug, not from `memory_mb`."""
        spec: dict[str, Any] = {
            "slug": self._slug,
            "ttl_seconds": max(MIN_TTL_S, min(timeout_s, MAX_TTL_S)),
            "egress": {"mode": "deny_all"},
        }
        if self._image:
            spec["image"] = self._image
        box = self._json("create", "POST", "/api/v1/sandboxes", payload=spec, timeout_s=CREATE_TIMEOUT_S)
        box_id = box.get("id")
        if not isinstance(box_id, str) or not box_id:
            raise SandboxError("sandcovery sent no sandbox id")
        try:
            for _ in range(MAX_POLLS):
                if box.get("status") != "creating":
                    break
                self._sleep(POLL_S)
                box = self._json("status check", "GET", self._path(box_id))
            if box.get("status") != "running":
                raise SandboxError("sandcovery did not start the sandbox")
            egress = box.get("egress")
            if not isinstance(egress, dict) or egress.get("mode") != "deny_all":
                raise SandboxError("sandcovery did not confirm that the sandbox has no network")
            prepared = self.exec(box_id, ["sh", "-c", PREPARE], 30, 4096)
            if prepared.exit_code != 0:
                raise SandboxError("the sandbox image needs a writable /workspace and Python 3.11 or newer")
        except Exception:
            try:
                self.destroy(box_id)
            except SandboxError:
                pass  # the time to live removes it
            raise
        self._folders[box_id] = {WORKSPACE, f"{WORKSPACE}/.tf", "/tmp"}  # noqa: S108 (a path inside the sandbox)
        return box_id

    def write(self, box: str, path: str, data: bytes) -> None:
        folder = posixpath.dirname(path)
        made = self._folders.setdefault(box, set())
        if folder not in made:
            if self.exec(box, ["mkdir", "-p", "--", folder], 30, 4096).exit_code != 0:
                raise SandboxError("sandcovery could not create a folder in the sandbox")
            made.add(folder)
        query = urllib.parse.urlencode({"path": path})
        self._send("file write", "PUT", f"{self._path(box)}/files/content?{query}", data,
                   "application/octet-stream", CALL_TIMEOUT_S)  # fmt: skip

    def exec(self, box: str, argv: list[str], timeout_s: int, max_out: int) -> RunOutput:
        # `timeout` inside the box gives a definite exit code; the API's own limit is only the backstop.
        command = shlex.join(["timeout", "-k", "2", str(timeout_s), *argv])
        reply = self._json(
            "command",
            "POST",
            f"{self._path(box)}/exec",
            payload={"command": command, "timeout_seconds": timeout_s + 10},
            timeout_s=timeout_s + EXEC_MARGIN_S,
        )
        code, out, err = reply.get("exit_code"), reply.get("stdout"), reply.get("stderr")
        if not isinstance(code, int) or not isinstance(out, str) or not isinstance(err, str):
            raise SandboxError("sandcovery sent a command result that cannot be read")
        ran_ms = reply.get("duration_ms")
        timed_out = code == 124 or (code == 137 and isinstance(ran_ms, int) and ran_ms >= timeout_s * 1000)
        stdout = out.encode("utf-8", "replace")
        return RunOutput(
            code, stdout[:max_out], err.encode("utf-8", "replace")[-65536:], timed_out, len(stdout) > max_out
        )

    def destroy(self, box: str) -> None:
        self._folders.pop(box, None)
        self._send("destroy", "DELETE", self._path(box), None, None, CALL_TIMEOUT_S, gone_is_ok=True)

    # -- HTTP -------------------------------------------------------------------------------------------------------------
    @staticmethod
    def _path(box: str) -> str:
        return f"/api/v1/sandboxes/{urllib.parse.quote(box, safe='')}"

    def _json(
        self,
        what: str,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        timeout_s: float = CALL_TIMEOUT_S,
    ) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        reply = self._send(what, method, path, body, "application/json" if body else None, timeout_s)
        try:
            data = reply.json()
        except ValueError as exc:
            raise SandboxError(f"sandcovery's {what} reply is not JSON") from exc
        if not isinstance(data, dict):
            raise SandboxError(f"sandcovery's {what} reply is not an object")
        return data

    def _send(
        self,
        what: str,
        method: str,
        path: str,
        body: bytes | None,
        content_type: str | None,
        timeout_s: float,
        *,
        gone_is_ok: bool = False,
    ) -> HttpReply:
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self._key}",
        }
        if content_type:
            headers["Content-Type"] = content_type
        try:
            reply = self._transport.request(method, self._base + path, headers, body, timeout_s)
        except PartnerUnavailable as exc:
            raise SandboxError(f"sandcovery did not answer the {what} ({brief(exc)})") from exc
        if 200 <= reply.status < 300 or (gone_is_ok and reply.status == 404):
            return reply
        code = _error_code(reply)
        raise SandboxError(
            f"sandcovery refused the {what} (HTTP {reply.status}{', ' + code if code else ''})"
        )
