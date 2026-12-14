# S70: Controls, timeline, act tabs, keyboard

| | |
| --- | --- |
| Track | Track C (controls) |
| Wave | 3 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S21 S23 |
| Blocks | S80 |
| Parallel with | S14 S30b S40a S50a S63 S71 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S70.md`; do not pick one silently.


## Goal

Give the visitor the controls: Play and Pause, Back and Next, a scrubber with a tick for every beat, four speeds, the four act tabs, Restart, the tab buttons that choose which pane shows, and the keyboard. The part draws no story. It reads the state and calls the clock and `ctx`, so everything it does is also done by pressing the same buttons in a test.

## Files

* Create:
  * `site/src/stage/js/70-controls.js`
  * `site/src/stage/css/70-controls.css`
  * `tests/test_stage_controls.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, pane selection, mounting)
  * `02-STYLE-AND-MOTION.md` (motion rules 1 to 7, reduced motion)
  * `site/src/stage/js/10-model.js` (S20: `stepTarget`, `beatIndexAt`, `acts`) and `site/src/stage/js/20-clock.js` (S21)
  * `site/src/stage_script.json` (S12: `ui.controls`, `ui.panes`, `ui.tabs`, `ui.reduced_hint`; use `ctx.script.ui`, never type a user-facing sentence in the code)
  * `site/src/tour.js` (how the tour guards storage, uses `aria-disabled` and ignores keys inside scrolling blocks)
  * `tests/stage_helpers.py` (S01: `run_stage_js`) and `site/src/stage_illustrative.json`

## Steps

1. Create `70-controls.js`, namespace `controls`, `mount(container, ctx)` for `stg-controls`, returning `{ render(state, prev), destroy() }`. Also export three pure helpers so tests need no DOM: `nextTarget(timeline, t_ms, decided, reduced)`, `backTarget(timeline, t_ms, reduced)` and `formatTime(ms)` (`m:ss`).
2. Build the part once, in this order, all with `createElement` and `textContent`:
   * Row 1: Back, Play (it becomes Pause), Next, Restart (real `<button type="button">` with the text of `ui.controls`); the scrubber (`<input type="range" min="0" max="duration_ms" step="1">` with `aria-label` from `ui.controls.scrubber` and `aria-valuetext` from `ui.controls.beat_of`, slots `{i}` and `{n}`); the time (`0:07 / 0:31`, its `title` is `ui.controls.stage_time`, because this is compressed stage time and not real time, H5).
   * Row 2: the speed group (`role="group"`, four buttons 0.5, 1, 2, 4 with `aria-pressed`, text from `ui.controls.speed_value`), the act tabs, the panel tabs, the phone tabs, and one line with `ui.controls.keys_hint`.
