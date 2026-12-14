# S93: Optional: abuse controls

| | |
| --- | --- |
| Track | Optional track L (live mode) |
| Wave | 10 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S91 |
| Blocks | S94 |
| Parallel with | none |
| Required | no, optional |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S93.md`; do not pick one silently.

> **Start only when the owner has written the decision in `LEDGER.md` and S91 is merged.** The runner code exists only after S91; read `done/S91.md` for its module and endpoint names. This patch uses those names and invents none.

## Goal

Add the controls that keep a public live endpoint from being used up or abused: a per-visitor limit, a daily cap, an Origin check, a bearer token between the front door and the runner, strict input limits, and refusals that name the replay. The controls work in the runner's own process and need no outside service.

## Files

* Create:
  * `src/toolforge/live/**` (new modules for limits and the token check; do not rewrite S91's files)
  * `tests/test_live_abuse.py`
* Edit:
  * only the one place in S91's code where the app is assembled, to put the checks in front of the start endpoint (name it in `done/S93.md`)
* Read only:
  * `done/S91.md` (names, endpoints, stream messages)
  * `docs/LIVE_MODE.md` (limits, numbers the owner chose, threat model)
  * `src/toolforge/showcase/app.py` (`same_origin` and the Host and Origin guard: copy the idea, do not import a private helper)

## Steps

1. Read the numbers in `docs/LIVE_MODE.md` (runs per visitor per hour, concurrent runs per visitor, the daily cap, the queue length). If a number is missing, write it as a named setting with the recommendation from the document and a comment; never invent one silently.
2. Visitor key. Work out the client address the way the deployment needs it: from the socket address, or from a forwarding header only when the request comes from the trusted proxy's address. A header from anyone else is ignored. Keep counters in memory only, expire them, and store nothing that identifies a person beyond what the decision allows (prefer a salted hash that changes every day).
3. Limits: per-visitor concurrency and rate, a global daily cap, and the queue bound of S91. A limit answers with a closed-vocabulary reason (`busy`, `limit`, `disabled`) and a status code, and the body names the replay as the fallback. Never an error text that echoes input.
4. Origin check. The start endpoint accepts a request only when its `Origin` is the one allowed by the decision (same idea as `same_origin` in `showcase/app.py`); a missing or foreign `Origin` is refused. Read-only endpoints keep their own rules.
5. Bearer token. The runner accepts a start request only with the token the front door holds. The token comes from the environment, is never written in the repository, a data file, a log line or an error message, is compared in constant time, and the runner refuses to start live mode when the token is empty or short. Document how to rotate it in `done/S93.md`.
6. Input limits. Method allow-list, a small maximum body, a fixed content type, a scenario id that must match the allow-list of S91, a header size cap, a request timeout.
7. Logging. One line per refusal: the reason word and a counter. No body, no token, no raw address unless the decision says so.
8. Tests with a fake clock and a fake runner (no Docker, no network).

## Acceptance tests

* `tests/test_live_abuse.py::test_the_per_visitor_rate_and_concurrency_limits_refuse_with_a_closed_reason`.
* `::test_the_daily_cap_refuses_and_resets_by_the_fake_clock`.
* `::test_a_forwarding_header_is_trusted_only_from_the_trusted_proxy`.
* `::test_a_foreign_or_missing_origin_is_refused_on_the_start_endpoint`.
* `::test_a_missing_wrong_or_short_token_is_refused_and_compared_in_constant_time`.
* `::test_oversized_bodies_wrong_methods_and_unknown_scenarios_are_refused`.
* `::test_refusals_name_the_replay_and_log_no_secret`.
* `::test_the_token_never_appears_in_any_response_or_log_line`.

## Run

```
pytest tests/test_live_abuse.py tests/test_live_runner.py tests/test_live_events.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* A forwarding header that anyone can set is not an address. Trust it only from the proxy.
* In-memory counters reset when the process restarts. That is acceptable for a demo only if the daily cap also lives somewhere that survives a restart, or the owner accepts the gap in writing; say which in `done/S93.md`.
* Limits that count by address punish people behind one address (a school, an office). Keep the limits generous enough for a class, and say so in the document.
* A token in a log, in a test file or in `.env.example` with a real value fails `tests/test_repo_hygiene.py` and is a leak. Examples use an obvious placeholder.
* Do not turn the controls into a login system. There are no accounts and no cookies (R4).

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `done/S93.md` names the one place in S91's code that was edited, how the token is rotated, and whether the daily cap survives a restart. No secret appears in any file, response or log line.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S93.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S93`: `stage: S93 Optional: abuse controls`. No `Co-Authored-By` line, no model name, no "generated by" line.
