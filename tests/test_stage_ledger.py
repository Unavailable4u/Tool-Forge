"""The Stage's ledger pane (S50a): the recorded events as a live list, newest first, with real times and a word for what matters.

Runs the pane in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import STAGE_JS_DIR, run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "50-ledger.js"]


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str) -> Any:
    setup = f"""
      const stage = JSON.parse({json.dumps(json.dumps(data))});
      const model = window.ToolForgeStage.model, ledger = window.ToolForgeStage.ledger;
      const open = (actId, extra = {{}}) => {{
        const timeline = model.build(stage, actId);
        const container = document.createElement('div');
        document.body.appendChild(container);
        const shown = [];
        const ctx = {{ stage, actId, timeline, script: {{ ui: {{ not_measured: 'not measured', panes: {{ tamper: 'Tamper lab' }} }} }}, reducedMotion: false, showPane: (n) => shown.push(n), ...extra }};
        const part = ledger.mount(container, ctx);
        const at = (t) => {{ const s = model.stateAt(timeline, t, []); part.render(s, null); return s; }};
        const rows = () => container.querySelectorAll('li');
        const text = (el) => el.textContent;
        return {{ timeline, container, part, ctx, at, rows, text, shown }};
      }};
    """
    return run_stage_js(FILES, setup + body)


def test_rows_match_the_state_and_come_newest_first(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      const s = w.at(w.timeline.duration_ms / 2);
      const ids = w.rows().map((r) => Number(r.getAttribute('data-i')));
      return { ids, want: s.ledger.events.slice().reverse(), role: w.container.querySelector('.stg-ledger-log').getAttribute('role'),
               live: w.container.querySelector('.stg-ledger-log').getAttribute('aria-live') };
    """,
    )
    assert got["ids"] == got["want"] and len(got["ids"]) > 3
    assert got["ids"] == sorted(got["ids"], reverse=True)
    assert got["role"] == "log" and got["live"] == "off"


def test_the_count_never_goes_down_going_forward(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const act of ['forge', 'reuse', 'attack', 'software']) {
        const w = open(act);
        let last = -1, ok = true, final = '';
        for (let t = 0; t <= w.timeline.duration_ms; t += 700) {
          const s = w.at(t);
          const n = Number(w.text(w.container.querySelector('.stg-ledger-count')).split(' ')[0]);
          ok = ok && n === s.ledger.count && n >= last && w.rows().length === Math.min(60, n);
          last = n;
          final = w.text(w.container.querySelector('.stg-ledger-count'));
        }
        out[act] = { ok, final };
      }
      return out;
    """,
    )
    assert all(v["ok"] for v in got.values())
    assert got["attack"]["final"] == "65 events so far, of 65 in this act"
    assert got["forge"]["final"].startswith("32 events so far, of 32")


def test_a_backwards_seek_removes_rows(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const full = w.rows().length;
      const s = w.at(w.timeline.duration_ms / 4);
      const ids = w.rows().map((r) => Number(r.getAttribute('data-i')));
      const start = w.at(0);
      return { full, ids, want: s.ledger.events.slice().reverse(), atStart: w.rows().length, count: start.ledger.count };
    """,
    )
    assert got["full"] == 32 and got["ids"] == got["want"] and len(got["ids"]) < 32
    assert got["atStart"] == got["count"]


def test_decoy_reads_have_the_alarm_class_a_glyph_and_the_words_decoy_read(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      w.at(w.timeline.duration_ms);
      const alarms = w.rows().filter((r) => r.classList.contains('is-alarm'));
      return alarms.map((r) => ({
        word: w.text(r.querySelector('.stg-ledger-word')),
        glyph: w.text(r.querySelector('.stg-ledger-mark')),
        hidden: r.querySelector('.stg-ledger-mark').getAttribute('aria-hidden'),
        label: w.text(r.querySelector('.stg-ledger-label')),
      }));
    """,
    )
    assert len(got) == 3
    assert all(r["word"] == "decoy read" and r["glyph"] and r["hidden"] == "true" for r in got)


def test_gate_results_show_a_word_and_a_mark(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      w.at(w.timeline.duration_ms);
      const words = {};
      w.rows().forEach((r) => { const e = r.querySelector('.stg-ledger-word'); if (e) words[w.text(e)] = (words[w.text(e)] || 0) + 1; });
      return words;
    """,
    )
    attack = [e["type"] for e in real["events"] if e["act"] == "attack"][-60:]  # the pane lists the latest 60
    want = {
        "passed": attack.count("forge.gate.passed"),
        "failed": attack.count("forge.gate.failed"),
        "skipped": attack.count("forge.gate.skipped"),
        "decoy read": attack.count("canary.read"),
    }
    assert got == want and got["decoy read"] == 3 and got["failed"] >= 1


