"""`toolforge corroborate <name[@version]>`: run a registered tool's own tests in the configured remote provider and record whether they agree.

It changes nothing about the tool. The result is saved under `<home>/corroboration/` for the operator to read next to the approval. The exit
code is 0 when the provider agreed, 1 when it disagreed and 2 when nothing was checked, so a script cannot mistake "skipped" for a pass.
"""

from __future__ import annotations

import argparse
import json

from toolforge.config import load_settings
from toolforge.partners.factory import make_backup_runner, make_remote_runner
from toolforge.registry import Registry
from toolforge.services import corroborate as service

EXIT = {service.AGREED: 0, service.DISAGREED: 1, service.SKIPPED: 2}


def _cmd_corroborate(args: argparse.Namespace) -> int:
    settings = load_settings()
    runner = make_remote_runner(settings)
    backup = make_backup_runner(settings)
    with Registry.from_settings(settings) as registry:
        result = service.corroborate(
            settings,
            registry,
            args.ref,
            runner,
            provider=settings.remote_provider.strip().lower() or "none",
            backup=backup,
        )
    service.save(settings, result)
    if args.json:
        print(json.dumps(result.as_dict(), indent=2, ensure_ascii=True))
    else:
        print(f"{result.ref} on {result.provider}: {result.status.upper()}\n  {result.summary}")
        for hint in result.hints:
            print(f"  - {hint}")
    return EXIT[result.status]


def register(subparsers: argparse._SubParsersAction) -> None:
    command = subparsers.add_parser(
        "corroborate",
        help="re-run a registered tool's own tests in the configured remote sandbox provider (a second opinion)",
        description=(
            "Gate G3 again, in a provider that is not the one that verified the tool. Never changes the tool's status. "
            "Exit code 0: agreed, 1: disagreed, 2: nothing was checked."
        ),
    )
    command.add_argument("ref", help="name@version, or name for its active version")
    command.add_argument("--json", action="store_true", help="print the result as JSON")
    command.set_defaults(handler=_cmd_corroborate)
