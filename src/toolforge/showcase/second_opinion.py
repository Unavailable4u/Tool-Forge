"""The one button on the public demo that spends money: run a fixed tool's own tests again, now, at a partner sandbox.

**What a visitor chooses.** One switch: "simulate a Sandcovery outage". Not the tool, not the providers and not a line of code: the tool is
`DEMO_TOOL` at its active version, read from the showcase's own copy of the data, and Sandcovery is asked first with BoxLite behind it, which
is what `toolforge corroborate` does. The keys are read from this process and are in no reply.

**What it costs, at most.** One run at a time, one start per `COOLDOWN_S`, and `DAILY_CAP` starts in any 24 hours, for everybody together. A
run that could not check the tool is counted too. The counters live in memory, so a restarted server starts again from nothing.

**The simulated outage** is the real Sandcovery client with a transport that reaches nothing: no request leaves this machine and no Sandcovery
key is used, so what follows (the first provider skips, BoxLite is asked) is the same code path as a real outage. The reply says it was
simulated.

**Nothing is saved.** The recorded second opinions stay as `toolforge corroborate` wrote them.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import anyio

from toolforge.config import Settings
from toolforge.errors import ToolForgeError
from toolforge.partners.factory import make_remote_runner
from toolforge.partners.http import HttpReply, PartnerUnavailable
from toolforge.partners.remote import RemoteRunner
from toolforge.partners.sandcovery import SandcoveryBackend
from toolforge.registry import Registry
from toolforge.sandbox.base import SandboxRunner
from toolforge.services import corroborate
from toolforge.textsafety import sanitize

if TYPE_CHECKING:
    from toolforge.showcase.app import Allowance

log = logging.getLogger(__name__)

DEMO_TOOL = "csv_summary"
PRIMARY, BACKUP = "sandcovery", "boxlite"
COOLDOWN_S = 60.0
DAILY_CAP = 30
DAY_S = 86_400.0

Runners = tuple[SandboxRunner | None, tuple[str, SandboxRunner] | None]


class _Unreachable:
    """A Sandcovery transport that reaches nothing."""

    def request(
        self, method: str, url: str, headers: dict[str, str], body: bytes | None, timeout_s: float
    ) -> HttpReply:
        raise PartnerUnavailable("simulated outage")


def _has_key(secret: Any) -> bool:
    return bool(secret and secret.get_secret_value().strip())


def make_runners(settings: Settings, simulate_outage: bool) -> Runners:
    """The first provider and the backup, built from this process's keys. Raises `ConfigError` for a missing key."""
    backup: tuple[str, SandboxRunner] | None = None
    if _has_key(settings.boxlite_api_key):
        other = make_remote_runner(settings.model_copy(update={"remote_provider": BACKUP}))
        backup = (BACKUP, other) if other else None
    if simulate_outage:
        first: SandboxRunner | None = RemoteRunner(
            SandcoveryBackend(
                "not-a-key",  # the transport sends nothing
                base_url=settings.sandcovery_base_url,
                slug=settings.sandcovery_slug,
                image=settings.sandcovery_image,
                transport=_Unreachable(),
            )
        )
    else:
        first = make_remote_runner(settings.model_copy(update={"remote_provider": PRIMARY}))
    return first, backup


