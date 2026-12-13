"""`BoxliteBackend`: a `RemoteBackend` on BoxLite Cloud's REST API, for the second opinion (`toolforge corroborate`).

The calls and field names follow BoxLite's published OpenAPI file (`openapi/box.openapi.yaml` in boxlite-ai/boxlite). The SDK is not a
dependency: the API is plain HTTPS, so the standard library is enough. A box is created with outbound and inbound networking `disabled`. It is
destroyed and refused unless the reply confirms that the outbound side is off and a connection attempt from inside it fails. The API key
travels only in the `Authorization` header and appears in no error text.
"""

from __future__ import annotations

import io
import json
import posixpath
import tarfile
import time
import urllib.parse
import uuid
from collections.abc import Callable
from typing import Any

from toolforge.errors import SandboxError, brief
from toolforge.partners.http import USER_AGENT, HttpReply, PartnerUnavailable
from toolforge.partners.sandcovery import Transport, UrllibTransport
from toolforge.sandbox.base import WORKSPACE, RunOutput

BASE_URL = "https://api.boxlite.ai"
IMAGE = "python:3.12-slim"
# A box stops itself after this long without use and is deleted this long after stopping, even if this process dies.
IDLE_STOP_S, DELETE_AFTER_STOP_S = 600, 600
CREATE_TIMEOUT_S = 180
CALL_TIMEOUT_S = 60
EXEC_MARGIN_S = 30
MAX_SYNC_S = 300  # the API's limit for a synchronous command
MIN_OUTPUT, MAX_OUTPUT = 65536, 10 * 1024 * 1024
MIN_MEMORY_MB = 256
POLL_S, MAX_POLLS = 2.0, 90
BUSY_RETRIES = 5

# Run first in every box: the image must be able to run the harness, and the box must not reach the network.
PREPARE = f"""
import os, socket, sys
if sys.version_info < (3, 11):
    sys.exit(4)
os.makedirs('{WORKSPACE}/.tf', exist_ok=True)
try:
    socket.create_connection(('1.1.1.1', 443), timeout=3).close()
except OSError:
    sys.exit(0)
sys.exit(3)
"""


def _error_code(reply: HttpReply) -> str:
    """The API's short error word (`insufficient_balance`, `resource_exhausted`, ...), never its free text."""
    try:
        data = reply.json()
        error = data.get("error")
        code = error.get("code") if isinstance(error, dict) else data.get("code")
    except (ValueError, AttributeError):
        return ""
    ok = isinstance(code, str) and 0 < len(code) <= 40 and code.replace("_", "").isalnum()
    return code if ok else ""


def _box_id(data: dict[str, Any]) -> str:
    box_id = data.get("box_id") or data.get("id")
    return box_id if isinstance(box_id, str) else ""


def _outbound_mode(box: dict[str, Any]) -> str:
    network = box.get("network")
    outbound = network.get("outbound") if isinstance(network, dict) else None
    mode = outbound.get("mode") if isinstance(outbound, dict) else None
    return mode if isinstance(mode, str) else ""


def _one_file_tar(name: str, data: bytes) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.PAX_FORMAT) as tar:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.mode = 0o644
        tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


