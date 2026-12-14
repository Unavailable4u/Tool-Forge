# S00: Scaffold, lazy loader, budgets

| | |
| --- | --- |
| Track | Phase 0 (foundation) |
| Wave | 0 |
| Size | M (about 400 changed lines or fewer) |
| Needs | none |
| Blocks | S01 S22 |
| Parallel with | none |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S00.md`; do not pick one silently.

## Goal

Make room for the stage without touching the core page's budget. Add a `--with-stage` build flag (off by default, so today's build stays byte for byte the same), a tiny lazy loader, the empty shell of the stage section with every container id, a separate 350 KB budget, and the guard tests that every later patch must keep green.

## Files

* Create:
  * `site/src/stage-loader.js` (at most 2.5 KB)
  * `site/src/partials/stage.html` (the shell: section `#stage`, every container id from contracts section 3, noscript fallback pointing to `#tour`)
  * `site/src/stage/css/.gitkeep`, `site/src/stage/js/.gitkeep`, `site/src/stage/assets/.gitkeep`
  * `tests/test_stage_static.py`
* Edit:
  * `scripts/build_site.py`
  * `site/src/index.html` (two inline placeholders only)
  * `tests/site_helpers.py` (`build_dist` takes `with_stage`; new `core_size` and `stage_size`)
  * `tests/test_site_offline.py` (only `test_the_whole_site_fits_the_size_budget`)
  * `tests/test_site_build.py` (only `test_the_site_is_small`)
  * `tests/test_site_plots.py` (only the size line of `test_plots_need_no_script_and_load_nothing`)
  * `docs/SITE.md` (a short note: two budgets, why, how to build with the stage)
* Read only:
  * `01-CONTRACTS.md` sections 1, 6, 7, 11
  * `scripts/build_site.py`: `expand`, `Context`, `build`, `main`
  * `tests/test_site_build.py::test_the_build_writes_the_expected_files_and_leaves_no_placeholder`

## Steps

1. Read `build_site.py`. Placeholders are `{{name}}` filled from `values` (a dict that `Context` keeps by reference) and `{{partial:name}}` includes. The last check in `build` raises `SiteError` when a built `.html`, `.css`, `.js`, `.json` or `.svg` still holds `{{`.
2. Add `with_stage: bool = False` and `stage_data: Path | None = None` (default `site/data/stage.json`) to `build(...)`, and `--with-stage` and `--stage-data` to `main()`. A missing stage data file with the flag on is a `SiteError`.
3. In `build`, after `ctx` exists, set `values["stage_section"]` to the expanded text of `partials/stage.html` and `values["stage_script"]` to `<script src="stage-loader.js" defer></script>` when the flag is on, and to the empty string when it is off.
4. In `site/src/index.html` append `{{stage_section}}` to the end of the existing `{{partial:hero}}` line, and `{{stage_script}}` to the end of the `<script src="tour.js" defer></script>` line. Appended inline, an empty value leaves the file byte for byte as it is today. Do not put either on a line of its own.
5. With the flag on: concatenate `site/src/stage/css/*.css` in filename order into `dist/stage/stage.css` and `site/src/stage/js/*.js` into `dist/stage/stage.js` (a newline between files; both files exist even when the folders hold only `.gitkeep`); copy `site/src/stage/assets/*` (not `.gitkeep`) into `dist/stage/`; copy `site/src/stage-loader.js` to `dist/stage-loader.js`; copy the stage data file to `dist/data/stage.json` and `site/src/stage_script.json` to `dist/data/stage_script.json` (when that file does not exist yet, skip it and warn). Copy the committed data; never regenerate it (section 11).
6. Exempt `data/stage.json` from the final `{{` check in `build`, by name, and nothing else.
7. Write `site/src/stage-loader.js`: an IIFE, no `fetch`, no storage, no address. It finds `#stage`, and when the section is within one screen (an `IntersectionObserver` with `rootMargin` of `100%` vertically) or `#stg-start` is pressed, it adds `<link rel="stylesheet" href=data-css>` and `<script src=data-js>`; on the script's `load` it calls `window.ToolForgeStage.boot.start(section)`; on any error, or when `boot.start` is missing, it un-hides `#stg-fallback`. Without `IntersectionObserver` it waits for the button. It runs once.
8. Write the shell `partials/stage.html`: `<section id="stage" class="section room" aria-labelledby="stage-title" data-css="stage/stage.css" data-js="stage/stage.js" data-stage="data/stage.json" data-script="data/stage_script.json" data-scene="stage/scene.svg" data-glossary="data/glossary.json">` with a heading, one sentence, the `#stg-start` button, `#stg-fallback` (hidden, written text and a link to `#tour`), a `<noscript>` pointing to `#tour`, and an empty element for every container id in contracts section 3 (exactly once each). `#stg-frame` carries the `hidden` attribute (boot removes it after the first successful render, S23).
9. In `tests/site_helpers.py` add `core_size(dist)` (all files except `stage/**`, `data/stage*.json` and `social.png`) and `stage_size(dist)` (`stage/**` plus `data/stage*.json`), and let `build_dist(..., with_stage=False)` pass the flag through. Change the three size assertions to `core_size(dist) < 400 * 1024` (the plots test used to sum every file, so keep its meaning: no `social.png`, no stage files). Keep the `styles.css < 40 KB` and `app.js < 12 KB` lines.
10. Write `tests/test_stage_static.py` (below). It builds once with the flag, as a module fixture.
11. Add the note to `docs/SITE.md`: the two budgets, that 400 KB is the project's own guard (commit a00607a), and the build command with `--with-stage`.

