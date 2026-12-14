# S61b: Blast Radius dimension cards

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 5 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S61a S13 |
| Blocks | S80 |
| Parallel with | S62 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S61b.md`; do not pick one silently.

## Goal

Add the five dimension cards to the Blast Radius: network, secrets, files, compute and persistence, each with a count that counts up and a plain verdict. Anything the recording did not measure is drawn hatched and says "not measured". The cards read the act's `blast` list from the data.

## Files

* Create:
  * none
* Edit:
  * `site/src/stage/js/61-blast.js` (the cards half; S61a made the file)
  * `site/src/stage/css/61-blast.css`
  * `tests/test_stage_blast.py` (card tests)
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage_script.json` (S12: the texts and `ui` strings; use `ctx.script`, never type a user-facing sentence in the code)
  * `01-CONTRACTS.md` section 2 (Blast: every field and where it comes from)
  * `scripts/stage_blast.py` (S13: how the numbers are made)

## Steps

1. Read `ctx.stage.blast[actId]` (a **list**, correction 8). Show one tab or row per entry (the attack act has two: `expense_totals_quiet@0.1.0` and `csv_totals@1.0.0`). The entry whose tool is `state.blast.current` is shown live; entries in `state.blast.reached` are shown final; later entries are shown dimmed with `not measured yet`.
2. Five cards: **Network**: `no_route` reads "no route (the sandbox had no network)", and `attempts` null reads "attempts: not measured"; a run entry with `attempts` 0 reads "0 attempts seen". **Secrets**: `decoys_planted` (or "not measured"), `seeded_batches`, `decoys_touched`, status words `observed` or `none observed`. **Files** and **Compute**: hatched, "not measured" (until S15). **Persistence**: `sandboxes_created` and `sandboxes_destroyed` and the plain line "equal numbers: nothing was left running" only when they are equal.
3. Counts count up while the tool is `current`: the value shown is the model-driven number (`state.room.reads_shown` for decoys touched, a linear count from 0 to the final value over the beat for the others) and the final value once the tool is in `reached`. Under reduced motion show the final value at once.
4. Verdict line per entry: `caught` ("caught: 3 decoy reads" with a cross glyph), `clean` ("clean in this run" with a tick and the sentence "this is evidence, not proof" from `ctx.script.ui.evidence_not_proof`), `not_measured`.
5. Hatched "not measured" uses the hatch of `is-skipped`; the words are always present (R7). Never show `0` where the data says `null`.
6. Add the cards' css to `61-blast.css`.

## Acceptance tests

* `tests/test_stage_blast.py::test_one_row_per_entry_of_the_act_list` (two in the attack act, one in the others).
* `::test_the_attack_act_shows_caught_for_the_quiet_tool_with_three_touches_and_clean_for_csv_totals`.
* `::test_null_attempts_read_not_measured_not_zero`.
* `::test_files_and_compute_are_hatched_and_say_not_measured`.
* `::test_persistence_shows_equal_counts_and_the_nothing_left_running_line_only_when_equal`.
* `::test_counts_count_up_with_the_state_and_end_at_the_final_value`.
* `::test_the_clean_verdict_carries_the_evidence_not_proof_sentence` (H6).
* `::test_the_reuse_entry_is_built_from_the_run_and_says_so`.

## Run

```
pytest tests/test_stage_blast.py tests/test_stage_blast_data.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `blast` is a list per act, not an object (correction 8). Code that reads `blast[act].network` will fail on the real data.
* Never write `safe`, `secure` or `proven`. `clean` means none observed in this run (H6).
* A G6 entry has `network.attempts: null` (a G6 event does not count attempts). It is not zero (correction 7).
* Keep the file's two halves independent so a failure in the cards does not stop the picture.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S61b.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S61b`: `stage: S61b Blast Radius dimension cards`. No `Co-Authored-By` line, no model name, no "generated by" line.
