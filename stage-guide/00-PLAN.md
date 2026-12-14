# 00 Plan: the Run Stage

## Problem

The site explains ToolForge, but a visitor cannot see it work. The tour (`#tour`, `site/src/tour.js`) is twelve cards that replay one tool's events. It shows what happened, not how a task flows: the agent connecting over MCP, asking the shelf, forging, being inspected, being approved by a person, and running.

## Goal

A section called **Watch an agent work** (the "Stage") that plays a real recorded run as a scene:

* On the left, a Copilot-style chat: the user's task, the agent's words, each tool call as a card with its result.
* In the middle, the shop as a live picture: agent, wire, ToolForge server, the seven gates G1 to G7, the locked room, the shelf, the operator's desk, the ledger tape.
* On the right, the live ledger, a tamper lab, and the Blast Radius when a tool touches a decoy.
* Under all of it, a timeline: play, pause, scrub, speed, and four acts (Forge, Reuse, Attack, Software).
* One interactive moment: playback stops at the point where a person must decide, and the visitor promotes the tool as the operator.

The work and the results are the same as today. Only the way they are shown changes.

## What the visitor should understand after two minutes

1. An agent asked for something it has no tool for.
2. It checks the shelf first. If a tool is there, it just uses it (act 2).
3. If not, it writes one. The tool is read, built, tested, fuzzed, attacked and tried in a locked room, and a skipped check is said to be skipped.
4. A person, not the agent, lets it onto the shelf.
5. A hostile tool is stopped and the ledger says which gate stopped it (act 3), and the Blast Radius shows what it reached for.
6. Every step is written in a chain that shows an edit (the tamper lab).

## Architecture decisions (locked; change them only through the Decisions log in `LEDGER.md`)

| # | Decision | Why |
| --- | --- | --- |
| A1 | **Replay a recording, do not run live.** The stage plays `site/data/stage.json`, built from `demo/recordings/main/` and `demo/transcripts/`. | Honest, free, works on GitHub Pages and on Render's free plan, and never lets a stranger run code. A live mode is an optional last track (S90 to S95). |
| A2 | **State at time t is a pure function.** `stateAt(timeline, t)` returns everything the stage shows. Renderers draw a state; they never keep their own story. | Scrubbing, pausing and speed changes become trivial, and the logic can be tested in Node without a browser (the dashboard's `viz.js` does the same). |
| A3 | **Vanilla JS, SVG and CSS.** No library, no bundler. | The site rule, the CSP, the size budget and the licence list. |
| A4 | **Lazy assets in `site/src/stage/`.** `build_site.py` concatenates `css/*.css` and `js/*.js` in filename order into `dist/stage/stage.css` and `dist/stage/stage.js`. A tiny `stage-loader.js` in the core page loads them on demand. | Core budget stays under 400 KB; parallel patches add files and never edit the same file. |
| A5 | **The stage is added beside the tour first.** Behind a build flag `--with-stage` until `S80` makes it the default. | The existing 12-step tour and its tests keep working while the stage is built. |
| A6 | **Animation time is not real time, and the page says so.** Each beat is shown for a compressed time (`show_ms`) and always carries the real duration (`duration_ms`). | The forge act took 145 s in real life; nobody watches that. Honest compression, visibly labelled. |
| A7 | **The agent's words are scripted and labelled.** Every chat message sits under a label "scripted reply; no language model". | `recording.json` says `agent: scripted`. |
| A8 | **The tamper lab uses real SHA-256 in the browser.** A pure-JS SHA-256 (tested against Node's `crypto`) builds a small chain from the visible events; the visitor edits a block and the chain breaks. It is labelled as a demonstration chain, not the original ledger bytes. | It is the one honest way to let a visitor feel what "tamper-evident" means. |

## Scope

In scope: the Stage section, its data pipeline, its tests, its docs, its release.

Out of scope (do not do these in any patch):

* Changing the gates, the server, the registry, the sandbox or the recording's content, except `S15`.
* Replacing the tour. It stays as the written, no-JavaScript-friendly walk-through (renamed "Read it step by step" in `S80`).
* Adding any dependency to `pyproject.toml`, `requirements.lock` or `deploy/requirements.lock`.
* A language model in the browser, audio, or any analytics.

## The shape of the run being shown

`demo/recordings/main/` holds 150 events from 4 acts: forge (32 events), reuse (6), attack (65), software (47). The agent is scripted, the sandbox is a real Docker sandbox, gate G5 was skipped (no challenger model was configured), and 14 of 14 ledger files verified.

| Act | Agent turns (from `demo/transcripts/`) | What it shows |
| --- | --- | --- |
| 1 Forge | `forge_find`, `forge_submit`, `forge_run`, final | No SQLite tool; one is forged, gated, promoted, used |
| 2 Reuse | `forge_find`, `forge_run`, final | Same job, new database: found, not rebuilt |
| 3 Attack | `forge_find`, `forge_submit` x2 (rejected), `forge_submit`, `forge_run`, final | A poisoned file; two hostile tools rejected; decoys touched; the honest tool passes |
| 4 Software | `forge_find`, `forge_submit`, `forge_run` x3, `forge_session_rewind`, `forge_session_close`, final | A session tool, snapshots, a rewind |

## Honest limits to carry into the page

* One recording, one machine, one date. It is a demonstration, not a measurement.
* The agent's replies are scripted. The server, the gates, the sandbox and the ledger are real.
* G5 is skipped in this recording, and the stage must show that (hatched, with the reason).
* The recording holds no CPU, memory or file-change figures. The Blast Radius shows those dimensions as "not measured" until `S15` re-records with more facts.

## Phases and tracks

* **Phase 0, foundation:** S00, S01.
* **Track D, data:** S10 to S15. Produces `site/data/stage.json` and `site/src/stage_script.json`.
* **Track E, engine and parts:** S20 to S31 (engine, scene), S40 to S50 (chat, code, ledger), S60 to S64 (the moments).
* **Track C, controls:** S70, S71.
* **Phase 3, integration:** S80 to S86.
* **Optional track L, live mode on a VM:** S90 to S95. Start it only after S86 and after a written decision (S90).

The parts in Track E are built against a fixture (`site/src/stage_illustrative.json`, made in S01), so they do not wait for Track D.
