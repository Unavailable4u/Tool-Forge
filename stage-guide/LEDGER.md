# LEDGER: how the work runs, what is done, what is left

It is the only place that says what state the work is in. **Only the person in charge edits it, after a merge.** A session that finishes a patch writes `stage-guide/done/<ID>.md` instead (status, date, one line, tests run, anything left over, or `BLOCKED` on the first line), so two sessions never edit the same table row and never conflict on merge.

**Progress: 13 of 34 required patches done. 0 of 7 optional patches done.**

Statuses: `todo`, `doing`, `review`, `done`, `blocked`.
Sizes: `S` = about 150 changed lines or fewer, `M` = about 400 or fewer. Anything bigger was already split into lettered sub-patches (`S30a`, `S30b`, `S30c`). If a session finds its patch does not fit, it stops, writes a Blocker, and proposes a split. It does not push a half patch.

## The workflow

1. A person (or a lead model) picks every `todo` patch whose `Needs` are all `done`.
2. Each goes to one session, on its own branch `stage/<ID>`, with `03-SESSION-PROMPT.md` filled in.
3. The session reads `README.md`, this file, `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md` (front-end patches) and its own patch file. Nothing else is needed.
4. The session does only its patch, runs the tests its patch lists, and writes `stage-guide/done/<ID>.md`. It does not edit this file.
5. The branch is merged into `stage`. The person in charge copies the session's `done/<ID>.md` into this file (row status and note, Done log, progress line). Patches that were waiting on it are now startable.
6. A session that finds the contract wrong or a dependency missing writes a `BLOCKED` report in `done/<ID>.md` and stops. The person in charge copies it into Blockers below. A session does not change the contract by itself.

## Status table

Columns: `Needs` must be `done` before starting. `Parallel with` lists patches that can run at the same time because they touch different files. `Owns` is the set of files only this patch may create or edit (see the ownership map in `01-CONTRACTS.md`).

