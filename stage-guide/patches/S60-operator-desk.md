# S60: Operator desk: the human moment

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 4 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S23 S30b |
| Blocks | S80 |
| Parallel with | S30c S31 S40b S50b S61a S64 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S60.md`; do not pick one silently.

## Goal

The operator moment. When playback reaches the operator beat, the stage stops, a desk card appears with what the operator is asked, and the visitor presses Promote to let it continue. It teaches that a human has the last word, and it never claims the choice is recorded.

## Files

* Create:
  * `site/src/stage/js/60-operator.js`
  * `site/src/stage/css/60-operator.css`
  * `tests/test_stage_operator.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage_script.json` (S12: the texts and `ui` strings; use `ctx.script`, never type a user-facing sentence in the code)
  * `docs/approvals.md` (what G7 asks, and when no approval brief is needed)

## Steps

1. Create `60-operator.js`, namespace `operator`, `mount(container, ctx)` (container `stg-pane-operator`). Read `state.operator` (`waiting`, `tool`).
2. When `waiting` is false and the beat is not current, show the idle hint ("No decision needed right now"). When `waiting` is true, show the desk card: the tool name and version, the permissions from the beat's lifecycle record (network hosts, secrets: both 0 in the recording), and the sentence that no approval brief was needed because the tool asks for no network and no secrets (G7 rules in `docs/approvals.md`).
3. The Promote button (a real `<button>`) calls `ctx.decide(beatId)` with the operator beat's id. Reason chips ("Permissions match the task", "Evidence looks right", "I need a second look") are UI only: choosing one changes nothing and the card says "your choice is not recorded: this is a replay" (H4).
4. Call `ctx.showPane("operator")` when `waiting` turns true (if boot provides it), then move focus to the Promote button when the hold arrives by playback (not when the visitor scrubs there), and give the card `role="group"` with an accessible name. Enter and Space press it; Escape does nothing.
5. Option "Pause here" (a checkbox, default on) stored under `toolforge-stage-pause-operator` in `try/catch`. When off, the part calls `ctx.decide` itself as soon as it sees `waiting`, so playback does not stop.
6. Slide in over 500 ms with transform and opacity; under reduced motion the card just appears. Next (S70) while waiting counts as a press of Promote.
7. After the decision, the tool card "travels to the shelf": the part sets a class on the shelf part through the scene (`stg-shelf` `is-active`); the model already puts the tool on `state.shelf`.

## Acceptance tests

* `tests/test_stage_operator.py::test_the_card_shows_only_while_waiting`.
* `::test_promote_calls_decide_with_the_beat_id`.
* `::test_the_chips_change_nothing_and_the_replay_note_is_shown`.
* `::test_the_button_works_with_the_keyboard` (Enter and Space on the stand-in).
* `::test_focus_moves_to_promote_only_when_the_hold_arrives_by_playback`.
* `::test_with_pause_off_the_part_decides_by_itself` and the key is `toolforge-stage-pause-operator`.
* `::test_blocked_storage_does_not_break_it`.
* `::test_it_states_that_no_approval_brief_was_needed_when_permissions_are_empty`.
* `::test_the_text_is_text_only`.

## Run

```
pytest tests/test_stage_operator.py tests/test_stage_model.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* Do not say the visitor approved anything real. The decision is a replay of a recorded one (H4).
* The hold is released only through `ctx.decide`. Do not touch the clock directly.
* `state.operator.waiting` is a pure function of time and `decided`; render from it, do not keep your own copy of whether the visitor pressed.
* Auto-continue must still leave the operator beat visible for its `show_ms`.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S60.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S60`: `stage: S60 Operator desk: the human moment`. No `Co-Authored-By` line, no model name, no "generated by" line.
