![ToolForge logo](docs/assets/logo.jpg)

# ToolForge

**An MCP server that lets an AI agent build, verify and reuse its own tools, safely.**

Agents get stuck the moment a task needs a capability they were not given: a file format nobody wrote a parser for, a
database they have no query tool for, a program they cannot drive. ToolForge closes that gap. When an agent has no tool
for the job, it asks ToolForge to forge one. The tool is written, tested, attacked, measured and only then published
into a registry where this agent, and any other MCP client, can find and reuse it. Every tool runs inside a hardened
sandbox, always, and carries a signed-off list of what it is allowed to touch.

> Status: early development. In place so far: packaging, a command line entry point, typed configuration, the error model,
> the tool package format, the registry, the sandbox layer on top of MiniLocker, the verification gates G1 to G4 and G6
> (containment, with a Blast Radius report per tool), permissions that become the sandbox's network, operator approvals (G7),
> brokered secrets, the MCP server with its operator commands, the second-model gate (G5), the server-side builder, reuse
> ranking, self-repair with rollback, stateful sessions, the runtime image and recipes, browser plans and the GUI kit, signed portable
> bundles, optional tool chains, the attack lab, the operator dashboard and the benchmark harness.

## Design

```
 any MCP client (Claude Desktop, an IDE, your own agent)
        |  MCP (stdio or streamable HTTP)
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

* **Forge**: the agent submits a tool package (code, tests, manifest) or asks the server to build one from a goal.
* **Verify**: seven gates (static checks, build, self-tests, schema fuzzing, an independent challenger, containment
  probing, approval) decide whether the tool is published. Every gate writes to a tamper-evident ledger.
* **Run**: tools execute only inside a fresh MiniLocker sandbox with exactly the permissions their manifest declares.
* **Reuse and repair**: tools are versioned, searchable, scored by real outcomes, and repaired through the same gates.

## Getting started

You need Python 3.12 or newer. Docker is needed later, for real sandboxes; the unit tests do not need it. On Windows,
work inside WSL2 (Ubuntu) and keep the repository on the Linux side.

```
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
make test
make lint
toolforge version
toolforge config
```

Every setting is optional and has a default; `.env.example` lists them all. Copy it to `.env` to change one. No API key is
needed to begin: a language model is only needed for the challenger gate and the builder.

## Connect an MCP client

`toolforge serve` runs the MCP server (stdio by default, `--transport http` for a local HTTP listener). After `toolforge submit <dir>`
verifies a tool, the operator runs `toolforge promote <name>@<version> --reason "..."` to make it active. Setup, client
configuration, and the security rules are in `docs/clients.md`. How tools are ranked, described, repaired and rolled back is in
`docs/repair.md`.
Handing a verified tool to another operator as a signed bundle is in `docs/PROVENANCE.md`.
The optional `forge_chain` tool (off unless `TOOLFORGE_CHAIN_ENABLED=true`, see `docs/CHAINS.md`) runs a short fixed list of active tools in one call.

<!-- tools:begin -->
| Tool | Input | Returns |
| --- | --- | --- |
| `forge_find` | `query: str`, `limit: int = 5` | ranked active tools with `confidence`, a one-line `why`, `uses`, `success_rate` (or null) and permissions |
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

## The operator dashboard

`toolforge dashboard` serves a local web page (http://127.0.0.1:8787/) where you read the registry, the gates and the Blast Radius report,
see the permission diff of an approval request, and approve, deny, promote, quarantine, release or roll back with the same refusals as the
command line. It is a separate process from `toolforge serve`; an agent has no route to it. See [docs/dashboard.md](docs/dashboard.md).

## The benchmark

`python -m bench` (run from a checkout) measures whether an agent finishes tasks that need a tool it does not have, with and without
ToolForge, and reports success rates with Wilson 95 percent intervals; `python -m bench context` measures what the server's answers cost
and needs neither Docker nor a model. Method, hypotheses and status: [docs/BENCHMARK.md](docs/BENCHMARK.md).

## Repository layout

```
src/toolforge/   the package: command line entry point, settings, error types
tests/           unit tests (marked docker, llm and attacks suites are skipped when their prerequisite is missing)
.github/         continuous integration
```

## License

MIT.
