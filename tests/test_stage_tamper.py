"""The Stage's tamper lab (S50b): a hash chain built in the browser, a pure-JavaScript SHA-256 and a block you can edit.

Runs the part in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). The SHA-256 is checked against Node's own `crypto`. Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import STAGE_JS_DIR, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "51-tamper.js"]
SOURCE = STAGE_JS_DIR / "51-tamper.js"
CSS = ROOT / "site" / "src" / "stage" / "css" / "51-tamper.css"
UI = json.loads((ROOT / "site" / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]
ZEROS = "0" * 64


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str) -> Any:
    setup = f"""
      const stage = JSON.parse({json.dumps(json.dumps(data))});
      const UI = JSON.parse({json.dumps(json.dumps(UI))});
      const crypto = require('crypto');
      const node = (text) => crypto.createHash('sha256').update(text, 'utf8').digest('hex');
      const model = window.ToolForgeStage.model, tamper = window.ToolForgeStage.tamper;
      const open = (actId, extra = {{}}) => {{
        const timeline = model.build(stage, actId);
        const container = document.createElement('div');
        document.body.appendChild(container);
        const ctx = {{ stage, actId, timeline, script: {{ ui: UI }}, reducedMotion: false, ...extra }};
        const part = tamper.mount(container, ctx);
        const at = (t) => {{ const s = model.stateAt(timeline, t, []); part.render(s, null); return s; }};
        const blocks = () => container.querySelectorAll('.stg-tamper-block');
        const one = (el, sel) => el.querySelector(sel);
        const edit = (k, value, type = 'input') => {{
          const li = blocks()[k];
          const field = one(li, '.stg-tamper-input');
          field.value = value;
          field.dispatchEvent(new Event(type, {{ bubbles: true }}));
        }};
        const click = (k) => one(blocks()[k], '.stg-tamper-editbtn').click();
        const reset = () => one(container, '.stg-tamper-reset').click();
        const status = () => one(container, '.stg-tamper-status').textContent;
        const note = () => one(container, '.stg-tamper-note');
        const marks = () => blocks().map((li) => ({{
          failed: li.classList.contains('is-failed'), passed: li.classList.contains('is-passed'), flash: li.classList.contains('stg-flash'),
          glyph: one(li, '.stg-tamper-glyph').textContent, word: one(li, '.stg-tamper-word').textContent,
          hash: one(li, '.stg-tamper-hash').textContent, text: one(li, '.stg-tamper-text').textContent,
        }}));
        return {{ timeline, container, part, ctx, at, blocks, one, edit, click, reset, status, note, marks }};
      }};
    """
    return run_stage_js(FILES, setup + body)


def test_sha256_matches_node_crypto_for_known_vectors() -> None:
    got = run(
        {},
        """
      const known = {
        '': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
        'abc': 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
      };
      const texts = ['', 'abc', 'héllo ✓ 日本語 😀', 'a\\ud800b', 'line\\none\\r\\ntwo\\t', '0'.repeat(1000)];
      for (const n of [1, 54, 55, 56, 57, 63, 64, 65, 119, 120, 121, 127, 128, 129, 1023, 1024]) texts.push('a'.repeat(n));
      let seed = 20260101;
      const next = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
      const spans = [[32, 126], [160, 2047], [2048, 0xd7ff], [0xe000, 0xffff], [0x10000, 0x10ffff]];
      for (let n = 0; n < 1000; n += 1) {
        let s = '';
        const length = Math.floor(next() * 150);
        for (let k = 0; k < length; k += 1) {
          const [lo, hi] = spans[Math.floor(next() * spans.length)];
          s += String.fromCodePoint(lo + Math.floor(next() * (hi - lo + 1)));
        }
        texts.push(s);
      }
      const wrong = texts.filter((t) => tamper.sha256(t) !== node(t)).map((t) => t.slice(0, 20));
      return { count: texts.length, wrong, empty: tamper.sha256(''), abc: tamper.sha256('abc'), known,
               shape: /^[0-9a-f]{64}$/.test(tamper.sha256('x')) };
    """,
    )
    assert got["count"] > 1000
    assert got["wrong"] == []
    assert got["empty"] == got["known"][""] and got["abc"] == got["known"]["abc"]
    assert got["shape"] is True


def test_the_chain_links_each_block_to_the_previous_hash() -> None:
    got = run(
        {},
        """
      const links = tamper.chain(['one', 'two', 'three', 'four']);
      return {
        first: links[0].prev,
        linked: links.slice(1).every((l, k) => l.prev === links[k].hash),
        hashes: links.every((l) => l.hash === node(l.prev + '\\n' + l.text)),
        texts: links.map((l) => l.text),
        distinct: new Set(links.map((l) => l.hash)).size,
        empty: tamper.chain([]),
        same: JSON.stringify(tamper.chain(['one', 'two'])) === JSON.stringify(tamper.chain(['one', 'two'])),
        order: tamper.chain(['a', 'b'])[1].hash !== tamper.chain(['b', 'a'])[1].hash,
      };
    """,
    )
    assert got["first"] == ZEROS
    assert got["linked"] is True and got["hashes"] is True
    assert got["texts"] == ["one", "two", "three", "four"] and got["distinct"] == 4
    assert got["empty"] == [] and got["same"] is True and got["order"] is True


def test_the_blocks_are_the_last_eight_visible_events_with_the_first_eight_hash_characters(
    real: dict[str, Any],
) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const early = w.at(0);
      const emptyAtStart = { blocks: w.blocks().length, emptyShown: !w.one(w.container, '.stg-tamper-empty').hidden,
                             statusHidden: w.one(w.container, '.stg-tamper-status').hidden };
      const s = w.at(w.timeline.duration_ms);
      const marks = w.marks();
      const links = tamper.chain(marks.map((m) => m.text));
      return {
        emptyAtStart,
        ids: w.blocks().map((li) => Number(li.getAttribute('data-i'))),
        want: s.ledger.events.slice(-8),
        total: s.ledger.events.length,
        hashes: marks.map((m) => m.hash),
        expect: links.map((l) => l.hash.slice(0, 8)),
        lengths: marks.map((m) => Array.from(m.text).length),
        first: marks[0].text,
        emptyAfter: w.one(w.container, '.stg-tamper-empty').hidden,
        status: w.status(),
      };
    """,
    )
    assert got["emptyAtStart"] == {"blocks": 0, "emptyShown": True, "statusHidden": True}
    assert got["total"] > 8 and got["ids"] == got["want"] and len(got["ids"]) == 8
    assert got["hashes"] == got["expect"] and all(len(h) == 8 for h in got["hashes"])
    assert all(0 < n <= 60 for n in got["lengths"])
    assert got["first"].startswith(f"{got['ids'][0]} ")
    assert got["emptyAfter"] is True and got["status"] == UI["chain_ok"]


