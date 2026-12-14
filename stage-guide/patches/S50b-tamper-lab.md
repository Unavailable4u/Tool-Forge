# S50b: Tamper lab: pure-JS SHA-256 chain

| | |
| --- | --- |
| Track | Track E (engine and parts) |
| Wave | 4 |
| Size | M (about 400 changed lines or fewer) |
| Needs | S50a |
| Blocks | S80 |
| Parallel with | S30c S31 S40b S60 S61a S64 |
| Required | yes |

Read first: `README.md`, `LEDGER.md` (your row, read only), `00-PLAN.md`, `01-CONTRACTS.md`, `02-STYLE-AND-MOTION.md`. If this file and the contracts disagree, say so in `done/S50b.md`; do not pick one silently.

## Goal

Let the visitor try to tamper with a ledger. A small hash chain is built in the browser from the visible events with a pure-JavaScript SHA-256; editing one block makes that block and every block after it turn red. It is labelled as a demonstration in the visitor's browser, not the recorded chain.

## Files

* Create:
  * `site/src/stage/js/51-tamper.js`
  * `site/src/stage/css/51-tamper.css`
  * `tests/test_stage_tamper.py`
* Edit:
  * none
* Read only:
  * `01-CONTRACTS.md` sections 3, 4 and 4b (state shape, the shared API, mounting)
  * `02-STYLE-AND-MOTION.md` (motion table and rules)
  * `tests/stage_helpers.py` (S01: `run_stage_js`, the Node runner with the DOM stand-in)
  * `site/src/stage_script.json` (S12: the texts and `ui` strings; use `ctx.script`, never type a user-facing sentence in the code)
  * `docs/PROVENANCE.md` and `docs/lifecycle.md` (what the real ledger chains and what it does not claim)
  * `01-CONTRACTS.md` H7

## Steps

1. Create `51-tamper.js`, namespace `tamper`. First the pure part: `sha256(text) -> hex` for a UTF-8 string, synchronous, no `crypto.subtle` (it is async and needs a secure context), written with typed arrays; `chain(blocks) -> [{ text, prev, hash }]` where `hash = sha256(prev + "\n" + text)` and the first `prev` is 64 zeros.
2. `mount(container, ctx)` (container `stg-pane-tamper`): take the last 8 events visible in `state.ledger.events`, make a block text from each (`i`, type, tool, label; fixed fields only), and chain them. Draw each block with its text and the first 8 characters of its hash.
3. Each block has an "Edit this block" button. It opens a text field limited to 60 characters, pre-filled with the block text. On change recompute the chain from that block on; every block whose hash now differs from the original is marked broken with the class `is-failed`, a cross glyph and the word "broken"; the blocks before it stay `is-passed` with a tick. The status line says `ctx.script.ui.chain_ok` or `chain_broken`. A "Reset" button restores the blocks.
4. When the visible events change (the stage moves), rebuild the chain and discard edits.
5. Always show the H7 sentence (`ctx.script.ui.tamper_note`): this is a demonstration in your browser on the events you can see, not the chain the recording made, and a ledger that is changed is detected by a check of the chain, it is not prevented.
6. Broken blocks flash from left to right 80 ms apart (CSS delays); no flash under reduced motion.
7. Test the SHA-256 against Node's `crypto` module.

## Acceptance tests

* `tests/test_stage_tamper.py::test_sha256_matches_node_crypto_for_known_vectors` empty string, `abc`, the 56-byte and 64-byte boundaries, a multi-byte UTF-8 string, and 1000 random strings from a fixed seed.
* `::test_the_chain_links_each_block_to_the_previous_hash`.
* `::test_editing_a_block_breaks_it_and_every_later_block_but_not_earlier_ones`.
* `::test_reset_restores_the_original_hashes`.
* `::test_the_edit_field_is_limited_to_60_characters_and_is_text`.
* `::test_the_demonstration_note_is_always_visible` (H7).
* `::test_broken_blocks_have_the_class_a_glyph_and_the_word_not_colour_alone`.
* `::test_no_network_and_no_subtle_crypto_in_the_source`.

## Run

```
pytest tests/test_stage_tamper.py
pytest tests/test_site_*.py tests/test_tour_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py tests/test_stage_*.py
make lint
```

## Pitfalls

* This is not the recording's chain (H7). The page must say so every time it is shown.
* Do not claim tampering is impossible. A hash chain makes a change detectable by a check; the words are "detected" and "broken".
* `crypto.subtle` is async, needs a secure context and is missing on a plain `http://localhost` in some browsers. Pure JavaScript keeps the part testable and working everywhere.
* Never pass the edit text to anything but `textContent` and the hash function.

## Done

- [ ] The tests above pass, and so does the whole group in Run (the baseline before any stage work is 244 passed, 1 skipped).
- [ ] `make lint` is clean.
- [ ] No hex colour (outside the indigo lines of `00-tokens.css`), no web address, no `innerHTML`, no secret-shaped text was added to a stage file (R1, R3, R5, R11, R12).
- [ ] Files use LF line endings (`tests/test_repo_hygiene.py` checks every tracked file).
- [ ] `stage-guide/done/S50b.md` is written (status, date, one line on what changed, tests run and their result, anything left over). `LEDGER.md` is not edited.
- [ ] One commit on branch `stage/S50b`: `stage: S50b Tamper lab: pure-JS SHA-256 chain`. No `Co-Authored-By` line, no model name, no "generated by" line.
