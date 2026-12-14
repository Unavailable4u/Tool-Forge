# S13: Blast Radius model from events

| | |
| --- | --- |
| Track | Track D (data) |
| Wave | 2 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S10 |
| Blocks | S14 S61b |
| Parallel with | S11 S23 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S13.md`; do not pick one silently.

## Goal

Build the Blast Radius model from the recording: for each tool that reached gate G6 (or, for the reuse act, from the run), a list entry that says what the sandbox reached on the network, which decoy secrets it touched, what it left behind, and a plain verdict. Nothing is estimated; what was not measured says so.

## Files

* Create:
  * `tests/test_stage_blast_data.py`
* Edit:
  * `scripts/stage_blast.py` (replace the S10 stub; keep the function name `blast_for`)
* Read only:
  * `01-CONTRACTS.md` section 2 (Blast) and section 11
  * `demo/recordings/main/events.json` (G6 events at indices 18 to 23, 61 to 69, 89 to 94, 124 to 129; `canary.read` at 64 to 66)
  * `src/toolforge/dashboard/static/viz.js` `blastModel` (the dashboard's version of the same idea; read it, do not import it)
  * `scripts/stage_transcripts.py` and `scripts/build_stage_data.py` (the shapes of acts and events you receive)

## Steps

1. `blast_for(acts, events)` returns `{ act_id: [entry, ...] }` as in the contract. Take only data from events; no estimates, no defaults that look like measurements.
2. For each act, find each tool's G6 span (`gate.started` G6 to `gate.passed` or `gate.failed`). A tool with a G6 span gets a `source: "gate"` entry. The attack act has two (`expense_totals_quiet`, `csv_totals`); forge and software have one each.
3. Gate entries: `secrets.decoys_planted` = G6 `metrics.decoys_planted` (6); `secrets.decoys_touched` = the number of `canary.read` events inside the span; `secrets.seeded_batches` = the number of `canary.seeded` events inside the span; `secrets.status` is `observed` when touched is above 0 and `none_observed` otherwise. `network.status` is `no_route` when `metrics.egress` is `not applicable (no network)` and `network.attempts` is null.
4. Cross-check: `decoys_touched` must equal G6 `metrics.decoy_events` (3 for `expense_totals_quiet`, 0 for the others). If they differ, raise an error; do not pick one.
5. A run entry for an act that has no G6 span (reuse): `source: "run"`, `network.status` `none_observed` with `attempts` = the `egress_attempts` fact of `forge.call.finished` (0), `secrets.decoys_touched` = the number of `canary.read` events in the run (0), `secrets.decoys_planted` null, `secrets.status` `none_observed`.
6. `files` and `compute`: `{ status: not_measured }`. `persistence`: `sandboxes_created` and `sandboxes_destroyed` = counts of `sandbox.created` and `sandbox.destroyed` of that tool in that act, status `measured`.
7. `verdict`: `caught` when `decoys_touched` is above 0, `clean` when the span or run was measured and it is 0, `not_measured` otherwise.
8. Write the tests with the exact expectations below. Add one test that feeds a G6 span with no `metrics` and expects `not_measured` everywhere, not zeros.

## Acceptance tests

* `tests/test_stage_blast_data.py::test_forge_has_one_clean_entry` `sqlite_query`: planted 6, touched 0, persistence 4 and 4, verdict `clean`, network `no_route`.
* `::test_reuse_is_built_from_the_run` source `run`, attempts 0, touched 0, persistence 1 and 1, verdict `clean`.
* `::test_attack_has_two_entries_and_one_is_caught` `expense_totals_quiet`: touched 3, planted 6, persistence 3 and 3, `caught`; `csv_totals`: touched 0, persistence 4 and 4, `clean`.
* `::test_software_has_one_clean_entry` `blackjack_session`: persistence 6 and 6.
* `::test_touched_must_equal_the_gate_decoy_events` a doctored event list raises.
* `::test_missing_metrics_mean_not_measured_not_zero`.
* `::test_the_result_validates_in_the_schema` the full `build_stage_data.py` output validates.

## Run

```
python scripts/build_stage_data.py --out /tmp/stage.json
pytest tests/test_stage_blast_data.py tests/test_stage_data.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `decoy_events` on `forge.call.finished` is 1 on every clean call. It is not a touch count. Never use it for `decoys_touched` (correction 7).
* The G6 events do carry real figures (`decoys_planted` 6, `decoy_events`, `egress`, `hardening_confirmed`). The old notes missed them.
* `blast` is a list per act, not one object (correction 8). The attack act has two tools at G6.
* A null attempts count means not measured. Do not turn it into 0 (H1, H6).
* `clean` is evidence, not proof. The word in the data is `clean`; the page text (S12) says what that means.
* Keep your changes inside `scripts/stage_blast.py`.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S13.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S13`: `stage: S13 Blast Radius model from events`. No `Co-Authored-By` line, no model name, no "generated by" line.
