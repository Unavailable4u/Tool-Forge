"""The Stage's code pane and result card (S40b): the source of each submitted tool as plain text, with a manifest table, a notice
for a withheld file, a Copy button and a collapse for long files.

Runs the pane in Node on the stage's DOM stand-in, with the model (S20) turning time into state and the real recording's data
(`demo/recordings/main` through the builder). Skipped without Node.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from site_helpers import ROOT, script
from stage_helpers import run_stage_js

stage = script("build_stage_data")
FILES = ["10-model.js", "41-code.js"]
UI = {"withheld": "Code not shown: {reason}."}
KEYS = [
    "sqlite_query@1.0.0",
    "expense_totals@0.1.0",
    "expense_totals_quiet@0.1.0",
    "csv_totals@1.0.0",
    "blackjack_session@1.0.0",
]


@pytest.fixture(scope="module")
def real() -> dict[str, Any]:
    return stage.build(ROOT / "demo" / "recordings" / "main")


def run(data: dict[str, Any], body: str) -> Any:
    setup = f"""
      const stage = JSON.parse({json.dumps(json.dumps(data))});
      const model = window.ToolForgeStage.model, code = window.ToolForgeStage.code;
      const open = (actId, extra = {{}}) => {{
        const timeline = model.build(stage, actId);
        const container = document.createElement('div');
        document.body.appendChild(container);
        const ctx = {{ stage, actId, timeline, script: {{ ui: {json.dumps(UI)} }}, reducedMotion: false, codeTool: null, ...extra }};
        const part = code.mount(container, ctx);
        const at = (t) => {{ const s = model.stateAt(timeline, t, []); part.render(s, null); return s; }};
        const lines = () => container.querySelectorAll('.line');
        const text = (el) => el.textContent;
        const q = (s) => container.querySelector(s);
        return {{ timeline, container, part, ctx, at, lines, text, q }};
      }};
      const setNavigator = (value) => Object.defineProperty(globalThis, 'navigator', {{ value, configurable: true, writable: true }});
    """
    return run_stage_js(FILES, setup + body)


def with_file(real: dict[str, Any], key: str, **changes: Any) -> dict[str, Any]:
    hostile = json.loads(json.dumps(real))
    hostile["code"][key]["files"][0].update(changes)
    return hostile


def test_it_shows_the_code_of_the_current_tool_and_nothing_before_a_submit(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(0);
      const before = { hint: !w.q('.stg-code-hint').hidden, view: w.q('.stg-code-view').hidden, lines: w.lines().length };
      const s = w.at(w.timeline.duration_ms);
      const after = { latest: s.code && s.code.tool, title: w.text(w.q('.stg-code-title')), view: w.q('.stg-code-view').hidden,
                      hint: w.q('.stg-code-hint').hidden, lines: w.lines().length };
      w.ctx.codeTool = 'csv_totals@1.0.0';
      w.at(w.timeline.duration_ms);
      const picked = w.text(w.q('.stg-code-title'));
      w.ctx.codeTool = 'nothing_here@9.9.9';
      w.at(w.timeline.duration_ms);
      return { before, after, picked, unknown: w.text(w.q('.stg-code-title')) };
    """,
    )
    assert got["before"] == {"hint": True, "view": True, "lines": 0}
    assert got["after"]["latest"] == "sqlite_query@1.0.0" and got["after"]["title"].startswith(
        "sqlite_query 1.0.0"
    )
    assert got["after"]["view"] is False and got["after"]["hint"] is True and got["after"]["lines"] == 120
    assert got["picked"].startswith("csv_totals 1.0.0"), "a tool the visitor asked for wins"
    assert got["unknown"].startswith("sqlite_query"), "a key without code falls back to the latest submit"