## Acceptance tests

* `tests/test_stage_static.py::test_the_default_build_is_byte_identical` builds without the flag and compares every file's SHA-256 with a build made from a copy of `site/` where the two placeholders and the stage files are removed.
* `::test_the_flag_adds_exactly_the_stage_files` lists the new files (`stage-loader.js`, `stage/stage.css`, `stage/stage.js`, `data/stage.json`; `stage_script.json` when present) and finds nothing else new.
* `::test_the_core_stays_under_400_kb_and_the_stage_under_350_kb` uses `core_size` and `stage_size`.
* `::test_the_loader_is_small_and_quiet` loader at most 2500 bytes, no `fetch(`, no `localStorage`, no `http`.
* `::test_every_container_id_exists_once` all ids of contracts section 3 appear exactly once in the built `index.html`, and no id is both a container and an SVG part id.
* `::test_banned_strings_are_absent_from_stage_js` no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function`, `setTimeout(` with a string, `Math.random`, `Date.now`, `navigator.sendBeacon`, `XMLHttpRequest`, `WebSocket`, `EventSource`, `document.cookie`, `http://`, `https://`.
* `::test_fetch_is_only_in_boot_and_scene` `fetch(` appears only in `90-boot.js` and `30-scene.js`, and its first argument is a variable, not a string literal.
* `::test_stage_css_has_no_url_import_or_hex_outside_the_indigo_lines` no `url(`, no `@import`; a hex colour is allowed only on a `--stg-indigo` line of `00-tokens.css`.
* `::test_only_the_allowed_storage_keys` any `localStorage` key string is one of `toolforge-tour-mode`, `toolforge-stage-speed`, `toolforge-stage-pause-operator`.
* `tests/test_site_build.py::test_the_site_is_small`, `tests/test_site_offline.py::test_the_whole_site_fits_the_size_budget` and `tests/test_site_plots.py::test_plots_need_no_script_and_load_nothing` pass on the default build.
* `tests/test_site_build.py::test_the_build_writes_the_expected_files_and_leaves_no_placeholder` still passes unchanged (the default build has the same files).

## Run

```
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_stage_static.py tests/test_site_build.py tests/test_site_offline.py tests/test_site_plots.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* **Three** tests hold the 400 KB number (correction 1). Search for `400 * 1024` in `tests/` before you finish.
* Byte-identical means the placeholder shares a line with existing text. A placeholder on its own line leaves an empty line behind and changes the file.
* `values` must reach `expand` through `Context`; check that `Context` keeps the same dict object before you add keys after it is made.
* An unfilled `{{stage_section}}` raises `unknown placeholder` in `expand`, so the key must exist in `values` even when the flag is off.
* The stage CSS and JS folders are empty at this point. The build must still write both output files (empty is fine) so the loader never meets a 404 in a half-built branch.
* The Docker build does not copy `demo/`. Nothing here may import from `demo/`.
* `test_site_build.py` pins the exact dist file list for the default build. It must not change in this patch (S80 changes it when the default flips).

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S00.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S00`: `stage: S00 Scaffold, lazy loader, budgets`. No `Co-Authored-By` line, no model name, no "generated by" line.
