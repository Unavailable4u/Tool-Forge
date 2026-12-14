"""MiniLocker's two Docker networks. Its egress proxy creates them, under fixed names, and removes only its container when it stops.

They are reused by the next run, so they are no leak on a machine that keeps running tools. A clean-up is different: `toolforge doctor --clean`
and the Docker test session remove them, when nothing is attached to them. MiniLocker makes them again the next time it needs them.
"""

from __future__ import annotations

from collections.abc import Collection
from typing import Any

NETWORK_LABEL = "minilocker=net"


def remove_idle_networks(client: Any, *, keep: Collection[str] = ()) -> list[str]:
    """Remove MiniLocker's networks that have no container attached, except those named in `keep`. Returns the names removed.

    It never raises: a network that cannot be listed, read or removed stays, and whoever checks for leftovers afterwards sees it.
    """
    try:
        found = client.networks.list(filters={"label": NETWORK_LABEL})
    except Exception:  # noqa: BLE001 (sandbox boundary: nothing is removed when the list cannot be read)
        return []
    removed: list[str] = []
    for network in found:
        if str(network.name) in keep:
            continue
        try:
            network.reload()  # the list does not say what is attached
            if network.attrs.get("Containers"):
                continue
            network.remove()
        except Exception:  # noqa: BLE001, S112 (sandbox boundary: in use after all, or already gone)
            continue
        removed.append(str(network.name))
    return removed


__all__ = ["NETWORK_LABEL", "remove_idle_networks"]
