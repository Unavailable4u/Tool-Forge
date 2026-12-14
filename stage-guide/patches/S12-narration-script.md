# S12: Narration script and glossary terms

| | |
| --- | --- |
| Track | Track D (data) |
| Wave | 1 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S01 |
| Blocks | S14 S71 |
| Parallel with | S10 S20 S21 S22 S30a |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S12.md`; do not pick one silently.

## Goal

Write the narration: for every key in the closed list, a Simple text and a Technical text, the terms they use and a link to the project docs, plus every fixed interface string the stage shows. Stage-only terms live in the script file, not in the shared glossary.

## Files

* Create:
  * `site/src/stage_script.json`
  * `tests/test_stage_script.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` section 2 (closed list of narration keys, the script file)
  * `tests/test_tour_captions.py` and `site/src/tour_captions.json` (the rules and the style to follow)
  * `site/src/glossary.json` (the existing terms; do not edit it)
  * `docs/verification.md`, `docs/sessions.md`, `docs/lifecycle.md`, `docs/approvals.md`, `docs/ATTACKS.md` (the targets of `doc` links)
  * `site/stage.schema.json` (S01)

## Steps

1. List the keys from the schema's `narrationKey` enum (51). Create `keys.<key>` for every one: `simple`, `technical`, `terms` (a list of term names), `doc` (a repository path that exists, or null).
2. Simple: at most 45 words, sentences of 20 words or fewer on average, plain words, no jargon that is not marked. Technical: at most 45 words, names real things (gate ids, tool names, event types, byte counts as `{n}` slots only where the stage fills them). Use `{tool}`, `{gate}`, `{n}` slots and nothing else.
3. Put stage-only terms in the top-level `terms` object: `agent`, `tool`, `gate`, `shelf`, `skipped`, `decoy`, `sandbox`, `ledger`, `hash chain` and `blast radius` if the shared glossary lacks them. Check `glossary.json` first: where a term already exists there, reference it from `terms: [...]` of a key and do not copy it. `glossary.json` is not edited (correction 4).
4. `lifecycle.verified_basic` must say that gate G5 was skipped and why in one clause (no challenger model was configured).
5. Write `ui`: `replay_label` (H4: this is a replay of one recorded run), `scripted_label` (`Agent (scripted reply)`, H8), `task_label`, `took_shown` (`took {real} s, shown in {shown} s`, H5), `skipped_reason_G5`, `not_measured`, `withheld` (code not shown, with the reason slot), `unverified_session` (the arguments of this call cannot be checked against the recording because the session id was replaced), `promote_button`, `promote_hint`, `tamper_note` (H7: a demonstration in your browser, not the recorded chain), `chain_ok`, `chain_broken`, `controls` labels (play, pause, back, next, restart, speed, act tabs), `mode_simple`, `mode_technical`, `fallback` (the written fallback text for H9), `blast_title`, `evidence_not_proof` (H6), and the strings the later bodies use: `task_label`, `scripted_label`, `took_shown`, `unverified_session`, `withheld`, `tamper_note`, `chain_ok`, `chain_broken`, `skipped_reason_G5`, `replay_label`, `fallback`, `not_a_benchmark` (S63: one recording, not a benchmark), `notes_title`, `read_more`, `in_the_shop`, `this_tool` (the two-word stand-in when a `{tool}` slot has no tool), `reduced_hint` (autoplay is off because the system asks for reduced motion), `panes` (an object: `ledger`, `blast`, `code`, `operator`, `tamper`, `session`, `reuse` to their tab labels) and `tabs` (an object: `chat`, `ledger`, `notes`). The `controls` object holds exactly: `play`, `pause`, `back`, `next`, `restart`, `speed`, `speed_value` (`{x}x`), `scrubber`, `stage_time` (the time shown is compressed stage time, not real time), `beat_of` (`Beat {i} of {n}`), `acts`, `act_n` (`Act {n}: {title}`), `panels`, `keys_hint` (the key list in words). Slots in `ui` strings are `{real}`, `{shown}`, `{x}`, `{i}`, `{n}`, `{title}`, `{reason}` and nothing else.
6. Never write `safe`, `secure`, `proof`, `guarantee`, `unhackable`, or a superlative (H6). The honest wording is `caught`, `none observed`, `not measured`.
7. Write `tests/test_stage_script.py` modelled on `tests/test_tour_captions.py`, reusing its helpers by import where it allows.

## Acceptance tests

* `tests/test_stage_script.py::test_there_is_an_entry_for_every_narration_key_and_no_other`.
* `::test_every_entry_has_simple_technical_terms_and_doc`.
* `::test_each_text_is_at_most_45_words`.
* `::test_simple_sentences_average_20_words_or_fewer`.
* `::test_simple_has_no_unmarked_jargon` same jargon list as the tour test.
* `::test_every_term_resolves` in the shared glossary or in `terms`; and the shared glossary file is unchanged (its term set equals the tour test's fixed set).
* `::test_every_doc_link_exists` the path is a file in the repository.
* `::test_slots_are_only_tool_gate_and_n`.
* `::test_verified_basic_says_g5_was_skipped`.
* `::test_no_hype_words` the word list from the tour test plus `safe`, `secure`, `proof`.
* `::test_ui_has_every_string_the_parts_need` the key list in this patch's step 5.

## Run

```
pytest tests/test_stage_script.py tests/test_tour_captions.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `tests/test_tour_captions.py` requires `glossary.json` to equal a fixed set of terms, each opened by a tour caption. One added term breaks it (correction 4).
* A term in a Simple text must be marked the way the tour marks it, or the jargon test fails. Read the helper before you write.
* Do not describe the replay as a live run, and never say the agent is a model (A7, H8): it is scripted.
* Keep every text short enough to read in ten seconds at 28 characters per second of typing; the chat types them.
* Both texts may mention a number only through a slot; never type a measurement into the script (H1).

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S12.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S12`: `stage: S12 Narration script and glossary terms`. No `Co-Authored-By` line, no model name, no "generated by" line.