def test_editing_a_block_breaks_it_and_every_later_block_but_not_earlier_ones(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const before = w.marks();
      w.click(3);
      w.edit(3, 'a different text');
      const after = w.marks();
      const out = { before, after, status: w.status(), text: after[3].text };
      w.edit(3, before[3].text, 'change');
      out.undone = { marks: w.marks().map((m) => m.failed), status: w.status() };
      w.edit(6, 'x');
      out.last = w.marks().map((m) => m.failed);
      w.edit(6, before[6].text);
      w.edit(0, 'first changed');
      out.firstEdit = w.marks().map((m) => m.failed);
      return out;
    """,
    )
    assert len(got["before"]) == 8
    assert all(m["passed"] and not m["failed"] for m in got["before"])
    assert got["before"][0]["hash"] == got["after"][0]["hash"]
    assert [m["failed"] for m in got["after"]] == [False, False, False] + [True] * 5
    assert [m["passed"] for m in got["after"]] == [True, True, True] + [False] * 5
    assert all(got["before"][k]["hash"] == got["after"][k]["hash"] for k in range(3))
    assert all(got["before"][k]["hash"] != got["after"][k]["hash"] for k in range(3, 8))
    assert got["text"] == "a different text"
    assert got["status"] == UI["chain_broken"]
    assert got["undone"] == {"marks": [False] * 8, "status": UI["chain_ok"]}, (
        "putting the text back mends the chain"
    )
    assert got["last"] == [False] * 6 + [True, True], "block 6 and the one after it"
    assert got["firstEdit"] == [True] * 8


def test_reset_restores_the_original_hashes(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const before = w.marks();
      w.click(2);
      w.edit(2, 'changed');
      w.edit(5, 'changed too');
      const broken = w.marks().filter((m) => m.failed).length;
      w.reset();
      const after = w.marks();
      return {
        broken, before, after, status: w.status(),
        fields: w.blocks().map((li) => w.one(li, '.stg-tamper-input').value),
        closed: w.blocks().map((li) => [w.one(li, '.stg-tamper-edit').hidden, w.one(li, '.stg-tamper-editbtn').getAttribute('aria-expanded')]),
      };
    """,
    )
    assert got["broken"] == 6
    assert got["after"] == [{**m, "flash": False} for m in got["before"]]
    assert got["status"] == UI["chain_ok"]
    assert got["fields"] == [m["text"] for m in got["before"]]
    assert all(c == [True, "false"] for c in got["closed"])


