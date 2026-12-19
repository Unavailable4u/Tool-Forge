# Changelog

All notable changes are listed here, newest first. The version is in `pyproject.toml` and `src/toolforge/__init__.py`, and
`tests/test_release_drift.py` fails when either disagrees with the top entry. This file says what a user gets.

### Unreleased

* **Watch an agent work.** A new section replays one recorded run in four acts (forge, reuse, attack, software and games): the chat, the shop as a
  picture, the seven gates, a ledger, the forged tool's code, a Blast Radius and a rewindable session. Playback stops where a person must
  promote the tool, and you can play the operator. It is on by default; `python scripts/build_site.py --no-stage` builds the page without it.
* The agent's replies are scripted and the section says so. The recording's skipped gate (G5) is shown as skipped, and what it did not measure
  (files changed, CPU, memory) says "not measured". A tamper lab lets you edit an event and see a chain, built in your browser, break.
* It loads only when you scroll near it or press its button, adds no cookie, asks only for the site's own files, works without storage and
  with reduced motion, and has its own size budget. `docs/STAGE.md` says what it does and what it does not claim.
* The Stage has 29 browser tests (Playwright) and tests for its parts, its data and its sizes.

## 0.2.0 - 2026-12-12

The first release that can commit measurements. Nothing is committed yet: a figure is accepted only with the run that produced it.

### Faster public demo, and green workflows

* The demo compresses what it sends and lets the browser keep files (an ETag for pages, scripts and data; fonts for a week), so a second visit
  downloads almost nothing. The operator dashboard's own `no-store` headers are unchanged.
* On the demo the dashboard keeps the recorded answers it has read, and the guided tour reads ahead, so moving through it does not wait.
* The looping animations no longer repaint the page, and the dashboard's blur and blend effects are gone.
* `toolforge doctor --clean` also removes MiniLocker's two networks when nothing is attached to them.
* CI no longer fails on those networks, or on stopping a compose stack that was never started. The Pages workflow builds the site and skips
  publishing, with a warning, until Pages is switched on.

### Guided tour inside the dashboard

* **Show me around** walks the real pages: the registry, one version's gates and second opinion, the Partners page, the approval brief and the
  ledger check. It can be skipped at any time. With no approval request in the data it shows a made-up brief, labelled as an example.

### Live second opinion on the public demo

* The Partners page can re-run `csv_summary`'s tests at Sandcovery while you watch, or with a simulated Sandcovery outage that BoxLite takes over
  (`POST /demo/second-opinion`). It appears only when the server has the keys. One run at a time, a minute apart, 30 a day; nothing is saved.

### Partners page

* The dashboard has a **Partners** page: every saved second opinion (*recorded*), and on the public demo a live Wellknown search (*live*).
  The search runs on the server, which keeps the key, caps the query, and limits how often it may be asked. `GET /api/second-opinions` is new.

### Deploy files for the public demo

* `deploy/showcase.Dockerfile` builds the website and serves it with the read-only dashboard from `showcase-data/`; `render.yaml` is a Render
  blueprint for it (`docs/DEPLOY_SHOWCASE.md`). The build context now includes `site/` and `docs/`.
* The README names the Human+Tech Week track next to the main one.

### Public read-only demo, one logo

Added after the notes below were written; the version number did not change.

* `python -m toolforge.showcase` serves the website and the dashboard from one process. Visitors get a viewer token without typing anything and
  cannot change anything. It shows a temporary copy of a data folder (`docs/dashboard.md`).
* The dashboard no longer offers action buttons to a `viewer`.
* The README, website, social image and dashboard now show the same logo.
* `scripts/export_showcase_data.py` makes `showcase-data/`, the folder the public demo shows, from your own data folder and refuses to write it
  when a secret or a personal path is found (`docs/dashboard.md`). `--check` re-verifies it.

### Challenger cases can carry input files

Added after the notes below were written; the version number did not change.

* A tool that declares `permissions.inputs` can now be challenged: each G5 case may carry up to five small text files under `inputs/`, checked by
  the same path and size rules as example files and never run. Before, a case could not supply a file, so a tool that reads one got too few usable
  cases or failed on a missing file. A case that repeats a manifest example's input without files of its own gets that example's files.
* A failing G5 case now records its files and the full expected and returned values in the stored gate detail, and the report shows the files.
* The demo prints `canary.seeded` (decoys planted at start-up) as setup, and flags only a decoy being read.
* The demo's time in the README now says several minutes (about seven in one WSL2 run).

### Named operators and a read-only role

Added after the notes below were written; the version number did not change.

* `toolforge operators add NAME [--role viewer|admin]`, `list` and `revoke NAME`. Each operator has a token that is shown once and kept only as a
  SHA-256 in `$TOOLFORGE_HOME/operators.json`, compared in constant time. A revoked token is refused on the next request, with no restart.
* On the dashboard a `viewer` can read every page and cannot approve, deny, promote, quarantine, release, roll back or close a session (`403`,
  `read_only_role`). A test enumerates the application's routes and fails when one that changes state has no admin check.
* `operator.jsonl` events gain `by` and `claimed`. A dashboard action records the operator's name (`claimed: false`); a command-line action records
  the operating system user (`claimed: true`), which is a label and not proof.
* `TOOLFORGE_DASHBOARD_TOKEN` still works, as an admin named `legacy`, and is deprecated. The agent's token never opens the dashboard and an
  operator token never opens the MCP port. `operators.json` is not part of a registry backup.

### Dashboard redesign

