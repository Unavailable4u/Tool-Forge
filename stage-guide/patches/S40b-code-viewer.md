# S40b: Tool result cards and code viewer

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 4 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S40a |
| Blocks | S80 |
| Parallel with | S30c S31 S50b S60 S61a S64 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S40b.md`; do not pick one silently.

## Goal

Show the code: result cards for what a tool returned and a code viewer that shows the tool's own source file for each submitted tool, as plain text with line numbers, with a clear notice when a file is withheld.

## Files

* Create:
  * `site/src/stage/js/41-code.js`
  * `site/src/stage/css/41-code.css`
  * `tests/test_stage_code.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `site/src/stage_illustrative.json` (S01: the fixture every test of this patch uses)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage_script.json` (S12: the texts and `ui` strings; use `ctx.script`, never type a user-facing sentence in the code)
  * `01-CONTRACTS.md` section 2 (Code) and R12

## Steps

1. Create `41-code.js`, namespace `code`, `mount(container, ctx)` (container `stg-pane-code`). It shows the code of `ctx.codeTool` when boot has set one (the visitor pressed "Show code" on a card, `ctx.showCode`), otherwise of `state.code.tool` (key into `ctx.stage.code`), or an empty hint ("Submit a tool to see its code") when `state.code` is null.
2. Header: tool name and version, the manifest summary as a small table (kind, entrypoint, permissions: network, secrets, inputs, browser) built from the entry's `manifest`.
3. Body: one `<pre>` with one `<span class="line">` per line; text set with `textContent`; line numbers by a CSS counter on the span (`::before`, `counter-increment`), so the numbers are not part of the copied text. No syntax highlighting (that would need markup from text; R1).
4. A file whose `text` is null shows `ctx.script.ui.withheld` with its `withheld` reason (secret shapes, R12), never the text.
5. A "Copy" button copies the text with `navigator.clipboard.writeText` when it exists; if it does not, select the `<pre>` contents with `Range` and say "Press Ctrl+C". Never throw. The button is a real `<button>`.
6. Result cards: expose `code.resultCard(ctx, beat)` used by the chat for `result` beats (title, ok or failed with word and glyph, `result_bytes` as "n bytes", and a note that the full result is not stored in the recording, since only sizes are kept).
7. Long files (up to 6000 characters, about 150 lines): the pane scrolls; the header stays visible. Show the first 120 lines and a "Show all" button when longer.
8. Write `41-code.css` using `--stg-*` tokens and the mono face.

## Acceptance tests

* `tests/test_stage_code.py::test_it_shows_the_code_of_the_current_tool_and_nothing_before_a_submit`.
* `::test_each_line_is_a_span_with_text_only` (a line containing `<script>` appears as characters).
* `::test_line_numbers_are_not_in_the_text` the span texts do not start with digits added by the viewer.
* `::test_a_withheld_file_shows_the_notice_and_no_text`.
* `::test_the_manifest_summary_lists_permissions`.
* `::test_copy_falls_back_without_the_clipboard_api` and never throws.
* `::test_long_files_are_collapsed_with_a_show_all_button`.
* `::test_result_card_shows_size_and_status_words`.
* `::test_it_works_for_all_five_code_keys_of_the_real_data` (skipped when `site/data/stage.json` is absent).

## Run

```
pytest tests/test_stage_code.py
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* Code is untrusted text. It must never reach `innerHTML`, and it is never run (R1, R2).
* No highlighter library, no regular-expression tokenizer that builds markup. Plain text only.
* All five tools in the recording pass the secret scan and hold no URL (correction 17), but the builder can still withhold a file; the notice path must work.
* The recording keeps no result bodies, only sizes. Say so; do not invent a result.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S40b.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S40b`: `stage: S40b Tool result cards and code viewer`. No `Co-Authored-By` line, no model name, no "generated by" line.
