# ToolForge

**An MCP server that lets an AI agent build, verify and reuse its own tools, safely.**

Agents get stuck the moment a task needs a capability they were not given: a file format nobody wrote a parser for, a
database they have no query tool for, a program they cannot drive. ToolForge closes that gap. When an agent has no tool
for the job, it asks ToolForge to forge one. The tool is written, tested, attacked, measured and only then published
into a registry where this agent, and any other MCP client, can find and reuse it. Every tool runs inside a hardened
sandbox, always, and carries a signed-off list of what it is allowed to touch.

> Status: early development. The project skeleton is in place: packaging, a command line entry point, typed
> configuration, the error model, tests and continuous integration. The registry, the sandbox, the verification gates and
> the MCP server are not built yet; the sections below describe the design they will follow.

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

## Repository layout

```
src/toolforge/   the package: command line entry point, settings, error types
tests/           unit tests (marked docker, llm and attacks suites are skipped when their prerequisite is missing)
.github/         continuous integration
```

## License

MIT.
