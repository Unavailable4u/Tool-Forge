# S85: Docs, changelog, known limits

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 8 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S84 |
| Blocks | S86 |
| Parallel with | none |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S85.md`; do not pick one silently.

## Goal

Write down what was built and what it does not claim. A new `docs/STAGE.md` explains the stage; the site notes, the known limitations, the changelog, the README paragraph and the feature list say the same things in their own places. Every figure comes from running the build, not from this guide.

## Files

* Create:
  * `docs/STAGE.md`
* Edit:
  * `docs/SITE.md` (a stage section, the two budgets, `--no-stage`; replace S00's short note)
  * `docs/KNOWN_LIMITATIONS.md` (one or two bullets, format kept)
  * `CHANGELOG.md` (under a heading `## Unreleased`; no version bump)
  * `README.md` (the Website paragraph, about line 246)
  * `site/site.json` (one new row in `features`)
* Read only:
  * `01-CONTRACTS.md` (H1 to H9, R1 to R12, sections 5, 7, 8, 11), `00-PLAN.md`
  * the stage code, its tests and `done/*.md` of every merged patch (what was really built, what was left over)
  * `tests/test_release_drift.py`, `tests/test_site_build.py::test_the_limitations_are_the_limitations_file`, `tests/test_site_build.py` (feature link test), `tests/test_site_html.py`

## Steps

1. Read first, write second. Read the `done/*.md` reports and the built code. Anything the reports call unfinished, skipped or surprising goes into the docs as it is. Run the default build and the two `du`-style size commands below; write the real numbers.
2. `docs/STAGE.md`, in plain words, with these parts: what the stage is and the two-minute story it tells; how it works (it replays `site/data/stage.json`; `stateAt` is a pure function of time; the scene, chat, ledger, code, operator, blast, session, reuse, tamper and notes parts; the controls and keys); the data pipeline (`scripts/build_stage_data.py`, the transcripts and blast helpers, `site/src/stage_script.json`, the schema, `site/data/stage.json` committed and never rebuilt by the site build, the drift test); the rebuild commands (data, site with and without `--no-stage`, tests, browser tests); the budgets (core 400 KB, `styles.css` 40 KB, stage assets 350 KB and the per-file limits) and **why 400 KB**: it is the project's own guard from commit a00607a, not a limit of GitHub Pages or Render, no reason for the exact number is recorded, and `docs/SITE.md` says to drop a weight before raising it, so the stage lives in a lazily loaded folder; privacy and safety rules (no cookie, three storage keys, own files only, text only); accessibility and reduced motion, stated as what is tested; and the honest limits.
3. The honest limits, all of them, without softening: the agent is scripted and no language model chose anything; it is one recording from one machine on one date, a demonstration and not a measurement; gate G5 was skipped in this recording and the stage shows it as skipped; files changed and CPU and memory are not measured (the recording has no such figures; S15 would add them); animation time is compressed and every real duration is shown beside it; the tamper lab's chain is built in the visitor's browser and is not the original ledger; the optional live mode is not built unless the S90 track was run.
4. `docs/SITE.md`: add the stage section (where the files are, how the build joins them, the loader), the two budgets with the reason above, and how `--no-stage` and the old `--with-stage` (a no-op) work. Remove what S00's note says that is no longer true.
5. `docs/KNOWN_LIMITATIONS.md`: add one or two lines in the exact shape `* **Title.** Text.` (for example one about the single scripted recording, one about the dimensions not measured). The file already has a line that says the tour shows one recorded run; do not repeat it. Keep at least five bullets. The test that compares this file with the built `#limits` block then passes by itself.
6. `CHANGELOG.md`: add `## Unreleased` above the first version heading with a short list of what the stage adds. The release-drift test takes the first heading with digits as the version, so the new heading must not contain digits and the version must not change.
7. `README.md`: extend the Website paragraph by one or two sentences and a link to `docs/STAGE.md`. `site/site.json`: add one row to `features` with `name`, `text`, `chip` set to `built` and `doc` set to `docs/STAGE.md` (the feature-link test checks that the file exists, which is why this patch writes the file first).
8. Words to avoid in every file: safe, secure, proof, guaranteed. Say "checked", "saw", "none observed", "not measured".

## Acceptance tests

* `tests/test_release_drift.py` passes unchanged (version still the first numbered heading).
* `tests/test_site_build.py`: the limitations test (counts equal, at least five), the feature-link test, and the whole file.
* `tests/test_tour_static.py`, `tests/test_site_html.py` (plain-language and link tests also read the features and limits text).
* `tests/test_repo_hygiene.py` (LF endings, no secret shapes) over the new and edited files.
* By hand: every command in `docs/STAGE.md` was run once and works; every path it names exists; every figure was copied from a real run of this tree.

## Run

```
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge
du -sb /tmp/dist /tmp/dist/stage /tmp/dist/data/stage.json /tmp/dist/data/stage_script.json
pytest tests/test_release_drift.py tests/test_site_build.py tests/test_tour_static.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `docs/KNOWN_LIMITATIONS.md` lines must be `* **Title.** Text.`. A heading, a sub-bullet or a wrapped line is not counted, and the built `#limits` block then disagrees with the file.
* A heading `## Unreleased` is ignored by the drift test only because it has no digits. `## 0.3.0` or `## Unreleased 0.3` would be read as the version.
* Do not write that the stage "runs" the agent or "shows the tool is safe". It plays a recording; a clean result is evidence, not proof (H6).
* The features row is plain page text. It goes through the plain-language checks: short sentences, no unexplained jargon.
* Docs must match the code at the moment of writing. If a `done/*.md` says something was left out, the docs say it was left out.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] Every command in `docs/STAGE.md` was run and every figure was measured on this tree; the words safe, secure, proof and guaranteed appear nowhere in the new text.
- [ ] `## Unreleased` is the only new changelog heading and the version did not change.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S85.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S85`: `stage: S85 Docs, changelog, known limits`. No `Co-Authored-By` line, no model name, no "generated by" line.