| ID   | Title                                                | Track | Wave          | Needs                                               | Parallel with               | Size | Status         | Note           |
| ---- | ---------------------------------------------------- | ----- | ------------- | --------------------------------------------------- | --------------------------- | ---- | -------------- | -------------- |
| S00  | Scaffold, lazy loader, budgets                       | 0     | 0             | none                                                | none                        | M    | done           | `done/S00.md`  |
| S01  | Contracts, schema, sample data, test helpers         | 0     | 0             | S00                                                 | none                        | M    | done           | `done/S01.md`  |
| S10  | Data builder core: events to beats and time map      | D     | 1             | S01                                                 | S12 S20 S21 S22 S30a        | M    | done           | `done/S10.md`  |
| S12  | Narration script and glossary terms                  | D     | 1             | S01                                                 | S10 S20 S21 S22 S30a        | M    | done           | `done/S12.md`  |
| S20  | Model: `stateAt` and Node tests                      | E     | 1             | S01                                                 | S10 S12 S21 S22 S30a        | M    | done           | `done/S20.md`  |
| S21  | Clock: play, pause, seek, speed                      | E     | 1             | S01                                                 | S10 S12 S20 S22 S30a        | S    | done           | `done/S21.md`  |
| S22  | CSS tokens, layout, reduced motion                   | E     | 1             | S00                                                 | S10 S12 S20 S21 S30a        | M    | done           | `done/S22.md`  |
| S30a | Scene SVG asset                                      | E     | 1             | S01                                                 | S10 S12 S20 S21 S22         | M    | done           | `done/S30a.md` |
| S11  | Scripted turns, code excerpts, hash check            | D     | 2             | S10                                                 | S13 S23                     | M    | done           | `done/S11.md`  |
| S13  | Blast Radius model from events                       | D     | 2             | S10                                                 | S11 S23                     | S    | done           | `done/S13.md`  |
| S23  | Boot: mount, lazy load, fallback                     | E     | 2             | S20 S21 S22                                         | S11 S13                     | M    | done           | `done/S23.md`  |
| S14  | Build integration, drift test, illustrative fallback | D     | 3             | S11 S12 S13                                         | S30b S40a S50a S63 S70 S71  | M    | done           | `done/S14.md`  |
| S30b | Scene renderer: parts, highlights                    | E     | 3             | S23 S30a                                            | S14 S40a S50a S63 S70 S71   | M    | `done/S30b.md` |                |
| S40a | Chat pane: bubbles, typing, tool cards               | E     | 3             | S23                                                 | S14 S30b S50a S63 S70 S71   | M    | todo           |                |
| S50a | Ledger pane: live event list                         | E     | 3             | S23                                                 | S14 S30b S40a S63 S70 S71   | S    | done           | `done/S50a.md` |
| S63  | Reuse comparison bars                                | E     | 3             | S23                                                 | S14 S30b S40a S50a S70 S71  | S    | todo           |                |
| S70  | Controls, timeline, act tabs, keyboard               | C     | 3             | S21 S23                                             | S14 S30b S40a S50a S63 S71  | M    | todo           |                |
| S71  | Narration panel, Simple and Technical                | C     | 3             | S12 S23                                             | S14 S30b S40a S50a S63 S70  | S    | todo           |                |
| S30c | Scene motion: packets on the wires                   | E     | 4             | S30b                                                | S31 S40b S50b S60 S61a S64  | M    | todo           |                |
| S31  | Gate strip: states, hatch, timing                    | E     | 4             | S20 S30b                                            | S30c S40b S50b S60 S61a S64 | M    | todo           |                |
| S40b | Tool result cards and code viewer                    | E     | 4             | S40a                                                | S30c S31 S50b S60 S61a S64  | M    | todo           |                |
| S50b | Tamper lab: pure-JS SHA-256 chain                    | E     | 4             | S50a                                                | S30c S31 S40b S60 S61a S64  | M    | todo           |                |
| S60  | Operator desk: the human moment                      | E     | 4             | S23 S30b                                            | S30c S31 S40b S50b S61a S64 | M    | todo           |                |
| S61a | Blast Radius scene                                   | E     | 4             | S30b                                                | S30c S31 S40b S50b S60 S64  | M    | todo           |                |
| S64  | Session filmstrip and rewind                         | E     | 4             | S23 S30b                                            | S30c S31 S40b S50b S60 S61a | M    | todo           |                |
| S61b | Blast Radius dimension cards                         | E     | 5             | S61a S13                                            | S62                         | S    | todo           |                |
| S62  | Attack act: rejection stamps and retry               | E     | 5             | S31 S40a                                            | S61b                        | S    | todo           |                |
| S80  | Page integration: stage becomes the default          | I     | 6             | S14 S30c S31 S40b S50b S60 S61b S62 S63 S64 S70 S71 | none                        | M    | todo           |                |
| S81  | Hero loop and scroll motion                          | I     | 7             | S80                                                 | S82 S83                     | S    | todo           |                |
| S82  | Accessibility pass                                   | I     | 7             | S80                                                 | S81 S83                     | M    | todo           |                |
| S83  | Mobile layout and performance pass                   | I     | 7             | S80                                                 | S81 S82                     | M    | todo           |                |
| S84  | Browser tests (Playwright)                           | I     | 8             | S81 S82 S83                                         | none                        | M    | todo           |                |
| S85  | Docs, changelog, known limits                        | I     | 8             | S84                                                 | none                        | S    | todo           |                |
| S86  | Release: Render and GitHub Pages                     | I     | 8             | S85                                                 | none                        | S    | todo           |                |
| S15  | Optional: richer re-record (needs Docker)            | D     | any after S14 | S14                                                 | anything                    | M    | todo           | optional       |
| S90  | Optional: live mode decision and threat model        | L     | 9             | S86                                                 | none                        | S    | todo           | optional       |
| S91  | Optional: live runner service                        | L     | 9             | S90                                                 | S92                         | M    | todo           | optional       |
| S92  | Optional: front-end live adapter                     | L     | 9             | S23 S90                                             | S91                         | M    | todo           | optional       |
| S93  | Optional: abuse controls                             | L     | 10            | S91                                                 | none                        | M    | todo           | optional       |
| S94  | Optional: VM deploy                                  | L     | 11            | S91 S93                                             | none                        | M    | todo           | optional       |
| S95  | Optional: live tests and failover                    | L     | 12            | S92 S94                                             | none                        | M    | todo           | optional       |

## Waves: what to start together

