# S91: Optional: live runner service

| | |
| --- | --- |
| Track | Optional track L (live mode) |
| Wave | 9 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S90 |
| Blocks | S93 S94 |
| Parallel with | S92 |
| Required | no, optional |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S91.md`; do not pick one silently.

> **Start only when the owner has written the decision in `LEDGER.md` and `docs/LIVE_MODE.md` (S90) is merged.** No code for this exists yet: there is no `src/toolforge/live/` folder and no endpoint. The module and function names below are not given on purpose; this patch chooses them and writes them in `done/S91.md` so S92, S93 and S94 can read them.

## Goal

Build the runner service: it takes a scenario id, runs that fixed scenario with the scripted agent against a fresh `TOOLFORGE_HOME`, and streams sanitised events and beats in the wire format fixed in `docs/LIVE_MODE.md`. It runs one or two scenarios at a time, stops at a time limit, can be switched off, and never accepts anything but a scenario id.

## Files

* Create:
  * `src/toolforge/live/**` (new package: a runner, an event sanitiser, the HTTP and stream layer; choose the module names and list them in `done/S91.md`)
  * `tests/test_live_runner.py`
  * `tests/test_live_events.py`
* Edit:
  * none
* Read only:
  * `docs/LIVE_MODE.md` (decision, limits, wire format, threat model)
  * `demo/acts.py`, `demo/recording.py`, `demo/transcripts/*.json`, `bench/agent.py` (how a scripted run is driven and how its events are cleaned)
  * `scripts/build_stage_data.py`, `scripts/stage_transcripts.py` (the rules that turn events into beats; S10 and S11 own them: do not edit)
  * `src/toolforge/showcase/app.py` (server style, `same_origin`, headers) and `pyproject.toml` (no new dependency may be added)

## Steps

1. Read first, name second. Find out how `demo/recording.py` drives a scenario, which events it keeps and how it strips everything else. Write what you found at the top of `done/S91.md`.
2. Reuse the sanitising and beat rules instead of copying them. If `scripts/build_stage_data.py` cannot be imported from the package, do not edit it and do not paste its tables: write `BLOCKED` in `done/S91.md` and put the options (a shared module moved by the owner, or an import path) in front of the person in charge.
3. Run a scenario: a fixed allow-list of ids from `docs/LIVE_MODE.md`; anything else is rejected before any work starts. A fresh temporary `TOOLFORGE_HOME` per run, deleted at the end even after a failure; no secret in the environment of the run; the sandbox exactly as the recording used it.
4. Stream: events and beats in the wire format, each string from a closed vocabulary or a fixed template, never copied from tool output. A message `started` first, `done` or `failed` (reason from a closed list) last.
5. Limits: concurrency (1 or 2, from the decision), a wall-clock limit per run that stops the run and says so, a bounded queue, a kill switch checked before every run (the switch's name and place come from the decision).
6. HTTP: an endpoint to start a run and one to read its stream, and a health check. Only the methods and paths needed, a small body limit, a fixed set of response headers, no CORS opened wider than the decision says.
7. Tests with fakes, no Docker: a fake sandbox and a fake agent feed canned events; assert sanitising, the allow-list, cleanup after failure, the time limit, the queue and the kill switch. Real-sandbox tests are marked and skip when Docker is missing.
8. Write `done/S91.md` with the module names, the endpoints, the exact stream messages and what the person in charge must give S92, S93 and S94.

## Acceptance tests

* `tests/test_live_events.py::test_only_closed_vocabulary_reaches_the_stream` (hostile tool output, markup and secret-shaped text never appear in an event).
* `::test_events_validate_against_the_stage_schema_pieces` (the `Event` and `Beat` shapes of `site/stage.schema.json`).
* `tests/test_live_runner.py::test_an_unknown_scenario_is_refused_before_any_work`.
* `::test_each_run_gets_a_fresh_home_that_is_removed_even_after_a_failure`.
* `::test_the_time_limit_stops_a_run_and_says_why`.
* `::test_concurrency_and_the_queue_are_bounded`.
* `::test_the_kill_switch_refuses_new_runs_and_names_the_replay`.
* `::test_a_real_run_matches_the_recording_in_beat_kinds` (marked, skips without Docker).

## Run

```
pytest tests/test_live_runner.py tests/test_live_events.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* This is the first code in the repository that runs when a stranger asks. Treat every input as hostile: the scenario id, the headers, the body size, the request rate (S93 adds the limits per visitor, but this service must not fall over without them).
* The real sandbox runs real Docker. The public process must never hold the Docker socket (S94 splits the roles); do not design a service that needs it in the same process as the HTTP port.
* No new dependency in `pyproject.toml`, `requirements.lock` or `deploy/requirements.lock`.
* Do not put a model, a free-text prompt or a file upload anywhere in the path.
* A run that fails half way must still produce a clean `failed` message and clean up; the front end shows the replay then.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `done/S91.md` lists the module names, the endpoints, the exact stream messages and what S92, S93 and S94 must be given. No new dependency was added.
- [ ] `BLOCKED` is on the first line of `done/S91.md` if the sanitising and beat rules could not be reused without editing a file this patch does not own.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S91.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S91`: `stage: S91 Optional: live runner service`. No `Co-Authored-By` line, no model name, no "generated by" line.
