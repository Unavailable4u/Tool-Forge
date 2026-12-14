# S30a: Scene SVG asset

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 1 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S01 |
| Blocks | S30b |
| Parallel with | S10 S12 S20 S21 S22 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S30a.md`; do not pick one silently.

## Goal

Draw the scene: one self-contained SVG with every part and id of the contract, three decoy slots, the wire, the seven gate stations, the ledger tape and the stamp. It is plain, labelled drawing with no script and no style attributes; the state classes and the motion come from CSS and JavaScript.

## Files

* Create:
  * `site/src/stage/assets/scene.svg` (at most 40 KB)
  * `tests/test_stage_scene_asset.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `site/src/assets/tour-stage.svg` (the tour's existing picture, for the look, not to reuse)
  * `site/src/assets/gates/` (the gate icons)

## Steps

1. Draw a `viewBox="0 0 800 520"` SVG with `role="img"`, a `<title>` ("ToolForge in one picture: an agent, the MCP wire, the server with seven gates, the sandbox room and the shelf") and a `<desc>` that explains it in two sentences. S82 will update the description per beat through the same two elements; give them the ids `stg-title` and `stg-desc`.
2. Add every id of contracts section 3 exactly once: `stg-user`, `stg-agent`, `stg-wire` (a group) with `stg-wire-path` (one `<path>` the packets will follow), `stg-server`, `stg-gate-G1` to `stg-gate-G7` (seven stations in a row inside the server, each a group with an outline `<rect>`, a label `<text>` "G1" to "G7" and an empty `<g class="stg-glyph">` for the tick, cross or hatch), `stg-room` (a dashed outline box under the server, with a padlock drawn from paths and the text "network: none"), `stg-decoy-1` to `stg-decoy-3` (three small key shapes inside the room), `stg-shelf` (a shelf with three empty slots), `stg-operator` (a desk and a small figure), `stg-ledger` (a tape: a row of ten empty blocks) and `stg-stamp` (an empty group at the centre).
3. Colours and strokes: use `class` names only (`stg-outline`, `stg-fill`, `stg-text`) and `fill="currentColor"` / `stroke="currentColor"`; no hex, no `style=""`, no `<style>` element (S22's CSS styles the classes; keep the class list in a comment at the top of the file).
4. Group the parts in reading order (user, agent, wire, server, room, shelf, operator, ledger, stamp) so the SVG reads sensibly with a screen reader. Give interactive-looking parts no `tabindex`.
5. No `<script>`, no `href`, no `url(`, no `xlink`, no `<image>`, no `<foreignObject>`, no web address other than the single `xmlns` of the root.
6. Write `tests/test_stage_scene_asset.py`; parse the file with `xml.etree.ElementTree`.
7. Look at it in a browser (build with `--with-stage` once S22 exists, or open the file directly) and check it at 360 px and 1100 px width.

## Acceptance tests

* `tests/test_stage_scene_asset.py::test_every_contract_id_exists_exactly_once` (the 13 groups of ids: user, agent, wire, wire-path, server, G1 to G7, room, three decoys, shelf, operator, ledger, stamp) and no duplicate id anywhere.
* `::test_it_has_a_title_and_a_description`.
* `::test_it_has_no_script_style_href_url_image_or_address` apart from the root `xmlns`.
* `::test_it_is_at_most_40_kb`.
* `::test_no_container_id_is_used_inside_the_svg` none of the `stg-pane-*` ids and none of `stg-frame`, `stg-scene`, `stg-gates`, `stg-controls`, `stg-live` appear in it.
* `::test_the_wire_path_is_a_single_path_with_a_d_attribute`.
* `::test_it_parses_as_well_formed_xml`.

## Run

```
pytest tests/test_stage_scene_asset.py tests/test_stage_static.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* `stg-ledger` and `stg-operator` are parts of this SVG; the page's panes are `stg-pane-ledger` and `stg-pane-operator` (correction 5). Do not reuse a pane id here.
* The offline test strips only `xmlns="http://www.w3.org/2000/svg"`. Any other address in the file fails the build (R11).
* No fonts are loaded by the SVG; it inherits the page's. Text sizes are in the SVG's own units.
* Keep the drawing readable at 360 px wide: labels of at least 12 SVG units, a minimum gap of 8 between stations.
* Leave glyph groups empty: the gate strip (S31) and the scene renderer (S30b) draw tick, cross and hatch from state.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S30a.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S30a`: `stage: S30a Scene SVG asset`. No `Co-Authored-By` line, no model name, no "generated by" line.
