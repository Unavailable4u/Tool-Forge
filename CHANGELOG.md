# Changelog

All notable changes are listed here, newest first. The version is in `pyproject.toml` and `src/toolforge/__init__.py`, and
`tests/test_release_drift.py` fails when either disagrees with the top entry. This file says what a user gets.

## 0.1.0 - 2026-12-12

The first release. ToolForge is an MCP server that lets an AI agent build, verify and reuse its own tools, with the tool code running only
inside a sandbox.

### What it does

* **Tools as packages.** A tool is a manifest, code, tests and examples, validated before anything runs. Versions are immutable and move
  through one state machine (`submitted`, `verifying`, `verified`, `active`, `quarantined` and the rest) in a SQLite registry with frozen
  blobs.
* **Six gates, then a person.** G1 static check, G2 build from wheels only, G3 the tool's own tests and examples, G4 schema fuzz, G5 an
  independent challenger model, G6 containment with planted decoy credentials; G7 is the operator's approval for network hosts and secrets
 . A gate that cannot run is skipped, never passed.
* **Sandboxes by MiniLocker.** Tool code runs in hardened Docker containers through one adapter to a pinned MiniLocker commit.
* **An MCP server** with 14 tools (15 with the optional chain tool), over stdio or HTTP with a bearer token; nothing in it can approve,
  promote, release, roll back or delete.
* **Building and reuse.** A server-side builder writes a package from a goal and examples; tools are found by ranking, repaired, and
  rolled back; stateful tools run in sessions that can be rewound.
* **Software and browser tools.** A runtime image, recipes and reference packs for software use, browser plans and a GUI kit.
* **Measuring and showing.** The Forge Attack Lab (hostile authors against a real server), the benchmark harness, an operator
  dashboard, a scripted demo with a recording, a landing site and a guided tour of the recording.
* **Optional:** portable signed bundles with provenance and declarative tool chains.

### Added in this release

* `SECURITY.md`: the threat model, with a test named for every promise.
* `toolforge registry gc`: removes blobs of old rejected versions and blobs no version names; never rows or ledgers; a dry run unless told
  otherwise.
* `docs/PERFORMANCE.md`, from the committed recording, with what was not measured said plainly; `docs/DEPENDENCIES.md`; `docs/doctor.md`.
* CI in two jobs: a fast one (lint, unit tests, site build) and a full one (the runtime image, the Docker tests, the attack suite and a smoke
  run of the compose stack); `scripts/compose_smoke.py`.
* An audit of every error message for host paths, Docker identifiers and uncapped untrusted text, and the `errors.brief()` helper it led to.
* A dependency audit: exact pins, every direct import declared, licences checked, every CI action pinned to a commit.
* A check that the Docker and attack test sessions leave no containers, networks or temporary directories behind.
* More drift tests: the README quick start against the site's, the doctor checks against their page, the version against this file.

### Changed

* Five packages that ToolForge imports directly (`anyio`, `starlette`, `uvicorn`, `mcp-types`, `pydantic-core`) are now declared and pinned
  in `pyproject.toml`. Run `pip install -e ".[dev,sandbox]"` again after updating.
* Error messages built from Docker, SQLite or validation text now redact identifiers and host paths and are capped. Where a message used to
  show the `$TOOLFORGE_HOME` folder it now shows `$TOOLFORGE_HOME/...`.

### Known limits

See `docs/KNOWN_LIMITATIONS.md` and `SECURITY.md`. In short: static checks and the challenger are advisory, the egress allowlist is global, the
compose stack's full start is not recorded as tried, and Windows is supported only through WSL2.