class LiveSecondOpinion:
    """Says whether a live run is possible, and does one. `start()` and `run()` are two steps so that a refusal costs no thread."""

    def __init__(
        self,
        settings: Settings,
        registry: Registry,
        *,
        cooldown: Allowance,
        daily: Allowance,
        runners: Callable[[Settings, bool], Runners] = make_runners,
    ) -> None:
        self._settings = settings
        self._registry = registry
        self._cooldown = cooldown
        self._daily = daily
        self._runners = runners
        self._running = threading.Lock()

    def __repr__(self) -> str:
        return "LiveSecondOpinion()"

    def _ref(self) -> str | None:
        record = self._registry.active_version(DEMO_TOOL)
        return record.label if record is not None else None

    def info(self) -> dict[str, Any]:
        """What the page needs before it offers the button. It contacts nobody."""
        ref = self._ref()
        available, note = True, None
        if not _has_key(self._settings.sandcovery_api_key):
            available, note = (
                False,
                "this server has no Sandcovery key (TOOLFORGE_SANDCOVERY_API_KEY), so it runs nothing live",
            )
        elif ref is None:
            available, note = False, f"the data shown here has no active version of {DEMO_TOOL}"
        outage = available and _has_key(self._settings.boxlite_api_key)
        return {
            "tool": ref,
            "available": available,
            "outage_available": outage,
            "note": note,
            "running": self._running.locked(),
            "left_today": self._daily.remaining(),
            "daily_cap": DAILY_CAP,
            "cooldown_s": int(COOLDOWN_S),
        }

    def start(self, simulate_outage: bool) -> tuple[int, dict[str, Any], int | None]:
        """`(200, {}, None)` when a run may begin, and then `run()` must be called. Else the HTTP status, the reply and the wait."""
        info = self.info()
        if not info["available"]:
            return 200, {"status": "not_configured", "note": info["note"]}, None
        if simulate_outage and not info["outage_available"]:
            note = "the outage cannot be shown: this server has no BoxLite key (TOOLFORGE_BOXLITE_API_KEY), so nothing could take over"
            return 200, {"status": "not_configured", "note": note}, None
        if not self._running.acquire(blocking=False):
            return 409, {"status": "busy", "note": "a run is already going; try again when it ends"}, None
        wait = self._cooldown.take("*")
        if wait is not None:
            self._running.release()
            note = f"one run at a time, with a pause between them; try again in {wait} seconds"
            return 429, {"status": "rate_limited", "note": note}, wait
        wait = self._daily.take("*")
        if wait is not None:
            self._running.release()
            note = f"the demo has used all {DAILY_CAP} runs it allows in 24 hours; the recorded results are still here"
            return 429, {"status": "rate_limited", "note": note}, wait
        return 200, {}, None

    async def run(self, simulate_outage: bool) -> dict[str, Any]:
        # The thread releases the lock, so a request that is cancelled cannot let a second run start beside the first.
        return await anyio.to_thread.run_sync(self._run, simulate_outage)

    def _run(self, simulate_outage: bool) -> dict[str, Any]:
        began = time.monotonic()
        try:
            ref = self._ref() or DEMO_TOOL
            first, backup = self._runners(self._settings, simulate_outage)
            result = corroborate.corroborate(
                self._settings, self._registry, ref, first, provider=PRIMARY, backup=backup
            )
        except ToolForgeError as exc:
            log.warning("the live second opinion did not run: %s", exc.message)
            return {"status": "error", "note": sanitize(exc.message, max_chars=300)}
        except Exception:  # a visitor is told it failed; the cause goes to the server's log
            log.exception("the live second opinion failed")
            return {"status": "error", "note": "the run failed on this server; nothing was checked"}
        finally:
            self._running.release()
        took_over = result.provider == BACKUP and result.status != corroborate.SKIPPED
        return {
            "status": result.status,
            "ref": result.ref,
            "provider": result.provider,
            "summary": sanitize(result.summary, max_chars=300),
            "hints": [sanitize(h, max_chars=300) for h in result.hints[:5]],
            "tests_ran": result.metrics.get("tests_ran"),
            "tests_passed": result.metrics.get("tests_passed"),
            "took_over_from": PRIMARY if took_over else None,
            "simulated_outage": simulate_outage,
            "checked_at": result.checked_at,
            "seconds": round(time.monotonic() - began, 1),
        }


__all__ = [
    "BACKUP",
    "COOLDOWN_S",
    "DAILY_CAP",
    "DAY_S",
    "DEMO_TOOL",
    "PRIMARY",
    "LiveSecondOpinion",
    "make_runners",
]