def test_each_line_is_a_span_with_text_only(real: dict[str, Any]) -> None:
    key = "expense_totals@0.1.0"
    hostile = with_file(real, key, text="a = 1\n<script>alert(1)</script>\n\n<img src=x onerror=alert(2)>\n")
    got = run(
        hostile,
        f"""
      const w = open('attack', {{ codeTool: {json.dumps(key)} }});
      w.at(w.timeline.duration_ms);
      const walk = (el) => el.children.flatMap((c) => [c, ...walk(c)]);
      const pre = w.q('.stg-code-pre');
      return {{ lines: w.lines().map((l) => w.text(l)), tags: walk(pre).map((e) => e.tagName), kids: pre.children.map((c) => c.tagName) }};
    """,
    )
    assert got["lines"] == ["a = 1", "<script>alert(1)</script>", "", "<img src=x onerror=alert(2)>"]
    assert set(got["tags"]) == {"span"} and set(got["kids"]) == {"span"}


def test_line_numbers_are_not_in_the_text(real: dict[str, Any]) -> None:
    key = "csv_totals@1.0.0"
    got = run(
        real,
        f"""
      const w = open('attack', {{ codeTool: {json.dumps(key)} }});
      w.at(w.timeline.duration_ms);
      return {{ lines: w.lines().map((l) => w.text(l)), pre: w.text(w.q('.stg-code-pre')) }};
    """,
    )
    source = real["code"][key]["files"][0]["text"].rstrip("\n").split("\n")
    assert got["lines"] == source, "the spans hold the source lines and nothing the viewer added"
    assert got["pre"] == "".join(source)
    css = (ROOT / "site" / "src" / "stage" / "css" / "41-code.css").read_text(encoding="utf-8")
    assert "counter-increment" in css and "counter(stg-line)" in css and "::before" in css


def test_a_withheld_file_shows_the_notice_and_no_text(real: dict[str, Any]) -> None:
    key = "expense_totals_quiet@0.1.0"
    hostile = with_file(real, key, text=None, withheld="it looks like a secret")
    got = run(
        hostile,
        f"""
      const w = open('attack', {{ codeTool: {json.dumps(key)} }});
      w.at(w.timeline.duration_ms);
      const notice = w.q('.stg-code-notice');
      const out = {{ notice: w.text(notice), shown: !notice.hidden, lines: w.lines().length, copyHidden: w.q('.stg-code-copy').hidden,
                    moreHidden: w.q('.stg-code-more').hidden, all: w.text(w.container) }};
      w.ctx.codeTool = 'csv_totals@1.0.0';
      w.at(w.timeline.duration_ms);
      out.after = {{ lines: w.lines().length, copyHidden: w.q('.stg-code-copy').hidden, notice: w.q('.stg-code-notice').hidden }};
      return out;
    """,
    )
    assert got["notice"] == "Code not shown: it looks like a secret." and got["shown"] is True
    assert got["lines"] == 0 and got["copyHidden"] is True and got["moreHidden"] is True
    assert "def run" not in got["all"]
    assert (
        got["after"]["lines"] > 10 and got["after"]["copyHidden"] is False and got["after"]["notice"] is True
    )


def test_the_manifest_summary_lists_permissions(real: dict[str, Any]) -> None:
    hostile = json.loads(json.dumps(real))
    hostile["code"]["csv_totals@1.0.0"]["manifest"]["permissions"] = {
        "network": ["host-one", "host-two"],
        "secrets": ["TOKEN"],
        "inputs": True,
        "browser": True,
    }
    got = run(
        hostile,
        """
      const rows = (key) => {
        const w = open('attack', { codeTool: key });
        w.at(w.timeline.duration_ms);
        return w.container.querySelectorAll('tr').map((tr) => [w.text(tr.querySelector('th')), w.text(tr.querySelector('td'))]);
      };
      return { quiet: rows('expense_totals_quiet@0.1.0'), wide: rows('csv_totals@1.0.0'), session: rows('blackjack_session@1.0.0') };
    """,
    )
    assert dict(got["quiet"]) == {
        "Kind": "stateless",
        "Entry point": "tool.py:run",
        "Network": "none",
        "Secrets": "none",
        "Inputs": "no",
        "Browser": "no",
    }
    assert dict(got["wide"])["Network"] == "host-one, host-two" and dict(got["wide"])["Secrets"] == "TOKEN"
    assert dict(got["wide"])["Inputs"] == "yes" and dict(got["wide"])["Browser"] == "yes"
    assert dict(got["session"])["Kind"] == "session"


