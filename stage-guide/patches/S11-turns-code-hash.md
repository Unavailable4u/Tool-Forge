# S11: Scripted turns, code excerpts, hash check

| | |
| --- | --- |
| Track | Track D (data) |
| Wave | 2 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S10 |
| Blocks | S14 |
| Parallel with | S13 S23 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S11.md`; do not pick one silently.

## Goal

Add the words and the proof to the data: the task prompt, the agent's scripted replies, each call (with its arguments shown only when they match the recorded hash), the shelf result, the verdict and the code of every submitted tool. Aligns the authored transcripts with the recording and fails loudly when they do not fit.

## Files

* Create:
  * `tests/test_stage_transcripts.py`
* Edit:
  * `scripts/stage_transcripts.py` (replace the S10 stub; keep the function name `add_turns`)
* Read only:
  * `01-CONTRACTS.md` section 2 (Code, call and turn beats) and section 11 (Calls and turns)
  * `demo/transcripts/*.json` (four files; `turns[].say`, `turns[].reply.action`, `.tool`, `.arguments`)
  * `demo/recordings/main/transcript.json` (`acts[].calls[]`: `step`, `tool`, `ok`, `duration_ms`, `argument_chars`, `result_chars`, `arguments_sha256`)
  * `bench/agent.py` `Agent._call` (how the hash is made)
  * `demo/acts.py` (around line 80: how an act's task is found, `demo_tasks.TASK` or `bench_tasks.get(id)`), `demo/tasks.py`, `bench/tasks/__init__.py` (`get`, `prompt_for`)
  * `src/toolforge/verify/secretscan.py` (`scan(text, file) -> list[Finding]`)

## Steps

1. Read `Agent._call`: the stored hash is `sha256(json.dumps(arguments, ensure_ascii=False, sort_keys=True))`; the recording keeps its first 12 hex characters and `argument_chars` is the length of that string. Write `authored_digest(arguments) -> (hex12, chars)`.
2. Per act, take the transcript turns whose `reply.action` is `call` and align them with the recording's `calls` by order and tool name. A different count or a tool name mismatch raises an error that names the act and the position (never guess).
3. Cut the act's beats into call segments with a cursor, in call order: a `forge_submit` ends at its `verified` or `rejected` lifecycle beat (the `promoted` operator beat follows the result and is not part of the call); a `forge_run` ends at its run beat, or at the next `session.step` beat when it is a session step; a `forge_session_rewind` ends at the `rewound` beat; a `forge_session_close` ends at the `closed` beat; `forge_find` has no events.
4. For each call insert, in order: a `say` beat (the turn's `say`, at most 240 characters), a `call` beat (tool, `ok`, real `duration_ms`, `verified`, and `preview` only when verified: `forge_find` the query, `forge_run` the JSON of the arguments at most 300 characters, never for `forge_submit`), the call's event beats (already built by S10), and a `result` beat. `verified` is true only when the digest and the character count both match.
5. Four calls cannot verify, all in the software act: both session `forge_run` calls, `forge_session_rewind` and `forge_session_close` (the script holds `$session_id`, the recording hashed the real id). For these set `verified: false`, no preview, reason `session`. Any other mismatch raises an error (correction 9).
6. Insert a `task` beat at the start of each act (the prompt the agent was given: read `task: {id, seed, sibling}` from the act's transcript file, find the task as `demo/acts.py` does, call its `generate(seed, sibling)` and `bench.tasks.prompt_for(instance)`; at most 400 characters, cut at a word boundary with `...` if longer). Do these imports inside the function, with the repository root on `sys.path`, so the module still imports without them, a `shelf` beat after the `forge_find` result (`found` exactly when the act has no `forge.submitted` event and `sibling` is true in the transcript's `task` and in `transcript.json`; so only the reuse act), and a `verdict` beat at the end (`accepted` or `rejected`, from the act's `checker` field in `transcript.json`; all four acts say `accepted`).
7. Build `code` for every `forge_submit`, keyed `name@version` from the manifest (five keys: `sqlite_query@1.0.0`, `expense_totals@0.1.0`, `expense_totals_quiet@0.1.0`, `csv_totals@1.0.0`, `blackjack_session@1.0.0`). The entry file is `manifest.entrypoint` (`tool.py:run`, so `tool.py`), at most 6000 characters, plus a manifest summary (name, version, kind, entrypoint, permissions: network, secrets, inputs, browser). Scan the text with `secretscan.scan`; if there is any finding, or a web address, or `{{`, set `text` to null and `withheld` to a short reason (correction 17).
8. Fill the act `result` object from `transcript.json` `acts[]` (`answered`, `checker`, `steps`, `requests`, `wall_ms`, `tokens_estimated`, `sibling`) and `task.prompt` from the same prompt as the `task` beat, without inventing figures. `tokens_estimated` stays an estimate and keeps that name (the recording's `tokens_measured` is null).
9. Write the tests. Keep the function pure (data in, beats out) so S14 can call it with fixtures.

## Acceptance tests

* `tests/test_stage_transcripts.py::test_every_call_is_aligned_with_its_turn` 17 calls over 4 acts (3, 2, 5, 7).
* `::test_thirteen_calls_verify_and_four_session_calls_do_not` the four are in the software act with reason `session` and no preview.
* `::test_any_other_mismatch_fails_loudly` change one forge argument in a copy and expect an error.
* `::test_a_count_or_tool_mismatch_fails_loudly`.
* `::test_submit_has_no_preview_and_run_preview_is_at_most_300_chars`.
* `::test_the_shelf_is_found_only_for_reuse`.
* `::test_code_exists_for_all_five_submits` the five keys above; each text at most 6000 characters and not null.
* `::test_the_code_has_no_secret_shape_no_address_and_no_double_braces`.
* `::test_a_secret_shaped_file_is_withheld` a fixture with a fake key shape is replaced by `text: null` and a reason.
* `::test_say_is_at_most_240_characters` and `::test_the_output_still_validates_and_covers_every_event_once`.

## Run

```
python scripts/build_stage_data.py --out /tmp/stage.json
pytest tests/test_stage_transcripts.py tests/test_stage_data.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* Do not expect all 17 hashes to match. Four cannot (correction 9). A test that demands 17 will fail and tempt someone to loosen the check; keep exactly 13 and 4.
* `forge_submit` gets code in every act that has one, software included (correction 17). The old note said only forge and attack.
* The promoted operator beat belongs after the submit's result, not inside the submit segment (correction 11).
* Never print or store the matched secret text. `secretscan.scan` returns only where it was found; keep it that way.
* Code is text only. The viewer (S40b) will set it with `textContent`; you must not add markup or highlighting spans to the data.
* Keep your changes inside `scripts/stage_transcripts.py`. If `build_stage_data.py` must change, write a BLOCKED report for S10's owner.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S11.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S11`: `stage: S11 Scripted turns, code excerpts, hash check`. No `Co-Authored-By` line, no model name, no "generated by" line.
