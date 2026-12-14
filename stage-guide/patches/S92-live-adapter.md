# S92: Optional: front-end live adapter

| | |
| --- | --- |
| Track | Optional track L (live mode) |
| Wave | 9 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S23 S90 |
| Blocks | S95 |
| Parallel with | S91 |
| Required | no, optional |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S92.md`; do not pick one silently.

> **Start only when the owner has written the decision in `LEDGER.md` and has approved, in the Decisions log, the contract and test changes listed in step 1.** No code for this exists yet: there is no `80-live.js`. The wire format is fixed in `docs/LIVE_MODE.md` (S90), which is why this patch can run beside S91.

## Goal

Add the browser side of live mode: an adapter that starts a live run, reads its stream and hands the finished act to the existing replay machinery, so the model, the clock and every part stay unchanged. If anything goes wrong the visitor gets the replay.

## Files

* Create:
  * `site/src/stage/js/80-live.js`
  * `tests/test_stage_live.py`
* Edit:
  * none, unless the owner's approval in step 1 names them
* Read only:
  * `docs/LIVE_MODE.md` (wire format, fallback, the changes list)
  * `01-CONTRACTS.md` sections 4b and 6 (context, mounting, start-up, data attributes) and R3
  * `site/src/stage/js/90-boot.js`, `10-model.js`, `20-clock.js`, `70-controls.js`
  * `tests/test_stage_static.py`, `tests/test_site_offline.py`, `src/toolforge/showcase/app.py` (where the page CSP header is set)

## Steps

1. Check the approval first. Live mode needs changes in files this patch does not own. The Decisions log must name each one, or you write `BLOCKED` in `done/S92.md` and stop. Expect these to be on the list (find the real lines before you write them):
   * contracts R3 and sections 3, 4b (a mounting row), 6 (a `data-live` attribute) and `docs/STAGE_CONTRACT.md`;
   * the shell `partials/stage.html` (S80's file: a button and the attribute) and `90-boot.js` (S23's file: starting the adapter);
   * `tests/test_stage_static.py::test_fetch_is_only_in_boot_and_scene` and `::test_banned_strings_are_absent_from_stage_js` (the stream needs `fetch(` or `EventSource`, which S00's tests ban);
   * `tests/test_site_offline.py` (no address except the repository's: use a relative path to stay inside it);
   * the page CSP, if the runner is on another origin (a same-origin path behind a proxy needs no `connect-src` change, because `default-src 'self'` covers it; grep for `Content-Security-Policy` in `src/` and `tests/` to find every place that states the policy).
2. Design to the smallest change. The adapter does not stream beats into a running clock (`20-clock.js` takes its `duration_ms` once and S21's file is not yours). It collects the stream until `done`, builds an act object in the shape of `stage.json`, and passes it to boot as a one-act stage (through `boot.build(config, data)` if that accepts a stage object; check, and if it does not, write what is needed in `done/S92.md` instead of editing boot), then the visitor watches it with the same controls. While it waits, it shows the real elapsed time in words (a status line the shell already has) and a Cancel button. If the owner wants beats to appear during the run, that needs a way to extend the clock: write the proposal in `done/S92.md`; do not edit S21's file.
3. Write `80-live.js` (namespace `live`) like every stage module: an IIFE, `textContent` only, no `innerHTML`, no timers (use the clock or the stream's own events), the address taken from a variable that comes from the page's `data-live` attribute, never a literal. Validate every message against the closed shapes of the wire format before use; an unknown field or a string outside its vocabulary ends the run with a failure, not a guess.
4. Labels. While live, the H4 label says so (a recorded replay is not live and a live run is not a recording): the strings come from `ctx.script.ui`; if S12 has none, list the keys you need in `done/S92.md` for the person in charge; do not edit `stage_script.json`.
5. Failure paths, all ending in the replay with a plain sentence: disabled (kill switch), busy, no answer, a stream cut, a malformed message, a run that ends in `failed`, and the visitor pressing Cancel. The replay never stops being available (H9).
6. Test against a fake stream: a recorded list of messages in the wire format, fed through a stand-in `fetch`, in the Node runner. No network, no runner needed.

## Acceptance tests

* `tests/test_stage_live.py::test_a_valid_stream_becomes_an_act_that_model_build_accepts`.
* `::test_a_message_outside_the_closed_vocabulary_fails_the_run`.
* `::test_every_failure_path_ends_in_the_replay_with_a_sentence`.
* `::test_cancel_stops_reading_and_returns_to_the_replay`.
* `::test_the_address_comes_from_the_page_attribute_and_the_source_has_no_literal_address`.
* `::test_text_from_the_stream_is_text_only`.
* The tests the owner approved changing, each changed in the smallest way and listed in `done/S92.md` with the reason.

## Run

```
pytest tests/test_stage_live.py tests/test_stage_static.py tests/test_stage_boot.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* This patch breaks the project's strongest site rule (the page makes no request but to its own files) on purpose, and only with the owner's written approval. Without it, stop.
* GitHub Pages is static. The live button must appear only in a build that has a runner behind it; the default build must be unchanged.
* A live act shown through the replay machinery is still a real run. Do not label it "recorded", and do not label a recording "live".
* The scripted agent is not a language model, live or not (A7, H8).
* Do not store anything about the visitor, and do not add a storage key (R4).

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] `done/S92.md` lists every contract line and test that was changed, each with the owner's approval; the default build is unchanged.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S92.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S92`: `stage: S92 Optional: front-end live adapter`. No `Co-Authored-By` line, no model name, no "generated by" line.
