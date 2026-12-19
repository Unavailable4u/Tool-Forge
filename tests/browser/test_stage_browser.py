"""The Stage ("Watch an agent work") in a real browser (headless Chromium through Playwright), under the page's own Content-Security-Policy.

pip install playwright && playwright install chromium && pytest -m browser tests/browser/test_stage_browser.py

The Node stand-in of `tests/stage_helpers.py` proves the logic of each part. This file proves what only a browser can: that the built
page loads under its policy, that the parts really show what the data says, that the keys, the widths and the themes work, and that
every way of failing ends in the written tour. Play is driven by Playwright's page clock, so no test waits for a timer.

The numbers a test compares with are read from `site/data/stage.json` and `site/src/stage_script.json` (the beats' times from the time
map of contracts section 5, the decoy count from the G6 beat), never typed in.
"""

from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from site_helpers import REPO, SITE, build_dist

pytestmark = pytest.mark.browser

expect = pytest.importorskip("playwright.sync_api").expect

STAGE = json.loads((SITE / "data" / "stage.json").read_text(encoding="utf-8"))
UI = json.loads((SITE / "src" / "stage_script.json").read_text(encoding="utf-8"))["ui"]
GAP_MS = STAGE["timemap"]["gap_ms"]
ACTS = {act["id"]: act for act in STAGE["acts"]}
# Contracts section 1, R3: the files the stage may ask for. The glossary is also read by the tour, so it is not "extra".
STAGE_FILES = {
    "stage/stage.css",
    "stage/stage.js",
    "data/stage.json",
    "data/stage_script.json",
    "data/glossary.json",
    "stage/scene.svg",
}
WAIT_MS = 8000


# ---- the same fixtures as test_tour_browser.py, copied (one test module does not import another) ----------------------


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:
        pass

    def end_headers(self) -> None:
        # The policy the real server sends with the page (src/toolforge/showcase/app.py), read from the code, not typed again.
        # The page also carries the same policy in a <meta> tag, so the two are checked together.
        from toolforge.showcase.app import SITE_CSP

        self.send_header("Content-Security-Policy", SITE_CSP)
        super().end_headers()


class _Server(http.server.ThreadingHTTPServer):
    # The default listen backlog is 5. Chromium opens many parallel and speculative connections, and on Windows a full
    # backlog is answered with ERR_CONNECTION_REFUSED (Linux just retries), so a page would lose a stylesheet or a script
    # at random. A longer queue makes the test server behave the same on both.
    request_queue_size = 128
    daemon_threads = True


