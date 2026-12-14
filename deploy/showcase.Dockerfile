# The public demo: the website at /, a read-only dashboard at /dashboard, one process (`python -m toolforge.showcase`, docs/DEPLOY_SHOWCASE.md).
# Build context: the repository root. The MiniLocker submodule is NOT needed: the showcase never starts a sandbox.
#
#   docker build -f deploy/showcase.Dockerfile -t toolforge-showcase .
#   docker run --rm -p 8080:8080 -e TOOLFORGE_SHOWCASE_PUBLIC_HOST=localhost:8080 toolforge-showcase
#
# Nothing secret goes into this image: the only token is made at start-up, in memory, and it is a read-only (viewer) one.
FROM python:3.12-slim-bookworm

# The address on the website's GitHub button. A Docker build has no git remote, so it is given here (never a placeholder: --release refuses one).
ARG REPO_URL=https://github.com/Unavailable4u/Tool-Forge

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp TMPDIR=/tmp \
    TOOLFORGE_SHOWCASE_DATA=/app/showcase-data

RUN useradd --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app

# Every dependency comes from deploy/requirements.lock, checked against its hashes (docs/DEPENDENCIES.md, "The lock").
COPY deploy/requirements.lock /tmp/requirements.lock
RUN pip install --require-hashes -r /tmp/requirements.lock \
 && rm /tmp/requirements.lock

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-deps .

# The website. It is built here, from the same sources the tests check, with a button that opens the dashboard on this server.
COPY .env.example ./
COPY scripts ./scripts
COPY site ./site
COPY docs ./docs
RUN python scripts/build_site.py --release --repo-url "$REPO_URL" --dashboard-url dashboard \
 && chmod -R a+rX /app

# The recorded data the dashboard shows (scripts/export_showcase_data.py). The server copies it into a temporary folder at start-up and serves the copy.
COPY showcase-data ./showcase-data
COPY deploy/showcase-entrypoint.sh /usr/local/bin/showcase-entrypoint
RUN chmod 0755 /usr/local/bin/showcase-entrypoint && chmod -R a+rX /app/showcase-data

USER 10001:10001
# Hosting platforms set PORT; 8080 is the default.
ENV PORT=8080
EXPOSE 8080
ENTRYPOINT ["/usr/local/bin/showcase-entrypoint"]
