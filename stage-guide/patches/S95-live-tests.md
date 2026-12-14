# S95: Optional: live tests and failover

| | |
| --- | --- |
| Track | Optional track L (live mode) |
| Wave | 12 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S92 S94 |
| Blocks | none |
| Parallel with | none |
| Required | no, optional |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S95.md`; do not pick one silently.

> **Start only when the owner has written the decision in `LEDGER.md`, and S92 and S94 are merged.** The browser tests need the live adapter (S92) and the runner's stream (S91); read `done/S91.md`, `done/S92.md` and `done/S94.md` for the real names. This patch invents none.

## Goal

Prove that live mode fails well. The page must fall back to the replay, with a plain sentence, in every way the live path can break, and the deployment files must keep the rules that make it safe to expose. The tests use a fake live server, so they need no Docker and no network.

## Files

* Create:
  * `tests/browser/test_stage_live_browser.py`
  * `tests/test_live_failover.py`
* Edit:
  * none
* Read only:
  * `tests/browser/test_stage_browser.py` (S84: `open_stage`, `base_url`, the CSP canary and how it serves the page)
  * `docs/LIVE_MODE.md` (fallback rules, closed reasons), `done/S91.md`, `done/S92.md`, `done/S93.md`, `done/S94.md`
  * `deploy/live/**` and `docs/DEPLOY_LIVE.md`

## Steps

1. Browser tests, marked `browser` and skipped without Playwright like S84's. Start a small fake live server inside the test (the wire format of `docs/LIVE_MODE.md`, canned messages) and serve the built page so the live path points at it. Copy the fixtures you need from S84's file; do not import one test module from another.
2. Scenarios, one test each: a normal live run ends in the same stage the replay shows and is labelled live; the kill switch (`disabled`) shows the replay with a sentence; `busy` and `limit` do the same; no answer within the time the page allows; the stream is cut half way; a malformed message; a message outside the vocabulary; a run that ends in `failed`; Cancel; the fake server returning a foreign `Origin` or a wrong token (the page must show the replay, and the test checks the refusal came from the server side). In every failure the replay still plays, the label says what the visitor is seeing, and the console shows no error that came from our code.
3. Check the page's rules still hold with live mode on: with live mode off (no `data-live` attribute) the page makes no request but to its own files and the default build is unchanged; with it on, the only extra request is to the declared address.
4. `tests/test_live_failover.py`, Python only: the runner and the front door return a closed reason for each refusal and name the replay; killing the runner mid-run leaves no temporary home behind; the failover wording in `docs/LIVE_MODE.md` matches the reasons the code uses.
5. Static deployment checks in the same file, over `deploy/live/**` (the pytest for what S94 verified by command): the public service does not mount the Docker socket; only the proxy publishes ports; every service has resource limits; `.env.example` holds no real value; no file holds a secret shape.
6. Write `done/S95.md` with what ran, what was skipped and why, and the manual checklist for the first real deploy (certificate, firewall listing, a run from a phone, the kill switch pulled and restored).

## Acceptance tests

* `tests/browser/test_stage_live_browser.py::test_a_live_run_plays_with_the_same_parts_and_a_live_label`.
* `::test_every_failure_mode_ends_in_the_replay_with_a_sentence` (disabled, busy, limit, no answer, cut stream, malformed message, failed run, cancel, refused origin or token).
* `::test_with_live_off_the_page_makes_no_extra_request`.
* `tests/test_live_failover.py::test_every_refusal_has_a_closed_reason_and_names_the_replay`.
* `::test_a_killed_run_leaves_nothing_behind`.
* `::test_the_deployment_files_keep_the_socket_out_of_the_public_service`.
* `::test_the_deployment_files_hold_no_secret_and_set_limits_on_every_service`.

## Run

```
pytest -m browser tests/browser/test_stage_live_browser.py
pytest tests/test_live_failover.py tests/test_live_abuse.py tests/test_live_runner.py tests/test_stage_live.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* A fake server that is friendlier than the real one proves nothing. Make it send the same messages, the same headers and the same refusals as the runner and the front door, from the same wire-format document.
* A fallback that works only when the live path fails fast is not a fallback. Test the slow failures (no answer, cut stream) with the page's own time limit.
* These tests do not replace one real run on the real machine. Say so in `done/S95.md`.
* Do not edit the tests of S84 or S92 to make yours pass. If a shared helper is missing, copy it.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `done/S95.md` says what ran, what was skipped and why, and gives the checklist for the first real deploy.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S95.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S95`: `stage: S95 Optional: live tests and failover`. No `Co-Authored-By` line, no model name, no "generated by" line.
