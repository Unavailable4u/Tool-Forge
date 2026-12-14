# S80: Page integration: stage becomes the default

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 6 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S14 S30c S31 S40b S50b S60 S61b S62 S63 S64 S70 S71 |
| Blocks | S81 S82 S83 |
| Parallel with | none |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S80.md`; do not pick one silently.

## Goal

Make the stage part of the page. Fill the shell that S00 left, add a "Watch an agent work" button to the hero and a "Watch" entry to the menu, rename the tour heading to "Read it step by step", and flip the build so the stage is on by default (`--no-stage` builds the old page). This patch adds no core CSS and no stage logic: it connects what exists and updates the tests that pin the page.

## Files

* Create:
  * `tests/test_stage_page.py`
* Edit:
  * `site/src/partials/stage.html` (fill the shell; from now on only this patch edits it)
  * `site/src/partials/hero.html`
  * `site/src/partials/header.html`
  * `site/src/partials/tour.html` (the heading text only)
  * `scripts/build_site.py` (only the default, `--no-stage`, `--with-stage` kept as a no-op alias, `build(with_stage=True)` and the values `stage_cta`, `stage_nav`, `tour_primary`)
  * `tests/site_helpers.py` (only the default of `with_stage` in `build_dist`)
  * `tests/test_stage_static.py` (only the two tests that build without the flag)
  * `tests/test_site_html.py` (the page map: `SECTIONS` and the nav targets)
  * `tests/test_site_build.py` (the exact dist file list and the `{{` check)
  * `tests/test_tour_static.py` (only if a test fails; say which one in `done/S80.md`)
* Read only:
  * `01-CONTRACTS.md` sections 3, 6, 7, 8 and 9 (containers, the page, budgets, ownership, how to run)
  * `site/src/stage_script.json` (S12: `ui.replay_label`) and `site/data/stage.json` (S14)
  * `site/src/partials/tour.html` (how it spells the repository base address: `{{repo_url}}/blob/main/`)
  * `site/src/index.html` and `scripts/build_site.py` (`build`, `main`, `Context`, `expand`; `tour_primary` is set near line 1065)

## Steps

1. Confirm what the design below assumes, in the real files (checked once at commit 9dd0239): the header nav pattern is `{{dashboard_nav}}<li>...`, the hero pattern is `{{dashboard_cta}}<a class="btn{{tour_primary}}" href="#tour">`, and `tour_primary` is `""` when there is a dashboard URL and `" btn-primary"` otherwise. Report any difference in `done/S80.md`.
2. `build_site.py`. Give `build` the parameter `with_stage: bool = True`. In `main()` add a mutually exclusive pair: `--no-stage` (sets it to False) and `--with-stage` (accepted, changes nothing, help text says it is kept for old commands). Compute three values before `expand` runs, next to the existing ones, and set all three in **both** modes (an unfilled placeholder raises `unknown placeholder`):
   * `stage_cta`: `<a class="btn{primary}" href="#stage">Watch an agent work</a>` followed by a newline and 8 spaces (the shape of `dashboard_cta`), where `primary` is `" btn-primary"` only when there is no dashboard URL; empty string without the stage. Build the class in Python. Do not put a `{{...}}` placeholder inside a value unless you first check that `expand` re-expands values.
   * `stage_nav`: `<li><a href="#stage">Watch</a></li>` followed by a newline and the indentation of the list in `header.html`; empty without the stage.
   * `tour_primary`: `""` when there is a dashboard URL **or** the stage is on, otherwise `" btn-primary"`.
3. `hero.html`: put `{{stage_cta}}` straight after `{{dashboard_cta}}` and before the tour link. Do not touch the text `Take the 2-minute tour`, `href="#tour"` or `href="#quickstart"` (two tests read them, see Pitfalls). With `--no-stage` and no dashboard URL the hero must come out byte for byte as it was.
4. `header.html`: put `{{stage_nav}}` first inside the nav list, before `{{dashboard_nav}}` and Partners. Leave the Tour entry as it is.
5. `tour.html`: change the visible heading text to "Read it step by step" and nothing else (keep the `id` and every `aria-labelledby` as they are). Search `tests/` and `docs/` for the old heading text ("The tour: one tool, start to finish") and fix a test only if it fails.
6. Fill `partials/stage.html`. It must stay one `<section id="stage" class="section room" aria-labelledby="stage-title">` with the six `data-css`, `data-js`, `data-stage`, `data-script`, `data-scene`, `data-glossary` attributes S00 wrote, plus `data-blob="{{repo_url}}/blob/main/"` (copy the spelling from `tour.html`). Inside, in this order, with no nested `<section>`:
   * `<h2 id="stage-title">Watch an agent work</h2>` and one `<p class="summary">` of two or three plain sentences (sentences of at most 20 words, no jargon the page does not explain, never "safe" or "secure"). Say what the visitor will see and that it is a recording.
   * `#stg-label` with the exact text of `ui.replay_label` from `stage_script.json` (H4; a test compares the two), and `#stg-badge`, empty (boot fills it from `stage.json`).
   * `#stg-start`, a `<button type="button">` with a verb ("Watch the replay").
   * `#stg-fallback` with the `hidden` attribute: a short written paragraph saying the animated stage did not load, and a link `<a href="#tour">` to the written tour (H9).
   * `<noscript>` with one sentence and a link to `#tour`.
   * `#stg-frame` with the `hidden` attribute, holding every other container id of contracts section 3, empty, once each, in reading order: `stg-status`, `stg-pane-chat`, `stg-scene`, `stg-gates`, `stg-pane-notes`, then the seven right-column panes (`stg-pane-ledger`, `stg-pane-blast`, `stg-pane-code`, `stg-pane-operator`, `stg-pane-tamper`, `stg-pane-session`, `stg-pane-reuse`), `stg-controls`, `stg-live` (with `aria-live="polite"`). The DOM order is the keyboard and screen-reader order (S82 tests it), so do not reorder for looks.
   * No `style=` attribute, no inline script, no event-handler attribute (R2).
7. `tests/site_helpers.py`: the default of `with_stage` in `build_dist` becomes True. In `tests/test_stage_static.py` the two tests that build without the flag (`test_the_default_build_is_byte_identical`, `test_the_flag_adds_exactly_the_stage_files`) now pass `with_stage=False` explicitly; keep their names, and change their docstrings to say "a build without the stage".
8. `tests/test_site_html.py`: `SECTIONS` gains `"stage"` right after `"top"` (the test compares the block list with `SECTIONS` in page order); add `#stage` to whatever list the nav-target test reads. Run the file and fix only what fails because of the new section.
9. `tests/test_site_build.py`: in the exact sorted list of `test_the_build_writes_the_expected_files_and_leaves_no_placeholder` add `data/stage.json` and `data/stage_script.json` (after `data/results.json`) and `stage-loader.js`, `stage/scene.svg`, `stage/stage.css`, `stage/stage.js` (after `index.html`, before `styles.css`). Make the `{{` loop skip `data/stage.json` by name and nothing else.
10. Write `tests/test_stage_page.py` (below). Search for every other caller of `build` and `build_dist` (`grep -rn "build_dist\|build_site" tests scripts deploy .github Makefile`): each one now gets the stage, so each must work with it.
11. Measure, do not estimate: the bytes this patch added to the built `index.html` (compare `--no-stage` with the default build). Write the figure in `done/S80.md`: S81's core additions and this markup share the 12 KB core allowance of contracts section 7.

## Acceptance tests

* `tests/test_stage_page.py::test_the_stage_follows_the_hero_in_the_default_build` (section ids in page order: `top`, `stage`, then the rest).
* `::test_the_menu_has_watch_first_and_the_hero_has_both_links` (first nav item links `#stage`; the hero holds `#stage`, `#tour` and `#quickstart`).
* `::test_the_tour_heading_is_renamed_and_its_twelve_steps_are_intact` (take the step count from the tour data file the tour tests already use, not from a literal).
* `::test_a_build_without_the_stage_is_the_old_page` (`--no-stage`: no `id="stage"`, no leftover `{{`, the hero links only the tour, the dist list is the old one).
* `::test_the_shell_is_inert_without_script` (the frame has `hidden`, a `<noscript>` and a link to `#tour` exist, no `style=`, no inline `<script>`).
* `::test_the_data_attributes_name_files_the_build_ships` (each of the six `data-*` addresses is a file in `dist`; `data-blob` equals the repo address plus `/blob/main/`).
* `::test_the_shell_label_equals_the_script_label` (`#stg-label` text equals `ui.replay_label` in `data/stage_script.json`).
* `::test_the_page_loads_only_the_three_scripts` (`app.js`, `tour.js`, `stage-loader.js`).
* `::test_the_stage_has_no_nested_section_and_every_button_is_typed_and_named`.
* Existing and changed: `tests/test_site_html.py`, `tests/test_site_build.py`, `tests/test_site_offline.py`, `tests/test_site_plots.py`, `tests/test_tour_static.py` and `tests/test_stage_static.py` all pass on the default build.

## Run

```
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist-old --repo-url https://github.com/Unavailable4u/Tool-Forge --no-stage
python -m http.server -d /tmp/dist 8000   # open http://localhost:8000 (not file://)
pytest tests/test_stage_page.py tests/test_stage_static.py tests/test_site_build.py tests/test_site_html.py tests/test_tour_static.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `test_plain_language_rules_hold` needs "Take the 2-minute tour", `href="#tour"` and `href="#quickstart"` between `id="top"` and `id="problem"`, and `test_tour_static.py::test_the_hero_still_leads_to_the_tour_and_the_feature_is_claimed` needs `href="#tour">Take the 2-minute tour</a>`. Keep that link text and href exactly.
* `test_every_section_names_itself_and_opens_with_a_summary` finds sections with a non-greedy regex, so one nested `<section>` in the shell breaks it. It also wants a heading inside the section named by `aria-labelledby` and `class="summary"`.
* Every `<button>` in the built page needs `type="button"` and an accessible name (an existing test).
* `test_site_offline.py` scans every built file for `http://` and `https://`. The repository address in `data-blob` is on its list. Nothing else with an address may be added.
* This patch makes the default build include the stage, so `pages.yml` (it runs `python scripts/build_site.py --release` with no stage flag) will publish it from the next merge to the Pages branch, and `deploy/showcase.Dockerfile` will build it into the image. Merge into `stage`, not into the published branch, until S86 is done.
* The default build now needs `site/data/stage.json`. A build from a tree without it fails with S00's `SiteError`; that is intended.
* Without JavaScript the `#stg-start` button does nothing and the `<noscript>` text explains it. The loader is S00's file; do not edit it. If this looks confusing, say so in `done/S80.md` and let the person in charge decide.
* `docs/STAGE_CONTRACT.md` (S01's copy) and the contracts, sections 6 and 9, still describe `--with-stage`. Do not edit them; list the lines in `done/S80.md` so the person in charge can update the wording with a Decisions log entry.
* No core CSS here. If the shell looks unstyled in the default build before S22's CSS is loaded, that is correct: the stage styles arrive with the lazy `stage.css`.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] No hex colour, no `style=` attribute, no inline script and no web address other than the repository's (`data-blob`) was added to the page (R1, R2, R3, R5, R11).
- [ ] `done/S80.md` gives the bytes added to the built `index.html` (S81 needs them), the order of the hero buttons, and the lines of `docs/STAGE_CONTRACT.md` and the contracts that still say `--with-stage`.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S80.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S80`: `stage: S80 Page integration: stage becomes the default`. No `Co-Authored-By` line, no model name, no "generated by" line.
