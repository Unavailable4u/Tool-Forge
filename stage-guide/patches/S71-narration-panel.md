# S71: Narration panel, Simple and Technical

| | |
| --- | --- |
| Track | Track C (controls) |
| Wave | 3 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S12 S23 |
| Blocks | S80 |
| Parallel with | S14 S30b S40a S50a S63 S70 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S71.md`; do not pick one silently.


## Goal

Say in words what the stage is doing, one beat at a time: the Simple or Technical text of the current beat, the glossary terms it uses as buttons, the real time of the beat and how long it is shown (H5), and one polite announcement for people who cannot see the picture. The text is the author's (`stage_script.json`); this part only chooses, fills and shows it.

## Files

* Create:
  * `site/src/stage/js/71-narration.js`
  * `site/src/stage/css/71-narration.css`
  * `tests/test_stage_narration.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` section 2 (narration keys, the script file, `terms`), sections 4b and 6 (`textFor`, `data-blob`), H5 and H6
  * `site/src/stage_script.json` (S12) and `site/src/glossary.json` (shared terms; never edited)
  * `site/src/tour.js` (`MARKUP`, `renderCaption`, `toggleTerm`: the grammar and the behaviour to copy)
  * `site/src/stage_illustrative.json`, `tests/stage_helpers.py`

## Steps

1. Create `71-narration.js`, namespace `narration`, `mount(container, ctx)` for `stg-pane-notes`, returning `{ render(state, prev), destroy() }`. Export the pure `textFor(ctx, state, mode)` of contracts 4b (plain text, no markers) and the helpers it uses: `parse(text)` (the tour's grammar, `/\[\[([a-z_]+)(?:\|([^\]]+))?\]\]|`([^`]+)`/g`), `fill(text, slots)` and `slotsFor(ctx, state, beat)`.
2. Which beat. At `state.t_ms === 0` show the intro of the act (`keys["act.intro." + ctx.actId]`). Otherwise the beat is `ctx.timeline.beats[state.beat_index]` and its key is `beat.narration`. A missing key shows nothing and never throws.
3. Slots, and only these three. `{tool}`: `beat.tool`, else `state.blast.current` for a G6 gate beat, else `state.code.tool`, else `ui.this_tool`. `{gate}`: `beat.gate`, else `state.stamp.gate` for a rejected lifecycle beat. `{n}`: the beat's `count` (decoy), else `room.decoy_reads`, else `step`, else `result_bytes`, else `result_chars`. An unknown slot name is left as it is and a test fails (the script may only use the three).
4. Structure: a heading (`ui.notes_title`); the mode group (`role="group"`, two buttons `ui.mode_simple` and `ui.mode_technical`, `aria-pressed`, a press calls `ctx.setMode(mode)`); a paragraph with the text; a definition panel (`id="stg-term-panel"`, hidden) for the open term; the timing line; the document line. Build the text as nodes: plain text as text nodes, `[[id]]` and `[[id|label]]` as `<button type="button" data-term>` (when the id is in `ctx.script.terms` or `ctx.glossary`, otherwise plain text), `` `x` `` as `<code>`.
5. A term button toggles the panel (`aria-expanded`, `aria-controls="stg-term-panel"`). A stage-only term (a string in `ctx.script.terms`) shows its name and the string. A shared glossary term shows `term`, `plain` and `ui.in_the_shop` plus `analogy`. Changing beat closes the panel.
6. Timing (H5). For a beat with `duration_ms` (gate, run, result), show `ui.took_shown` with `{real}` as seconds with one decimal and `{shown}` as `show_ms` seconds with one decimal. Beats without a real duration show no timing line. Never print a figure that is not in the beat.
7. Document line. When `beat`'s key has `doc` and the page gives a base address (`document.getElementById("stage").getAttribute("data-blob")`, set by S80), show a link (`ui.read_more`, the path as its text) to the base plus the path with `rel="noopener noreferrer"` and `target="_blank"`. Without the attribute show the path as plain text. This file contains no address (R11).
8. Announcing. Call `ctx.speak(textFor(...))` once per beat change, but not while the clock is playing faster than 1x. When the clock pauses, holds or ends, speak the current beat once (use `ctx.clock.on("pause" | "hold" | "end", fn)`, and make the callbacks do nothing after `destroy`). Never announce on the first render.
9. `render` rewrites only when the beat, the mode or the open term changed. `71-narration.css` uses `--stg-*` tokens, the serif face for the text, the mono face for `code`; term buttons look like links with a dotted underline and a visible focus ring; a hidden panel takes no space.

## Acceptance tests

* `tests/test_stage_narration.py::test_text_comes_from_the_script_by_the_beats_narration_key`.
* `::test_slots_are_filled_from_the_beat_and_no_brace_is_left_for_any_beat_of_the_real_data` (skipped when `site/data/stage.json` is missing; run both modes for every beat of all four acts).
* `::test_the_intro_of_the_act_shows_at_time_zero`.
* `::test_the_toggle_calls_set_mode_and_marks_the_pressed_button`.
* `::test_terms_open_a_definition_from_the_stage_terms_or_the_glossary_and_an_unknown_term_is_plain_text`.
* `::test_beats_with_a_real_duration_show_the_took_shown_line_and_others_do_not`.
* `::test_the_announcement_is_once_per_beat_and_quiet_when_playing_fast`.
* `::test_the_document_link_needs_the_page_attribute_and_is_plain_text_without_it`.
* `::test_text_for_strips_markers_and_is_pure`.
* `::test_hostile_text_stays_text` (markup in a script string and in a beat field).
* `::test_the_module_has_no_address_no_innerhtml_and_no_timers`.

## Run

```
pytest tests/test_stage_narration.py tests/test_stage_script.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* The tour and the stage share one stored choice (`toolforge-tour-mode`), but each reads it only when it starts. A change in one section is not shown in the other until the page is reloaded. Say it in `done/S71.md`; do not add a second key (R4).
* `glossary.json` is not edited and no stage term goes into it (`tests/test_tour_captions.py` pins its term set).
* Do not describe the replay as a live run and do not say the agent is a model (A7, H8); the words come from the script, so the part has nothing of its own to say.
* A term button opens text; it is not a link, so Space and Enter must work and nothing may navigate.
* If a script text needs a slot the beat cannot fill, the fault is S12's text. Report it in `done/S71.md` with the key; do not edit `stage_script.json`.
* At 2x and 4x the live region would chatter. The rule in step 8 is the fix; keep it.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S71.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S71`: `stage: S71 Narration panel, Simple and Technical`. No `Co-Authored-By` line, no model name, no "generated by" line.