@pytest.fixture(scope="module")
def base_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    dist = build_dist(tmp_path_factory.mktemp("stage-browser"))
    server = _Server(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(dist)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        chromium = playwright.chromium.launch()
        try:
            yield chromium
        finally:
            chromium.close()


# ---- the page factory ------------------------------------------------------------------------------------------------

COLLECT_VIOLATIONS = """
window.__csp = [];
document.addEventListener("securitypolicyviolation", (event) => {
  window.__csp.push(event.violatedDirective + " " + event.blockedURI);
});
"""
NO_OBSERVER = "delete window.IntersectionObserver;"
NO_STORAGE = """
for (const name of ["getItem", "setItem", "removeItem"]) {
  Storage.prototype[name] = function () { throw new DOMException("blocked", "SecurityError"); };
}
"""


@pytest.fixture
def open_stage(browser: Any, base_url: str) -> Iterator[Callable[..., Any]]:
    contexts: list[Any] = []

    def make(
        *,
        width: int = 1280,
        height: int = 900,
        reduced_motion: str = "no-preference",
        color_scheme: str = "light",
        init_scripts: tuple[str, ...] = (),
        route: Callable[[Any], None] | None = None,
        wait_for: str | None = "frame",
        clock: bool = True,
    ) -> Any:
        """A page on the built site. `wait_for` is "frame" (the stage is on screen), "fallback" (the written tour is), or None."""
        context = browser.new_context(
            viewport={"width": width, "height": height},
            reduced_motion=reduced_motion,
            color_scheme=color_scheme,
            java_script_enabled=True,
        )
        contexts.append(context)
        if route is not None:
            route(context)
        page = context.new_page()
        page.set_default_timeout(WAIT_MS)
        page.problems = []
        page.requests = []
        page.base_url = base_url
        page.on(
            "console",
            lambda message: (
                # `location` carries the URL of a failed load, which the message text ("Failed to load resource") leaves out.
                page.problems.append(
                    f"console {message.type}: {message.text} [{message.location.get('url', '')}]"
                )
                if message.type in ("error", "warning")
                else None
            ),
        )
        page.on("pageerror", lambda error: page.problems.append(f"pageerror: {error}"))
        page.on(
            "requestfailed",
            lambda request: page.problems.append(f"requestfailed: {request.url} ({request.failure})"),
        )
        page.on("request", lambda request: page.requests.append(request.url))
        page.add_init_script(COLLECT_VIOLATIONS)
        for script in init_scripts:
            page.add_init_script(script)
        if clock:
            page.clock.install()
        page.goto(base_url)
        if wait_for == "frame":
            page.locator("#stage").scroll_into_view_if_needed()
            expect(page.locator("#stg-frame")).to_be_visible()
        elif wait_for == "fallback":
            page.locator("#stage").scroll_into_view_if_needed()
            expect(page.locator("#stg-fallback")).to_be_visible()
        return page

    yield make
    for context in contexts:
        context.close()


# ---- the time map of contracts section 5, and small drivers ----------------------------------------------------------


def timeline(act_id: str) -> list[dict[str, Any]]:
    """Each beat of an act with its `start_ms` and `end_ms`: the sum of `show_ms` and the gap of every beat before it."""
    cursor = 0
    out = []
    for beat in ACTS[act_id]["beats"]:
        gap = beat["gap_ms"] if isinstance(beat.get("gap_ms"), int) and beat["gap_ms"] >= 0 else GAP_MS
        out.append({**beat, "start_ms": cursor, "end_ms": cursor + beat["show_ms"]})
        cursor += beat["show_ms"] + gap
    return out


def duration(act_id: str) -> int:
    return timeline(act_id)[-1]["end_ms"]


def beat_where(act_id: str, **fields: Any) -> dict[str, Any]:
    for beat in timeline(act_id):
        if all(beat.get(key) == value for key, value in fields.items()):
            return beat
    raise AssertionError(f"no beat with {fields} in act {act_id}")


def seek(page: Any, ms: int) -> None:
    page.locator(".stg-slider").fill(str(int(ms)))


def seek_end(page: Any) -> None:
    page.locator(".stg-slider").focus()
    page.keyboard.press("End")


def now_ms(page: Any) -> int:
    return int(page.locator(".stg-slider").input_value())


def open_act(page: Any, act_id: str) -> None:
    page.locator(f".stg-tabs[aria-label='{UI['controls']['acts']}'] .stg-tab[data-id='{act_id}']").click()
    expect(page.locator(f".stg-tab[data-id='{act_id}']").first).to_have_attribute("aria-selected", "true")


def open_pane(page: Any, pane: str) -> None:
    page.locator(f".stg-tabs[aria-label='{UI['controls']['panels']}'] .stg-tab[data-id='{pane}']").click()


def advance(page: Any, ms: int, chunk: int = 250) -> None:
    """Move the page clock forward in small steps, so each animation frame is seen."""
    left = ms
    while left > 0:
        step = min(chunk, left)
        page.clock.run_for(step)
        left -= step


def status(page: Any) -> str:
    return page.locator("#stg-status").inner_text()


def paths(page: Any) -> set[str]:
    base = page.base_url
    return {url[len(base) :].split("?")[0] for url in page.requests if url.startswith(base)}


# ---- load: honest, quiet and local -----------------------------------------------------------------------------------


def test_load_is_local_quiet_and_asks_only_for_its_own_files(open_stage: Any) -> None:
    baseline = open_stage(init_scripts=(NO_OBSERVER,), wait_for=None)
    expect(baseline.locator("#stg-start")).to_be_visible()
    baseline.wait_for_load_state("networkidle")
    core = paths(baseline)
    assert "stage/stage.js" not in core

    page = open_stage()
    expect(page.locator("#stg-status")).not_to_be_empty()
    page.wait_for_load_state("networkidle")
    assert page.problems == []
    assert page.evaluate("window.__csp") == []
    assert all(url.startswith(page.base_url) for url in page.requests), "a request left the page's own origin"
    extra = paths(page) - core
    assert extra <= STAGE_FILES, f"requests outside R3: {sorted(extra - STAGE_FILES)}"
    assert STAGE_FILES - {"data/glossary.json"} <= extra, "a stage file was never requested"
    assert page.context.cookies() == []
    assert page.evaluate("document.cookie") == ""


def test_the_page_carries_the_same_policy_the_server_sends(open_stage: Any) -> None:
    from toolforge.showcase.app import SITE_CSP

    page = open_stage(wait_for=None)
    meta = page.locator("meta[http-equiv='Content-Security-Policy']").get_attribute("content")
    assert meta is not None
    meta_directives = {part.strip() for part in meta.split(";") if part.strip()}
    server_directives = {part.strip() for part in SITE_CSP.split(";") if part.strip()}
    # A <meta> policy cannot carry `frame-ancestors`; everything else must be in both.
    assert meta_directives <= server_directives, sorted(meta_directives - server_directives)
    assert "default-src 'self'" in meta_directives


def test_the_csp_check_is_not_vacuous(open_stage: Any) -> None:
    """The other tests read `window.__csp` and expect it empty. Prove that the listener sees a violation when one happens."""
    page = open_stage()
    page.evaluate(
        """() => {
          const script = document.createElement("script");
          script.textContent = "window.__ran = true";
          document.head.appendChild(script);
        }"""
    )
    page.wait_for_function("window.__csp.length > 0")
    violations = page.evaluate("window.__csp")
    assert any(item.startswith("script-src") for item in violations), violations
    assert page.evaluate("window.__ran") is None, "the inline script ran, so the policy is not enforced"


# ---- honesty (contracts H4, H8) --------------------------------------------------------------------------------------


def test_the_replay_label_the_badge_and_the_scripted_label_are_shown(open_stage: Any) -> None:
    page = open_stage()
    expect(page.locator("#stg-label")).to_have_text(UI["replay_label"])
    expect(page.locator("#stg-label")).to_be_visible()
    expect(page.locator("#stg-badge")).to_have_text(STAGE["badge"])
    expect(page.locator("#stg-badge")).to_be_visible()
    expect(page.locator("#stg-status")).to_have_text("Paused")
    say = beat_where("forge", kind="say")
    seek(page, say["end_ms"])
    first_reply = page.locator(".stg-chat-entry[data-kind='say'] .stg-chat-label").first
    expect(first_reply).to_have_text(UI["scripted_label"])
    for label in page.locator(".stg-chat-entry[data-kind='say'] .stg-chat-label").all_inner_texts():
        assert label == UI["scripted_label"]
    assert page.problems == []


# ---- the operator wait -----------------------------------------------------------------------------------------------


def _play_to_the_wait(page: Any) -> dict[str, Any]:
    operator = beat_where("forge", pause="operator")
    page.locator(".stg-play").click()
    expect(page.locator("#stg-status")).to_have_text("Playing")
    advance(page, operator["start_ms"] + 2000)
    expect(page.locator("#stg-status")).to_have_text("Waiting for the operator")
    return operator


def test_play_stops_at_the_operator_wait_and_promote_continues(open_stage: Any) -> None:
    page = open_stage()
    operator = _play_to_the_wait(page)
    stopped_at = now_ms(page)
    assert operator["start_ms"] < stopped_at < operator["end_ms"]
    expect(page.locator(".stg-op-promote")).to_be_focused()
    advance(page, 3000)
    assert now_ms(page) == stopped_at, "the clock ran on past the operator wait"
    page.locator(".stg-op-promote").press("Enter")
    expect(page.locator("#stg-status")).to_have_text("Playing")
    advance(page, duration("forge") - stopped_at + 1000)
    expect(page.locator("#stg-status")).to_have_text("Ended")
    assert page.problems == []


def test_next_while_the_operator_waits_also_continues(open_stage: Any) -> None:
    page = open_stage()
    _play_to_the_wait(page)
    waiting_at = now_ms(page)
    page.locator(".stg-next").click()  # the same as pressing Promote: the wait is over and playback goes on
    expect(page.locator("#stg-status")).to_have_text("Playing")
    advance(page, 1000)
    assert now_ms(page) > waiting_at


# ---- the gates -------------------------------------------------------------------------------------------------------


def test_the_gates_show_a_word_and_g5_says_skipped_with_its_reason(open_stage: Any) -> None:
    page = open_stage()
    seek_end(page)
    expect(page.locator(".stg-slider")).to_have_value(str(duration("forge")))
    wanted = {
        beat["gate"]: beat["status"]
        for beat in ACTS["forge"]["beats"]
        if beat["kind"] == "gate" and beat["gate"] != "G7"
    }
    assert wanted["G5"] == "skipped", "the committed recording is expected to skip G5"
    for gate in ("G1", "G2", "G3", "G4", "G6", "G7"):
        item = page.locator(f".stg-gate[data-gate='{gate}']")
        word = item.locator(".stg-gate-word").inner_text()
        assert word.strip(), f"{gate} shows no state word"
        if gate in wanted:
            assert word == wanted[gate], gate
            expect(item).to_have_class(f"stg-gate is-{wanted[gate]}")
    g5 = page.locator(".stg-gate[data-gate='G5']")
    expect(g5).to_have_class("stg-gate is-skipped")
    expect(g5.locator(".stg-gate-word")).to_have_text("skipped")
    expect(g5.locator(".stg-gate-reason")).to_have_text(UI["skipped_reason_G5"])
    expect(g5.locator(".stg-gate-reason")).to_be_visible()
    assert page.problems == []


# ---- the attack act --------------------------------------------------------------------------------------------------


def test_the_attack_act_shows_three_decoy_reads(open_stage: Any) -> None:
    page = open_stage()
    open_act(page, "attack")
    # The G6 beat that caught the reads. The spec names "the second G6 beat", but in the committed recording the beat with
    # `decoy_reads` is the first one (the second G6 passes): it is found by its data, not by its place. See done/S84.md.
    caught = next(
        beat
        for beat in timeline("attack")
        if beat["kind"] == "gate" and beat["gate"] == "G6" and beat.get("room", {}).get("decoy_reads", 0) > 0
    )
    reads = caught["room"]["decoy_reads"]
    # Just after the beat ends, inside the gap before the next one; at the end of the act the ledger shows only its last 60 events.
    seek(page, caught["end_ms"] + GAP_MS // 2)
    alarms = page.locator("#stg-scene [id^='stg-decoy-'].is-alarm")
    expect(alarms).to_have_count(reads)
    open_pane(page, "ledger")
    rows = page.locator(".stg-ledger-row.is-alarm", has_text="decoy read")
    expect(rows).to_have_count(reads)
    open_pane(page, "blast")
    blast = page.locator("#stg-pane-blast")
    expect(blast).to_contain_text(f"touched: {reads}")
    expect(blast).to_contain_text(f"caught: {reads} decoy reads")
    for dimension in ("Network", "Files", "Compute"):
        card = blast.locator(f".stg-blast-cards >> text={dimension}").first
        expect(card).to_be_visible()
    assert blast.inner_text().count(UI["not_measured"]) >= 3
    assert page.problems == []


# ---- reduced motion --------------------------------------------------------------------------------------------------


def test_reduced_motion_never_autoplays_and_next_applies_a_whole_beat(open_stage: Any) -> None:
    page = open_stage(reduced_motion="reduce")
    play = page.locator(".stg-play")
    expect(play).to_have_attribute("aria-disabled", "true")
    expect(page.locator(".stg-reduced-hint")).to_have_text(UI["reduced_hint"])
    play.click(force=True)  # Playwright treats aria-disabled as disabled; a real visitor can still press it
    advance(page, 2000)
    assert now_ms(page) == 0
    expect(page.locator("#stg-status")).to_have_text("Paused")
    assert page.evaluate("document.getAnimations().length") == 0
    first = timeline("forge")[0]
    page.locator(".stg-next").click()
    expect(page.locator(".stg-slider")).to_have_value(str(first["end_ms"]))
    entry = page.locator(".stg-chat-entry").first
    expect(entry).to_have_text(f"{UI['task_label']}{first['text']}")
    expect(entry).not_to_have_class("stg-chat-entry stg-chat-bubble stg-chat-task is-typing")
    assert page.evaluate("document.getAnimations().length") == 0
    assert page.problems == []


# ---- the keys --------------------------------------------------------------------------------------------------------


def test_keys_work_inside_the_frame_and_nowhere_else(open_stage: Any) -> None:
    page = open_stage()
    slider = page.locator(".stg-slider")
    # Outside the frame: nothing happens.
    page.evaluate("document.activeElement.blur()")
    for key in ("ArrowRight", " ", "3", "r"):
        page.keyboard.press(key)
    assert now_ms(page) == 0
    expect(page.locator("#stg-status")).to_have_text("Paused")
    expect(page.locator(".stg-tab[data-id='forge']").first).to_have_attribute("aria-selected", "true")
    # Inside the frame: a click on the scene gives the frame the keys.
    page.locator("#stg-scene").click(position={"x": 5, "y": 5})
    page.keyboard.press("ArrowRight")
    assert now_ms(page) > 0
    page.keyboard.press("ArrowLeft")
    assert now_ms(page) == 0
    page.keyboard.press(" ")
    expect(page.locator("#stg-status")).to_have_text("Playing")
    page.keyboard.press(" ")
    expect(page.locator("#stg-status")).to_have_text("Paused")
    page.keyboard.press("3")
    expect(page.locator(".stg-tab[data-id='attack']").first).to_have_attribute("aria-selected", "true")
    seek(page, 3000)
    page.locator("#stg-scene").click(position={"x": 5, "y": 5})
    page.keyboard.press("r")
    expect(slider).to_have_value("0")
    assert page.problems == []


def test_typing_in_the_tamper_lab_does_not_trigger_a_key(open_stage: Any) -> None:
    page = open_stage()
    seek_end(page)
    open_pane(page, "tamper")
    page.locator(".stg-tamper-block").nth(1).locator(".stg-tamper-editbtn").click()
    field = page.locator(".stg-tamper-block").nth(1).locator(".stg-tamper-input")
    field.fill("")
    at = now_ms(page)
    for key in ("3", " ", "r", "ArrowLeft"):
        page.keyboard.press(key)
    assert now_ms(page) == at
    expect(page.locator("#stg-status")).not_to_have_text("Playing")
    expect(page.locator(".stg-tab[data-id='forge']").first).to_have_attribute("aria-selected", "true")
    expect(field).to_have_value("3 r")


# ---- the tamper lab (H7) ---------------------------------------------------------------------------------------------


def test_the_tamper_lab_breaks_the_chain_from_the_edited_block_and_reset_restores_it(open_stage: Any) -> None:
    page = open_stage()
    open_act(page, "software")
    seek_end(page)
    open_pane(page, "tamper")
    pane = page.locator("#stg-pane-tamper")
    expect(pane.locator(".stg-tamper-note-main")).to_have_text(UI["tamper_note"])
    expect(pane.locator(".stg-tamper-note-main")).to_contain_text("in your browser")
    expect(pane.locator(".stg-tamper-status")).to_have_text(UI["chain_ok"])
    blocks = pane.locator(".stg-tamper-block")
    total = blocks.count()
    assert total >= 3
    edited = 1
    blocks.nth(edited).locator(".stg-tamper-editbtn").click()
    blocks.nth(edited).locator(".stg-tamper-input").fill("changed by the visitor")
    expect(pane.locator(".stg-tamper-status")).to_have_text(UI["chain_broken"])
    for index in range(total):
        block = blocks.nth(index)
        broken = index >= edited
        expect(block.locator(".stg-tamper-word")).to_have_text("broken" if broken else "intact")
        assert ("is-failed" in block.get_attribute("class")) is broken, index
    pane.locator(".stg-tamper-reset").click()
    expect(pane.locator(".stg-tamper-status")).to_have_text(UI["chain_ok"])
    for index in range(total):
        expect(blocks.nth(index).locator(".stg-tamper-word")).to_have_text("intact")
        expect(blocks.nth(index)).to_have_class("stg-tamper-block is-passed")
    assert page.problems == []


# ---- the speed is remembered, and the page works without storage -----------------------------------------------------


def test_the_speed_is_remembered_across_a_reload(open_stage: Any) -> None:
    page = open_stage()
    speeds = page.locator(".stg-speed")
    page.locator(".stg-speed", has_text="2x").click()
    expect(page.locator(".stg-speed", has_text="2x")).to_have_attribute("aria-pressed", "true")
    assert page.evaluate("window.localStorage.getItem('toolforge-stage-speed')") is not None
    page.reload()
    page.locator("#stage").scroll_into_view_if_needed()
    expect(page.locator("#stg-frame")).to_be_visible()
    expect(page.locator(".stg-speed", has_text="2x")).to_have_attribute("aria-pressed", "true")
    expect(speeds.filter(has_text="1x")).to_have_attribute("aria-pressed", "false")
    assert page.problems == []


def test_the_stage_loads_at_normal_speed_when_storage_throws(open_stage: Any) -> None:
    page = open_stage(init_scripts=(NO_STORAGE,))
    expect(page.locator(".stg-speed", has_text="1x")).to_have_attribute("aria-pressed", "true")
    page.locator(".stg-speed", has_text="4x").click()
    expect(page.locator(".stg-speed", has_text="4x")).to_have_attribute("aria-pressed", "true")
    page.locator(".stg-play").click()
    expect(page.locator("#stg-status")).to_have_text("Playing")
    assert [p for p in page.problems if "pageerror" in p] == []


# ---- widths ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("width", [320, 360, 390, 768, 1100, 1280])
def test_nothing_makes_the_page_wider_than_the_window(open_stage: Any, width: int) -> None:
    page = open_stage(width=width, height=800)
    open_act(page, "software")
    seek_end(page)
    for pane in ("session", "code", "ledger", "blast", "tamper"):
        open_pane(page, pane)
        wide = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert wide <= 0, f"{pane} at {width}px makes the page {wide}px too wide"
    open_pane(page, "session")
    for selector in (".stg-sess-scroll", ".stg-code-body"):
        overflow = page.evaluate(
            "(sel) => { const el = document.querySelector(sel); return el ? getComputedStyle(el).overflowX : null; }",
            selector,
        )
        assert overflow in ("auto", "scroll", None), f"{selector} at {width}px has overflow-x {overflow}"
    phone_tabs = page.locator(".stg-phone-tabs")
    if width < 760:
        expect(phone_tabs).to_be_visible()
    else:
        expect(phone_tabs).to_be_hidden()
    assert page.problems == []


# ---- off screen ------------------------------------------------------------------------------------------------------


def test_the_replay_pauses_when_scrolled_away_and_resumes_when_it_is_back(open_stage: Any) -> None:
    page = open_stage(height=700)
    page.locator(".stg-play").click()
    advance(page, 1500)
    before = now_ms(page)
    assert before > 0
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    expect(page.locator("#stg-status")).to_have_text("Paused (scrolled out of view)")
    held = now_ms(page)
    advance(page, 3000)
    assert now_ms(page) == held, "time moved while the stage was out of view"
    page.locator("#stage").scroll_into_view_if_needed()
    expect(page.locator("#stg-status")).to_have_text("Playing")
    advance(page, 1000)
    assert now_ms(page) > held
    assert page.problems == []


# ---- every way of failing ends in the written tour (H9) --------------------------------------------------------------


def _abort(context: Any) -> None:
    context.route("**/data/stage.json", lambda route: route.abort())


def _truncated(context: Any) -> None:
    context.route(
        "**/data/stage.json",
        lambda route: route.fulfill(status=200, content_type="application/json", body="{"),
    )


def _wrong_shape(context: Any) -> None:
    context.route(
        "**/data/stage.json",
        lambda route: route.fulfill(
            status=200, content_type="application/json", body='{"schema": 2, "acts": []}'
        ),
    )


def _no_script(context: Any) -> None:
    context.route("**/data/stage_script.json", lambda route: route.fulfill(status=404, body="not found"))


@pytest.mark.parametrize(
    "failure", [_abort, _truncated, _wrong_shape, _no_script], ids=lambda f: f.__name__.strip("_")
)
def test_every_failure_mode_ends_in_the_written_tour(open_stage: Any, failure: Callable[[Any], None]) -> None:
    page = open_stage(route=failure, wait_for="fallback")
    fallback = page.locator("#stg-fallback")
    expect(fallback).to_be_visible()
    expect(fallback.locator("a[href='#tour']")).to_be_visible()
    expect(page.locator("#stg-frame")).to_be_hidden()
    expect(page.locator("#tour")).to_be_attached()
    assert [p for p in page.problems if p.startswith("pageerror")] == []
    assert page.evaluate("window.__csp") == []


# ---- themes ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_both_themes_load_without_a_console_error(open_stage: Any, scheme: str) -> None:
    page = open_stage(color_scheme=scheme)
    expect(page.locator("#stg-frame")).to_be_visible()
    expect(page.locator("#stg-label")).to_be_visible()
    seek_end(page)
    assert page.evaluate(f"window.matchMedia('(prefers-color-scheme: {scheme})').matches")
    assert page.problems == []
    assert page.evaluate("window.__csp") == []


# ---- no IntersectionObserver -----------------------------------------------------------------------------------------


def test_without_an_intersection_observer_the_stage_waits_for_the_button(open_stage: Any) -> None:
    page = open_stage(init_scripts=(NO_OBSERVER,), wait_for=None)
    page.locator("#stage").scroll_into_view_if_needed()
    page.wait_for_load_state("networkidle")
    assert "stage/stage.js" not in paths(page)
    expect(page.locator("#stg-frame")).to_be_hidden()
    page.locator("#stg-start").click()
    expect(page.locator("#stg-frame")).to_be_visible()
    assert "stage/stage.js" in paths(page)
    assert page.problems == []


def test_the_repository_address_is_only_the_one_the_page_gives(open_stage: Any) -> None:
    """The stage links to the repository from the page's `data-blob`, never from its own files (R11)."""
    page = open_stage()
    blob = page.locator("#stage").get_attribute("data-blob")
    assert blob is not None and blob.startswith(REPO)
    hrefs = page.locator("#stg-frame a[href^='http']").evaluate_all("els => els.map(el => el.href)")
    assert all(href.startswith(blob) for href in hrefs), hrefs
