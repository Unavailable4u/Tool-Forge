# Deploying the public demo

The public demo is one process: `python -m toolforge.showcase` serves the website at `/` and a read-only dashboard at `/dashboard`, both
from recorded data (`showcase-data/`, see [dashboard.md](dashboard.md)). Visitors type nothing and can change nothing.

## Pick a host that runs a server

It needs a host that keeps a normal Python process running and gives it a writable temporary folder. Render, Railway, Fly.io and Hugging Face
Spaces (Docker) all build [`deploy/showcase.Dockerfile`](../deploy/showcase.Dockerfile). **Serverless platforms such as Vercel do not fit:**

* At start-up the server makes the visitors' read-only token and keeps it in memory. A platform that runs several short-lived copies can
  hand out a token on one copy and then send the next request to another, which answers 401.
* The dashboard has a live event stream (`/api/events`), which request time limits cut off.
* The server copies the registry into a temporary folder and opens SQLite there.

GitHub Pages cannot run the dashboard. It can host the static website alone (`python scripts/build_site.py`), but then the dashboard
button has nowhere to go.

## Before you deploy

1. `showcase-data/` is committed and checked: `python scripts/export_showcase_data.py --check`. Everybody who opens the demo can read it.
2. The repository is on GitHub and the host can read it.
3. `TOOLFORGE_DASHBOARD_TOKEN` is **not** set on the host. That is an admin token, and the server refuses to start with it.

## Render

`render.yaml` at the root of the repository describes one free web service that builds the Dockerfile.

1. In Render choose **New**, then **Blueprint**, pick the repository and apply `render.yaml`.
2. Wait for the build. The address is `https://<service-name>.onrender.com`; the exact name is on the service's page.
3. Open it on a phone and a computer: the website loads, **Open the live dashboard** shows tools with no typing, and *Verify the hash chain*
   passes on a tool's page.
4. Put the address in the README (the two comments under the title) and in the submission.

Render sets `PORT` and `RENDER_EXTERNAL_HOSTNAME`. The entrypoint ([`deploy/showcase-entrypoint.sh`](../deploy/showcase-entrypoint.sh)) passes the
second one on as `TOOLFORGE_SHOWCASE_PUBLIC_HOST`, because the server checks every request's `Host` header against it. If every page
answers 403, the host name was not the one visitors use: set `TOOLFORGE_SHOWCASE_PUBLIC_HOST` yourself in the service's **Environment**
page. It takes one name, so a custom domain replaces the `onrender.com` one.

A free service sleeps after a while without visitors, and the first request afterwards waits for it to start. Open the address just before
anyone is meant to look at it.

## Another Docker host

Build the same image, give it `PORT` if the host does not already, and set `TOOLFORGE_SHOWCASE_PUBLIC_HOST` to the host name visitors use
(a name such as `demo.example.org`, no path). Put TLS in front; the server speaks plain HTTP. `GET /healthz` answers `ok` and ignores the
`Host` header, so a platform can probe it.

## Try the image on your machine

```bash
docker build -f deploy/showcase.Dockerfile -t toolforge-showcase .
docker run --rm -p 8080:8080 -e TOOLFORGE_SHOWCASE_PUBLIC_HOST=localhost:8080 toolforge-showcase
```

Then open <http://localhost:8080/>. The build needs the repository root as its context, and not the MiniLocker checkout: the showcase never
starts a sandbox. The address on the website's GitHub button is the `REPO_URL` build argument (`--build-arg REPO_URL=https://github.com/you/fork`).

## Secrets

The image holds none, and neither does `render.yaml`. Partner keys are set as environment variables in the host's own secret settings:
`TOOLFORGE_WELLKNOWN_API_KEY`, `TOOLFORGE_SANDCOVERY_API_KEY`, `TOOLFORGE_BOXLITE_API_KEY` (`.env.example` lists the rest). The recorded demo
needs none of them. The live Wellknown search on the Partners page needs `TOOLFORGE_WELLKNOWN_ENABLED=true` and `TOOLFORGE_WELLKNOWN_BASE_URL`
(and the key, if the index wants one); without them the box answers that nothing was asked.

The **Run the second opinion** button on the same page appears when `TOOLFORGE_SANDCOVERY_API_KEY` is set; add `TOOLFORGE_BOXLITE_API_KEY` for the
simulated outage that BoxLite takes over. Each run is billed to those accounts. After a deploy, press the button once as it is and once with the
outage switch (wait a minute between them), and check that both say `agreed` and name the provider you expect. Visitors share 30 runs in any 24
hours ([dashboard.md](dashboard.md)).

## What the image does not have

* No share image for link previews: building one needs an SVG converter, and the image has none, so the page uses a plain share card.
* The page's canonical address is derived from the repository (a GitHub Pages address). Set `site_url` in `site/site.json` to the live address
  if link previews should name it.