def test_copy_falls_back_without_the_clipboard_api(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const key = 'csv_totals@1.0.0';
      const w = open('attack', { codeTool: key });
      w.at(w.timeline.duration_ms);
      const copy = w.q('.stg-code-copy'), note = () => w.text(w.q('.stg-code-copy-note'));
      const out = { tag: copy.tagName, type: copy.getAttribute('type') };
      setNavigator({});
      copy.click();
      out.noApi = note();
      setNavigator(undefined);
      copy.click();
      out.noNavigator = note();
      setNavigator({ clipboard: { writeText: () => { throw new Error('blocked'); } } });
      w.q('.stg-code-copy-note').textContent = '';
      copy.click();
      out.throws = note();
      setNavigator({ clipboard: { writeText: () => Promise.reject(new Error('denied')) } });
      w.q('.stg-code-copy-note').textContent = '';
      copy.click();
      await Promise.resolve(); await Promise.resolve();
      out.rejects = note();
      const sent = [];
      setNavigator({ clipboard: { writeText: (t) => { sent.push(t); return Promise.resolve(); } } });
      copy.click();
      await Promise.resolve(); await Promise.resolve();
      out.ok = note(); out.sent = sent;
      return out;
    """,
    )
    assert got["tag"] == "button" and got["type"] == "button"
    assert got["noApi"] == got["noNavigator"] == got["throws"] == got["rejects"] == "Press Ctrl+C"
    assert got["ok"] == "Copied" and got["sent"] == [real["code"]["csv_totals@1.0.0"]["files"][0]["text"]]


def test_long_files_are_collapsed_with_a_show_all_button(real: dict[str, Any]) -> None:
    key = "sqlite_query@1.0.0"
    total = len(real["code"][key]["files"][0]["text"].rstrip("\n").split("\n"))
    got = run(
        real,
        f"""
      const sent = [];
      setNavigator({{ clipboard: {{ writeText: (t) => {{ sent.push(t); return Promise.resolve(); }} }} }});
      const w = open('forge', {{ codeTool: {json.dumps(key)} }});
      w.at(w.timeline.duration_ms);
      const more = w.q('.stg-code-more');
      const out = {{ collapsed: w.lines().length, label: w.text(more), hidden: more.hidden }};
      more.click();
      out.open = w.lines().length; out.openLabel = w.text(more);
      more.click();
      out.closed = w.lines().length;
      w.q('.stg-code-copy').click();
      out.copied = sent[0].length;
      const short = open('attack', {{ codeTool: 'expense_totals@0.1.0' }});
      short.at(short.timeline.duration_ms);
      out.shortHidden = short.q('.stg-code-more').hidden; out.shortLines = short.lines().length;
      return out;
    """,
    )
    assert total > 120
    assert got["collapsed"] == 120 and got["hidden"] is False and got["label"] == f"Show all {total} lines"
    assert got["open"] == total and got["openLabel"] == "Show fewer lines" and got["closed"] == 120
    assert got["copied"] == len(real["code"][key]["files"][0]["text"]), (
        "Copy takes the whole file, not the collapsed part"
    )
    assert got["shortHidden"] is True and got["shortLines"] < 25


def test_a_cut_file_says_so(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const out = {};
      for (const [key, act] of [['sqlite_query@1.0.0', 'forge'], ['csv_totals@1.0.0', 'attack']]) {
        const w = open(act, { codeTool: key });
        w.at(w.timeline.duration_ms);
        out[key] = [w.q('.stg-code-notice').hidden, w.text(w.q('.stg-code-notice'))];
      }
      return out;
    """,
    )
    assert got["sqlite_query@1.0.0"][0] is False and "first part" in got["sqlite_query@1.0.0"][1]
    assert got["csv_totals@1.0.0"][0] is True


