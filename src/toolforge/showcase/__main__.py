"""`python -m toolforge.showcase`: serve the website and a read-only dashboard with recorded data.

    python -m toolforge.showcase [--data DIR] [--site DIR] [--host H] [--port P] [--runs-dir DIR]

The port is `--port`, else `PORT` (what hosting platforms set), else 8080. It binds 127.0.0.1 unless
`TOOLFORGE_SHOWCASE_PUBLIC_HOST` is set, and then every interface. Data comes from `--data`, else `TOOLFORGE_SHOWCASE_DATA`, else
(on this machine only) `TOOLFORGE_HOME`. See `app.py`.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import anyio

from toolforge.config import load_settings
from toolforge.errors import ConfigError, ToolForgeError
from toolforge.showcase.app import Showcase, build_showcase

DEFAULT_PORT = 8080


def choose_port(flag: int | None, environment: str | None) -> int:
    """`--port`, else `PORT`, else 8080."""
    text = str(flag) if flag is not None else (environment or "").strip() or str(DEFAULT_PORT)
    if not text.isdecimal() or not 1 <= int(text) <= 65535:
        raise ConfigError("the port must be a number from 1 to 65535", hint="check --port or PORT")
    return int(text)


async def serve(showcase: Showcase, log_level: str) -> None:
    import uvicorn

    config = uvicorn.Config(
        showcase.app,
        host=showcase.host,
        port=showcase.port,
        log_level=log_level.lower(),
        access_log=False,
        lifespan="on",
        timeout_graceful_shutdown=3,  # an open event stream must not keep the process alive
    )
    await uvicorn.Server(config).serve()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m toolforge.showcase", description="Serve the public demo."
    )
    parser.add_argument(
        "--data", type=Path, default=None, help="ToolForge data folder to show (it is copied, never written)"
    )
    parser.add_argument(
        "--site", type=Path, default=Path("site/dist"), help="the built website (default: site/dist)"
    )
    parser.add_argument(
        "--host",
        default=None,
        help="address to bind (default: 127.0.0.1, or 0.0.0.0 with a public host name)",
    )
    parser.add_argument("--port", type=int, default=None, help="port to bind (default: PORT, else 8080)")
    parser.add_argument(
        "--runs-dir", type=Path, default=None, help="stored attack and benchmark results (default: DATA/runs)"
    )
    args = parser.parse_args(argv)
    try:
        settings = load_settings()
        logging.basicConfig(
            stream=sys.stderr,
            level=getattr(logging, settings.log_level),
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            force=True,
        )
        showcase = build_showcase(
            settings,
            site=args.site,
            port=choose_port(args.port, os.environ.get("PORT")),
            host=args.host,
            data=args.data,
            runs_dir=args.runs_dir,
        )
    except ToolForgeError as exc:
        print(f"showcase: {exc.message}" + (f"\nshowcase: {exc.hint}" if exc.hint else ""), file=sys.stderr)
        return 2
    try:
        shown = "127.0.0.1" if showcase.host == "0.0.0.0" else showcase.host  # noqa: S104 (compared, never bound)
        print(
            f"showcase: http://{shown}:{showcase.port}/  (dashboard at /dashboard, read-only)",
            file=sys.stderr,
        )
        if not showcase.has_data:
            print(
                "showcase: warning: the data folder holds no registry, so the dashboard is empty",
                file=sys.stderr,
            )
        if 'href="dashboard"' not in (args.site / "index.html").read_text(encoding="utf-8"):
            print(
                "showcase: warning: the website has no dashboard button; build it with --dashboard-url dashboard",
                file=sys.stderr,
            )
        anyio.run(serve, showcase, settings.log_level)
    except KeyboardInterrupt:
        pass
    finally:
        showcase.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