class BoxliteBackend:
    name = "boxlite"
    no_network = True  # asked for on every create, confirmed in the reply and probed from inside

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "",
        image: str = "",
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._key = api_key
        self._base = (base_url or BASE_URL).rstrip("/").removesuffix("/v1")
        self._image = image or IMAGE
        self._transport = transport or UrllibTransport()
        self._sleep = sleep
        self._boxes_path: str | None = None
        self._folders: dict[str, set[str]] = {}

    def __repr__(self) -> str:
        return f"BoxliteBackend(image={self._image!r})"

    # -- the four calls ---------------------------------------------------------------------------------------------------
    def create(self, *, memory_mb: int, timeout_s: int, label: str) -> str:
        """A running box with no network. It lives as long as it is used; `timeout_s` is not a field the API has."""
        spec = {
            "name": f"toolforge-{uuid.uuid4().hex[:16]}",
            "image": self._image,
            "cpus": 1,
            "memory_mib": max(MIN_MEMORY_MB, memory_mb),
            "network": {"outbound": {"mode": "disabled"}, "inbound": {"mode": "disabled"}},
            "auto_stop": IDLE_STOP_S,
            "auto_delete": DELETE_AFTER_STOP_S,
            "auto_resume": False,
        }
        box = self._json("create", "POST", self._boxes(), payload=spec, timeout_s=CREATE_TIMEOUT_S)
        box_id = _box_id(box)
        if not box_id:
            raise SandboxError("boxlite sent no box id")
        try:
            box = self._start(box_id, box)
            if _outbound_mode(box) != "disabled":
                raise SandboxError("boxlite did not confirm that the box has no network")
            prepared = self._run(box_id, ["python", "-c", PREPARE], 30, 4096, cwd=None)
            if prepared.exit_code == 3:
                raise SandboxError("the boxlite box can reach the network, so it is refused")
            if prepared.exit_code != 0:
                raise SandboxError("the box image needs a writable /workspace and Python 3.11 or newer")
        except Exception:
            try:
                self.destroy(box_id)
            except SandboxError:
                pass  # idle stop and auto delete remove it
            raise
        self._folders[box_id] = {WORKSPACE, f"{WORKSPACE}/.tf", "/tmp"}  # noqa: S108 (a path inside the sandbox)
        return box_id

    def write(self, box: str, path: str, data: bytes) -> None:
        folder, name = posixpath.split(path)
        made = self._folders.setdefault(box, set())
        if folder not in made:
            if self.exec(box, ["mkdir", "-p", "--", folder], 30, 4096).exit_code != 0:
                raise SandboxError("boxlite could not create a folder in the box")
            made.add(folder)
        # The API takes a tar archive and unpacks it into an existing folder.
        query = urllib.parse.urlencode({"path": folder})
        self._send("file upload", "PUT", f"{self._box(box)}/files?{query}", _one_file_tar(name, data),
                   "application/x-tar", CALL_TIMEOUT_S)  # fmt: skip

    def exec(self, box: str, argv: list[str], timeout_s: int, max_out: int) -> RunOutput:
        return self._run(box, argv, timeout_s, max_out, cwd=WORKSPACE)

    def destroy(self, box: str) -> None:
        self._folders.pop(box, None)
        path = f"{self._box(box)}?force=true"
        for _ in range(BUSY_RETRIES - 1):
            reply = self._send("destroy", "DELETE", path, None, None, CALL_TIMEOUT_S, also_ok=(404, 409))
            if reply.status != 409:  # 409: the box is changing state; ask again
                return
            self._sleep(POLL_S)
        self._send("destroy", "DELETE", path, None, None, CALL_TIMEOUT_S, also_ok=(404,))

    # -- helpers ----------------------------------------------------------------------------------------------------------
    def _start(self, box_id: str, box: dict[str, Any]) -> dict[str, Any]:
        """Start the box if the create call did not, and wait until it runs."""
        if box.get("status") == "running":
            return box
        # 408: still starting; 409: a start or an image pull is already under way. Both are settled by the polling below.
        self._send(
            "start", "POST", f"{self._box(box_id)}/start", None, None, CREATE_TIMEOUT_S, also_ok=(408, 409)
        )
        for _ in range(MAX_POLLS):
            box = self._json("status check", "GET", self._box(box_id))
            if box.get("status") == "running":
                return box
            if box.get("status") == "failed":
                break
            self._sleep(POLL_S)
        raise SandboxError("boxlite did not start the box")

    def _run(self, box: str, argv: list[str], timeout_s: int, max_out: int, *, cwd: str | None) -> RunOutput:
        # `timeout` inside the box gives a definite exit code; the API's own limit is only the backstop.
        payload: dict[str, Any] = {
            "command": "timeout",
            "args": ["-k", "2", str(timeout_s), *argv],
            "sync": True,
            "timeout_seconds": min(timeout_s + 10, MAX_SYNC_S),
            "max_output_bytes": max(MIN_OUTPUT, min(max_out, MAX_OUTPUT)),
        }
        if cwd:
            payload["working_dir"] = cwd
        started = time.monotonic()
        reply = self._send("command", "POST", f"{self._box(box)}/exec", json.dumps(payload).encode("utf-8"),
                           "application/json", payload["timeout_seconds"] + EXEC_MARGIN_S, also_ok=(408,))  # fmt: skip
        if reply.status == 408:  # the server's limit ran out and it killed the command
            return RunOutput(124, b"", b"", True, False)
        data = self._object("command", reply)
        code, out, err = data.get("exit_code"), data.get("stdout"), data.get("stderr")
        if not isinstance(code, int) or not isinstance(out, str) or not isinstance(err, str):
            raise SandboxError("boxlite did not send the result of a synchronous command")
        timed_out = code == 124 or (code in (137, -9) and time.monotonic() - started >= timeout_s)
        stdout = out.encode("utf-8", "replace")
        truncated = bool(data.get("stdout_truncated")) or len(stdout) > max_out
        return RunOutput(
            code, stdout[:max_out], err.encode("utf-8", "replace")[-65536:], timed_out, truncated
        )

    # -- HTTP -------------------------------------------------------------------------------------------------------------
    def _boxes(self) -> str:
        """The boxes collection. A hosted key has a routing prefix, which `/v1/me` names; a plain server has none."""
        if self._boxes_path is None:
            reply = self._send("key check", "GET", "/v1/me", None, None, CALL_TIMEOUT_S, also_ok=(404,))
            prefix = self._object("key check", reply).get("path_prefix") if reply.status != 404 else None
            if isinstance(prefix, str) and prefix:
                self._boxes_path = f"/v1/{urllib.parse.quote(prefix, safe='/')}/boxes"
            else:
                self._boxes_path = "/v1/boxes"
        return self._boxes_path

    def _box(self, box: str) -> str:
        return f"{self._boxes()}/{urllib.parse.quote(box, safe='')}"

    @staticmethod
    def _object(what: str, reply: HttpReply) -> dict[str, Any]:
        try:
            data = reply.json()
        except ValueError as exc:
            raise SandboxError(f"boxlite's {what} reply is not JSON") from exc
        if not isinstance(data, dict):
            raise SandboxError(f"boxlite's {what} reply is not an object")
        return data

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
        content_type = "application/json" if body else None
        return self._object(what, self._send(what, method, path, body, content_type, timeout_s))

    def _send(
        self,
        what: str,
        method: str,
        path: str,
        body: bytes | None,
        content_type: str | None,
        timeout_s: float,
        *,
        also_ok: tuple[int, ...] = (),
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
            raise SandboxError(f"boxlite did not answer the {what} ({brief(exc)})") from exc
        if 200 <= reply.status < 300 or reply.status in also_ok:
            return reply
        code = _error_code(reply)
        raise SandboxError(f"boxlite refused the {what} (HTTP {reply.status}{', ' + code if code else ''})")
