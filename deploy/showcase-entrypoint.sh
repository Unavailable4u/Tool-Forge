#!/bin/sh
# Start the public demo. The showcase must be told the host name visitors use (it checks every request's Host header), so this finds it:
# TOOLFORGE_SHOWCASE_PUBLIC_HOST if you set it, else RENDER_EXTERNAL_HOSTNAME, which Render sets on a web service. With neither it stops, saying so.
set -eu

host="${TOOLFORGE_SHOWCASE_PUBLIC_HOST:-${RENDER_EXTERNAL_HOSTNAME:-}}"
if [ -z "$host" ]; then
    echo "showcase: no public host name. Set TOOLFORGE_SHOWCASE_PUBLIC_HOST to the host name visitors use (for example demo.example.org)," >&2
    echo "showcase: or, to try the image on your own machine, to localhost:8080." >&2
    exit 2
fi
TOOLFORGE_SHOWCASE_PUBLIC_HOST="$host"
export TOOLFORGE_SHOWCASE_PUBLIC_HOST

exec python -m toolforge.showcase "$@"
