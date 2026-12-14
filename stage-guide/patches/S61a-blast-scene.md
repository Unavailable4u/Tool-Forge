# S61a: Blast Radius scene

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 4 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S30b |
| Blocks | S61b |
| Parallel with | S30c S31 S40b S50b S60 S64 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S61a.md`; do not pick one silently.

## Goal

Draw the Blast Radius picture: the sandbox boundary being drawn, its lock, the three decoy secrets inside, a line from the tool to each decoy it touched, a burst when one is touched, and a slow wave that stops at the wall when there is no network route. It shows what a tool could reach, with only measured things drawn as reached.

## Files

* Create:
  * `site/src/stage/js/61-blast.js` (first half: the scene)
  * `site/src/stage/css/61-blast.css`
  * `tests/test_stage_blast.py` (scene tests)
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage_script.json` (S12: the texts and `ui` strings; use `ctx.script`, never type a user-facing sentence in the code)
  * `01-CONTRACTS.md` section 2 (Blast) and H1, H6
  * `src/toolforge/dashboard/static/viz.js` (`blastModel`: the dashboard's version of the same idea)
  * `docs/ATTACKS.md` and `docs/verification.md` G6 (what the decoys are)

## Steps

1. Create `61-blast.js`, namespace `blast`, `mount(container, ctx)` (container `stg-pane-blast`). It builds a small own SVG (viewBox 320 by 200) with `ctx.sceneSvg.namespaceURI` (R11); if `ctx.sceneSvg` is null, render a text-only version.
2. Draw: a dashed rounded boundary (the walls), a padlock, the tool as a small box in the middle, three decoy key shapes inside the walls, and a wave (three arcs) outside the boundary on the left for the network. Give each element an id inside this SVG prefixed `stg-blast-` (never the scene's ids).
3. `render(state, prev)`: walls draw (stroke-dashoffset from the clock, a pure function of the beat progress) when `state.room.open`; the lock and the words `network: none` appear with the room; for each of `state.room.reads_shown` decoys draw a reach line from the tool to that decoy and burst it (three short rays; `is-alarm`); when `state.room.network` is `none` the wave runs and stops at the wall (a loop of 3.6 s under normal motion, a static drawing under reduced motion).
4. Only draw a reach to a decoy for a measured read: `reads_shown` comes from `canary.read` events. Draw nothing for the other dimensions (files, compute); S61b's cards say `not measured` for them.
5. Text in the picture (`network: none`, `decoys: 6 planted`, `3 touched`) comes from the data (`stage.blast[act]` for the current tool: `decoys_planted`, `decoys_touched`) and `ctx.script.ui`; when `decoys_planted` is null say `planted: not measured`.
6. S61b adds the cards to the same file next. Leave a clear section comment `// cards (S61b)` and keep `mount` returning one handle whose `render` calls both halves.

## Acceptance tests

* `tests/test_stage_blast.py::test_the_scene_draws_walls_lock_and_three_decoys_when_the_room_opens`.
* `::test_reach_lines_equal_reads_shown` for 0, 1, 2 and 3 in the attack act's G6 beat.
* `::test_no_reach_line_without_a_measured_read` in a clean G6 beat.
* `::test_the_wave_stops_at_the_wall_when_there_is_no_route`.
* `::test_reduced_motion_draws_the_final_picture_without_loops`.
* `::test_text_comes_from_the_data_and_nulls_say_not_measured`.
* `::test_without_a_scene_svg_it_renders_text_only`.
* `::test_the_source_has_no_namespace_address`.

## Run

```
pytest tests/test_stage_blast.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* Draw what was measured, and no more (H1, H6). The recording measured decoy reads and sandbox counts; it did not measure files or compute. Do not draw arrows into them.
* The network is closed for G6; the picture shows a wave that cannot cross, not a network test that passed (G6 cannot show what a tool does with network access).
* Own ids start with `stg-blast-`; the scene's ids belong to S30a.
* S61b edits the same file after you. Keep your code in clearly separated functions and do not leave half-finished hooks.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S61a.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S61a`: `stage: S61a Blast Radius scene`. No `Co-Authored-By` line, no model name, no "generated by" line.
