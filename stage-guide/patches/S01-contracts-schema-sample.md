# S01: Contracts, schema, sample data, test helpers

| | |
| --- | --- |
| Track | Phase 0 (foundation) |
| Wave | 0 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S00 |
| Blocks | S10 S12 S20 S21 S30a |
| Parallel with | none |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S01.md`; do not pick one silently.

## Goal

Freeze the data contract in code. Copy the contracts into `docs/`, write the JSON Schema, a hand-made illustrative sample and the test helpers (including a Node runner), so every other patch builds against something that already validates.

## Files

* Create:
  * `docs/STAGE_CONTRACT.md` (a copy of `01-CONTRACTS.md`)
  * `site/stage.schema.json`
  * `site/src/stage_illustrative.json`
  * `tests/stage_helpers.py`
  * `tests/test_stage_schema.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 2, 3, 4 and 11
  * `tests/viz_helpers.py` (the Node runner and the DOM stand-in to copy the idea from)
  * `scripts/build_tour_data.py` (`FACTS`, `METRICS`, `PERMISSIONS`, `CHOICES`)
  * `pyproject.toml` (`jsonschema==4.26.0` is already a dependency)

## Steps

1. Copy `01-CONTRACTS.md` to `docs/STAGE_CONTRACT.md` with the title `Stage data contract`. After this patch, `docs/STAGE_CONTRACT.md` is the copy the code points to; the guide keeps its own.
2. Write `site/stage.schema.json` (draft 2020-12, `additionalProperties: false` everywhere). Caps: strings at most 400 characters (code text 6000, `say` 240), at most 60 beats per act, at most 20 events per beat, at most 5 code files. Numbers are `["integer", "null"]` where the contract allows null. `narrationKey` is the closed enum of contracts section 2 (spell out the 51 keys: the gate keys are `gate.G1.passed|failed|skipped` for G1 to G6). `facts` allows only the keys the contract lists, including `step`, `from_step`, `to_step`, `steps`, `state_bytes`, `snapshot_bytes` and, in `metrics`, `egress` (enum with the one string `not applicable (no network)`).
3. Model the Act of section 2: `task` is `{ id, prompt }` (prompt at most 400 characters) and `result` is `{ answered, checker, steps, requests, wall_ms, tokens_estimated, sibling }` (`answered` and `sibling` booleans, `checker` the words `accepted` or `rejected`, the rest integers or null, `additionalProperties: false`). Then model every beat kind of section 2 with `oneOf` (`task`, `say`, `call`, `result`, `shelf`, `verdict`, `lifecycle`, `gate`, `run`, `sandbox`, `decoy`, `operator`, `session`). `call` carries `verified` (boolean), `reason` (nullable word from a short enum: `session`, `mismatch`) and `preview` (nullable string, at most 300).
4. Model `blast` as an object whose values are **arrays** of the Blast entry of section 2 (correction 8): `source` is `gate` or `run`; `network.attempts` and `secrets.decoys_planted` may be null; `persistence` counts are integers or null; `verdict` is `caught`, `clean` or `not_measured`.
5. Model `code` as `{ "<tool@version>": { "files": [ { "file", "text" (string or null), "withheld" (string or absent) } ], "manifest": {...summary} } }`, keys matching `^[a-z0-9_]+@[0-9][0-9.]*$`.
6. Hand-write `site/src/stage_illustrative.json`: `source: "illustrative"`, one act of each kind, at least one beat of every kind, a G5 `skipped` gate with its reason, one G6 beat with `decoy_reads: 3`, two `call` beats (one `verified: true` with a preview, one `verified: false`, reason `session`), a `blast` list of one entry, one `code` entry with a short excerpt, and in every act a `task` of `{ id, prompt }` and a `result` with the seven fields (the measured ones are `null` in the sample). Numbers that would be measurements are `null`; the only figures are structural counts (3 decoy reads, 6 decoys planted). Labels come from the contract's templates.
7. Write `tests/stage_helpers.py`: `load_schema()`, `load_sample()`, `validate(document)` (raises with the JSON path), `STAGE_JS_DIR`, and `run_stage_js(files, script)` that runs Node on a list of stage JS files plus a script and returns parsed JSON. The runner gets a DOM stand-in like the one in `tests/viz_helpers.py` (`createElement`, `createElementNS`, `appendChild`, `setAttribute`, `textContent`, `classList`, `addEventListener`, `importNode`, and a `DOMParser` stub that returns a small fixed SVG document for the scene tests) that records what is built and has no way to parse markup. It also counts its own work in `document.stats` (`created`, `appended`, `removed`, `attributes`, `text`), which S83 reads to bound what one clock tick may change. It skips itself when Node is missing.
8. Write `tests/test_stage_schema.py` (below).

## Acceptance tests

* `tests/test_stage_schema.py::test_the_illustrative_sample_validates`.
* `::test_the_sample_has_a_beat_of_every_kind_and_the_lazy_cases` every beat kind, a skipped G5, three decoy reads in one G6 beat, a code excerpt, an unverified call.
* `::test_unknown_keys_are_refused` an extra key on a beat, a fact, a metric and the top level each fail.
* `::test_text_caps_are_enforced` a 401-character label and a 241-character `say` fail.
* `::test_the_narration_key_enum_is_the_contract_list` the enum equals the list parsed from `docs/STAGE_CONTRACT.md`.
* `::test_blast_is_a_list_per_act` an object instead of a list fails.
* `::test_the_contract_copy_matches_the_guide_headings` `docs/STAGE_CONTRACT.md` has the same `##` headings as the guide's contracts file when the guide is present (skip otherwise).
* `::test_the_node_runner_works` a one-line script returns JSON (skipped without Node).

## Run

```
pytest tests/test_stage_schema.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `additionalProperties: false` on `facts` is what keeps free text out. Do not loosen it to make the sample pass.
* The sample must contain no invented measurement. If a figure would be a measurement, it is `null` (H1).
* The schema allows what the builder in S10 to S13 will emit and nothing else. When you are unsure of a key, read the contracts section 2 and section 11 again; a missing key is an issue for the person in charge, not something to add silently.
* Keep the sample under 25 KB so it does not eat the stage budget by accident (it is not shipped; only the real `stage.json` is).

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S01.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S01`: `stage: S01 Contracts, schema, sample data, test helpers`. No `Co-Authored-By` line, no model name, no "generated by" line.
