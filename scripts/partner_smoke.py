"""Check the configured remote sandbox provider for real: open a box, run Python in it, see that it has no network, destroy it.

Usage: `python scripts/partner_smoke.py`, with TOOLFORGE_REMOTE_PROVIDER and the provider's key set (`.env`). It costs a few seconds of
sandbox time. Exit code 0 only when all of it worked.
"""

from __future__ import annotations

import sys

from toolforge.config import load_settings
from toolforge.errors import ToolForgeError
from toolforge.partners.factory import make_remote_runner
from toolforge.sandbox.base import SandboxSpec

PROBE = (
    "import socket\n"
    "try:\n"
    "    socket.create_connection(('1.1.1.1', 443), timeout=5).close()\n"
    "    print('NETWORK_OPEN')\n"
    "except OSError:\n"
    "    print('NETWORK_BLOCKED')\n"
)


def main() -> int:
    try:
        settings = load_settings()
        runner = make_remote_runner(settings)
        if runner is None:
            print("no provider: set TOOLFORGE_REMOTE_PROVIDER", file=sys.stderr)
            return 2
        with runner.open(SandboxSpec(image=settings.runtime_image, network="none", label="smoke")) as handle:
            handle.put("probe.py", PROBE.encode("utf-8"))
            sum_ = handle.run(["python", "-c", "print(1+1)"], 30, 1000)
            net = handle.run(["python", "/workspace/probe.py"], 30, 1000)
        closed = handle.close()
    except ToolForgeError as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    ran = sum_.exit_code == 0 and sum_.stdout.strip() == b"2"
    blocked = net.stdout.strip() == b"NETWORK_BLOCKED"
    print(f"python ran: {'yes' if ran else 'NO'}")
    print(f"network blocked: {'yes' if blocked else 'NO'}")
    print(f"sandbox destroyed: {'yes' if closed.destroyed else 'NO'}")
    return 0 if ran and blocked and closed.destroyed else 1


if __name__ == "__main__":
    raise SystemExit(main())