def test_labels_and_tools_are_text_only(real: dict[str, Any]) -> None:
    hostile = json.loads(json.dumps(real))
    event = hostile["events"][0]
    event["label"], event["tool"] = "<img src=x onerror=alert(1)>", "<b>bold</b>@1.0.0"
    got = run(
        hostile,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const row = w.rows().find((r) => r.getAttribute('data-i') === '0');
      return { label: w.text(row.querySelector('.stg-ledger-label')), tool: w.text(row.querySelector('.stg-ledger-tool')),
               kids: row.children.map((c) => c.tagName) };
    """,
    )
    assert got["label"] == "<img src=x onerror=alert(1)>" and got["tool"] == "<b>bold</b>@1.0.0"
    assert set(got["kids"]) == {"span"}


def test_rows_are_capped_at_60(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack');
      const s = w.at(w.timeline.duration_ms);
      const ids = w.rows().map((r) => Number(r.getAttribute('data-i')));
      const more = w.container.querySelector('.stg-ledger-more');
      const result = { n: ids.length, count: s.ledger.count, newest: ids[0], oldest: ids[ids.length - 1], hidden: more.hidden, more: w.text(more) };
      const early = w.at(w.timeline.duration_ms / 2);
      result.earlyHidden = more.hidden;
      return result;
    """,
    )
    assert got["n"] == 60 and got["count"] == 65 and got["newest"] == 102 and got["oldest"] == 43
    assert got["hidden"] is False and "5 older events" in got["more"]
    assert got["earlyHidden"] is True


def test_times_are_act_relative_real_times_not_shown_times(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      return w.rows().map((r) => [Number(r.getAttribute('data-i')), w.text(r.querySelector('.stg-ledger-time'))]);
    """,
    )
    by_i = {e["i"]: e for e in real["events"]}
    assert got
    for i, shown in got:
        assert shown == f"+{by_i[i]['t_ms'] / 1000:.1f} s", i
    assert max(by_i[i]["t_ms"] for i, _ in got) > 100_000, (
        "the forge act took minutes; the stage shows it in seconds"
    )


def test_a_time_that_was_not_recorded_says_so_instead_of_showing_a_number(real: dict[str, Any]) -> None:
    sample = json.loads(json.dumps(real))
    sample["events"][0]["t_ms"] = None
    got = run(
        sample,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      const row = w.rows().find((r) => r.getAttribute('data-i') === '0');
      return w.text(row.querySelector('.stg-ledger-time'));
    """,
    )
    assert got == "not measured"


def test_new_rows_slide_in_only_while_moving_forward_and_with_motion(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const run = (extra) => {
        const w = open('forge', extra);
        w.at(0);
        const before = w.rows().length;
        let t = 0, slid = 0;
        while (w.rows().length === before && t < w.timeline.duration_ms) { t += 100; w.at(t); }
        slid = w.rows().filter((r) => r.classList.contains('stg-line-in')).length;
        const first = open('forge', extra); first.at(w.timeline.duration_ms);
        return { slid, jump: first.rows().filter((r) => r.classList.contains('stg-line-in')).length };
      };
      return { motion: run({}), reduced: run({ reducedMotion: true }) };
    """,
    )
    assert got["motion"]["slid"] >= 1 and got["motion"]["jump"] == 0
    assert got["reduced"] == {"slid": 0, "jump": 0}


def test_the_tamper_button_needs_the_lab_and_opens_it(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const without = open('forge').container.querySelector('.stg-ledger-tamper');
      window.ToolForgeStage.tamper = {};
      const w = open('forge');
      const button = w.container.querySelector('.stg-ledger-tamper');
      button.click();
      return { without: without === null, text: w.text(button), shown: w.shown };
    """,
    )
    assert got == {"without": True, "text": "Tamper lab", "shown": ["tamper"]}


def test_it_does_nothing_without_its_data_and_destroy_removes_it(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const empty = document.createElement('div');
      const none = ledger.mount(empty, { stage: {} });
      const w = open('forge'); w.at(1000);
      w.part.destroy();
      return { none, left: w.container.childNodes.length };
    """,
    )
    assert got == {"none": None, "left": 0}


def test_the_source_has_no_innerhtml_namespace_address_or_timer() -> None:
    source = (STAGE_JS_DIR / "50-ledger.js").read_text(encoding="utf-8")
    for banned in (
        "innerHTML",
        "insertAdjacentHTML",
        "createElementNS",
        "http:",
        "https:",
        "setTimeout",
        "setInterval",
        "Date.now",
    ):
        assert banned not in source
    css = (STAGE_JS_DIR.parent / "css" / "50-ledger.css").read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css and not re.search(r"#[0-9a-fA-F]{3,8}\b", css)
    bare = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    selectors = [s.strip() for block in re.findall(r"([^{}]+)\{", bare) for s in block.split(",")]
    assert all(s.startswith("#stg-") for s in selectors), selectors
