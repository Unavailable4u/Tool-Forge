# S86: Release: Render and GitHub Pages

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 8 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S85 |
| Blocks | S90 |
| Parallel with | none |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`. If this file and the contracts disagree, say so in `done/S86.md`; do not pick one silently.

## Goal

Check that the stage reaches visitors: the showcase image builds with it, the server serves each stage file with the right type and headers, a second visit costs almost nothing, `/healthz` still answers, and GitHub Pages publishes it. Add a test that needs no Docker, and decide, with figures, whether any cache header should change (the default answer is no).

## Files

* Create:
  * `tests/test_showcase_stage.py`
* Edit (only if a change is chosen in step 6 or a check fails):
  * `deploy/**` (including `deploy/showcase.Dockerfile`)
  * `render.yaml`
  * `src/toolforge/showcase/app.py` (cache headers only)
* Read only:
  * `src/toolforge/showcase/app.py` (the Host and Origin guard, `SITE_TYPES`, `Cache-Control`, the ETag, gzip, the page CSP header, `/healthz`)
  * `tests/test_showcase.py` (`make_data`, `make_site`, `make_showcase`, `client_for`, `PORT`, and `test_a_second_visit_downloads_no_file_again` for the ETag and 304 pattern)
  * `tests/site_helpers.py` (`build_dist`), `.github/workflows/pages.yml`, `docs/RELEASE.md`

## Steps

1. Read `app.py` and `deploy/showcase.Dockerfile` first. The Dockerfile copies `scripts`, `site` and `docs` (not `demo/`) and builds with `--release --dashboard-url dashboard`; the server reads `site/dist` and serves a file whose suffix is in `SITE_TYPES` (`.html .css .js .json .svg .png .woff2 .txt`) with `Cache-Control: no-cache`, an ETag, gzip and the page CSP header; `/healthz` is exempt from the Host and Origin guard.
2. If Docker is available: `docker build -f deploy/showcase.Dockerfile -t toolforge-showcase .` and look inside the image: `site/dist` must hold `stage-loader.js`, `stage/stage.js`, `stage/stage.css`, `stage/scene.svg`, `data/stage.json` and `data/stage_script.json`. If Docker is not available, write "not run" in `done/S86.md`; do not skip silently.
3. Run it with `TOOLFORGE_SHOWCASE_PUBLIC_HOST=localhost:8080` (publish port 8080) and check with `curl -i`: `/healthz` answers `ok`; `/` contains `id="stage"`; `/dashboard` still answers; `/stage/stage.js` is `text/javascript`, `/stage/stage.css` is `text/css`, `/stage/scene.svg` is `image/svg+xml`, `/data/stage.json` is `application/json` (write the exact strings the server returns, including any charset).
4. Write `tests/test_showcase_stage.py` without Docker: build the real site with `build_dist`, serve it with `build_showcase(Settings(home=...), site=dist, port=PORT, data=make_data(tmp_path))` (use the helpers of `tests/test_showcase.py` the way it does, following the import style the existing tests use; do not edit that file), and assert: the content type of each stage file and of `/`; the page CSP header is present on `/` and equals the policy the code defines; `ETag` and a `304` on a repeat request for `stage/stage.js` and `data/stage.json`; `Cache-Control: no-cache` on both; gzip when the client sends `Accept-Encoding: gzip` and the decoded body equals the file; `/healthz` answers with a foreign `Host`; `/stage/../` and an encoded variant do not leave the site folder.
5. Add two small static checks to the same file: `deploy/showcase.Dockerfile` does not copy `demo/` and does not pass `--no-stage`; `.github/workflows/pages.yml` does not pass `--no-stage`.
6. Caching. Compare transfer sizes with `curl --compressed -w '%{size_download}\n' -o /dev/null -s <url>` for `/`, `/stage/stage.js`, `/stage/stage.css`, `/stage/scene.svg`, `/data/stage.json` and `/data/stage_script.json`, locally and (after the owner's deploy) on the real host. The files are not hash named, so long caching is wrong: a stale `stage.js` next to a new `stage.json` falls back to the written tour but looks broken. Leave the headers as they are. If the figures make a change worth it, the most you may do is `max-age=300` for `/stage/` files, with a test that `data/` stays `no-cache`; put the figures and your reasoning in `done/S86.md` and let the person in charge decide before you edit `app.py`.
7. The live checks on Render and on GitHub Pages need the owner's deploy and are done by the person in charge. Put the exact commands (steps 3 and 6 with the real host) in `done/S86.md` under "to run after the deploy", with a result column to fill in. A session without network writes "not run", never a guess.
8. No version bump and no tag: the owner decides, `docs/RELEASE.md`.

## Acceptance tests

* `tests/test_showcase_stage.py::test_the_stage_files_are_served_with_the_right_types`.
* `::test_the_page_carries_the_content_security_policy_header`.
* `::test_a_second_visit_gets_a_304_for_the_stage_files`.
* `::test_the_stage_files_are_gzipped_and_decode_to_the_same_bytes`.
* `::test_healthz_answers_with_a_foreign_host`.
* `::test_paths_cannot_leave_the_site_folder`.
* `::test_no_long_caching_and_data_stays_no_cache`.
* `::test_the_dockerfile_and_the_pages_workflow_keep_the_stage_on`.
* By hand (recorded in `done/S86.md`): the image contents, the curl results, the size comparison.

## Run

```
docker build -f deploy/showcase.Dockerfile -t toolforge-showcase .
docker run --rm -p 8080:8080 -e TOOLFORGE_SHOWCASE_PUBLIC_HOST=localhost:8080 toolforge-showcase
curl -i localhost:8080/healthz
curl --compressed -w '%{size_download}\n' -o /dev/null -s localhost:8080/stage/stage.js
pytest tests/test_showcase_stage.py tests/test_showcase.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* The container port and the environment variable names above come from the handoff notes. Read the Dockerfile and `app.py` for the real ones before you run anything.
* `/healthz` is the only path exempt from the Host and Origin guard. A check that sends a foreign `Host` to any other path should be refused; test both.
* Do not add long caching, and do not add a hash to file names here: the build and the loader (S00) expect the plain names.
* The Docker build has no `demo/`. If anything in the site build reaches for it, the image build fails; that is a bug in the build, report it (S14 owns it).
* Never write a secret, a token or the real host's private details into `done/S86.md`.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] `done/S86.md` records what was run (image contents, curl results, size comparison), what was "not run", and the commands to repeat after the owner's deploy, with a result column. No version bump, no tag.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S86.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S86`: `stage: S86 Release: Render and GitHub Pages`. No `Co-Authored-By` line, no model name, no "generated by" line.