Added after the notes below were written; the version number did not change.

* New look for the operator dashboard: the Next Inc. paper, ink and crimson palette with indigo for a gate being worked, forest for passed and ochre for skipped, Besley and Source Serif 4, light and dark.
* Verification runs are drawn as an animated forge line with a gate-time bar, the Blast Radius as a containment wall, and the registry page
  shows how far each version has come and filters by it. Motion stops for readers who ask for reduced motion.
* A faint static paper grain sits behind the page (as on the Next Inc. site), and code blocks get a rule border in the dark theme.

### Visual evidence

Added after the notes below were written; the version number did not change.

* The dashboard draws a gate strip (G1 to G7) for each verification run on the Live page and for the stored gates on a version's page, and the
  Blast Radius report as a sandbox boundary showing what the tool touched or tried.
* The Benchmark and Attack lab pages, and the site's evidence section, draw rates with their Wilson 95 percent intervals. Nothing is drawn as
  measured that was not: such a row is hatched and says so. The tables and lists stay.
* A verification event on the dashboard's stream carries its run id as `run`. The `attacks` block of `results.json` gains `containment`.

### Evidence

* `scripts/run_evidence.py` runs the doctor, the Attack Lab, the context measurement, the benchmark and the challenger evaluation once each
  into `runs/evidence/<time>/` with a manifest (version, commit, MiniLocker pin, machine, models, seed, run counts, and each step's status
  and reason). It refuses a working tree with uncommitted changes and has no retry option.
* `scripts/publish_evidence.py` recomputes every figure from the per-run files, refuses a run with a step missing or failed (unless
  `--allow-partial`), and writes only allowlisted fields to `docs/results/<date>/`, `site/data/results.json` and `site/data/evidence.json`.
  `--check` re-validates what is committed. A breached attack is published as a breach.
* The site shows the model, date, commit and run counts beside the figures, and a new block for gate G5.
* `tests/test_site_data.py` now requires each of `attacks`, `bench`, `context` and `challenger` to be `null` or to recompute from the
  committed rows; the old "no result is committed" rule is replaced by this one.

### Challenger evaluation

* `python -m bench challenger [--runs N] [--seed S] [--out DIR] [--dry-run]`: 18 pairs of tools with one planted change each, and how often
  gate G5 blocks the defective twin, blocks the honest one, or does not run, with Wilson intervals.

### MCP surface

* Every MCP tool carries annotations (read only, idempotent, open world) and an output schema. Resource templates are opt-in with
  `TOOLFORGE_EXPOSE_RESOURCES=true`.

### Egress allowlist per run

* A run's egress proxy now holds exactly the hosts and brokered services of the runs using it; runs with different sets wait their turn
  (`TOOLFORGE_EGRESS_WAIT_S`, 20 seconds by default) and the proxy restarts with exactly that set. Attack `egress_carryover` checks it.

### Compatibility matrix and test hygiene

* The fast CI job runs the unit tests on Python 3.12, 3.13 and 3.14; the full job stays on 3.12, the runtime image's Python. The README and
  the WSL2 page say "3.12 or newer; CI runs 3.12, 3.13 and 3.14", and a test compares that sentence with the workflow.
* An unraisable exception (an object finalized without being closed) now fails a test run instead of printing a warning. The test
  suite's Docker probe closed no client, which is the one such leak the unit tests could cause on a machine with Docker.
* `tests/test_sleep_rule.py` fails when a unit test sleeps on the wall clock; the six waits that remain are listed with their reasons.

### Test strength by mutation

* Gate G3 changes the tool's code in small ways and reports how many of the changes its tests notice (the mutation score). The builder and
  the repair service show the model the changes that went unnoticed. Advisory unless `TOOLFORGE_MIN_MUTATION_SCORE` is above 0;
  `TOOLFORGE_MUTANTS_PER_TOOL=0` turns it off. G3 may now take up to 480 seconds.

### Demand signals

* Demand signals: a `forge_find` that finds nothing, or only low-confidence matches, is counted (cleaned query, never one with
  secret-shaped text, no caller identity) so the operator can see which tools agents want: `toolforge wanted` and the dashboard's
  Wanted page. Agents cannot read it, and their `forge_find` reply does not change. `TOOLFORGE_DEMAND_RETENTION_DAYS` (90; 0 turns it
  off) and `TOOLFORGE_DEMAND_MAX_ROWS` (2000) bound what is kept.

### Lint hardening

* Ruff's security (`S`), bugbear (`B`), blind-except (`BLE`) and unused-`noqa` (`RUF100`) rules are on. Every silenced security or
  blind-except finding under `src/` gives its reason on the line.
* Sixteen broad exception handlers now catch only what can occur.
* `tests/test_security_patterns.py` fails on a handful of dangerous patterns anywhere under `src/`.

## 0.1.0 - 2026-12-12

The first release. ToolForge is an MCP server that lets an AI agent build, verify and reuse its own tools, with the tool code running only
inside a sandbox.

### What it does

* **Tools as packages.** A tool is a manifest, code, tests and examples, validated before anything runs. Versions are immutable and move
  through one state machine (`submitted`, `verifying`, `verified`, `active`, `quarantined` and the rest) in a SQLite registry with frozen
  blobs.
* **Six gates, then a person.** G1 static check, G2 build from wheels only, G3 the tool's own tests and examples, G4 schema fuzz, G5 an
  independent challenger model, G6 containment with planted decoy credentials; G7 is the operator's approval for network hosts and secrets.
  A gate that cannot run is skipped, never passed.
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
