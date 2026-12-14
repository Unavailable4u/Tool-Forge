# S90: Optional: live mode decision and threat model

| | |
| --- | --- |
| Track | Optional track L (live mode) |
| Wave | 9 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S86 |
| Blocks | S91 S92 |
| Parallel with | none |
| Required | no, optional |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S90.md`; do not pick one silently.

> **Start only when the owner has written the decision in `LEDGER.md` (Decisions log).** The live track (S90 to S95) is optional. Nothing in it exists yet: no code, no module, no endpoint. This patch writes a document; it creates no code, and every name it gives to later patches is a proposal until `docs/LIVE_MODE.md` is merged.

## Goal

Write down what "live mode" would be and what could go wrong, before anyone builds it: the decision, the limits, a threat model, the wire format that S91 and S92 will build against in parallel, and the list of rules and tests that live mode would change. The output is `docs/LIVE_MODE.md`, which the owner reads and approves.

## Files

* Create:
  * `docs/LIVE_MODE.md`
* Edit:
  * none
* Read only:
  * `00-PLAN.md` (A1: replay, not live; A7), `01-CONTRACTS.md` (H1 to H9, R1 to R12, section 2)
  * `docs/verification.md`, `docs/ATTACKS.md`, `docs/sessions.md`, `docs/approvals.md` (what the gates and the sandbox do)
  * `demo/acts.py`, `demo/recording.py`, `demo/transcripts/*.json`, `bench/agent.py` (how a scripted run produces events)
  * `src/toolforge/showcase/app.py` (the Host and Origin guard, `same_origin`, the page CSP header) and `deploy/showcase.Dockerfile`, `render.yaml`
  * `LEDGER.md` (the owner's decision: read it first and quote it)

## Steps

1. Quote the owner's decision at the top of the document with its date. If the decision log has no such entry, write `BLOCKED` on the first line of `done/S90.md` and stop.
2. Write "What live mode is". A visitor presses one button and one of three fixed scenarios runs for real: the same scripted agent (no language model), the real server, gates, sandbox and ledger, in a fresh `TOOLFORGE_HOME` that is deleted afterwards. The three scenarios are chosen by the owner from the four acts and named here. There is no free text: the only things a visitor can send are a scenario id and a start request. The stage then shows the run with the same parts as the replay. Say plainly what it is not: not a chat with a model, not a place to run your own tool, not a benchmark.
3. Write "Limits". Concurrency 1 or 2 (the owner picks), a wall-clock limit per run (the forge act took 145 s in the recording, so say what the limit is and what happens at the limit), a daily cap, a queue length, and a kill switch that turns live mode off in seconds and returns every visitor to the replay.
4. Write "Threat model" as a table: asset, who might attack it, how, the control, who owns the control, how we would know. Cover at least: visitor code running on our machine (none: scenarios are fixed and the code is ours), the sandbox and the host's Docker (the hostile tools in the attack act are ours and are meant to be caught; say what happens if containment fails), resource exhaustion and cost, abuse of the start endpoint, leaks (no secrets in the runner's environment, a fresh home per run, event sanitising by the rules of `demo/recording.py`), the runner's host being taken over, logs and IP addresses (what is kept, for how long), and a visitor lying about what they saw (every event shown is labelled live and real). Never write that anything is safe or secure; write what is checked and what is not.
5. Write "Wire format". The runner streams the same shapes as `site/data/stage.json`: `Event` and `Beat` objects (contracts section 2), closed vocabulary only, plus a few control messages (`started`, `done`, `failed` with a reason from a closed list, `busy`). Fix the field names here, because S91 (server) and S92 (browser) run in parallel and must not invent them separately. Say which existing builder rules produce the beats, and flag the open question for S91: `scripts/build_stage_data.py` is a script, not an importable package, so how the runner reuses its rules is a decision for the owner.
6. Write "What changes if we build it". List every rule and test that live mode touches, with the reason, and mark each "owner approves": R3 (only own files; a live endpoint is a new request), the page's Content-Security-Policy (a different origin needs a `connect-src` change; the same origin, through a proxy path, does not, because `default-src 'self'` already covers it, but R3 and the tests still change), S00's static tests (`fetch(` only in boot and scene, banned strings such as `EventSource`), `tests/test_site_offline.py` (no address except the repository's), `docs/STAGE_CONTRACT.md` and the Decisions log. GitHub Pages cannot run live mode (it is static); say which builds would show the button.
7. Write "Fallback". Any failure (disabled, busy, slow start, stream cut, bad event) ends in the replay with a plain sentence, never a half-built stage (H9). The replay is always there.
8. Write "Open questions for the owner", each with the options and a recommendation: host and who pays, the proxy product, the three scenarios, the numbers in step 3, log retention, whether the browser talks to the runner directly or through the showcase server.

## Acceptance tests

There is no code, so the checks are for a reader:

* Every section above exists, in that order, and every threat has a control, an owner and a way to notice.
* `grep -n -i "safe\|secure\|guarantee\|unhackable" docs/LIVE_MODE.md` finds nothing that claims safety (a quoted rule or a negation is fine).
* The wire format names every field a later patch needs, and says "closed vocabulary" next to every string.
* `tests/test_repo_hygiene.py` passes (LF, no secret shapes).

## Run

```
grep -n -i "safe\|secure\|guarantee\|unhackable" docs/LIVE_MODE.md
pytest tests/test_repo_hygiene.py tests/test_hygiene_audit.py
make lint
```

## Pitfalls

* Do not write code, a Dockerfile or a config here. A threat model that is also a design for the code invites the code to be built to match it.
* The recording contains a hostile tool by design. That is the product's own test, not a visitor's code; keep the two apart in the text.
* "No free text" is the strongest control in the whole track. Any later patch that adds a text field reopens this document.
* Do not promise numbers that the owner has not chosen. Write the options and a recommendation; leave the decision marked.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `docs/LIVE_MODE.md` quotes the owner's decision with its date, has every section of the steps, and claims safety nowhere.
- [ ] No code, no Dockerfile and no config was added.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S90.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S90`: `stage: S90 Optional: live mode decision and threat model`. No `Co-Authored-By` line, no model name, no "generated by" line.
