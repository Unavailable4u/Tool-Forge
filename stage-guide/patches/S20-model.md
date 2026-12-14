# S20: Model: `stateAt` and Node tests

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 1 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S01 |
| Blocks | S23 S31 |
| Parallel with | S10 S12 S21 S22 S30a |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S20.md`; do not pick one silently.

## Goal

Write the model: the pure functions that turn one act's beats into a timeline and any moment on it into a state. Every picture on the stage is drawn from `stateAt`, so seeking forwards or backwards must always give the same state for the same moment.

## Files

* Create:
  * `site/src/stage/js/10-model.js`
  * `tests/test_stage_model.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `01-CONTRACTS.md` section 5 (time map) and section 2 (beat kinds)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)

## Steps

1. Create `10-model.js` in the IIFE form of contracts section 4, namespace `model`. No DOM, no clock, no `Date`, no `Math.random`, no globals except the namespace.
2. `build(stage, actId)`: find the act, copy its beats (never change `stage`), set `index`, `start_ms`, `end_ms` (`start_ms` of beat i is the sum of `show_ms + gap_ms` of the beats before it; `end_ms = start_ms + show_ms`), `duration_ms` (the last `end_ms`), `holds` (one `{ at_ms: start_ms + 400, beat_id }` per beat whose `pause` is `"operator"`) and `byId` (beat id to beat). Return the timeline of 4b. Throw a clear error for an unknown act id.
3. `beatIndexAt`, `stepTarget` and `acts` exactly as in 4b. `stepTarget(tl, t, 1)` is the `start_ms` of the next beat (or `duration_ms` at the end); `stepTarget(tl, t, -1)` is the `start_ms` of this beat, or of the previous one when `t` is within 300 ms of this beat's start; both clamp to 0 and `duration_ms`.
4. `stateAt(timeline, t_ms, decided)`: a pure fold over the beats up to the one that contains `t_ms`. Do not keep a cursor between calls. Inside the current beat use `progress = (t - start_ms) / show_ms` clamped to 0..1.
5. Gates: all seven start `pending`. A `lifecycle` beat with phase `submitted` resets G1 to G7 to `pending` (a new tool starts again). A `gate` beat sets its gate `working` while it is current and its final state (`passed`, `failed`, `skipped`) from its end; `duration_ms` is the real time of the beat, `progress` the beat progress. A skipped gate stays `skipped` and carries the reason text slot. G7 follows the operator rules in 4b: `pending` before the operator beat, `working` while `operator.waiting`, `passed` after it ends or after `decided` holds its id, plus the note that no approval brief was needed when the permissions show no network and no secrets.
6. Room: `open` from the first sandbox event of the current gate or run until its destroyed event; `network` is `none` (the recording's sandboxes have no network; take it from the beat's `room` and the lifecycle `permissions`); `decoys` 3 slots; `decoy_reads` is the beat's total and `reads_shown` counts up with `progress` (`floor(progress * decoy_reads)`, the whole number once the beat has ended); `audited` and `destroyed` from the beat's `room`.
7. Chat: every `task`, `say`, `call` and `result` beat up to the current one, in order, as `{ id, kind, text, tool, status, typed }`; `typed` is 1 for earlier beats and `progress` for the current one. Ledger: `events` is the list of global event indexes of the beats up to the current one; the events of the current beat appear one by one across its `show_ms`; `count` is its length and can only grow with `t_ms`.
8. Code: `{ tool }` of the latest `lifecycle` `submitted` beat so far (null before the first). Blast: `current` is the tool of the G6 `gate` beat while it is current (or of the run beat in an act with no G6); `reached` lists the tools whose G6 gate beat (or run beat) has ended. Shelf: from `shelf` beats (`found` or `empty`), plus a promoted tool once its operator beat is decided. Session: from `session` beats (`open`, `steps`, `rewound_to`). Verdict from the `verdict` beat. Stamp: `{ kind: "rejected", gate, tool }` from a `lifecycle` `rejected` beat while it is current and after it. Wire: during a `call` beat `{ dir: "out", tool, progress }`, during its `result` beat `{ dir: "back", ... }`, otherwise null. `parts` marks which parts are `active` in the current beat and `done` earlier. `phase` is `idle` before 0, `paused-operator` while `operator.waiting`, `ended` at or after `duration_ms`, `running` otherwise.
9. Return a new object for every call. Write the Node tests with the fixture; add a hand-made hostile stage (a beat with markup in `label`) and show that the state carries it unchanged as text (rendering is the parts' job).

## Acceptance tests

* `tests/test_stage_model.py::test_build_sets_start_end_and_duration` and does not change its input (deep-equal before and after).
* `::test_seeking_forwards_and_backwards_gives_the_same_state` for 200 sampled times in both orders.
* `::test_state_is_pure` the same call twice gives equal results; the timeline is not changed.
* `::test_skipped_gates_stay_skipped_and_a_new_submit_resets_the_gates`.
* `::test_decoy_reads_count_up_and_end_at_the_beat_total` (3 in the attack act's G6 beat of the real data).
* `::test_the_ledger_count_never_goes_down_as_time_goes_up`.
* `::test_g7_is_pending_working_then_passed` and `::test_decided_releases_the_operator_wait` and `::test_seeking_past_the_operator_beat_counts_it_as_decided`.
* `::test_step_targets_are_clamped_and_skip_back_to_the_previous_beat_near_a_start`.
* `::test_it_works_on_the_real_stage_json_for_all_four_acts` (skipped when `site/data/stage.json` does not exist yet).
* `::test_the_module_has_no_dom_clock_or_random` source scan for `document`, `window.` (other than the namespace line), `Date`, `Math.random`, `setTimeout`.

## Run

```
pytest tests/test_stage_model.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* No hidden state. A cursor kept between calls makes backwards seeking differ from forwards seeking, which is exactly the bug the tests look for.
* Beats with no real duration get 900 ms; do not divide by `show_ms` when it is 0 (it never is, but guard it).
* The operator hold is at `start_ms + 400`, a fixed constant of the model; S21 and S60 read `timeline.holds`, they do not recompute it.
* Do not read `Date` or `performance` here. The clock is S21's.
* A skipped gate is not a failed gate, and not a passed one: do not merge the states.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S20.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S20`: `stage: S20 Model: `stateAt` and Node tests`. No `Co-Authored-By` line, no model name, no "generated by" line.
