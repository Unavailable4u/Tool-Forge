# S83: Mobile layout and performance pass

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 7 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S80 |
| Blocks | S84 |
| Parallel with | S81 S82 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S83.md`; do not pick one silently.

## Goal

Make the stage work on a phone and keep it cheap: a layout under 760 px that fits 320 and 360 px without sideways scrolling, a transport bar docked at the bottom of the frame, hard caps on what the panes may put in the page, and tests that bound how much work one clock tick and one boot may do.

## Files

* Create:
  * `site/src/stage/css/96-mobile.css`
  * `tests/test_stage_perf.py`
* Edit (size caps only, nothing else in these files):
  * `site/src/stage/js/40-chat.js`
  * `site/src/stage/js/41-code.js`
  * `site/src/stage/js/50-ledger.js`
  * `site/src/stage/js/51-tamper.js`
  * `site/src/stage/js/64-session.js`
* Read only:
  * `02-STYLE-AND-MOTION.md` (layout under 760 px, motion rule 7)
  * `site/src/stage/css/10-layout.css` (S22: `data-pane`, `data-tab`, the two breakpoints) and `css/70-controls.css` (S70: the phone tabs)
  * `site/src/stage/js/90-boot.js`, `20-clock.js` and the parts named above
  * `tests/stage_helpers.py` (S01: `run_stage_js` and `document.stats` with `created`, `appended`, `removed`, `attributes`, `text`)
  * `site/src/styles.css` (is the site header sticky? how tall?)

## Steps

1. `96-mobile.css`: every rule sits inside `@media (max-width: 759px)` or `@media (hover: none)`. No `url(`, tokens only (`--stg-*`), every selector starts with `#stage`, `#stg-` or `.stg-` (S00 and S22 tests). Rules that must not collide with S82's `95-a11y.css`: never lower a size it sets.
2. Scene on top and sticky: `#stg-scene` gets `position: sticky`, a block size of `42vh` followed by `42svh` (browsers without `svh` ignore the second line), and an offset below the site header if the header is sticky. The `data-tab` rules of S22 choose which panes show (`chat`, `ledger` with the pane named by `data-pane`, `notes`); finish what they leave open: pane height, gaps, the tab bar's look.
3. Transport docked at the bottom of the frame: `#stg-controls` uses `position: sticky` with `inset-block-end: 0` and padding-bottom `env(safe-area-inset-bottom)`, so it stays at the bottom of the frame while the frame is on screen. Do not use `position: fixed`: it would stay on screen over every other section.
4. No sideways page scroll at 320 and 360 px: `min-width: 0` on grid and flex children, `overflow-wrap: anywhere` for long tool names such as `sqlite_query@1.0.0`, `max-width: 100%` on the scene. The session filmstrip and the code viewer scroll sideways inside their own box (`overflow-x: auto`) and nowhere else. With `(hover: none)`: larger tick targets on the scrubber and no hover-only affordance.
5. Caps in the five JS files. Check each cap exists and fix only what is missing: ledger 60 rows (S50a; the attack act has 65 events, so its end state shows exactly 60), code 120 lines with the "Show all" button (S40b), tamper 8 blocks (S50b), session at most 12 frames (S64; the software act needs 6). Chat: the real data should give fewer than 40 entries in every act; measure it. If an act gives more, stop and report: a cap that hides messages needs a `ui` string from S12, so it is a decision for the person in charge.
6. Measure, then set the whole-frame cap. With the stand-in, mount every part present, seek each of the four acts to `duration_ms` and count the elements under the frame. The cap is the largest of the four, times 1.3, rounded up. Write the four counts, the largest and the cap in `done/S83.md`, and put the cap in the test as a named constant with a comment.
7. Tick cost. With the stand-in, put the clock in the middle of a beat, call `step(16)` ten times, and read `document.stats` before and after: the sum of `created`, `removed`, `attributes` and `text` changes per tick must be at most about 40 (the constant is `TICK_BUDGET = 40`). Record the real figure for each part in `done/S83.md`. A part over budget is not edited here (you do not own it): give it a named exception in the test with its measured value and list it for the person in charge.
8. Idle cost and boot cost. Replace `window.requestAnimationFrame` in the test script with a counter: while the clock is paused, suspended or ended, no frame is requested. Stub `fetch` to record addresses: `boot.start` fetches exactly four files (`stage.json`, `stage_script.json`, `glossary.json` and the scene), all taken from the config. Spy on `clock.create` and check it receives `watch` (so the stage pauses itself off screen).
9. Static checks over `96-mobile.css` and the built `stage.css` and `stage.js` sizes (limits of contracts section 7).

## Acceptance tests

* `tests/test_stage_perf.py::test_every_rule_in_the_mobile_file_is_inside_a_phone_or_touch_query`.
* `::test_the_mobile_file_has_no_url_only_tokens_and_selectors_inside_the_stage`.
* `::test_the_scene_is_sticky_at_42svh_with_a_vh_fallback_and_the_transport_is_docked_not_fixed`.
* `::test_long_content_scrolls_inside_its_own_box` (declarations for the filmstrip and the code viewer; the browser check is S84's).
* `::test_the_ledger_shows_at_most_60_rows_and_the_attack_act_ends_at_60`.
* `::test_the_code_viewer_shows_120_lines_then_all_on_request`.
* `::test_the_tamper_lab_has_at_most_8_blocks_and_the_session_strip_at_most_12_frames`.
* `::test_the_largest_end_state_is_under_the_frame_cap` (the cap constant and the four measured counts).
* `::test_one_tick_inside_a_beat_changes_at_most_forty_nodes_or_attributes`.
* `::test_no_frame_is_requested_while_paused_suspended_or_ended`.
* `::test_boot_fetches_exactly_four_files_and_creates_the_clock_with_watch`.

## Run

```
pytest tests/test_stage_perf.py tests/test_stage_css.py tests/test_stage_ledger.py tests/test_stage_code.py tests/test_stage_session.py tests/test_stage_tamper.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `position: fixed` on the transport would float over the rest of the page. `sticky` at the bottom of the frame is what "docked" means here.
* `100vh` on a phone is taller than what is visible (the browser bars). That is why the scene uses `svh` with `vh` as the fallback.
* Setting `overflow-x: hidden` on a parent hides a sideways overflow instead of fixing it. Fix the child that is too wide.
* The caps are a promise to the page, not a style. A cap that engages on the real data must say there is more, using a string from `ui` (S50a and S40b already do). The session and tamper caps do not engage on the real data; they only stop a runaway.
* The stand-in counts its own work, not a real browser's layout cost. These tests catch a part that rewrites everything every tick; real timing is S84's browser check and the owner's phone.
* `95-a11y.css` (S82) loads before `96-mobile.css` and runs in parallel with this patch. Do not edit it; if a rule of yours needs to override it, say so in `done/S83.md`.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] `done/S83.md` gives the four end-state element counts, the cap and how it was chosen, the measured cost of a tick per part, and any part over budget.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S83.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S83`: `stage: S83 Mobile layout and performance pass`. No `Co-Authored-By` line, no model name, no "generated by" line.
