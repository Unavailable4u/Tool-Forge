"""Removing MiniLocker's idle networks: only its own, only when nothing is attached, and never an error."""

from __future__ import annotations

from typing import Any

from toolforge.sandbox.networks import NETWORK_LABEL, remove_idle_networks


class FakeNetwork:
    def __init__(self, name: str, containers: dict[str, Any] | None = None, *, stuck: bool = False) -> None:
        self.name, self.attrs, self.stuck, self.removed = name, {}, stuck, False
        self._containers = containers or {}

    def reload(self) -> None:
        self.attrs = {"Containers": self._containers}

    def remove(self) -> None:
        if self.stuck:
            raise RuntimeError("has active endpoints")
        self.removed = True


class FakeClient:
    def __init__(self, *networks: FakeNetwork) -> None:
        self.asked: list[dict[str, str]] = []
        self.networks = self
        self._networks = list(networks)

    def list(self, filters: dict[str, str]) -> list[FakeNetwork]:
        self.asked.append(filters)
        return self._networks


def test_only_idle_networks_with_minilockers_label_are_removed() -> None:
    idle, busy = FakeNetwork("minilocker-internal"), FakeNetwork("minilocker-egress", {"abc": {}})
    client = FakeClient(idle, busy)
    assert remove_idle_networks(client) == ["minilocker-internal"]
    assert client.asked == [{"label": NETWORK_LABEL}]
    assert idle.removed and not busy.removed


def test_a_network_that_is_to_be_kept_or_will_not_go_stays() -> None:
    kept, stuck = FakeNetwork("minilocker-internal"), FakeNetwork("minilocker-egress", stuck=True)
    assert remove_idle_networks(FakeClient(kept, stuck), keep={"minilocker-internal"}) == []
    assert not kept.removed and not stuck.removed


def test_a_client_that_cannot_list_networks_removes_nothing() -> None:
    assert remove_idle_networks(object()) == []