def test_the_edit_field_is_limited_to_60_characters_and_is_text(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const li = w.blocks()[1];
      const field = w.one(li, '.stg-tamper-input');
      const start = { tag: field.tagName, type: field.getAttribute('type'), max: field.getAttribute('maxlength'),
                      value: field.value, shown: w.marks()[1].text, hidden: w.one(li, '.stg-tamper-edit').hidden,
                      expanded: w.one(li, '.stg-tamper-editbtn').getAttribute('aria-expanded') };
      w.click(1);
      const opened = { hidden: w.one(li, '.stg-tamper-edit').hidden, expanded: w.one(li, '.stg-tamper-editbtn').getAttribute('aria-expanded') };
      w.edit(1, 'x'.repeat(100));
      const long = { value: field.value.length, shown: w.marks()[1].text.length };
      w.edit(1, '<b>bold</b> <img src=x onerror=1>');
      const markup = { shown: w.marks()[1].text, elements: w.one(li, '.stg-tamper-text').querySelector('b') === null &&
                       w.one(li, '.stg-tamper-text').querySelector('img') === null, children: w.one(li, '.stg-tamper-text').childNodes.length };
      w.edit(1, '😀'.repeat(70));
      const wide = Array.from(w.marks()[1].text).length;
      return { start, opened, long, markup, wide, longest: Math.max(...w.marks().map((m) => Array.from(m.text).length)) };
    """,
    )
    assert got["start"]["tag"] == "input" and got["start"]["type"] == "text" and got["start"]["max"] == "60"
    assert got["start"]["value"] == got["start"]["shown"], "the field holds exactly the block's text"
    assert got["start"]["hidden"] is True and got["start"]["expanded"] == "false"
    assert got["opened"] == {"hidden": False, "expanded": "true"}
    assert got["long"] == {"value": 60, "shown": 60}
    assert got["markup"]["shown"] == "<b>bold</b> <img src=x onerror=1>"
    assert got["markup"]["elements"] is True and got["markup"]["children"] == 1, (
        "typed text is shown as text only"
    )
    assert got["wide"] == 60 and got["longest"] <= 60


def test_the_demonstration_note_is_always_visible(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const seen = [];
      const check = (w, label) => {
        let el = w.note(), visible = true;
        while (el && el !== w.container) { visible = visible && !el.hidden; el = el.parentNode; }
        seen.push([label, visible, w.note().textContent]);
      };
      const w = open('forge');
      check(w, 'mounted');
      w.at(0); check(w, 'empty');
      w.at(w.timeline.duration_ms); check(w, 'events');
      w.click(2); w.edit(2, 'changed'); check(w, 'edited');
      w.reset(); check(w, 'reset');
      w.at(w.timeline.duration_ms / 2); check(w, 'moved');
      const bare = open('forge', { script: {} });
      check(bare, 'no script');
      bare.at(bare.timeline.duration_ms);
      check(bare, 'no script, events');
      return { seen, status: bare.status() };
    """,
    )
    assert len(got["seen"]) == 8
    for label, visible, text in got["seen"][:5]:
        assert visible is True, label
        assert UI["tamper_note"] in text, label
    for label, visible, text in got["seen"]:
        assert visible is True, label
        assert "browser" in text and "not the recorded ledger" in text, label
        assert "detected" in text and "not prevented" in text, label
    assert got["status"].startswith("Chain intact")