3. Beat ticks. Over the scrubber, one `<li>` per beat of `ctx.timeline.beats` inside an `<ol aria-hidden="true">`; its place is the custom property `--stg-at` (`start_ms / duration_ms`, set once with `style.setProperty`) used by CSS as `inset-inline-start: calc(var(--stg-at) * 100%)`. Operator beats get the class `stg-tick-op` (taller, a diamond made with borders) and `lifecycle` beats with phase `rejected` get `stg-tick-stop` (a short bar). The timeline holds one act, so the ticks are beats and the acts are the tabs; say so in `done/S70.md`.
4. Play. `clock.toggle()`; the button text and `aria-pressed` follow `clock.isPlaying()`. When `ctx.reducedMotion` is true the clock never plays, so set `aria-disabled="true"`, ignore the click and show `ui.reduced_hint` as visible text next to the button (R6). While `state.operator.waiting`, Play does not release the hold: it calls `ctx.showPane("operator")` so the visitor sees what is asked.
5. Back and Next. Next is `clock.seek(nextTarget(...))`: `model.stepTarget(tl, t, 1)`, except that (a) with reduced motion it seeks to the `end_ms` of the next beat so the whole beat is applied at once, and (b) it never steps over an operator wait: when the beat it lands on has `pause: "operator"` and its id is not in `ctx.decided`, it lands on that beat's hold (`timeline.holds[].at_ms`) instead. While `state.operator.waiting`, Next calls `ctx.decide(id)` with the id of `ctx.timeline.beats[state.beat_index]` and seeks nowhere: that counts as pressing Promote. Back is `backTarget`: `model.stepTarget(tl, t, -1)` (with reduced motion the `end_ms` of the previous beat, or 0). `aria-disabled` is set on Back at 0 and on Next at the end; the buttons stay focusable.
6. Scrubber. `input` events call `clock.seek(Number(value))`. On `pointerdown` call `clock.suspend("scrub")` and on `pointerup`, `change` and `blur` call `clock.resume("scrub")`, so a drag is not fought by playback. `render` sets `value` and `aria-valuetext` from `state.t_ms`, except while a drag is in progress. If S21 turns out to accept only the two reasons it names, do not edit it: report it in `done/S70.md`.
7. Speed. On mount read `toolforge-stage-speed` in `try/catch` (accept 0.5, 1, 2, 4; anything else is 1) and call `clock.setSpeed`. A press calls `clock.setSpeed(x)` and stores the value in `try/catch`. Blocked storage changes nothing but persistence.
8. Act tabs. `role="tablist"` with one `role="tab"` per `model.acts(ctx.stage)` entry (text `ui.controls.act_n`), `aria-selected` for `ctx.actId`, roving `tabindex`, Left and Right move focus between tabs, Home and End go to the first and last, Enter and Space call `ctx.setAct(id)`. `setAct` destroys this part, so set a module-level flag `refocus = actId` first and let the next `mount` focus the selected tab. The new act starts paused at 0.
9. Restart calls `ctx.restart()`; the key is R.
10. Panel tabs. Offer one tab for each pane in `ledger, blast, code, operator, tamper, session, reuse` whose container (`stg-pane-<name>`) exists, with text from `ui.panes`; a press calls `ctx.showPane(name)`; `aria-selected` follows `data-pane` of the frame (default `ledger`). While `state.operator.waiting` turns true, call `ctx.showPane("operator")` once (remember the pane that was showing and do not return to it by force). Phone tabs: three buttons `chat`, `ledger`, `notes` (text `ui.tabs`) that set `data-tab` on the frame; default `chat`; CSS in this patch shows them only under 760 px.
11. Keyboard. One `keydown` listener on the stage frame (found by walking `parentNode` from the container to the element with id `stg-frame`; if it has no `tabindex`, set `-1` so a click on the scene or the chat gives the frame focus and the keys work). Ignore the event when a modifier key is down, when `defaultPrevented`, when the target is an `input`, `textarea`, `select`, `[contenteditable]`, `[role=slider]`, `[role=tab]`, or a scrolling block (`tabindex="0"` and not a button), and for Space and Enter when the target is a button or link (the button does its own work). Keys: Space play or pause, ArrowRight Next, ArrowLeft Back, `1` to `4` the act by number, R restart. Never call `preventDefault` on a key you did not handle. Keys outside the frame are never touched.
12. Going back must make the operator wait again. After any backwards seek (Back, the scrubber, a tick), delete from `ctx.decided` the id of every hold whose `at_ms` is at or after the new time. `ctx.decided` is shared by reference, and the clock already re-arms the hold (S21). If S23 later adds its own rule, the duplicate delete is harmless.
13. `render` only changes what differs from the last call (text, `aria-pressed`, `aria-disabled`, `value`). `destroy` removes the frame listener, empties the container and ignores later calls.
14. `70-controls.css`: tokens only. Buttons at least 44 by 44 px, a visible `:focus-visible` outline, the pressed state with a heavier outline and the word, never colour alone. The ticks, the operator diamond and the stop bar are drawn with borders. No `transition` on `inset-inline-start`. Under `prefers-reduced-motion: reduce` there is no transition at all. The phone tabs are `display: none` from 760 px up.

## Acceptance tests

* `tests/test_stage_controls.py::test_the_buttons_have_names_and_play_toggles_the_clock`.
* `::test_back_and_next_follow_step_targets_and_never_step_over_an_unreleased_operator_beat` (pure helpers, all four acts of the real data when present).
* `::test_next_while_the_operator_waits_calls_decide_with_the_beat_id`.
* `::test_reduced_motion_disables_play_and_next_applies_a_whole_beat`.
* `::test_the_scrubber_seeks_follows_the_clock_and_suspends_while_dragging`.
* `::test_there_is_a_tick_for_every_beat_and_the_operator_and_rejected_ticks_are_marked`.
* `::test_speed_buttons_set_the_clock_and_use_only_the_documented_key_and_blocked_storage_is_fine`.
* `::test_act_tabs_and_number_keys_call_set_act_and_the_new_mount_takes_focus`.
* `::test_keys_work_only_inside_the_frame_and_not_in_inputs_sliders_tabs_or_scrolling_blocks`.
* `::test_going_back_before_an_operator_beat_makes_it_wait_again`.
* `::test_panel_tabs_call_show_pane_the_phone_tabs_set_data_tab_and_the_operator_pane_follows_the_wait`.
* `::test_roles_and_states_are_set` (`tablist`, `tab`, `aria-selected`, `aria-pressed`, `aria-disabled`, the slider's name and value text).
* `::test_the_module_uses_no_timers_and_sets_text_only_with_textcontent`.

## Run

```
pytest tests/test_stage_controls.py tests/test_stage_model.py tests/test_stage_clock.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* A key handler that swallows arrows breaks the tab list, the slider and every scrolling pane. List what you ignore before you write what you handle, and test each ignored target.
* `ctx.setAct` destroys this part. Anything that must survive (the focus) goes through a module-level flag read by the next `mount`; nothing else may be kept between acts.
* The operator beat is the one place where Next must not skip. If Next can reach the end of an act without the visitor ever seeing the desk, S60 teaches nothing.
* Do not read the time or set a timer here. The clock owns time; this part only calls it (motion rule 6).
* `aria-disabled` keeps a button in the tab order, like the tour does. A real `disabled` loses focus when the last beat is reached.
* The same storage key (`toolforge-stage-speed`) is read by tests as a literal; S00's static test allows only the three keys of R4.
* Keep the file near 350 lines. If the panel and phone tabs do not fit, stop and propose a split (S70b) in `done/S70.md`; do not push half of it.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S70.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S70`: `stage: S70 Controls, timeline, act tabs, keyboard`. No `Co-Authored-By` line, no model name, no "generated by" line.
