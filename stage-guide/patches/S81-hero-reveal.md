# S81: Hero loop and scroll motion

| | |
| --- | --- |
| Track | Phase 3 (integration) |
| Wave | 7 |
| Size | S (about 150 changed lines or fewer) |
| Needs | S80 |
| Blocks | S84 |
| Parallel with | S82 S83 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S81.md`; do not pick one silently.

## Goal

Two small pieces of motion for the core page: the hero's picture loops quietly (a stamp pressing after step 2, on the cycle the hero already has) and the cards of the other sections fade in as they scroll into view. Both are optional polish: the page must be complete and readable without them, with motion switched off, with scripts off and in print.

## Files

* Create:
  * `tests/test_stage_reveal.py`
* Edit:
  * `site/src/styles.css`
  * `site/src/app.js`
* Read only:
  * `02-STYLE-AND-MOTION.md` (motion rules, reduced motion)
  * `site/src/partials/hero.html` (do not edit it: S80 owns it) and the hero rules and the `step-glow` keyframes in `styles.css`
  * `site/src/styles.css` (the reduced-motion block near line 1443, the print block, `.room`) and `site/src/app.js` (the one storage key `KEY`, how the `js` class is set)
  * `tests/test_site_build.py::test_the_site_is_small`, `tests/test_site_html.py`

## Steps

1. Look first. Find the existing 8 s `step-glow` cycle, the hero steps and the `.stamp` element, and note where the page already sets a `js` class on `<html>`. If the hero has no `.stamp`, say so in `done/S81.md` and skip the stamp; do not edit `hero.html`. If `app.js` does not set the `js` class, add that one line as the first statement and test it.
2. Hero loop, CSS only. Add a `stamp-press` keyframe on `.stamp` that uses only `opacity` and `transform`, runs once per 8 s cycle (the same `animation-duration` as `step-glow`) and lands just after step 2. No markup edit, no script. Put the `animation` use inside `@media (prefers-reduced-motion: no-preference)`, so under reduce the stamp simply shows in its final place (R6).
3. Reveal, script. In `app.js`, only when `"IntersectionObserver" in window`: select `.card, .gate, .feature` inside `section.section`, add the class `reveal` to each, observe them, and add `is-in` when one is at least 15 percent visible, then unobserve it. The class `reveal` is what the CSS keys on, so an element that appears later (the tour builds its own cards) is never hidden by a rule that nobody will undo. No timers, no storage, no `fetch(`, no new key.
4. Reveal, CSS. `.js .reveal:not(.is-in)` is hidden (`opacity: 0; transform: translateY(12px)`) and `.js .reveal.is-in` is shown with a 400 ms ease-out transition, both only inside `@media (prefers-reduced-motion: no-preference)`. A short stagger by `:nth-child` (at most three steps) is allowed. In `@media print` and in the reduced-motion block everything with `reveal` is shown at once (`opacity: 1; transform: none; transition: none`). Never animate `width`, `height`, `top` or `left`.
5. Nothing may stay hidden because the observer never fired. Elements already on screen at load are shown by the observer's first callback; an element inside a `display: none` region is not visible anyway; and with no `IntersectionObserver` nothing gets the `reveal` class.
6. Keep to the budget: add at most 12 KB to the core in total (CSS and script together, and counting the markup S80 reported in `done/S80.md`). The real headroom is about 15 KB in `styles.css` (24.6 KB now, limit 40) and about 8 KB in `app.js` (4.0 KB now, limit 12).
7. Write `tests/test_stage_reveal.py` (below). It reads the files; it needs no browser. Real scroll behaviour is S84's job.

## Acceptance tests

* `tests/test_stage_reveal.py::test_hiding_rules_exist_only_under_js_and_no_preference` (parse `styles.css`: every rule that sets `opacity: 0` for `.reveal` sits under `.js` and inside the `no-preference` block).
* `::test_reduced_motion_and_print_show_everything`.
* `::test_the_reveal_never_targets_a_bare_card_gate_or_feature` (the hiding selectors name `.reveal`, not `.card`, `.gate` or `.feature`).
* `::test_the_script_guards_the_observer_and_adds_the_marker_class` (`IntersectionObserver` is feature-checked; `reveal` and `is-in` appear).
* `::test_app_js_keeps_one_storage_key_and_no_banned_strings` (one storage key, no `fetch(`, no `innerHTML`, no `setTimeout`, no address).
* `::test_the_hero_keyframes_use_only_opacity_and_transform_and_stop_under_reduced_motion` (`stamp-press`).
* `::test_the_core_files_stay_under_their_limits` (`styles.css` under 40 KB, `app.js` under 12 KB, the core under 400 KB with `core_size`).
* `::test_the_stage_does_not_use_the_revealed_classes` (no `.card`, `.gate` or `.feature` in `site/src/stage/**`: every stage class starts with `stg-`).

## Run

```
pytest tests/test_stage_reveal.py tests/test_site_build.py tests/test_site_html.py tests/test_site_offline.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* A rule like `.js .card { opacity: 0 }` hides cards that nothing will ever reveal (anything built after load, any browser where the observer fails). Hide only what the script has marked.
* `.gate` and `.card` also exist in the tour and in the dashboard styles. Keep the selectors inside `section.section` and key them on `reveal`.
* `app.js` is under a test that allows exactly one storage key and no `fetch(`. A second `localStorage` string, even in a comment, can fail it.
* The hero is S80's file. If a loop needs a markup change you cannot make, write it in `done/S81.md`; do not edit `hero.html`.
* Do not use `will-change` or leave a transition on elements after they are shown; it keeps layers alive for nothing.
* Anchor links (`#problem`) jump past the fade. That is fine; do not delay the jump.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped; later patches add tests and none may fail).
- [ ] `make lint` is clean.
- [ ] No storage key, no `fetch(`, no `innerHTML`, no timer and no web address was added to `app.js`; nothing hides content unless the script marked it.
- [ ] `done/S81.md` gives the bytes added to `styles.css` and `app.js` and says whether the hero had a `.stamp`.
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S81.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S81`: `stage: S81 Hero loop and scroll motion`. No `Co-Authored-By` line, no model name, no "generated by" line.