def test_broken_blocks_have_the_class_a_glyph_and_the_word_not_colour_alone(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      w.click(4);
      w.edit(4, 'tampered');
      const marks = w.marks();
      const glyphs = w.blocks().map((li) => w.one(li, '.stg-tamper-glyph').getAttribute('aria-hidden'));
      const flashed = marks.map((m) => m.flash);
      const calm = open('forge', { reducedMotion: true });
      calm.at(calm.timeline.duration_ms);
      calm.edit(4, 'tampered');
      const still = calm.marks().map((m) => m.flash);
      w.reset();
      return { marks, glyphs, flashed, still, afterReset: w.marks().map((m) => m.flash), calmBroken: calm.marks().filter((m) => m.failed).length };
    """,
    )
    for k, mark in enumerate(got["marks"]):
        if k < 4:
            assert mark["passed"] and not mark["failed"] and mark["glyph"] == "✓" and mark["word"] == "intact"
        else:
            assert mark["failed"] and not mark["passed"] and mark["glyph"] == "✗" and mark["word"] == "broken"
    assert set(got["glyphs"]) == {"true"}
    assert got["flashed"] == [False] * 4 + [True] * 4, "the broken blocks flash, the others do not"
    assert got["still"] == [False] * 8 and got["calmBroken"] == 4, (
        "no flash under reduced motion, still marked broken"
    )
    assert got["afterReset"] == [False] * 8


def test_the_flash_runs_left_to_right_80_ms_apart_in_the_css() -> None:
    css = CSS.read_text(encoding="utf-8")
    steps = {
        int(n): int(i)
        for n, i in re.findall(r"\.stg-tamper-block:nth-child\((\d+)\)\s*\{\s*--stg-i:\s*(\d+);", css)
    }
    assert steps == {n: n - 1 for n in range(1, 9)}
    motion = (ROOT / "site" / "src" / "stage" / "css" / "90-motion.css").read_text(encoding="utf-8")
    assert re.search(r"\.stg-flash\s*\{[^}]*calc\(var\(--stg-i, 0\) \* 80ms\)", motion)


def test_new_events_rebuild_the_chain_and_drop_the_edits(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const t = w.timeline.duration_ms;
      const s1 = w.at(t * 0.6);
      w.click(1);
      w.edit(1, 'changed');
      const edited = { broken: w.marks().filter((m) => m.failed).length, status: w.status() };
      w.part.render(s1, s1);
      const same = { broken: w.marks().filter((m) => m.failed).length, value: w.one(w.blocks()[1], '.stg-tamper-input').value,
                     open: w.one(w.blocks()[1], '.stg-tamper-edit').hidden };
      const s2 = w.at(t);
      const after = { ids: w.blocks().map((li) => Number(li.getAttribute('data-i'))), want: s2.ledger.events.slice(-8),
                      broken: w.marks().filter((m) => m.failed).length, status: w.status(),
                      open: w.blocks().map((li) => w.one(li, '.stg-tamper-edit').hidden) };
      const back = w.at(0);
      return { edited, same, after, grew: s2.ledger.events.length > s1.ledger.events.length, emptied: w.blocks().length };
    """,
    )
    assert got["edited"]["broken"] == 7 and got["edited"]["status"] == UI["chain_broken"]
    assert got["same"] == {"broken": 7, "value": "changed", "open": False}, (
        "a draw with the same events keeps the edit"
    )
    assert got["grew"] is True
    assert got["after"]["ids"] == got["after"]["want"]
    assert got["after"]["broken"] == 0 and got["after"]["status"] == UI["chain_ok"]
    assert all(got["after"]["open"])
    assert got["emptied"] == 0


def test_destroy_removes_the_part_and_a_late_render_does_nothing(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      w.at(w.timeline.duration_ms);
      const had = w.blocks().length;
      w.part.destroy();
      const state = model.stateAt(w.timeline, w.timeline.duration_ms, []);
      w.part.render(state, null);
      const none = tamper.mount(null, { stage });
      const bad = tamper.mount(document.createElement('div'), {});
      return { had, left: w.container.childNodes.length, none, bad };
    """,
    )
    assert got == {"had": 8, "left": 0, "none": None, "bad": None}


# --- Rules on the source -------------------------------------------------------------------------------------------


def test_no_network_and_no_subtle_crypto_in_the_source() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    for pattern in (
        r"\bfetch\b",
        r"XMLHttpRequest",
        r"WebSocket",
        r"sendBeacon",
        r"EventSource",
        r"\bsubtle\b",
        r"\bcrypto\b",
        r"\brequire\s*\(",
        r"\bimport\s*\(",
        r"https?://",
        r"innerHTML",
        r"outerHTML",
        r"insertAdjacentHTML",
        r"document\.write",
        r"\beval\s*\(",
        r"\bnew\s+Function\b",
        r"Math\.random",
        r"Date\.now",
        r"localStorage",
        r"sessionStorage",
        r"document\.cookie",
        r"setAttribute\(\s*[\"']style[\"']",
        r"\.style\b",
    ):
        assert not re.search(pattern, text), pattern
    assert "textContent" in text and "Uint32Array" in text


def test_the_stylesheet_uses_tokens_only() -> None:
    css = CSS.read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}(?![\w-])", css), "no hex colour"
    assert "url(" not in css and "@import" not in css and "!important" not in css
    assert "@keyframes" not in css, "the flash is the one in 90-motion.css"
