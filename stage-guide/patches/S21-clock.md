# S21: Clock: play, pause, seek, speed

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 1 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S01 |
| Blocks | S23 S70 |
| Parallel with | S10 S12 S20 S22 S30a |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S21.md`; do not pick one silently.

## Goal

Write the virtual clock: play, pause, seek, four speeds, holds that stop it for the operator, and a pause when the stage is hidden or off screen. In tests it moves only when told to, so nothing in the stage depends on real time.

## Files

* Create:
  * `site/src/stage/js/20-clock.js`
  * `tests/test_stage_clock.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)

## Steps

1. Create `20-clock.js`, namespace `clock`, API exactly as in 4b: `create({ duration_ms, holds, speed })` returns an object with `play`, `pause`, `toggle`, `seek`, `setSpeed`, `getSpeed`, `release`, `step`, `now`, `isPlaying`, `suspend`, `resume`, `on`, `destroy`.
2. Keep `t` (virtual ms), `speed`, a `playing` flag (what the visitor asked for) and a `suspended` set (reasons: `hidden`, `offscreen`). The clock advances only while `playing` and the set is empty.
3. `step(dt)` advances `t` by `dt * speed`, but never past the first hold at or after `t` that is not released (it stops exactly on `at_ms`, pauses, and emits `hold`), and never past `duration_ms` (it stops there and emits `end`). It emits `tick` with `t_ms` after every change.
4. `seek(t)` clamps to 0..`duration_ms`, emits `tick`, and does not change `playing`. Seeking backwards before a released hold makes that hold active again; seeking forwards past an unreleased hold is allowed (the visitor chose to skip) and counts it as released.
5. `release()` marks the hold at the current time as released and, when the visitor asked to play, continues. `setSpeed(x)` accepts 0.5, 1, 2 and 4 only; it emits `speed`.
6. Browser loop: when `window.requestAnimationFrame` exists and the clock is not in test mode, `play()` starts a loop that calls `step(now - last)` with the real frame delta (cap one frame at 100 ms, so a background tab does not jump). Never `setInterval`, never `setTimeout`.
7. Auto-suspend: when `document` exists, `visibilitychange` calls `suspend("hidden")` and `resume("hidden")`; an `IntersectionObserver` handed in as an option (`options.watch = element`) calls `suspend("offscreen")` and `resume("offscreen")`. Emit `pause` and `play` events for these too, with a `reason`, so the status line can say "Paused" (H-rule 7 of the motion rules).
8. With `prefers-reduced-motion: reduce` (an option `reducedMotion: true`), `play()` does nothing and `isPlaying()` stays false: the stage never autoplays; `seek` and `step` still work because Back and Next use them.
9. `destroy()` removes listeners, cancels the frame request and ignores later calls.

## Acceptance tests

* `tests/test_stage_clock.py::test_step_advances_by_dt_times_speed` for each of the four speeds.
* `::test_it_stops_at_the_end_and_emits_end_once`.
* `::test_it_stops_on_an_unreleased_hold_and_continues_after_release`.
* `::test_seeking_back_before_a_hold_makes_it_active_again` and `::test_seeking_past_a_hold_releases_it`.
* `::test_suspend_stops_the_clock_and_resume_restores_what_the_visitor_asked` two reasons at once need both resumed.
* `::test_reduced_motion_never_autoplays_but_still_steps_and_seeks`.
* `::test_unknown_speeds_are_ignored`.
* `::test_events_have_the_documented_payloads` (`tick` has `t_ms`, `hold` has the hold, `pause` after suspend has a reason).
* `::test_destroy_is_final`.
* `::test_the_module_uses_no_timer_functions` source scan: no `setTimeout`, `setInterval`.

## Run

```
pytest tests/test_stage_clock.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* A real timer anywhere breaks pause and scrub (motion rule 6). `requestAnimationFrame` is the only browser entry point and tests never call it.
* Do not let one long frame (a background tab coming back) jump the stage forward: cap the delta.
* The clock does not know about beats. Holds arrive as plain `{ at_ms, beat_id }` objects.
* Reduced motion blocks autoplay, not stepping: S70's Next button must still work.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S21.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S21`: `stage: S21 Clock: play, pause, seek, speed`. No `Co-Authored-By` line, no model name, no "generated by" line.
