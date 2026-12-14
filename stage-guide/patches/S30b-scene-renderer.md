# S30b: Scene renderer: parts, highlights

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 3 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S23 S30a |
| Blocks | S30c S31 S60 S61a S64 |
| Parallel with | S14 S40a S50a S63 S70 S71 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S30b.md`; do not pick one silently.

## Goal

Write the scene renderer: fetch the scene file as text, parse it, put it in the page, and set one state class on each part from the state. This is the only part that creates the SVG that the other parts draw on.

## Files

* Create:
  * `site/src/stage/js/30-scene.js`
  * `tests/test_stage_scene.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage/assets/scene.svg` (S30a)
  * `site/src/tour.js` (how the tour draws into its picture)

## Steps

1. Create `30-scene.js`, namespace `scene`, API `mount(container, ctx)` that returns `{ render, destroy, ready }`. `ready` is a promise that resolves once `ctx.sceneSvg` is set (S23 awaits it).
2. Fetch the scene as text. The address is `ctx.config.scene` (S23 puts the `data-scene` attribute there), held in a variable. Parse with `new DOMParser().parseFromString(text, "image/svg+xml")`; if there is a `parsererror`, or the root is not `svg`, or an id of contracts section 3 is missing, fail (S23 shows the fallback). Import the root with `document.importNode(root, true)` and append it to `container`. Set `ctx.sceneSvg` to that element.
3. Never write the SVG namespace address in this file: when you need a new SVG element (the others do too), use `ctx.sceneSvg.ownerDocument.createElementNS(ctx.sceneSvg.namespaceURI, tag)` (correction 6, rule R11). Expose a small helper `scene.el(ctx, tag, attrs)` for the other parts.
4. `render(state, prev)`: for each part id in `state.parts`, `stg-<part>`; for each gate `G1` to `G7`, `stg-gate-<G>`; for `room`, `stg-room`; for the three decoys, `stg-decoy-<n>`. Remove every `is-*` class of the first group (idle, active, working, passed, failed, skipped, pending) and add exactly one. Gates: `state.gates[G].state` to a class and, for `working`, set `--stg-progress` with `style.setProperty`. Room: `is-open` while `state.room.open`; decoy n gets `is-alarm` when `n <= state.room.reads_shown`. Shelf slots get `is-active` for each entry of `state.shelf`. Only touch the DOM when the value changed from `prev`.
5. Glyphs: for a gate that is `passed`, `failed` or `skipped`, fill its `.stg-glyph` group with a path built from the same shapes the dashboard uses (tick `M-12 1 l8 8 l16 -18`, cross `M-10 -10 l20 20 M10 -10 l-20 20`, skipped hatch `M-12 -8 l9 8 l-9 8 M2 -8 l9 8 l-9 8`; see `viz.js`), created through `scene.el`; clear it otherwise. Add a `<title>` child with the state word to each station ("G3: passed").
6. `destroy()` removes the SVG and clears `ctx.sceneSvg`.

## Acceptance tests

* `tests/test_stage_scene.py::test_mount_parses_the_scene_and_sets_sceneSvg` (the DOM stand-in needs a `DOMParser` stub; S01's helper provides one that reads a small fixture SVG).
* `::test_a_parser_error_or_a_missing_id_fails`.
* `::test_each_part_has_exactly_one_state_class` after a sequence of states.
* `::test_gate_classes_follow_the_state` pending, working, passed, failed, skipped.
* `::test_decoys_light_up_as_reads_are_shown` 0, 1, 2, 3.
* `::test_glyphs_are_made_with_the_scene_namespace` the created elements carry the namespace of the parsed root.
* `::test_the_source_has_no_namespace_address_and_no_innerhtml`.
* `::test_unchanged_values_do_not_touch_the_dom` count of `setAttribute` calls on a second identical render is 0.

## Run

```
pytest tests/test_stage_scene.py tests/test_stage_static.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `fetch(` is allowed here with a variable address (S00's test). A string literal fails it.
* No SVG namespace address (correction 6): use `namespaceURI` of the parsed root.
* `DOMParser` runs no script, but the scene must still be checked for `<script>`: refuse the file if one is found.
* At most one state class from the first group per part (contracts section 3); remove the others before you add.
* Reduced motion changes nothing here: classes are set at once and CSS decides whether anything moves.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S30b.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S30b`: `stage: S30b Scene renderer: parts, highlights`. No `Co-Authored-By` line, no model name, no "generated by" line.
