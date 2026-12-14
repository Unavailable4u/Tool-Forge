# S31: Gate strip: states, hatch, timing

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 4 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S20 S30b |
| Blocks | S62 S80 |
| Parallel with | S30c S40b S50b S60 S61a S64 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S31.md`; do not pick one silently.

## Goal

Draw the gate strip: seven small stations in a row below the scene that show, for the current moment, which gate is being worked on, which passed, failed or were skipped, and how long each really took against how long the stage shows it.

## Files

* Create:
  * `site/src/stage/js/31-gates.js`
  * `site/src/stage/css/31-gates.css`
  * `tests/test_stage_gates.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `src/toolforge/dashboard/static/viz.js` (`gateStates`, the glyph paths near line 206, and how `skipped` is drawn)
  * `docs/verification.md` (the seven gates and their names)
  * `site/src/stage_script.json` (S12, when merged: `ui.took_shown`, `ui.skipped_reason_G5`)

## Steps

1. Create `31-gates.js`, namespace `gates`, `mount(container, ctx)`. Build seven cells with `document.createElement`: a heading with the gate id and its name (the names in the table of `docs/verification.md`: G1 Static check, G2 Build, G3 Self-tests, G4 Schema fuzz, G5 Challenger, G6 Containment, G7 Approval; re-read the table before you write them), a glyph, a state word, and a duration line.
2. `render(state)`: read `state.gates[G]`. States: pending (thin outline, "waiting"), working (dashed indigo outline, pulse), passed (tick, solid forest outline), failed (cross, heavy outline), skipped (hatched fill, the word "skipped" and the reason slot, which for G5 reads from `ctx.script.ui.skipped_reason_G5`). Meaning is never by colour alone (R7): glyph, outline weight and the word are always there.
3. Duration line (honesty H5): for a finished gate show `took {real} s, shown in {shown} s` with `real` the gate's real `duration_ms` and `shown` the beat's `show_ms`, from `ctx.script.ui.took_shown`; for a skipped gate show `not run`; for pending nothing. Never invent a duration: if `duration_ms` is null say `not measured`.
4. Port the *ideas* of `Viz.gateStates` (a gate that failed stops the ones after it from claiming to have run; skipped is its own state), not the code, and not its events format: this part reads `state.gates` only.
5. Each cell is a `<li>` in an `<ol>` with `aria-label` "Gate G3: passed"; the whole strip is `role="group"` with a label. Update the label text only when the state changes; announcing is S71's job.
6. Create the glyphs with `createElementNS` using the namespace of `ctx.sceneSvg` when it exists, else skip glyph creation and use plain text marks ("✓" "✗") (no namespace address in the file, R11).
7. Add `31-gates.css`: layout of the strip (seven equal cells, wrapping to two rows under 400 px), states via the classes of contracts section 3. Hex colours are forbidden; use `--stg-*` tokens.

## Acceptance tests

* `tests/test_stage_gates.py::test_seven_cells_with_ids_and_names`.
* `::test_each_state_has_a_word_a_glyph_and_an_outline_class` for pending, working, passed, failed, skipped.
* `::test_a_skipped_gate_shows_its_reason_and_no_duration`.
* `::test_a_finished_gate_shows_real_and_shown_times` (for example 7.3 s real and 3.6 s shown for the first G6 of the data) and `::test_a_null_duration_says_not_measured`.
* `::test_a_failed_gate_does_not_make_later_gates_look_passed`.
* `::test_labels_are_text_not_markup`.
* `::test_only_changed_cells_are_touched`.
* `tests/test_stage_css.py` (S22) still passes with the new css file.

## Run

```
pytest tests/test_stage_gates.py tests/test_stage_css.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* G5 is skipped in every act of the recording (no challenger model was configured). Show that honestly with the word and the reason; never a tick (H3).
* The strip reads `state.gates` only. If you find yourself reading beats, the model (S20) is missing a field: report it, do not work around it.
* Durations are real times. The shown time is a presentation choice; always show both (H5).
* Do not import or copy `viz.js` code: it belongs to the dashboard and its tests.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S31.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S31`: `stage: S31 Gate strip: states, hatch, timing`. No `Co-Authored-By` line, no model name, no "generated by" line.
