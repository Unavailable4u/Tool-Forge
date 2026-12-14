# S10: Data builder core: events to beats and time map

| | |
| --- | --- |
| Track | Track D (data) |
| Wave | 1 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S01 |
| Blocks | S11 S13 |
| Parallel with | S12 S20 S21 S22 S30a |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S10.md`; do not pick one silently.

## Goal

Turn the recording's 150 events into beats: the builder's core. It keeps every event that has a label, groups them into gate, run, lifecycle, operator, session and sandbox beats, folds sandbox and canary events into rooms, and writes a deterministic time map. It also creates the two stub modules that S11 and S13 will fill, so the three patches never edit one file.

## Files

* Create:
  * `scripts/build_stage_data.py` (standard library plus `jsonschema`)
  * `scripts/stage_transcripts.py` (stub: `add_turns(acts, events, recording_dir, transcripts_dir) -> None`, does nothing yet)
  * `scripts/stage_blast.py` (stub: `blast_for(acts, events) -> dict`, returns `{}`)
  * `tests/test_stage_data.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 2, 5 and 11 (the rules you implement)
  * `scripts/build_tour_data.py` (`LABELS`, `FACTS`, `METRICS`, `PERMISSIONS`, `CHOICES`; import them with `importlib`, never edit that file)
  * `demo/recording.py` (`FACTS`, `METRICS`; the recording's event keys are `act`, `facts`, `ledger`, `t`, `tool`, `type`)
  * `demo/recordings/main/events.json` (150 events, key `events`) and `recording.json`
  * `site/stage.schema.json` and `tests/stage_helpers.py` (S01)

## Steps

1. Load the tour builder with `importlib` the way `scripts/build_site.py` does (`_tour_builder`). Make `STAGE_LABELS = {**LABELS, ...}` with templates for `sandbox.created`, `sandbox.audit`, `sandbox.destroyed`, `forge.session.opened`, `.step`, `.rewound`, `.closed` and the beats' own labels; fixed text with `{tool}`, `{gate}`, `{step}` slots only (correction 3: the tour's `LABELS` has none of these, which is 60 of 150 events).
2. Make `STAGE_FACTS = {**FACTS, "step": "int", "from_step": "int", "to_step": "int", "steps": "int", "state_bytes": "int", "snapshot_bytes": "int"}` and `STAGE_METRICS = {**METRICS, "egress": ...}` where `egress` passes only the exact string `not applicable (no network)`. Anything else is dropped and counted.
3. Read events, give each its global index `i` (0 to 149) and an act-relative `t_ms` (`round((t - first t of the act) * 1000)`). Keep an event only if it has a label and passes the allowlists; count dropped ones per reason and print the counts on stderr. Hostile text (a `label` or a fact that is not in the allowlists) is dropped, never repaired.
4. Cut each act into beats with the rules of contracts section 11. A gate beat spans `gate.started` to `passed`, `failed` or `skipped`. A run beat spans `call.started` to its `call.finished`, matched **last in, first out** (the software act nests its calls). A call box that contains `session.opened` is the session's: its leading events become a `sandbox` beat `created`, its trailing events a `sandbox` beat `destroyed`; the inner box (events 138 to 143) folds into the `session.rewound` beat (138 to 144). `submitted`, `verifying`, `verified`, `rejected` are `lifecycle` beats, `promoted` is an `operator` beat with `pause: "operator"`, `session.opened|step|closed` are `session` beats.
5. Fold the `sandbox.*` and `canary.*` events inside a gate or run beat into its `room` (`opened`, `decoys_seeded`, `audited`, `destroyed`, `decoy_reads` = number of `canary.read`). `forge.verified` becomes `verified_basic` when its `to` fact says so.
6. Fill each beat: `id` (`<act>-<n>`), `kind`, `events` (global indices), `at_ms`, `real_ms`, `show_ms = clamp(round(120 * sqrt(real_ms)), 450, 3600)` (a beat with no real duration gets `show_ms` 900), `gap_ms = 250`, `label`, `narration` (key from the closed list: gate beats use `gate.<G>.<passed|failed|skipped>`, run beats `run.ok|failed`, and so on), `facts` and the kind's own fields (section 2). Parts per kind come from the table in section 3.
7. Import `stage_transcripts.add_turns` and `stage_blast.blast_for` and call them after the beats exist (stubs do nothing). Assemble `{ schema: 1, source, acts, code: {}, blast }`. Sort keys, `ensure_ascii=True`, newline at the end, so two runs give the same bytes.
8. CLI: `python scripts/build_stage_data.py [recording_dir] [--out PATH] [--illustrative]`. Default recording dir `demo/recordings/main`, default out `site/data/stage.json`. `--illustrative` copies `site/src/stage_illustrative.json` instead (S14 wires the fallback). An explicit directory that does not exist is an error with exit code 1.
9. Validate the result against `site/stage.schema.json` with `jsonschema` before writing, and fail loudly on any beat that no event reaches or two beats share an event.

## Acceptance tests

* `tests/test_stage_data.py::test_the_output_validates_against_the_schema`.
* `::test_the_output_is_deterministic` two runs give identical bytes.
* `::test_every_event_belongs_to_exactly_one_beat` over the 150 events.
* `::test_event_index_ranges_per_act` forge 0 to 31, reuse 32 to 37, attack 38 to 102, software 103 to 149.
* `::test_beat_counts_from_events` forge 11 (6 gates), reuse 1, attack 24 (13 gates, 2 rejected), software 18 (6 gates, 3 session steps, 1 rewound).
* `::test_sandbox_created_per_act_and_tool` forge `sqlite_query` 4; reuse 1; attack `expense_totals_quiet` 3 and `csv_totals` 4; software 6.
* `::test_the_attack_act` 3 submits, 2 rejected, three decoy reads inside one G6 beat, the first reject at G1.
* `::test_the_software_act_nests_calls_correctly` the session `created` and `destroyed` sandbox beats exist, the rewound beat holds events 138 to 144.
* `::test_hostile_text_is_dropped` a label with markup and a fact with an unknown key are dropped and counted; nothing hostile reaches the output.
* `::test_beats_are_ordered_and_timed` `at_ms` never decreases; `show_ms` is within 450 and 3600.
* `::test_forge_submit_text_is_capped` (after S11, a skipped-until-then test is fine) and `::test_a_missing_directory_is_an_error`.

## Run

```
python scripts/build_stage_data.py --out /tmp/stage.json
pytest tests/test_stage_data.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* Pair call events last in, first out. First-with-first gives wrong spans in the software act (box 132..148 holds box 138..143).
* A box that sees `session.opened` is the session's, not a run. If you emit a run beat for it, the software act has 17 beats, not 18.
* The tour builder's `FACTS` lacks six keys and its `METRICS` lacks `egress`; if you import and use them unchanged, G6 and session beats lose their figures (corrections 3 and 7).
* Do not copy any free text from the recording. Labels come from the templates.
* Create the two stubs with the exact function names above, so S11 and S13 replace the bodies and nothing else (correction 12).
* Standard library plus `jsonschema` in the core. `scripts/build_stage_data.py` must run without Docker or network. Only S11's function imports repository code (`bench`, `demo`), and only inside the function.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S10.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S10`: `stage: S10 Data builder core: events to beats and time map`. No `Co-Authored-By` line, no model name, no "generated by" line.
