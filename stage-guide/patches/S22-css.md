# S22: CSS tokens, layout, reduced motion

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 1 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S00 |
| Blocks | S23 |
| Parallel with | S10 S12 S20 S21 S30a |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S22.md`; do not pick one silently.

## Goal

Write the stage's three style files: tokens (aliases of the site's colours plus the one new indigo), the layout (three columns on desktop, tabs on a phone) and the motion (keyframes with a reduced-motion override), and the tests that keep them honest.

## Files

* Create:
  * `site/src/stage/css/00-tokens.css`
  * `site/src/stage/css/10-layout.css`
  * `site/src/stage/css/90-motion.css`
  * `tests/test_stage_css.py`
* Edit:
  * none
* Read only:
  * `02-STYLE-AND-MOTION.md`
  * `01-CONTRACTS.md` sections 3 (container ids and state classes) and 7
  * `site/src/styles.css` (top 75 lines: the tokens; `.room` at line 704; the reduced-motion block at line 1443)
  * `site/src/tour.css` (how the tour styles inside `.room`)
  * `tests/test_site_html.py::test_text_colours_meet_aa_contrast` (`_ratio`, `_tokens`, `_themes` to copy the approach from)

## Steps

1. `00-tokens.css`: define `--stg-indigo` as the **only** hex lines: `#stage { --stg-indigo: #24307a; }`, and `#a3b0ff` for `:root[data-theme="dark"] #stage`, for `:root:not([data-theme="light"]) #stage` inside `@media (prefers-color-scheme: dark)`, and for `#stage.room` (the stage sits in a `.room` band, so the `.room` value is what people see; make that rule the last, so it wins). Then aliases only: `--stg-pass: var(--pass)`, `--stg-fail: var(--fail)`, `--stg-warn: var(--warn)` (ochre), `--stg-line: var(--line)`, `--stg-ink: var(--fg)`, `--stg-dim: var(--muted)`, `--stg-surface: var(--surface)`, `--stg-accent: var(--accent)`, `--stg-radius`, `--stg-gap`, `--stg-pane-h: 720px`.
2. `10-layout.css`: `#stg-frame` is a grid. At 1100 px and up: three columns 28% / 44% / 28%; chat on the left (`#stg-pane-chat`, scrolls), scene (`#stg-scene`) with the gate strip (`#stg-gates`) below it in the middle, the right column holds seven panes as tabs (ledger, Blast Radius, code, operator, tamper, session, reuse), of which exactly one shows at a time: the one named by the `data-pane` attribute of `#stg-frame` (`#stg-frame[data-pane="blast"] #stg-pane-blast` is shown, the others are `display: none`; no attribute means `ledger`); the narration pane `#stg-pane-notes` sits under the gate strip in the middle column; the transport (`#stg-controls`) spans the bottom; label and badge at the top; the frame is at most 720 px tall and nothing scrolls except chat and ledger. From 760 to 1099 px: two columns. Under 760 px: scene on top, sticky, 42 vh; the panes become tabs below (Chat, Ledger, Notes) selected by a `data-tab` attribute on `#stg-frame` that S70 sets (`chat` is the default; `ledger` shows the right-column pane chosen by `data-pane`; `notes` shows `#stg-pane-notes`); S83 owns the rest of the phone rules in `css/96-mobile.css`; the transport is fixed to the bottom of the frame. Use the site's type tokens (`var(--sans)`, `var(--serif)`, `var(--mono)`).
3. State classes of contracts section 3 get their looks here: `is-working` dashed indigo outline, `is-passed` solid forest outline, `is-failed` heavy outline, `is-skipped` hatched fill (a `repeating-linear-gradient`, no `url(`), `is-pending` thin outline, `is-dim`, `is-open`, `is-alarm`. Meaning never by colour alone (R7): each state also has a shape, set by the part that draws it.
4. `90-motion.css`: the keyframes of the motion table in `02-STYLE-AND-MOTION.md` (gate pulse 1.3 s loop, tick and cross draw with `stroke-dashoffset`, shake 4 px twice, hatch fade, wall draw, decoy burst, desk slide, ledger line slide, tamper flash, wave 3.6 s). Transform and opacity only for movement. Wrap every animation use in `@media (prefers-reduced-motion: no-preference)` or override it to `animation: none; transition: none` inside `@media (prefers-reduced-motion: reduce)`, which also allows a 100 ms fade.
5. Write `tests/test_stage_css.py` (below). Tokens are read from the three files, light and dark blocks parsed like `_themes()` does for the site.

## Acceptance tests

* `tests/test_stage_css.py::test_indigo_meets_aa_in_every_theme` light `#24307a` on `bg`, `band`, `surface` of the light theme at 4.5:1 or more; dark `#a3b0ff` on the dark theme's `bg`, `band`, `surface` and on `room`, `room-2`, `room-3`.
* `::test_the_only_hex_values_are_the_indigo_lines` over the three files.
* `::test_no_url_import_or_external_font`.
* `::test_every_keyframes_is_stopped_under_reduced_motion` each `@keyframes` name is referenced only inside a `no-preference` block or has a `reduce` override that sets `animation: none`.
* `::test_movement_uses_transform_and_opacity` no keyframe animates `width`, `height`, `top` or `left`.
* `::test_the_layout_has_the_two_breakpoints` rules at `min-width: 1100px` and `max-width: 759px`.
* `::test_every_state_class_has_a_rule` the ten classes of contracts section 3.
* `::test_selectors_stay_inside_the_stage` every selector starts with `#stage`, `#stg-` or `.stg-` (no leaking into the site).

## Run

```
pytest tests/test_stage_css.py tests/test_stage_static.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
python -m http.server -d /tmp/dist 8000   # then open http://localhost:8000 (not file://)
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* The site has no indigo token (only the dashboard has `--work`). Do not borrow the dashboard's; define `--stg-indigo` here (correction 16).
* `#stage` carries `.room`, which redefines `--bg`, `--fg` and friends. Your tokens must alias the *redefined* ones, which they do when they are declared on `#stage` (not on `:root`).
* `S00`'s static test allows a hex only on `--stg-indigo` lines of `00-tokens.css`. A second hex anywhere fails it.
* Keep the layout free of fixed pixel widths for text; the phone width is 360 px.
* A keyframe with no reduced-motion override is a failing test and a real accessibility problem.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S22.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S22`: `stage: S22 CSS tokens, layout, reduced motion`. No `Co-Authored-By` line, no model name, no "generated by" line.