| Wave    | Start these at the same time                           | Waits for                                  |
| ------- | ------------------------------------------------------ | ------------------------------------------ |
| 0       | S00, then S01 (one after the other)                    | nothing                                    |
| 1       | S10, S12, S20, S21, S22, S30a (six sessions)           | S01 (S22 needs only S00)                   |
| 2       | S11, S13, S23 (three sessions)                         | S10 for S11 and S13; S20, S21, S22 for S23 |
| 3       | S14, S30b, S40a, S50a, S63, S70, S71 (seven sessions)  | see Needs                                  |
| 4       | S30c, S31, S40b, S50b, S60, S61a, S64 (seven sessions) | see Needs                                  |
| 5       | S61b, S62 (two sessions)                               | see Needs                                  |
| 6       | S80 (one session, integration)                         | all of waves 1 to 5                        |
| 7       | S81, S82, S83 (three sessions)                         | S80                                        |
| 8       | S84, then S85, then S86                                | S81, S82, S83                              |
| any     | S15 (on a machine with Docker)                         | S14                                        |
| 9 to 12 | S90, then S91 and S92, then S93, S94, S95              | S86                                        |

## Dependency graph

```
S00 -> S01 -+-> S10 -+-> S11 -+
            |        +-> S13 -+--> S14 ---------------------------------+
            +-> S12 ---------+                                          |
            +-> S20 -+                                                  |
            +-> S21 -+-> S23 -+-> S30b -+-> S30c ---------------------+  |
S00 -> S22 ------------+      |        +-> S31 ----+-> S62 ---------+ |  |
            +-> S30a ---------+        +-> S60 -----------------------+ |
                              +-> S40a -> S40b ---------------------+ |  |
                              |       \-> S62                       | |  |
                              +-> S50a -> S50b ---------------------+ |  |
                              +-> S63 ------------------------------+ |  |
                              +-> S70 ------------------------------+ |  |
                              +-> S71 (also needs S12) -------------+ |  |
                              +-> S64 -----------------------------+ |  |
                    S30b -> S61a -> S61b (also needs S13) ---------+ |  |
                                                                   v v  v
                                                                   S80 -> S81,S82,S83 -> S84 -> S85 -> S86 -> (S90 -> S91,S92 -> S93 -> S94 -> S95)
```

Critical path (the longest chain of sessions that cannot overlap): S00, S01, S20, S23, S30b, S61a, S61b, S80, S82, S84, S85, S86. That is 12 sessions. With six to seven models working at once, most of the rest fits beside it.

## Rules for parallel work

- Two patches in the same wave never edit the same file. `01-CONTRACTS.md` has the ownership map. The few shared files (`scripts/build_site.py`, `site/src/partials/stage.html`, `docs/SITE.md`) are owned by exactly one patch each.
- Component CSS and JS go in numbered files under `site/src/stage/css/` and `site/src/stage/js/`. The build joins them in filename order, so adding a file never conflicts with another patch's file.
- Tests are per part: `tests/test_stage_<part>.py`. A patch never edits another patch's test file.
- If you need something that another patch owns, write a `BLOCKED` report. Do not edit it.
- Three files would otherwise be edited by three sessions at once (S10, S11 and S13 all feed `scripts/build_stage_data.py`). S10 therefore creates `scripts/stage_transcripts.py` (owned by S11) and `scripts/stage_blast.py` (owned by S13) as stubs, and imports them; S11 and S13 replace only their own stub.
- `tests/site_helpers.py` and the three size assertions (`test_site_offline.py`, `test_site_build.py::test_the_site_is_small`, `test_site_plots.py`) belong to S00. `test_site_build.py`'s exact file list and its `{{` check belong to S80.

## Decisions log

