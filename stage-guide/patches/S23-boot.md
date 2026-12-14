# S23: Boot: mount, lazy load, fallback

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 2 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S20 S21 S22 |
| Blocks | S30b S40a S50a S63 S70 S71 S60 S64 S92 |
| Parallel with | S11 S13 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S23.md`; do not pick one silently.

## Goal

Write the boot: the one place that reads the data attributes, fetches the data, builds the timeline and the shared context, mounts every part that exists, wires the clock to the drawing, and falls back to the written tour if anything fails.

## Files

* Create:
  * `site/src/stage/js/90-boot.js`
  * `tests/test_stage_boot.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `01-CONTRACTS.md` section 6 (the page, start-up, H9)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/tour.js` (how it reads `data-` attributes, fails to the written list and guards storage)

## Steps

1. Create `90-boot.js`, namespace `boot`, API `start(root)` (called by the loader) and `build(config, data)` (the testable part). `start` reads `data-stage`, `data-script`, `data-scene`, `data-glossary` from `root` into a **config object**; every `fetch` takes its address from that object, never from a literal (S00's static test). The same object becomes `ctx.config` (`{ stage, script, scene, glossary }`), which is how `30-scene.js` gets the scene address.
2. Fetch `stage.json`, `stage_script.json` and `glossary.json` (relative addresses, `credentials: "omit"`, no `cache` tricks). Check the minimum shape: `schema === 1`, `acts` is a non-empty array, every act has `id` and `beats` that is an array; the script has `keys` and `ui`; otherwise go to the fallback.
3. Choose the first act (or the one named in `location.hash` as `#stage-N`; ignore anything else). Build `timeline = model.build(stage, actId)`, the clock with `clock.create({ duration_ms, holds, speed, reducedMotion, watch: root })`, and the context of 4b. `mode` comes from `toolforge-tour-mode` in storage inside `try/catch` (default `simple`); a blocked storage must not break anything.
4. Mount in the order of the table in 4b: for each row, if `ns[module]` and its container exist, call `module.mount(container, ctx)` and keep the handle. Scene first, so that `ctx.sceneSvg` is set before `packets` and `attack` mount (`scene.mount` returns when the SVG is in; await it).
5. Wire the clock: on `tick`, compute `state = model.stateAt(timeline, t, [...ctx.decided])` and call `render(state, prev)` of every part, each in its own `try/catch` (a failing part is logged to nothing and disabled; the others continue). Also render once on mount and after `seek`.
6. Implement the `ctx` functions of 4b: `setMode` (store the key in try/catch, re-render), `setAct` (destroy all parts, clear `decided`, rebuild timeline, clock and context, mount again), `restart` (seek 0, clear `decided`), `decide` (add to `decided`, `clock.release()`, re-render), `speak(text)` (set the text of `#stg-live`), `showPane(name)` (for `ledger`, `blast`, `code`, `operator`, `tamper`, `session`, `reuse` set `data-pane` on `#stg-frame` and re-render; any other name is ignored), and `showCode(tool)` (set `ctx.codeTool` to the key and call `showPane("code")`; `ctx.codeTool` is null until then and is cleared by `setAct` and `restart`).
7. Status line `#stg-status`: Playing, Paused (with the reason when suspended), Waiting for the operator, Ended. Label `#stg-label` gets the H4 text from the script's `ui.replay_label`. All with `textContent`. When the first render has succeeded, remove `hidden` from `#stg-frame` and hide `#stg-start` (the shell ships the frame hidden, so a visitor never sees an empty frame).
8. Failure (H9): any fetch or shape failure, a missing container the page needs (`stg-frame`), or a thrown error in `build`, shows `#stg-fallback` with `ui.fallback` (or a built-in sentence if the script did not load), hides the frame and links to `#tour`; never leaves a half-built stage.
9. Export `window.ToolForgeStage.boot = { start, build }`; the loader calls `start` once.

## Acceptance tests

* `tests/test_stage_boot.py::test_boot_mounts_every_part_whose_container_and_module_exist` with stub parts and the DOM stand-in.
* `::test_a_missing_container_or_module_is_skipped_not_an_error`.
* `::test_a_part_that_throws_in_render_is_disabled_and_the_rest_keep_rendering`.
* `::test_bad_data_shows_the_fallback` (missing `acts`, wrong `schema`, empty beats, missing script).
* `::test_a_failed_fetch_shows_the_fallback`.
* `::test_set_act_destroys_and_remounts_all_parts_with_a_new_context`.
* `::test_decide_releases_the_hold_and_rerenders`.
* `::test_show_pane_sets_data_pane_for_known_names_only_and_show_code_sets_the_tool`.
* `::test_the_frame_is_unhidden_only_after_the_first_successful_render`.
* `::test_blocked_storage_does_not_break_boot` (a storage stand-in that throws).
* `::test_every_fetch_address_comes_from_the_config_object` source scan: `fetch(` is followed by an identifier or a member expression.
* `::test_text_is_only_set_with_textcontent` scan for `innerHTML` and friends (also covered by S00).

## Run

```
pytest tests/test_stage_boot.py tests/test_stage_static.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `fetch(` is allowed only here and in `30-scene.js`, with the address held in a variable (S00's test).
* Never trust the data's shape beyond what you checked. Every string goes to the page through `textContent` in the parts.
* A hash in the address must not be able to inject anything: accept only `#stage-1` to `#stage-4`.
* `localStorage` can throw. Read and write it only inside `try/catch` and use the in-memory value when it fails.
* A part that is missing (not yet merged) must never stop boot. Patches are merged in waves, and this file has to work with half the parts absent.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S23.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S23`: `stage: S23 Boot: mount, lazy load, fallback`. No `Co-Authored-By` line, no model name, no "generated by" line.
