# S82: Accessibility pass

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 7 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S80 |
| Blocks | S84 |
| Parallel with | S81 S83 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S82.md`; do not pick one silently.

## Goal

Make the stage usable without sight of the picture and without a mouse: one quiet live region with a clear policy, a description of the scene that follows the story, a focus order that equals the reading order, a name and a state on every control, text and outline colours that pass the contrast checks in both themes, a forced-colours mode, and touch targets of a sensible size. This patch checks what the parts do and fixes the gaps; it does not redesign them.

## Files

* Create:
  * `site/src/stage/css/95-a11y.css`
  * `tests/test_stage_a11y.py`
* Edit (accessibility changes only, nothing else in these files):
  * `site/src/stage/js/30-scene.js`
  * `site/src/stage/js/31-gates.js`
  * `site/src/stage/js/60-operator.js`
  * `site/src/stage/js/70-controls.js`
  * `site/src/stage/js/71-narration.js`
  * `site/src/stage/js/90-boot.js`
  * `site/src/stage/css/00-tokens.css` (token contrast only; the indigo hex lines stay the only hex values)
* Read only:
  * `01-CONTRACTS.md` sections 1 (R6, R7, R8), 3, 4 and 4b; `02-STYLE-AND-MOTION.md`
  * `tests/test_site_html.py` (`_ratio`, `_tokens`, `_themes`: copy the approach, `test_text_colours_meet_aa_contrast`) and `tests/test_stage_css.py` (S22)
  * `site/src/stage/js/*.js` and `css/*.css` of the other parts, `site/src/stage/assets/scene.svg` (ids `stg-title`, `stg-desc`)
  * `site/src/stage_script.json` (S12): use `ctx.script.ui`; if a sentence you need is missing, list it in `done/S82.md`, do not edit the script

## Steps

1. Audit first. Write the Node test helpers of `tests/test_stage_a11y.py` before any fix: mount every part present with the illustrative fixture and the stand-in, and list every interactive element (`button`, `input`, `a`, `[role=tab]`, `[tabindex]`) with its name, role and state attributes, every `aria-live` and `role=log|status|alert`, and every `tabindex`. Put the findings in `done/S82.md`, then fix them in the files above.
2. Live-region policy. One polite region exists, `#stg-live`, written only through `ctx.speak`. It speaks: the narration of a beat once (S71 already does; keep its rule of silence above 1x), the operator wait (in `60-operator.js`, once when `waiting` turns true, text `ui.promote_hint`), an act change (in `70-controls.js`, when `mount` runs with the `refocus` flag, text `ui.controls.act_n` with `{n}` and `{title}`), and the end of the act (in `90-boot.js`, on the clock's `end` event, the same status word the status line shows). It never speaks a ledger row, a chat bubble or a tick. In `90-boot.js` make `speak` ignore a text equal to the last one and let the newest text win. Every `role="log"` (chat, ledger) keeps `aria-live="off"`.
3. The picture's description. The scene root is one image for assistive technology. In `30-scene.js` make sure the root has `role="img"` and `aria-labelledby="stg-title stg-desc"`. In `90-boot.js`, after every render and guarded by `try/catch` (and by a check that `ns.narration && ns.narration.textFor` exists), set the text of `#stg-desc` to `narration.textFor(ctx, state, ctx.mode)` and the text of `#stg-title` to the title S30a wrote (remember it at mount) followed by `ui.controls.beat_of` with `{i}` and `{n}`. Use `textContent` only; touch the nodes only when the text changed. The gate strip (S31) is the accessible detail of the gates, so the stations inside the scene stay presentational.
4. Focus order equals reading order. No positive `tabindex` anywhere (only `0` and `-1`), no `tabindex` on the scene or its parts, roving `tabindex` in every tab list (S70), and the order of the containers in the built page is the order a person reads them (S80). Do not use CSS `order` or `*-reverse` to change it. If `css/10-layout.css` (S22) does, do not edit it: fix it in `95-a11y.css` if a few lines are enough, otherwise list it in `done/S82.md`.
5. Names and states. Every control has a name (text, or `aria-label` from `ctx.script.ui`) and, where it has a state, the right attribute: `aria-pressed` (speed, mode), `aria-selected` (tabs), `aria-expanded` and `aria-controls` (terms), `aria-disabled` (Back, Next, Play under reduced motion), `aria-valuetext` (scrubber). The gate cells say "Gate G3: passed" in words (S31). Fix only what the audit found.
6. Contrast, tests and fixes. In `tests/test_stage_a11y.py` resolve the stage tokens (follow `var(--x)` aliases through `00-tokens.css` and the site's `styles.css`, as `_tokens` does) in the light theme, the dark theme and inside `.room`, and check: text tokens (`--stg-ink`, `--stg-dim`, and each colour used for words: pass, fail, warn, indigo, accent) reach 4.5:1 on `--stg-surface`, the band and the room surfaces; outline colours (indigo, pass, fail, warn) reach 3:1 on the surfaces they sit on. Fix a failing token by pointing its alias at another existing site token, never by adding a hex line.
7. Forced colours. In `95-a11y.css` add `@media (forced-colors: active)` with system colours only (`CanvasText`, `Canvas`, `Highlight`, `ButtonText`, `GrayText`, `LinkText`). States must survive without any fill: working is a dashed outline, passed a solid one, failed a double or heavy one, skipped a dotted one, each also carrying its word and glyph. Do not set `forced-color-adjust: none`.
8. Focus and targets. In `95-a11y.css`: `#stage :focus-visible` gets a 2 px outline with an offset, made of tokens; every button, tab, `input` and `summary` inside `#stage` is at least 24 by 24 CSS px (`min-block-size` and `min-inline-size`); the transport buttons of `#stg-controls` are at least 44 px. No hover-only information.
9. Reduced motion, the JS path. Under `reducedMotion: true`: Play is `aria-disabled` and does nothing, the clock never schedules a frame, `Next` applies a whole beat, no part schedules its own animation. Test it with the stand-in by replacing `window.requestAnimationFrame` with a counter in the test script (the stand-in's `document.stats` does not count frames).
10. Do not claim a conformance level anywhere. Say what the tests check. A real screen-reader and keyboard pass in a browser is S84's job and the owner's manual check; say in `done/S82.md` that it was not done here. If a skip link would help, name the `ui` string it needs (S12 owns the script) and leave it out.

## Acceptance tests

* `tests/test_stage_a11y.py::test_every_interactive_element_has_a_name_and_the_right_state_attribute`.
* `::test_there_is_one_polite_region_and_every_log_is_aria_live_off`.
* `::test_speak_ignores_repeats_and_the_policy_speaks_operator_act_and_end_but_never_a_ledger_row`.
* `::test_the_scene_root_is_an_image_with_title_and_description_and_the_description_follows_the_beat`.
* `::test_no_positive_tabindex_and_no_css_reordering_in_the_stage`.
* `::test_text_tokens_meet_4_5_to_1_and_outline_tokens_3_to_1_in_every_theme_and_in_room`.
* `::test_forced_colours_block_uses_system_colours_only_and_keeps_state_shapes`.
* `::test_focus_ring_and_minimum_target_sizes_are_declared` (24 px, 44 px for the transport).
* `::test_reduced_motion_schedules_no_frames_and_next_applies_a_whole_beat`.
* `::test_the_edited_files_still_set_text_only_with_textcontent_and_use_no_timers`.

## Run

```
pytest tests/test_stage_a11y.py tests/test_stage_css.py tests/test_stage_controls.py tests/test_stage_narration.py tests/test_stage_operator.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* Two live regions that both speak make a stage that talks over itself. Keep one, and keep `role="log"` panes at `aria-live="off"`.
* Updating `#stg-desc` on every tick at 60 frames a second wastes work and can make readers chatter. Update only when the text changed.
* `role="img"` hides what is inside it from assistive technology, which is why the gate strip and the panes carry the real content.
* An alias that points at a token that passes in one theme can fail in `.room`. Test all three.
* Colours in forced-colours mode are the user's. A state drawn only by a fill vanishes there; the word and the outline style are what remain (R7).
* The edits to the six JS files are small, named and tested. If one of them needs a rewrite, stop and write `done/S82.md` with a proposed split.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] `done/S82.md` lists what the audit found, what was fixed, what was left over (a skip link needs a `ui` string) and says that no manual screen-reader pass was made here.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S82.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S82`: `stage: S82 Accessibility pass`. No `Co-Authored-By` line, no model name, no "generated by" line.