| Date       | Decision                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  | By   |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| (start)    | A1 to A8 in `00-PLAN.md` are locked                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       | plan |
| (start)    | Core site budget stays 400 KB (the project's own guard from commit a00607a; 367.8 KB used). Stage assets (`stage/` and `data/stage*.json`) get their own 350 KB budget                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | plan |
| (start)    | Time map: `show_ms = clamp(round(120 * sqrt(real_ms)), 450, 3600)`, gap 250 ms between beats                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              | plan |
| 2026-12-14 | Contracts corrected against the code at commit 9dd0239: three tests enforce 400 KB; S10 has its own labels and facts (the tour's drop 60 of 150 events); stage-only terms live in `stage_script.json`, not `glossary.json`; containers are `stg-pane-*`; no SVG namespace address in stage JS; G6 figures used by Blast; `blast` is a list per act; session hash mismatches are expected (4 of 17); nested call events; call-segment cursor; stub modules for S11 and S13; `done/<ID>.md` instead of editing this file; build copies `stage.json` and never regenerates it; indigo token defined by S22; every `forge_submit` has code. See `01-CONTRACTS.md` sections 1, 2, 3, 7, 8 and 11                                                                                                                                                                                                                                                                                                                               | plan |
| 2026-12-15 | Gaps closed while writing S70 to S95 (all in the files already): panes are chosen by `data-pane` and `data-tab` on `#stg-frame` (`ctx.showPane`, `ctx.showCode`, `ctx.codeTool`; S22 styles them, S23 sets `data-pane`, S70 builds the tab buttons and sets `data-tab`, S60 calls `showPane` before focusing); `narration.textFor` is S71's pure text helper that boot uses for the scene description (S82); the stage frame ships `hidden` and boot un-hides it; S80 flips the default through `--no-stage` and the values `stage_cta`, `stage_nav`, `tour_primary`, and edits `build_site.py`, `site_helpers.py` and two tests of `test_stage_static.py` for that one reason; `#stage` gets `data-blob`; S82 and S83 edit disjoint files (S82 owns `95-a11y.css`, S83 owns `96-mobile.css`); S30b and S30c create no CSS; S81 owns `tests/test_stage_reveal.py`; S85 owns the `site.json` features row; the stand-in counts its work in `document.stats` (S01). Contracts sections 4b, 6, 8 and 9 were changed to match | plan |
| 2026-12-15 | S15 regenerates `site/data/stage.json` (S14's file). Contracts section 8 now lists it in S15's row, and S15 runs alone between waves, after the owner's go-ahead. The wording `--with-stage` in contracts sections 6 and 9 and in `docs/STAGE_CONTRACT.md` is updated by the person in charge after S80 merges (S80 reports the lines)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | plan |
| 2026-12-19 | Stage budgets raised, core unchanged: `stage.js` 120 to 200 KB, `stage.css` 30 to 45 KB, stage total 350 to 420 KB (`data/stage.json` stays 150 KB, core stays 400 KB). Reason: with 11 of about 19 JS parts merged `stage.js` is 126.8 KB and the stage total 301 KB (measured by `build_site.py --with-stage`), and S40b, S50b, S60, S61, S62 and S64 are still to come. The 400 KB core guard is not touched | owner |

## Blockers

(none yet. Format: `date | patch | what is blocked | who must decide`)

## Done log

(one line per merged patch: `date | ID | branch | what changed | tests run`)

| 2026-12-15 | S00 | shaikh | `--with-stage` build flag, 1.9 KB lazy loader, stage shell and container ids, `core_size` and `stage_size` budgets, `tests/test_stage_static.py` | `done/S00.md` |
| 2026-12-15 | S01 | shaikh | Contracts copy, `stage.schema.json`, illustrative sample, stage test helpers (Node runner and DOM stand-in) | `done/S01.md` |
| 2026-12-15 | S30a | shaikh | `scene.svg` with every part id of contracts section 3, and its 7 tests | `done/S30a.md`: 19 passed with the static tests |
| 2026-12-15 | S22 | shaikh | `00-tokens.css`, `10-layout.css`, `90-motion.css` and 8 CSS tests | `done/S22.md`: 20 passed with the static tests |
| 2026-12-15 | S12 | shaikh | `stage_script.json`: 52 narration keys in two registers, 6 stage-only terms, `ui` strings; 17 tests | `done/S12.md` |
| 2026-12-15 | S21 | shaikh | `20-clock.js` virtual clock and 16 tests | `done/S21.md`: 28 passed with the static tests |
| 2026-12-15 | S20 | shaikh | `10-model.js` (`build`, `stateAt`, `beatIndexAt`, `stepTarget`, `acts`) and its Node tests | `done/S20.md` |
| 2026-12-15 | S10 | shaikh | `build_stage_data.py` (events to beats, rooms, time map, schema check) and the two stubs | `done/S10.md` |
| 2026-12-15 | S11 | shaikh | Scripted turns, hash check, tool code (`stage_transcripts.py`) | `done/S11.md` |
| 2026-12-15 | S13 | shaikh | Blast Radius entries from events (`stage_blast.py`), 10 tests | `done/S13.md`: 37 passed with the data tests; group 383 passed, 1 more skipped, plus the known Windows failures |
| 2026-12-15 | S23 | shaikh | `90-boot.js`: mount, lazy load, status line, fallback | `done/S23.md` |
| 2026-12-15 | S14 | shaikh | Build integration, drift test, illustrative fallback | `done/S14.md` |
| 2026-12-15 | S50a | shaikh | `50-ledger.js` and `50-ledger.css`: live event list, newest first, real times | `done/S50a.md`: 33 passed with the static and CSS tests; group 422 passed, 1 skipped, plus the known Windows failures |
