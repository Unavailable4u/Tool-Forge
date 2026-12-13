"""Which remote sandbox provider, if any, this install uses for the second opinion.

`BACKENDS` maps a provider name to a function that builds its `RemoteBackend` from `Settings`. A provider adds itself here (in its own module,
imported lazily by the function) and the rest of ToolForge learns of it with no other change.
"""

from __future__ import annotations

from collections.abc import Callable

from toolforge.config import Settings
from toolforge.errors import ConfigError
from toolforge.partners.remote import RemoteBackend, RemoteRunner


def _sandcovery(settings: Settings) -> RemoteBackend:
    from toolforge.partners.sandcovery import SandcoveryBackend

    key = settings.sandcovery_api_key.get_secret_value().strip() if settings.sandcovery_api_key else ""
    if not key:
        raise ConfigError(
            "sandcovery needs an API key",
            hint="set TOOLFORGE_SANDCOVERY_API_KEY (https://www.sandcovery.com/app)",
        )
    return SandcoveryBackend(
        key,
        base_url=settings.sandcovery_base_url,
        slug=settings.sandcovery_slug,
        image=settings.sandcovery_image,
    )


def _boxlite(settings: Settings) -> RemoteBackend:
    from toolforge.partners.boxlite import BoxliteBackend

    key = settings.boxlite_api_key.get_secret_value().strip() if settings.boxlite_api_key else ""
    if not key:
        raise ConfigError(
            "boxlite needs an API key",
            hint="set TOOLFORGE_BOXLITE_API_KEY (https://app.boxlite.ai, API Keys)",
        )
    return BoxliteBackend(key, base_url=settings.boxlite_base_url, image=settings.boxlite_image)


BACKENDS: dict[str, Callable[[Settings], RemoteBackend]] = {"sandcovery": _sandcovery, "boxlite": _boxlite}


def make_remote_runner(settings: Settings) -> RemoteRunner | None:
    """The configured provider's runner, or None when `remote_provider` is empty. An unknown name is a configuration error."""
    name = settings.remote_provider.strip().lower()
    if not name:
        return None
    build = BACKENDS.get(name)
    if build is None:
        known = ", ".join(sorted(BACKENDS)) or "none are installed"
        raise ConfigError(
            f"unknown remote provider {name!r}",
            hint=f"known providers: {known}; or leave TOOLFORGE_REMOTE_PROVIDER empty",
        )
    return RemoteRunner(build(settings))