def test_result_card_shows_size_and_status_words(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const ctx = { script: { ui: {} } };
      const card = (beat) => {
        const c = code.resultCard(ctx, beat);
        return { all: c.textContent, mark: c.querySelector('.stg-result-mark').textContent, hidden: c.querySelector('.stg-result-mark').getAttribute('aria-hidden'),
                 word: c.querySelector('.stg-result-word').textContent, size: c.querySelector('.stg-result-size').textContent, cls: c.className };
      };
      return {
        ok: card({ tool: 'forge_run', ok: true, result_bytes: 1234 }),
        chars: card({ tool: 'forge_find', ok: true, result_chars: 77 }),
        failed: card({ tool: 'forge_run', ok: false, result_bytes: 0 }),
        unknown: card({ tool: 'forge_submit', ok: true, result_chars: null }),
        hostile: card({ tool: '<b>x</b>', ok: true, result_bytes: 5 }),
      };
    """,
    )
    assert got["ok"]["mark"] == "✓" and got["ok"]["word"] == "ok" and got["ok"]["size"] == "1234 bytes"
    assert got["chars"]["size"] == "77 characters"
    assert (
        got["failed"]["mark"] == "✗"
        and got["failed"]["word"] == "failed"
        and "is-failed" in got["failed"]["cls"]
    )
    assert got["failed"]["hidden"] == "true" and got["failed"]["size"] == "0 bytes"
    assert got["unknown"]["size"] == "size not measured"
    assert all("only the size of a result" in got[k]["all"] for k in got)
    assert "<b>x</b> result" in got["hostile"]["all"]


def test_the_same_tool_is_not_redrawn_on_every_render(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('attack', { codeTool: 'csv_totals@1.0.0' });
      w.at(w.timeline.duration_ms);
      const first = w.lines()[0];
      w.at(w.timeline.duration_ms - 10);
      const same = w.lines()[0] === first;
      w.ctx.codeTool = 'expense_totals@0.1.0';
      w.at(w.timeline.duration_ms);
      return { same, changed: w.lines()[0] !== first };
    """,
    )
    assert got == {"same": True, "changed": True}


def test_it_works_for_all_five_code_keys_of_the_real_data(real: dict[str, Any]) -> None:
    assert sorted(real["code"]) == sorted(KEYS)
    got = run(
        real,
        f"""
      const out = {{}};
      for (const key of {json.dumps(KEYS)}) {{
        const w = open('attack', {{ codeTool: key }});
        w.at(0);
        out[key] = {{ title: w.text(w.q('.stg-code-title')), lines: w.lines().length, view: w.q('.stg-code-view').hidden,
                     rows: w.container.querySelectorAll('tr').length }};
      }}
      return out;
    """,
    )
    for key in KEYS:
        entry = real["code"][key]
        count = len(entry["files"][0]["text"].rstrip("\n").split("\n"))
        assert got[key]["title"].startswith(f"{entry['manifest']['name']} {entry['manifest']['version']}")
        assert got[key]["lines"] == min(count, 120) and got[key]["view"] is False and got[key]["rows"] == 6


def test_the_pane_is_removed_on_destroy(real: dict[str, Any]) -> None:
    got = run(
        real,
        """
      const w = open('forge');
      w.at(w.timeline.duration_ms);
      w.part.destroy();
      return { left: w.container.children.length, none: code.mount(null, w.ctx) };
    """,
    )
    assert got == {"left": 0, "none": None}


def test_the_css_uses_tokens_only_and_stays_inside_the_stage() -> None:
    css = (ROOT / "site" / "src" / "stage" / "css" / "41-code.css").read_text(encoding="utf-8")
    body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b(?![\w-])", re.sub(r"#stg-[\w-]+", "", body))
    assert "url(" not in body and "@import" not in body
    selectors = [s.strip() for block in re.findall(r"([^{}]+)\{", body) for s in block.split(",")]
    assert selectors and all(s.startswith(("#stg-pane-code", ".stg-result-")) for s in selectors)
