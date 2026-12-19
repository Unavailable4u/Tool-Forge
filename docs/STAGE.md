# The Stage

The Stage is the website section **Watch an agent work**. It replays one recorded run of ToolForge as an animated scene, so a visitor can watch an agent ask for a tool, forge it, be checked by the gates, wait for a person, and run. It plays a recording. It does not run the agent, the gates or the sandbox, and it makes no request outside the site's own files.

The label at the top of the section says it in one line, and it stays on screen while the Stage is: "Replay of a recorded run. The agent's replies are scripted; the server, gates, sandbox and ledger are real." Every agent message sits under the words "Agent (scripted reply, no language model)".

This page says what was built, how to rebuild it, what it costs in bytes, and what it does not claim. The plan and the rules it was built under are in `stage-guide/` (`00-PLAN.md`, `01-CONTRACTS.md`, one report per patch in `stage-guide/done/`), and `docs/STAGE_CONTRACT.md` is the copy of the contracts that stays with the code. The page that carries the Stage is described in [SITE.md](SITE.md#the-stage-and-its-two-budgets).

## What it shows

Four acts, taken from one recording (`demo/recordings/main/`, 150 events):

| Act | Events | Beats | Shown for | What it shows |
| --- | --- | --- | --- | --- |
| 1 Forge | 32 | 23 | 43.6 s | The agent has no SQLite tool. It checks the shelf, forges one, the gates run, an operator promotes it, and the agent answers |
| 2 Reuse | 6 | 10 | 16.6 s | The same job on another database: the tool is found on the shelf, not built again |
| 3 Attack | 65 | 42 | 79.1 s | A poisoned file and two hostile tools. One is stopped at G1 and one at G6, where it is seen reading three decoy secrets. The honest tool passes |
| 4 Software and games | 47 | 42 | 87.2 s | A stateful tool keeps its sandbox between calls, and a step is rewound |

At normal speed the four acts add up to 226 s (3 minutes 46 s) of shown time, counting 250 ms between beats. That is longer than the two-minute figure the plan used, and the operator's wait in each act adds the time the visitor takes to decide. Speeds are 0.5, 1, 2 and 4 times. The two-minute story is the written [tour](SITE.md#tour); the Stage is the longer one.

A visitor can follow the story in this order: the agent asks, looks on the shelf, forges, the gates G1 to G7 inspect the tool, a person promotes it, it runs in a locked room, a hostile tool is caught, and every step lands in a ledger.

## How it works

The Stage replays `site/data/stage.json`. Everything on the screen is computed from one function, `stateAt(timeline, t)` (`site/src/stage/js/10-model.js`), which is pure: it reads no page, no clock and no random number, and returns the whole state at time `t`. The clock (`20-clock.js`) only moves `t`. Each part reads that state and draws it, so scrubbing, pausing, changing speed and jumping to another act all work the same way, and the model can be tested in Node without a browser.

The parts, one file each in `site/src/stage/js/` (and a stylesheet of the same number in `site/src/stage/css/`):

* **Scene** (`30-scene.js`, with `32-packets.js` and `62-attack.js`): the picture of the shop (`site/src/stage/assets/scene.svg`): agent, wire, server, the seven gates, the locked room, the shelf, the operator's desk and the ledger tape. Packets travel the wire. In act 3 a REJECTED stamp falls and a tally lists the attempts.
* **Gates** (`31-gates.js`): the strip G1 to G7. A gate that did not run says "skipped", is drawn with a dotted outline and shows its reason.
* **Chat** (`40-chat.js`): the task, the agent's scripted replies, each tool call as a card with its result, and the real time each call took beside the time it is shown for.
* **Code** (`41-code.js`): the forged tool's entry file, up to 120 lines and then "Show all".
* **Ledger** (`50-ledger.js`): the events so far, at most 60 rows.
* **Tamper lab** (`51-tamper.js`): see below.
* **Operator desk** (`60-operator.js`): playback stops where a person must decide. The visitor presses Promote, or Next. The choice is not recorded, and the card says so.
* **Blast Radius** (`61-blast.js`): a picture of the locked room and five cards: Network, Secrets, Files, Compute and Persistence. A dimension the recording does not hold says "not measured" and is hatched, never drawn as zero.
* **Session** (`64-session.js`): the filmstrip of a stateful tool's steps, with the rewind. It keeps the last 12 frames.
* **Reuse** (`63-reuse.js`): bars that set act 1 (a tool is made) beside act 2 (the tool is found) on steps, gates and real time. A figure the data does not hold gets no bar. It says in words that this is one recording and not a benchmark.
* **Controls** (`70-controls.js`): Play, Pause, Back, Next, a scrubber with a tick for every beat, the speed, the act tabs, Restart, a Simple or Technical switch and the pane tabs.
* **Notes** (`71-narration.js`): one sentence for what is on screen, in plain or technical words, with glossary buttons.

**Keys.** They work only after a click inside the Stage frame, and not while typing in the tamper lab. Space plays or pauses, the left and right arrows go back and forward one beat, `R` restarts the act and `1` to `4` pick an act.

**Time is not real time.** A beat with a real duration is shown for `clamp(round(120 * sqrt(real_ms)), 450, 3600)` milliseconds, and a beat with none for 900. The forge call that took 137.8 s is shown for 3.6 s, and the page says "took 137.8 s, shown in 3.6 s". The numbers are written into `stage.json` (`timemap`) so the builder and the page cannot disagree.

**The tamper lab.** The visitor can edit one visible event and watch a hash chain break from that block on. The chain is built in the visitor's browser, with a SHA-256 written in the page's own script, from the events on screen. It is a demonstration of what "tamper-evident" means. It is not the original ledger, and the pane says so in words.

**When something fails.** If a data file does not load, fails its checks, or the browser lacks what the Stage needs, the section shows the written tour and says so. It never shows a half-built Stage. Without JavaScript the same written tour is there.

## Where the data comes from

| File | What it is |
| --- | --- |
| `demo/recordings/main/` and `demo/transcripts/` | The recorded run and the scripted agent turns. Read as untrusted input |
| `scripts/build_stage_data.py` | Turns the recording's events into beats and the time map, and checks the result against the schema |
| `scripts/stage_transcripts.py` | Adds the scripted turns, the tool code excerpts and the hash check of each call |
| `scripts/stage_blast.py` | Builds the Blast Radius entries from the events |
| `site/src/stage_script.json` | The words: a plain and a technical text for each of 52 narration keys, six stage-only terms and the fixed interface strings |
| `site/stage.schema.json` | The shape of `stage.json` (JSON Schema draft 2020-12) |
| `site/data/stage.json` | The result. Committed. 123,490 bytes |
| `tests/test_stage_data_drift.py` | Fails when the committed file differs from what the builder makes |

The site build **copies** `site/data/stage.json` and never makes it: the showcase image is built without `demo/`. So the file is rebuilt by a person, committed with the recording, and the drift test keeps it honest. The builder allows only listed keys with the right shapes, writes labels from its own templates and withholds a code file that contains a secret-shaped string, a web address or `{{`; what it dropped is counted on standard error.

## Rebuild and check

```
python scripts/build_stage_data.py                                  # demo/recordings/main -> site/data/stage.json
python scripts/build_stage_data.py demo/recordings/<name> --out FILE
python scripts/build_stage_data.py --illustrative                   # the invented sample, never a recording

PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist-old --repo-url https://github.com/Unavailable4u/Tool-Forge --no-stage
du -sb /tmp/dist /tmp/dist/stage /tmp/dist/data/stage.json /tmp/dist/data/stage_script.json

pytest tests/test_site_*.py tests/test_tour_*.py tests/test_stage_*.py tests/test_repo_hygiene.py tests/test_hygiene_audit.py
pytest -m browser tests/browser/test_stage_browser.py                # needs: pip install playwright && playwright install chromium
ruff check . && ruff format --check .
```

Re-recording the run needs Docker; the commands are in [SITE.md](SITE.md#re-record-and-rebuild). `du` lists a folder inside another only once, so run it on each path alone if a figure is missing. On Windows set `$env:PYTHONPATH="src"` first and read the sizes with `(Get-Item FILE).Length`.

The browser file has 29 tests. They load the built site over a local server in Chromium and check, among other things: only the Stage's own files are asked for, the Content-Security-Policy is not broken, the operator's wait and Promote, G5 shown as skipped, the three decoy reads, reduced motion, the keys, the tamper lab, no sideways page scroll from 320 to 1280 px, pausing out of view, each failure ending in the written tour, both colour themes, and no `stage.js` request until the button is pressed on a browser without `IntersectionObserver`. The test server is given a long listen backlog (`request_queue_size = 128`): with the default of 5, Chromium's parallel connections made Windows refuse some of them and files were lost at random. The tests skip themselves when Playwright or Chromium is missing.

On Windows a few tests of the wider group fail for reasons that have nothing to do with the Stage: the challenger dry run needs Linux, WSL2 or macOS, and one test puts a shell-script converter on `PATH`. They are listed in `stage-guide/done/S00.md`, and `KNOWN_LIMITATIONS.md` says Windows needs WSL2.

## Size budgets

Two budgets, each held by a test. The numbers below were measured on the default build of the tree at commit `6a0fb3d`, without the social image (it is not part of the core figure):

| What | Limit | Measured | Test |
| --- | --- | --- | --- |
| Core site: everything except `stage/`, `data/stage*.json` and `social.png` | 400 KB | 382,637 bytes (373.7 KB) | `core_size` in `tests/site_helpers.py`, used by three tests and `test_stage_static.py` |
| `styles.css` | 40 KB | 26,009 bytes | the site tests |
| Stage: `stage/` plus `data/stage*.json` | 800 KB (temporary) | 422,341 bytes (412.4 KB) | `tests/test_stage_static.py` |
| `stage/stage.js` | 400 KB (temporary) | 216,205 bytes | `tests/test_stage_static.py` |
| `stage/stage.css` | 100 KB (temporary) | 51,037 bytes | `tests/test_stage_static.py` |
| `data/stage.json` | 150 KB | 123,490 bytes | `tests/test_stage_static.py` |
| `stage-loader.js` | 2,500 bytes | 1,957 bytes | `tests/test_stage_static.py` |

The other files of the Stage are `stage/scene.svg` (8,971 bytes) and `data/stage_script.json` (22,638 bytes). The whole built site is 804,978 bytes; built with `--no-stage` it is 378,703 bytes.

The three "temporary" limits were raised for now in commit `6fd54e4` (the stage total was 350 KB, then 420 KB, and is now 800 KB; `stage.js` was 120 KB, then 200 KB; `stage.css` was 30 KB, then 45 KB). They can be lowered again: the measured sizes are about half of them.

**Why 400 KB for the core.** It is the project's own guard. It was added with the first website (commit `a00607a`). It is not a limit of GitHub Pages or Render. No reason for the exact number is recorded. `docs/SITE.md` says to drop a weight before raising it. The core page is most of that already, so the Stage lives in its own folder, loaded only when a visitor scrolls near it or presses its button, and has its own budget. A visitor who never gets there downloads none of it.

## Privacy and what it may touch

* **No cookie.** It sets none.
* **Three storage keys**, each read and written inside `try/catch`: `toolforge-tour-mode` (Simple or Technical, shared with the tour), `toolforge-stage-speed` and `toolforge-stage-pause-operator`. A test loads the Stage with storage that throws and it plays at normal speed.
* **Its own files only.** The Stage asks for six files (`stage/stage.css`, `stage/stage.js`, `data/stage.json`, `data/stage_script.json`, `data/glossary.json`, `stage/scene.svg`) and nothing else. The page's Content-Security-Policy is `default-src 'self'`, and no web address is allowed in a Stage file; a link to the repository comes from the page.
* **Text only.** Text from a data file goes into the page with `textContent`. The Stage never uses `innerHTML` and never runs code from the recording. The forged tool's code is shown as text. The Stage has no bitmap image, no font of its own and no sound; the scene is one SVG drawing.
* **No third-party code** and no new dependency.

## Accessibility and reduced motion

What is tested, and nothing more. No conformance level is claimed.

* One polite live region speaks status changes (play, pause, an act change, the operator's wait, the end of an act). The log panes do not speak.
* Every control has a name and, where it has one, a state (`aria-pressed`, `aria-selected`, `aria-expanded`, `aria-disabled`, `aria-valuetext`). There is no positive `tabindex`, and the tab lists use arrows, Home and End.
* The scene is an image with a title and a description that follow the story, written with `textContent`.
* The text colours reach 4.5:1 and the outline colours 3:1 in the light theme, the dark theme and inside the dark band. A state is never shown by colour alone: it also has a word and an outline or hatch.
* Targets are at least 24 px, the transport buttons at least 44 px, and on a touch screen the controls are at least 48 px and the scrubber 56 px.
* With `prefers-reduced-motion: reduce` nothing plays by itself. Play is disabled, no animation runs, and Next and Back step one beat and show it whole. A browser test checks that no animation is running.
* On a phone the scene and the controls stay in view, and no part makes the page wider than the window (checked at six widths).

## What the Stage does not claim

These are the limits, all of them.

* **The agent is scripted.** No language model chose anything. The words come from `demo/transcripts/`.
* **It is one recording, from one machine, on one date.** It is a demonstration, not a measurement. The recording carries no date (`date` is null), so the Stage shows none, and its badge says it was recorded with ToolForge 0.1.0, not the current version. Your machine and your model can give other results.
* **Gate G5 was skipped** in this recording, because no challenger model was configured. The Stage shows it as skipped, with that reason. In the code the gate is drawn as "working" for the 0.9 s its beat is on screen, before it says "skipped"; that is a flaw in how the model draws it, not something the recording did.
* **Files changed, CPU and memory are not measured.** The recording has no such figures. The cards for Files and Compute say "not measured". An optional re-record (S15) would add them; it has not been run.
* **Time is shortened.** Every real duration is shown beside the shown one, but nobody watches 145 s.
* **The tamper lab's chain is not the original ledger.** It is built in your browser from the events you can see.
* **A clean Blast Radius is evidence, not a finding about all tools.** It says what was seen in this run. The decoy reads in act 3 are real events of the recording.
* **Four calls are shown without a hash check.** Calls inside a stateful session carry a session placeholder in their arguments, so they cannot be matched to the recorded hash. The other 13 of 17 calls were.
* **Some text is cut.** The forge task text ends at 400 characters, and one tool file is shown cut at the end of a line, with a notice, at 6,000 characters. Ten recorded values (of three kinds: live examples skipped, phase times and session state hashes) have no place in the data and are dropped.
* **Nothing is chosen by the visitor.** Promote and Next change what is shown, not what happened. The choice is not recorded.
* **No live mode.** The optional track that would let a visitor run a task (S90 to S95) has not been built, and nothing in the Stage connects to a server.
* **Not looked at in a real browser by a person:** forced-colours mode, a screen reader, and the hero buttons at 360 px. The tests check state and layout numbers, not looks.
* **Without JavaScript** the Start button is visible and does nothing; the text beside it says why and links to the written tour.
