<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
  <img src="docs/assets/logo.svg" width="96" height="96" alt="ToolForge logo">
</picture>

# ToolForge

**An MCP server that lets an AI agent build, verify and reuse its own tools, safely.**

Built for **Agent Stack 48**, track *Tools & Toolkits for AI Agents*, with **Wellknown**, **Sandcovery** and **BoxLite**.

Also built for the **Human+Tech Week** special track, area 04 *Human+AI Collaboration & Trust*: a person, never the agent, approves every tool before it can be used ([how](#a-person-stays-in-charge)).

**Live demo: <https://toolforge-showcase.onrender.com/>** (read-only, no sign-in). Open the [dashboard](https://toolforge-showcase.onrender.com/dashboard) and press **Show me around** for a short guided tour.
<!-- Demo video: add the link here once it is recorded. -->

[Partner usage](#how-toolforge-uses-wellknown-sandcovery-and-boxlite) · [Human oversight](#a-person-stays-in-charge) · [Quick start](#quick-start) · [Architecture](docs/ARCHITECTURE.md)

Agents get stuck the moment a task needs a capability they were not given: a file format nobody wrote a parser for, a database they have no
query tool for, a program they cannot drive. When an agent has no tool for the job, it asks ToolForge to forge one. The tool is written,
tested, attacked and measured, and only then published into a registry where this agent, and any other MCP client, can find and reuse it.
A person, never the agent, decides what becomes usable.

## How ToolForge uses Wellknown, Sandcovery and BoxLite

Each partner does one job at one point in a tool's life. All three are optional.

![An agent's new tool: Wellknown search before building, local gates, a second run in Sandcovery with BoxLite as fallback, then a person decides](docs/assets/partners.svg)

| Partner | When it is used | What you get | How to use it | Code |
| --- | --- | --- | --- | --- |
| **Wellknown** | Before building, when the registry has no confident match | Public agents and MCP servers that may already do the job | the `forge_discover` MCP tool | [wellknown.py](src/toolforge/partners/wellknown.py) |
| **Sandcovery** | When the operator asks for a second opinion on a registered tool | The tool's own tests, run again in a sandbox that shares nothing with the first | `toolforge corroborate` | [sandcovery.py](src/toolforge/partners/sandcovery.py) |
| **BoxLite** | When the first provider could not run the check | The same check, so an outage does not leave a gap | backup provider of the same command | [boxlite.py](src/toolforge/partners/boxlite.py) |

### Wellknown: look before you build

The agent is told to call `forge_discover` when `forge_find` has no confident match. It searches the Wellknown index and returns listings
with a status that says whether the index actually answered, so "nothing found" and "could not ask" are never confused.

* A query that looks like it holds a secret is refused and never sent.
* Listings are third-party text: they are cleaned, scanned for injected instructions, and never run.

### Sandcovery: a second opinion from a separate sandbox

One sandbox passing its own tests is one opinion. `toolforge corroborate <name>@<version>` runs the same tests again in a Sandcovery sandbox
and records `agreed`, `disagreed` or `skipped`.

* The box is created with egress `deny_all`, and is refused if the reply does not confirm it.
* Tools that need network access or secrets are never sent to a remote sandbox.
* The result is evidence, shown on the tool's dashboard page. It never changes the tool's status on its own.

### BoxLite: the check survives an outage

With BoxLite as the backup, a check that Sandcovery could not run is run in a BoxLite Cloud box instead, and the result says which provider
answered and why the first did not. If Sandcovery answers `disagreed`, that answer stands: the backup is never used to get a better result.

* The box is created with networking disabled. It is destroyed and refused unless the reply confirms that and a connection attempt from inside fails.

### Run it with all three

```
TOOLFORGE_WELLKNOWN_ENABLED=true
TOOLFORGE_WELLKNOWN_BASE_URL=...              # the Wellknown search URL
TOOLFORGE_REMOTE_PROVIDER=sandcovery
TOOLFORGE_REMOTE_BACKUP_PROVIDER=boxlite
TOOLFORGE_SANDCOVERY_API_KEY=...
TOOLFORGE_BOXLITE_API_KEY=...
```

All settings are described in `.env.example`, and the limits of each integration in [docs/PARTNERS.md](docs/PARTNERS.md).

**What has been run.** On 13 December 2026, `csv_summary@1.0.4` was checked this way: Sandcovery agreed, and with Sandcovery made unreachable
on purpose (a simulated outage) BoxLite Cloud took over and agreed. `forge_discover` has been run with a real Wellknown key and returned
results from the live index.

## A person stays in charge

ToolForge is built so that an agent can do more without the people around it knowing less.

* **Consent:** nothing goes live on its own. A verified tool waits for an operator, and an agent has no MCP tool to promote or approve it.
* **Transparency:** a tool that asks for network access or secrets gets a plain-language approval brief and a diff of its permissions.
* **Honest uncertainty:** a gate that could not run says `skipped`. It is never counted as a pass.
* **Accountability:** every step lands on a hash-chained ledger, and a decision made on the dashboard carries the operator's name.

## How it works

```
 any MCP client (Claude Desktop, an IDE, your own agent)
        |  MCP (stdio, or HTTP with a bearer token)
        v
 +---------------------------+        +---------------------------------------------+
 |  ToolForge MCP server     |        |  MiniLocker (pinned dependency)             |
 |  find / describe / run    |  uses  |  hardened Docker sandboxes, egress proxy,   |
 |  submit / build / repair  +------->|  credential broker, decoys, hash-chained    |
 |                           |        |  ledger, Blast Radius report                |
 |  verification pipeline    |        +---------------------------------------------+
 |  G1..G7 gates             |
 |  registry (SQLite + blobs)|
 +---------------------------+
```

* **Forge:** the agent submits a tool package (code, tests, manifest) or asks the server to build one from a goal.
* **Verify:** seven gates (static checks, build, self-tests, schema fuzzing, an independent challenger, containment probing, approval) decide
  whether the tool is published. A gate that could not run says so; it is never counted as a pass.
* **Run:** tools execute only in a fresh MiniLocker sandbox, with the network closed unless an operator approved exact hosts.
* **Reuse and repair:** tools are versioned, searchable, scored by real outcomes, repaired through the same gates, and rolled back when needed.

The full picture, with the trust boundaries and the tool lifecycle, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). A short summary is in
[docs/PROJECT_SUMMARY.md](docs/PROJECT_SUMMARY.md).

## Quick start

You need Docker and Python 3.12 or newer; CI runs 3.12, 3.13 and 3.14. On Windows, work inside WSL2. Unit tests need no Docker; real sandboxes do.

```
git clone --recurse-submodules <this repository>
cd Tool-Forge
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,sandbox]"
toolforge images build        # the image tool sandboxes run in, once
toolforge doctor              # checks Python, Docker, the image and the MiniLocker checkout
toolforge serve               # the MCP server on stdio
```

A tool an agent submits is verified but not usable until you say so. With no model configured, the path is: submit, read the report, promote.

```
toolforge submit examples/toolpacks/csv_summary
toolforge promote csv_summary@1.0.0 --reason "reference tool, read it first"
```

No API key is needed to begin. A language model is needed only for the challenger gate (G5), the server-side builder, the benchmark and the
live demo, and each of those is optional.

## Run it with Docker Compose

```
cp .env.example .env          # then set TOOLFORGE_SERVER_TOKEN and TOOLFORGE_DASHBOARD_TOKEN to long random values
make demo-up                  # or: docker compose up -d --build
```

The MCP server is at `http://127.0.0.1:8765/mcp` and the dashboard at `http://127.0.0.1:8787/`; both listen on loopback only and want their bearer
token (for the dashboard, an operator token from `toolforge operators add`, or the deprecated `TOOLFORGE_DASHBOARD_TOKEN`). The containers never mount the Docker socket: they use a proxy that allows only the calls MiniLocker makes. Details, client configuration and
the security rules are in [docs/clients.md](docs/clients.md). This compose setup was written without a Docker daemon to try it on; the file and its
guards are tested, a full start has not been (see [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)).

## Connect an MCP client

After `toolforge submit <dir>` verifies a tool, the operator runs `toolforge promote <name>@<version> --reason "..."` to make it active.
`docs/clients.md` has the stdio and HTTP configuration for Claude Code and for any client that reads an MCP JSON file. How tools are ranked, described,
repaired and rolled back is in `docs/repair.md`. Handing a verified tool to another operator as a signed bundle is in
`docs/PROVENANCE.md`. The optional `forge_chain` tool (off unless `TOOLFORGE_CHAIN_ENABLED=true`, see `docs/CHAINS.md`) runs a short fixed list of
active tools in one call.

<!-- tools:begin -->
| Tool | Input | Returns |
| --- | --- | --- |
| `forge_find` | `query: str`, `limit: int = 5` | ranked active tools with `confidence`, a one-line `why`, `uses`, `success_rate` (or null) and permissions |
| `forge_discover` | `query: str`, `limit: int = 5` | third-party listings (`name`, `kind`, `description`, `url`, `score`) with a `status` that says whether the index answered |
| `forge_describe` | `name: str`, `version: str | null` | the sanitised manifest, a typed call `signature`, examples, status, lineage and gate summaries |
| `forge_run` | `name: str`, `args: object`, `files: object | null`, `session_id: str | null` | the call result: `ok`, the fenced `output` or `error`, `stdout`, `stderr`, `flags`; for a session tool also `session_id`, `step` |
| `forge_submit` | `package: {manifest, files}` | the verification report: status, gates with summaries and hints, `next_action` |
| `forge_status` | `name: str`, `version: str | null` | status, `next_step`, gate summaries and approval state |
| `forge_list` | `status: str | null` | versions with name, version, status and a short description (capped) |
| `forge_recipe` | `kind: str` | the documentation text (a recipe per kind of tool; an unknown kind lists them) |
| `forge_runtime_info` | none | Python version, runtime image, sandbox limits, preinstalled libraries (or null: not measured) |
| `forge_build` | `goal: str`, `examples: [{input, output?}] | null`, `sample_files: object | null`, `constraints: str | null` | `reused` or the built `tool` and `version`, its `status`, `rounds`, `usage`, the verification `report` and `next_action` |
| `forge_repair` | `name: str`, `problem: str`, `package: {manifest, files} | null` | `ok`, the new `version` and its `status`, `rounds`, the verification `report` and `next_action` |
| `forge_report_problem` | `name: str`, `version: str | null`, `description: str` | `stored`, the report id and what happens next |
| `forge_session_close` | `session_id: str` | `closed`, the number of `steps`, the sandbox audit result and a one-line Blast Radius `verdict` |
| `forge_session_rewind` | `session_id: str`, `step: int` | the `step` it is at now and the `steps_available` that can still be restored |
| `forge_session_list` | `session_id: str | null` | open sessions by public name (tool, steps, time left); with your `session_id`, its `steps_available` too |
| `forge_chain` | `steps: [{id, tool, args}]` | per step `status` (`ok`, `failed`, `skipped`), `run_id`, `duration_ms` and the fenced `output` or `error`; `stop_reason`, `flags` |
<!-- tools:end -->

## See it work

```
python demo/run_demo.py --replay demo/transcripts/                                  # four acts; allow several minutes (about seven in one WSL2 run)
python demo/run_demo.py --replay demo/transcripts/ --record demo/recordings/main/    # and write a sanitised recording
```

The demo is an agent loop talking to a real ToolForge server. In `--replay` mode the agent's replies are scripted (no language model, so it is
repeatable); the server, the gates, the sandbox and the ledger are real. Act 1 forges a SQLite tool, act 2 reuses it on other data, act 3 shows a
poisoned file steering an agent into submitting a credential stealer that is rejected, and act 4 plays a stateful game with a rewind. The script,
the shot list and the fallbacks are in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md). The recording committed in `demo/recordings/main/` says which
sandbox produced it.

## The operator dashboard

`toolforge dashboard` serves a local web page (http://127.0.0.1:8787/) where you read the registry, the gates and the Blast Radius report, see the
permission diff of an approval request, and approve, deny, promote, quarantine, release or roll back with the same refusals as the command line.
Each approval request opens with a plain-language brief: what the tool can do, what was checked, who made it and what approving changes.
It is a separate process from `toolforge serve`; an agent has no route to it. Name the people who may use it with `toolforge operators add alice --role viewer`
(or `--role admin`): a viewer can read every page and decide nothing, each token can be revoked with `toolforge operators revoke`, and the name goes into the
history of what the operator did. A command-line action records the operating system user instead, which is a label and not proof. See
[docs/dashboard.md](docs/dashboard.md#operators-and-roles).

## Measuring it

* **The benchmark:** `python -m bench` (from a checkout) measures whether an agent finishes tasks that need a tool it does not have, with and without
  ToolForge, with Wilson 95 percent intervals. `python -m bench context` needs neither Docker nor a model. [docs/BENCHMARK.md](docs/BENCHMARK.md).
* **The Attack Lab:** `toolforge attacks run` plays a catalogue of hostile tool authors against the pipeline and the sandbox and says what was
  contained, what breached and what was inconclusive. [docs/ATTACKS.md](docs/ATTACKS.md).
* **Results are committed only with their provenance.** `python scripts/run_evidence.py` runs every measurement once and
  `python scripts/publish_evidence.py` commits what it can recompute: the model, the date, the commit and the machine go beside every figure
  (`site/data/evidence.json`, `docs/results/`). They are one machine's, one model's and one date's. A figure that was not measured is
  written "not measured", never 0, and the repository says so until a run is published.

## MiniLocker

ToolForge uses [MiniLocker](https://github.com/shaikh-dotcom/MiniLocker), a pinned git submodule, for the one job it does best: running untrusted code and
proving what it did (hardened containers, the egress proxy and credential broker, decoy credentials, snapshots, the hash-chained ledger, the Blast Radius
report). It does not use MiniLocker's agent loop, control plane, shell policy engine or interface, and nothing from it is copied here. Only a few modules
import it, and a test keeps it that way. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) has the seam; its limits are in the limitations page.

## Limits

What ToolForge does not do, or does less well than this page might suggest, is in [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md). Read it before
relying on a tool the system has verified: the container is the security boundary, the gates are evidence, and neither is proof.

[SECURITY.md](SECURITY.md) is the threat model: what is protected, from whom, what is promised (each promise names the test that proves it) and
what is not. It also says how to report a problem. Other reference pages: [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md),
[docs/PERFORMANCE.md](docs/PERFORMANCE.md), [docs/doctor.md](docs/doctor.md), [docs/operations.md](docs/operations.md) (metrics, ledger
check, backup and restore), and the [changelog](CHANGELOG.md).

## Repository map

```
src/toolforge/        the server, registry, verification pipeline, sandbox adapter, CLI
tests/                unit tests (no Docker) and marked docker / llm / attacks / browser suites
examples/toolpacks/   reference tool packages
bench/                the benchmark and its task set
demo/                 the scripted demo, its transcripts and its committed recording
deploy/, docker-compose.yml   the container image and the one-command startup
scripts/              cover and slide builders, the website build, the compose smoke run
site/                 the static website (source, data and build output)
docs/                 reference pages
SECURITY.md, CHANGELOG.md   the threat model and the release history
third_party/minilocker  pinned git submodule (external dependency, never copied)
```

## Website

A static landing site is built from `site/` and published to GitHub Pages; it makes no network request and every number on it comes from a
results file or says "Not measured yet". `python scripts/build_site.py` builds it into `site/dist`, and [docs/SITE.md](docs/SITE.md) covers
previewing, editing the copy, refreshing the evidence and deploying. The page includes a twelve-step
[guided tour](docs/SITE.md#tour) that plays the events of a recorded demo run. The section **Watch an agent work** replays that run as an animated
scene with scripted agent replies; it plays a recording and runs nothing, and [docs/STAGE.md](docs/STAGE.md) says what it shows and what it does not claim.
Release steps are in [docs/RELEASE.md](docs/RELEASE.md).

## License

MIT.
