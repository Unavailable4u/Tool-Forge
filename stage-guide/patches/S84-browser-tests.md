# S84: Browser tests (Playwright)

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 8 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S81 S82 S83 |
| Blocks | S85 |
| Parallel with | none |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S84.md`; do not pick one silently.

## Goal

Test the stage in a real browser, the way a visitor meets it: nothing is requested but our own files, nothing breaks the page's Content-Security-Policy, playback stops where a person must decide, every gate shows its state in words, the attack act's burst is visible, reduced motion and the keyboard behave, phones do not scroll sideways, and every failure ends in the written tour.

## Files

* Create:
  * `tests/browser/test_stage_browser.py`
* Edit:
  * none
* Read only:
  * `tests/browser/test_tour_browser.py` (`_Quiet`, the module `base_url` and `browser` fixtures, the `open_tour` factory)
  * `tests/conftest.py` and `pyproject.toml` (the `browser` marker)
  * `site/data/stage.json`, `site/src/stage_script.json`, the stage JS and the built page (ids, classes, texts)
  * `src/toolforge/showcase/app.py` (where the page's Content-Security-Policy is defined, if the tour's test does not already apply it)

## Steps

1. Start the file with `pytest.importorskip("playwright.sync_api")` and `pytestmark = pytest.mark.browser`. There is no `tests/browser/conftest.py`, so copy the fixtures you need from `test_tour_browser.py` (do not import one test module from another): `_Quiet`, a module-scoped `base_url` (`build_dist` into a temp folder, served by `http.server`) and `browser` (sync Playwright, chromium). Write an `open_stage` factory like `open_tour`: viewport, `reduced_motion`, `color_scheme`, `page.clock.install()` before `goto`, collecting `page.problems` (console errors and `pageerror`), `page.requests` and `securitypolicyviolation` events (an `add_init_script` listener that pushes to `window.__csp`), then scroll `#stage` into view and wait until `#stg-frame` is no longer hidden.
2. Make the CSP check real before relying on it. Find out whether the policy reaches the page under `http.server` (a `<meta>` tag in the built page, or a header only the showcase server sends). If only the server sends it, give the test's handler the same header by reading the policy from the code that defines it, not by retyping it. Then add `test_the_csp_check_is_not_vacuous`: inject an inline script from `page.evaluate` and assert that a violation is recorded. A security test that cannot fail proves nothing.
3. Drive time with `page.clock.run_for(ms)`, not with sleeps. To find a moment (the end of a beat), compute it in the test from `data/stage.json` with the contract's time map (section 5: `start_ms` of a beat is the sum of `show_ms + gap_ms` before it) and set the scrubber with `fill()`; this also cross-checks the model.
4. Scenarios, one test each (they may share one page where they do not disturb each other):
   * Load: only requests to our own origin, only the files of contracts R3, no cookie (`context.cookies()` is empty), no console error, no `securitypolicyviolation`.
   * Honesty text: `#stg-label` equals `ui.replay_label`, `#stg-badge` equals the `badge` of `stage.json`, `#stg-status` says Paused before Play. The first chat bubble of an agent carries the label `ui.scripted_label`.
   * Operator moment (forge act): Play, run the clock, playback stops at the wait and the status says so; the Promote button has focus; pressing Promote continues; in a second run Next while it waits does the same; at the end the status says Ended.
   * Gates: seek to the end of the forge act with the scrubber (`End` key); G1 to G4, G6 and G7 show a state word, G5 has `is-skipped`, the word "skipped" and its reason `ui.skipped_reason_G5`.
   * Attack act burst: open act 3, seek to the end of the second G6 beat; three decoys have `is-alarm`, the ledger has three rows with the words "decoy read", the Blast Radius shows three decoys touched and the dimensions the recording lacks as "not measured".
   * Reduced motion (`reduced_motion="reduce"`): Play is `aria-disabled` and its click does nothing, `document.getAnimations()` is empty, Next applies a whole beat (the next chat entry is complete at once).
   * Keys: Space plays and pauses, the arrows step, `1` to `4` switch acts, `R` restarts, all only while focus is inside the frame; typing in the tamper lab's input does none of that.
   * Tamper lab: open the tamper pane, edit a block, the block and every later one become broken (class and word), Reset restores them, and the note says the chain is built in the browser (H7).
   * Speed: press 2x, reload, 2x is still pressed; with storage made to throw by an init script the stage still loads and starts at 1x.
   * Widths 320, 360, 390, 768, 1100 and 1280: `document.documentElement.scrollWidth` is not larger than `clientWidth`, the filmstrip and the code viewer may scroll inside their own box only, the phone tabs are visible below 760 px and hidden at 768.
   * Off screen: press Play, scroll the stage out of view, run the clock, the stage time does not advance and the status says Paused; scroll back and it moves on.
   * Failure: with `page.route` abort `data/stage.json`, then serve `{` (corrupt), then serve valid JSON of the wrong shape: each time `#stg-fallback` is visible with a link to `#tour` and the frame stays hidden.
   * Themes: `color_scheme="light"` and `"dark"` each load without a console error and with the frame visible.
   * No observer: delete `IntersectionObserver` in an init script; the stage does not load by itself (no request for `stage/stage.js`) and loads after `#stg-start` is pressed.
5. Keep it fast and quiet. Reuse one browser, one page per scenario, no fixed sleeps, and a timeout on every wait.
6. If a scenario fails, decide whether the stage or the test is wrong. Do not edit a stage file (you do not own them): write the failure in `done/S84.md` with the scenario, what you saw and the owner patch (S20 to S83), and mark that test `xfail(strict=True)` with the reason, so the suite shows it and cannot forget it.

## Acceptance tests

The scenarios above are the tests; name them `test_<scenario>` with the words of the list (for example `test_play_stops_at_the_operator_wait_and_promote_continues`, `test_the_attack_act_shows_three_decoy_reads`). In addition:

* `::test_the_csp_check_is_not_vacuous`.
* `::test_every_failure_mode_ends_in_the_written_tour`.
* The file skips cleanly when Playwright or chromium is missing, and `pytest` without `-m browser` does not run it.

## Run

```
pip install playwright && playwright install chromium
pytest -m browser tests/browser/test_stage_browser.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `page.clock.install()` must run before `goto`. After it, time stands still until `run_for` or `fast_forward`; Playwright's own waits keep working because they do not use the page clock.
* The stage starts when it nears the viewport. A test that never scrolls to it waits forever. `open_stage` scrolls.
* A plain `http.server` may send no Content-Security-Policy header, so a "no violations" assertion passes by doing nothing. Step 2 exists for that.
* Reading `stage.json` for expected numbers is fine, but never copy a number out of the data into the test as a literal: derive it (the decoy count from the G6 beat's `decoy_reads`).
* Do not make the tests depend on the machine's speed or on animation frames being exact. Seek, then assert state.
* `fill()` on a range input sets the value and fires the events; keyboard presses on the slider need the slider to have focus first.
* The attack act's ledger has 65 events and the pane shows 60 (S50a, S83); assert the decoy rows at the G6 moment, not at the end of the act.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `done/S84.md` lists every scenario that failed, what was seen, which patch owns the fault, and the `xfail(strict=True)` that marks it. A browser test that cannot fail (the CSP canary) is proved to fail.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S84.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S84`: `stage: S84 Browser tests (Playwright)`. No `Co-Authored-By` line, no model name, no "generated by" line.
