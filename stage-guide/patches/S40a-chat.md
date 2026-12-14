# S40a: Chat pane: bubbles, typing, tool cards

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 3 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S23 |
| Blocks | S40b S62 |
| Parallel with | S14 S30b S50a S63 S70 S71 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S40a.md`; do not pick one silently.

## Goal

Draw the chat: the task as a message from the user, the agent's scripted replies as bubbles that type out, and each tool call as a card that shows what was called, how long it really took and whether its arguments match the recording's hash. It is labelled honestly as a scripted agent.

## Files

* Create:
  * `site/src/stage/js/40-chat.js`
  * `site/src/stage/css/40-chat.css`
  * `tests/test_stage_chat.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage_script.json` (S12: the texts and `ui` strings; use `ctx.script`, never type a user-facing sentence in the code)
  * `01-CONTRACTS.md` section 2 (beat kinds `task`, `say`, `call`, `result`, `shelf`, `verdict`) and H4, H5, H8

## Steps

1. Create `40-chat.js`, namespace `chat`, `mount(container, ctx)` (container `stg-pane-chat`). Build a scrolling `role="log"` list with `aria-live="off"` (S71 owns announcements).
2. `render(state, prev)` reconciles `state.chat` with the DOM by `id`: append new entries, update the last one, remove entries after a backwards seek. Do not rebuild entries that did not change.
3. Kinds: `task` is a bubble labelled `ctx.script.ui.task_label` ("You (the task)"); `say` is a bubble labelled `ctx.script.ui.scripted_label` ("Agent (scripted reply)", H8); `call` is a tool card; `result` is a short result line under its call; `shelf` is a system note ("Shelf: found `sqlite_query@1.0.0`" or "nothing on the shelf"); `verdict` is a closing line ("Checker: accepted"). All text through `textContent`.
4. Typing: for the current `task` or `say` entry, compute the visible characters from `state.t_ms` and the beat's `start_ms` (`ctx.timeline.byId[id]`): `typing_ms = min(1600, length / 28 * 1000)`. At clock speed 2 or 4 (`ctx.clock.getSpeed()`), or with `ctx.reducedMotion`, show the whole text at once. Earlier entries are always whole.
5. Tool card: tool name in the mono face, the call's real duration ("took 137.8 s" and, for long calls, "shown in 3.6 s" from `ctx.script.ui.took_shown`, H5), `ok` or failed with word and glyph. Verification badge (from the beat's `verified`, `reason`): verified "arguments match the recording"; unverified because of `reason: "session"`: `ctx.script.ui.unverified_session`. Show `preview` in a mono block only when it is not null (it is null for `forge_submit` and for unverified calls).
6. A `forge_submit` card has a "Show code" button that asks the code part to show that tool (`ctx.showCode(tool)` if defined by boot; otherwise do nothing). A `result` with `ok: false` is drawn with the cross glyph and the word "failed".
7. Auto-scroll the log to the newest entry only when the user was already at the bottom (never steal scroll).
8. Write `40-chat.css` using `--stg-*` tokens only.

## Acceptance tests

* `tests/test_stage_chat.py::test_labels_are_the_scripted_agent_and_the_task_labels` (H8).
* `::test_typing_reveals_28_characters_a_second_capped_at_1_6_seconds`.
* `::test_typing_is_instant_at_2x_and_4x_and_with_reduced_motion`.
* `::test_a_call_card_shows_real_duration_and_shown_time`.
* `::test_a_verified_call_shows_its_preview_and_a_session_call_shows_the_reason_and_no_preview`.
* `::test_submit_never_shows_arguments`.
* `::test_a_backwards_seek_removes_later_entries`.
* `::test_text_with_markup_stays_text` (a `say` containing `<img onerror=...>`).
* `::test_entries_are_reused_not_rebuilt` (the same DOM node survives a re-render).

## Run

```
pytest tests/test_stage_chat.py tests/test_stage_css.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* The agent is scripted, not a language model (A7, H8). The label must say so wherever an agent bubble appears.
* Four software calls cannot be verified against the hash (correction 9). Show the reason; never show an unchecked preview as if it had been checked.
* The typing speed depends on the clock speed. `getSpeed()` is part of the clock API (4b); if it is missing when you start, S21 is not merged yet.
* `textContent` only. A `say` text that holds markup must show as characters.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S40a.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S40a`: `stage: S40a Chat pane: bubbles, typing, tool cards`. No `Co-Authored-By` line, no model name, no "generated by" line.
