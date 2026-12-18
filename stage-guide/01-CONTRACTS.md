# 01 Contracts

Every patch obeys this file. `S01` copies it into the repository as `docs/STAGE_CONTRACT.md`; from then on that copy is the one that counts, and a change to it needs a line in the Decisions log of `LEDGER.md` and a check of every patch that reads it.

## 1. Rules that never bend

### Honesty (H)

* **H1** The stage plays recorded events. It never invents an event, a time, a number, a result or a tool name.
* **H2** A gate that did not run says `skipped`. It is drawn hatched, with the reason, and is never drawn as passed. In the committed recording G5 is skipped (no challenger model was configured).
* **H3** A value that was not measured says "not measured" and is hatched. It is never drawn as zero or as a tick. The dimensions the recording does not hold (CPU, memory, files changed) are "not measured" until `S15`.
* **H4** A label "Replay of a recorded run. The agent's replies are scripted; the server, gates, sandbox and ledger are real." is always visible while the stage is on screen, and the badge from `stage.json` (`badge`) sits beside it.
* **H5** Animation time is not real time. Every beat that has a real duration shows it ("took 137.8 s, shown in 3.6 s"). The time map is in section 5.
* **H6** The stage never says a tool is "safe". It says what was checked and what was seen. A clean result is "evidence, not proof".
* **H7** The tamper lab says in words that its chain is built in the visitor's browser from the visible events, and is not the original ledger.
* **H8** An agent message is always shown under the label "scripted reply, no language model".
* **H9** If a data file fails to load or fails validation, the section falls back to the written tour and says so. It never shows a half-built stage.

### Safety and site rules (R)

* **R1** All text from a data file goes into the page with `textContent` or `createTextNode`. Never `innerHTML`, `insertAdjacentHTML`, `outerHTML`, `document.write`, `eval`, `new Function`, `setAttribute('style', ...)`.
* **R2** No inline `<script>`, no inline `style=` attribute in any HTML, no event-handler attribute. Set presentation with classes and with `element.style.setProperty('--x', ...)` for custom properties (the CSSOM is allowed by `default-src 'self'`; a `style` attribute is not). SVG geometry attributes (`transform`, `d`, `x`, `cx`, `stroke-dashoffset`) may be set with `setAttribute`.
* **R3** The only requests the stage makes are to its own files: `stage/stage.css`, `stage/stage.js`, `data/stage.json`, `data/stage_script.json`, `data/glossary.json`, `stage/scene.svg` (if loaded separately). No other URL, no `connect-src` change (until the optional live track).
* **R4** No cookie. Storage only inside `try/catch`, and only these keys: `toolforge-tour-mode` (Simple or Technical, shared with the tour), `toolforge-stage-speed`, `toolforge-stage-pause-operator`. The page must work with storage blocked.
* **R5** No third-party code and no new dependency. No font other than the three the site already ships. `stage.css` has no `@import` and no `url(` at all: the stage ships no images and no fonts of its own, and icons are inline SVG paths. It holds no hex colour either, with one exception: the `--stg-indigo` token lines in `css/00-tokens.css` (rule R8 and `02-STYLE-AND-MOTION.md`). The one extra file, `stage/scene.svg`, is fetched as text and added with `DOMParser` and `importNode`.
* **R6** Every animation has a reduced-motion path: with `prefers-reduced-motion: reduce` nothing autoplays, loops or moves; the stage steps with Next and Back and shows each state at once.
* **R7** Nothing is conveyed by colour alone. Each state also has a word and an outline or hatch style.
* **R8** Text colours meet WCAG AA in both themes. Use the site's tokens (`02-STYLE-AND-MOTION.md`); a new token needs a contrast check like `tests/test_site_html.py::test_text_colours_meet_aa_contrast`. The site has no indigo token (only the dashboard has `--work`), so S22 defines `--stg-indigo` in `css/00-tokens.css`: `#24307a` in the light theme, `#a3b0ff` in the dark theme and inside `.room` (the stage sits in a `.room` band, so the second value is the one people see). S22 adds a test that both values reach 4.5:1 against the surface they sit on.
* **R9** Files use LF endings and contain nothing shaped like a secret (`tests/test_repo_hygiene.py`).
* **R10** The stage must be silent: no sound, no vibration.
* **R11** No web address in any stage file. `tests/test_site_offline.py::test_every_address_in_the_site_is_the_repository_or_on_the_list` scans every built `.html`, `.css`, `.js`, `.json` and `.svg` for `http://` and `https://`. The only thing it forgives is `xmlns="http://www.w3.org/2000/svg"` on the root of an `.svg` file. So stage JavaScript never writes the SVG namespace address: it creates SVG elements with `sceneSvg.namespaceURI` (the namespace of the scene it already parsed). A link to the repository comes from the page, never from a stage file.
* **R12** Every `forge_submit` shown on the stage carries code (section 2, Code). The builder still withholds a file whose text looks like a secret (`toolforge.verify.secretscan`, or the shapes in `tests/test_repo_hygiene.py`): `tests/test_repo_hygiene.py` only checks secret shapes in `.env.example`, so the stage data file is not covered by it and the builder is the guard.

## 2. The data file `site/data/stage.json` (schema 1)

Built by `scripts/build_stage_data.py` (S10, S11, S13, S14). Validated by `site/stage.schema.json` (S01). The sample `site/src/stage_illustrative.json` (S01) follows the same schema and says `"source": "illustrative"`.

```
{
  "schema": 1,
  "source": "recording" | "illustrative",
  "badge": "Recorded from a real run on 2026-12-12, ToolForge 0.1.0",
  "caveats": ["The agent's replies were scripted. No language model chose what to do."],
  "recording": {
    "agent": "scripted", "isolated": true, "mode": "replay", "sandbox": "docker",
    "date": "2026-12-12" | null, "toolforge_version": "0.1.0", "seed": 7,
    "events": 150, "ledger_files": 14, "ledger_files_verified": 14, "g5": "skipped"
  },
  "timemap": { "min_ms": 450, "max_ms": 3600, "gap_ms": 250, "factor": 120 },
  "events": [ Event, ... ],
  "acts": [ Act, ... ],
  "code": { "<tool@version>": Code },
  "blast": { "<act id>": [ Blast, ... ] }          // a list: one entry per tool that reached G6 in that act
}
```

### Event (what the ledger pane lists)

```
{ "i": 0, "act": "forge", "t_ms": 12, "type": "forge.gate.started",
  "label": "G1 started", "tool": "sqlite_query@1.0.0", "gate": "G1",
  "facts": { "duration_ms": 356, ... } }          // only keys the builder allows
```

`label` is written from a fixed template, never copied from the recording. `facts` holds only integers, booleans, gate ids, 12-character hash prefixes and words from closed lists (see `scripts/build_tour_data.py`: `FACTS`, `METRICS`, `PERMISSIONS`, `CHOICES`).

**The tour builder's tables are not enough for the stage** (checked against `scripts/build_tour_data.py` at commit 9dd0239). The recording holds 150 events; the tour's `LABELS` have no template for `sandbox.created`, `sandbox.audit`, `sandbox.destroyed` (54 events) or for `forge.session.opened`, `forge.session.step`, `forge.session.rewound`, `forge.session.closed` (6 events), so a builder that only keeps events with a tour label drops 60 of 150. S10 therefore has its own `STAGE_LABELS` (the tour's labels plus the ten missing types), and its own fact keys: the tour's `FACTS` lacks `step`, `from_step`, `to_step`, `steps`, `state_bytes` and `snapshot_bytes`, and its `METRICS` lacks `egress` (the one allowed value is the string `"not applicable (no network)"`). S10 imports the tour's tables with `importlib` and extends copies of them; it never edits `build_tour_data.py`. The sample file and the schema allow the same keys.

### Act

```
{ "id": "forge", "number": 1, "title": "Forge", "shows": "one line from demo/acts.py",
  "task": { "id": "sqlite_join", "prompt": "authored text of the task" },
  "result": { "answered": true, "checker": "accepted" | "rejected", "steps": 3, "requests": 4,
              "wall_ms": 145230, "tokens_estimated": 25822, "sibling": false },
  "beats": [ Beat, ... ] }
```

### Beat (what the stage plays, in order)

Common fields on every beat:

```
{ "id": "forge-007", "kind": "<kind>", "at_ms": 412, "show_ms": 2264,
  "parts": ["server", "gate-G1"], "events": [3, 4], "narration": "gate.G1.passed",
  "pause": null | "operator" }
```

`at_ms` is the real offset from the first event of the act (null for beats that come from the transcript only). `show_ms` is the display time (section 5). `events` indexes into the top-level `events`.

| kind | Extra fields | Comes from |
| --- | --- | --- |
| `task` | `text` (the authored task prompt) | `demo/tasks.py` and `demo/acts.py` |
| `say` | `text` (the scripted agent line, at most 240 characters) | `demo/transcripts/*.json` `turns[].say` |
| `call` | `tool` (a meta-tool name), `args` (`{ "chars": 58, "sha12": "41865e6fd3e3", "verified": true, "preview": "..." or null }`) | transcript turn, hash checked against the recording |
| `result` | `tool`, `ok`, `duration_ms`, `result_chars`, `step` | `recording/transcript.json` calls |
| `shelf` | `outcome`: `found` or `empty` | derived: `found` exactly when the act has no `forge.submitted` event and `sibling` is true |
| `lifecycle` | `phase`: `submitted`, `verifying`, `verified`, `verified_basic`, `rejected`; `tool`; optional `permissions` (`{network_hosts, secrets, inputs, browser}`); `verified_basic` always carries the text that gate G5 was skipped | `forge.submitted`, `forge.verifying`, `forge.verified` (phase is `verified_basic` when its `to` fact says so: in the committed recording every tool is `verified_basic`, because G5 was skipped), `forge.rejected` |
| `gate` | `gate` (G1 to G6), `status` (`passed`, `failed`, `skipped`), `duration_ms`, `facts`, `room` (see below) | `forge.gate.started` plus its `passed`, `failed` or `skipped` |
| `operator` | `tool`; `pause: "operator"` | `forge.promoted` |
| `run` | `tool`, `ok`, `duration_ms`, `result_bytes`, `truncated`, `room` | `forge.call.started` plus `forge.call.finished` |
| `sandbox` | `phase`: `created`, `audit`, `destroyed` | `sandbox.*` events outside any gate or run |
| `decoy` | `phase`: `seeded`, `read`; `count` | `canary.*` events outside any gate or run |
| `session` | `phase`: `opened`, `step`, `rewound`, `closed`; `step`; `from_step` | `forge.session.*` |
| `verdict` | `checker` | `recording/transcript.json` act `checker` |

`room` folds the sandbox events that happened inside a gate or a run into that beat: `{ "opened": true, "decoys_seeded": true, "audited": true, "destroyed": true, "decoy_reads": 3 }`. A gate beat with `decoy_reads > 0` is what drives the Blast Radius burst.

The exact rules that turn events into beats, and the figures the tests pin, are in section 11.

### Closed list of narration keys

`task.prompt`, `say.agent`, `call.forge_find`, `call.forge_submit`, `call.forge_run`, `call.forge_session_rewind`, `call.forge_session_close`, `result.ok`, `result.failed`, `shelf.found`, `shelf.empty`, `lifecycle.submitted`, `lifecycle.verifying`, `lifecycle.verified`, `lifecycle.verified_basic`, `lifecycle.rejected`, `gate.G1.passed`, `gate.G1.failed`, `gate.G1.skipped`, and the same three for G2 to G6, `operator.promote`, `run.ok`, `run.failed`, `sandbox.created`, `sandbox.audit`, `sandbox.destroyed`, `decoy.seeded`, `decoy.read`, `session.opened`, `session.step`, `session.rewound`, `session.closed`, `verdict.accepted`, `verdict.rejected`, `act.intro.forge`, `act.intro.reuse`, `act.intro.attack`, `act.intro.software`. The list is the `narrationKey` enum in `site/stage.schema.json`. The builder (S10, S11) may only emit these; the script (S12) must have text for every one.

### Code (the forged tool's entry file, shown by the code viewer)

```
{ "file": "tool.py", "text": "...", "truncated": false, "manifest": { "name": "sqlite_query", "version": "1.0.0",
  "description": "...", "permissions": { "network": [], "secrets": [], "inputs": true, "browser": false } } }
```

Text is capped at 6000 characters. **Every** `forge_submit` carries code, in every act that has one (forge 1, attack 3, software 1: five keys, `sqlite_query@1.0.0`, `expense_totals@0.1.0`, `expense_totals_quiet@0.1.0`, `csv_totals@1.0.0`, `blackjack_session@1.0.0`). The key is `name@version` from the manifest. The code comes from the authored transcript (`demo/transcripts/*.json`, `turns[].reply.arguments.package`), not from the recording. The five `tool.py` files pass the secret scan, hold no web address and no `{{` (a test in S11 keeps it so). A file that does match a secret shape is not shown: `{ "file": "tool.py", "text": null, "withheld": "reason" }`.

### Blast (a list per act, built by S13, enriched by S15)

`blast` maps an act id to a **list** of entries, one for each tool that reached gate G6 in that act (the attack act has two: `expense_totals_quiet@0.1.0` and `csv_totals@1.0.0`). The reuse act has no G6, so its one entry is built from the run instead (`"source": "run"`).

```
{ "tool": "expense_totals_quiet@0.1.0", "source": "gate" | "run",
  "network":   { "status": "no_route" | "observed" | "none_observed" | "not_measured", "attempts": null | 0 },
  "secrets":   { "status": "observed" | "none_observed" | "not_measured", "decoys_planted": 6, "seeded_batches": 1, "decoys_touched": 3 },
  "files":     { "status": "not_measured" },
  "compute":   { "status": "not_measured" },
  "persistence": { "status": "measured" | "not_measured", "sandboxes_created": 3, "sandboxes_destroyed": 3 },
  "verdict": "caught" | "clean" | "not_measured" }
```

Where each figure comes from (all of it is in the recording; nothing is estimated):

* **Gate entries.** The `forge.gate.passed` or `forge.gate.failed` event of G6 carries real figures in `metrics`: `decoys_planted` (6 in every G6 of the recording), `decoy_events` (3 for `expense_totals_quiet`, 0 for the clean tools), `egress` (`"not applicable (no network)"`) and `hardening_confirmed`. So `secrets.decoys_planted` is `metrics.decoys_planted`, `network.status` is `no_route` when `egress` says there was no network, and `network.attempts` is `null` (a G6 event does not count attempts; null is "not measured", not zero).
* **`decoys_touched`** is the number of `canary.read` events inside the G6 span (3 for `expense_totals_quiet`, which equals its `decoy_events` metric; the builder checks the two agree and fails loudly if not). **`seeded_batches`** is the number of `canary.seeded` events in the span: one event per sandbox that had decoys planted, so it counts batches, not decoys.
* **Run entry (reuse).** `network.status` is `none_observed` with `attempts` taken from the `egress_attempts` fact of `forge.call.finished` (0), `secrets.decoys_touched` is the count of `canary.read` in the run (0), `secrets.decoys_planted` is `null`, `source` is `run`.
* **Persistence** counts the `sandbox.created` and `sandbox.destroyed` events of that tool in that act. Equal counts mean nothing was left behind. Expected: forge `sqlite_query` 4 and 4; reuse 1 and 1; attack `expense_totals_quiet` 3 and 3, `csv_totals` 4 and 4; software `blackjack_session` 6 and 6.
* **Verdict.** `caught` when `decoys_touched` is above 0; `clean` when the span was measured and `decoys_touched` is 0; `not_measured` otherwise. A clean verdict is "evidence, not proof" (H6).
* **Files and compute** are `not_measured` until S15.

Careful with the decoy numbers (H1). In the recording, `canary.seeded` is one event per sandbox that had decoys planted, so `seeded_batches` counts batches, not decoys. `decoys_touched` is the number of `canary.read` events (the tour says the hostile tool "touched three planted decoys"). The `decoy_events` fact on `forge.call.finished` is NOT a count of touches: it is 1 on clean calls too, because it counts the seeding event. Never use it as "touched" (the G6 `metrics.decoy_events` is a different thing and is a fair cross-check). The scene draws three decoy slots (the G6 design plants fake keys, an SSH key and an `.env` file, see `docs/verification.md`) and shows a reach line only for as many as `decoys_touched`, up to three.

### The script file `site/src/stage_script.json` (S12)

```
{ "schema": 1, "keys": { "<narration key>": { "simple": "...", "technical": "...", "terms": ["gate"], "doc": "docs/verification.md" } },
  "terms": { "agent": "...", "tool": "...", "gate": "...", "shelf": "...", "skipped": "..." },
  "ui": { "replay_label": "...", ... } }
```

**`glossary.json` is not touched.** `tests/test_tour_captions.py` requires `site/src/glossary.json` to equal a fixed set of terms, each opened by a tour caption, so adding a term there breaks that test. Terms only the stage uses (agent, tool, gate, shelf, skipped) live in the `terms` object of `stage_script.json`. A stage text that uses a glossary term links to it; a stage-only term is explained from `terms`. `ctx.glossary` is the glossary file and `ctx.script.terms` is the stage-only set.

## 3. The scene: ids, parts, states

The scene is one SVG (`site/src/stage/assets/scene.svg`, S30a), fetched as text and inserted into `#stg-scene`. Part ids (these live **inside** the SVG):

`stg-user`, `stg-agent`, `stg-wire` (the MCP wire, with `stg-wire-path`), `stg-server`, `stg-gate-G1` to `stg-gate-G7`, `stg-room`, `stg-decoy-1` to `stg-decoy-3`, `stg-shelf`, `stg-operator`, `stg-ledger` (the tape), `stg-stamp`.

**Page containers** are a separate set of ids, all in `site/src/partials/stage.html`, so none of them can collide with a part id above (`stg-ledger` and `stg-operator` are SVG parts, so the panes are `stg-pane-ledger` and `stg-pane-operator`). S00 creates every one of them, empty, once each:

`stg-frame` (the whole stage), `stg-label` (the H4 label), `stg-badge`, `stg-status` (the status line: Playing, Paused, Ended), `stg-start` (the Watch button), `stg-fallback` (the written fallback, H9), `stg-live` (the polite live region, S71 and S82), `stg-scene` (holds the SVG), `stg-gates` (the gate strip), `stg-controls` (transport, timeline, act tabs), `stg-pane-chat`, `stg-pane-code`, `stg-pane-ledger`, `stg-pane-operator`, `stg-pane-blast`, `stg-pane-tamper`, `stg-pane-session`, `stg-pane-reuse`, `stg-pane-notes`.

A part mounts into its container by id and does nothing when the container is missing. A test in S00 checks that each id above exists exactly once in the built page and that no id is both a container and an SVG part.

State classes, set by JS, styled by CSS: `is-idle`, `is-active`, `is-working`, `is-passed`, `is-failed`, `is-skipped`, `is-pending`, `is-dim`, `is-open`, `is-alarm`. A part has at most one state class from the first group at a time.

## 4. The JavaScript modules

All stage code is plain browser JavaScript in IIFEs (the style of `site/src/tour.js` and `dashboard/static/viz.js`), in files `site/src/stage/js/NN-name.js`. The build joins them in filename order into `dist/stage/stage.js`. Each file puts its API on one object, `window.ToolForgeStage`, and also exports it for Node tests:

```
(function () {
  "use strict";
  var api = { /* functions */ };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.name = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
```

| File | Namespace | Owner | Role |
| --- | --- | --- | --- |
| `10-model.js` | `model` | S20 | `build(stage, actId)` and `stateAt(timeline, t_ms)` (pure) |
| `20-clock.js` | `clock` | S21 | virtual clock |
| `30-scene.js` | `scene` | S30b | draws parts and highlights from a state |
| `31-gates.js` | `gates` | S31 | gate strip |
| `32-packets.js` | `packets` | S30c | motion along wires |
| `40-chat.js` | `chat` | S40a | chat pane |
| `41-code.js` | `code` | S40b | tool result cards and code viewer |
| `50-ledger.js` | `ledger` | S50a | live event list |
| `51-tamper.js` | `tamper` | S50b | SHA-256 and the chain lab |
| `60-operator.js` | `operator` | S60 | operator desk |
| `61-blast.js` | `blast` | S61a, S61b | Blast Radius |
| `62-attack.js` | `attack` | S62 | stamps and retry |
| `63-reuse.js` | `reuse` | S63 | comparison bars |
| `64-session.js` | `session` | S64 | filmstrip |
| `70-controls.js` | `controls` | S70 | transport and timeline |
| `71-narration.js` | `narration` | S71 | narration panel |
| `80-live.js` | `live` | S92 (optional) | live adapter |
| `90-boot.js` | `boot` | S23 | mounts everything |

Every part with a picture exposes `mount(container, ctx) -> { render(state, prevState), destroy() }`. `ctx` is the object listed in section 4b (it adds `actId`, `decided`, `setMode`, `setAct`, `restart` and `decide`); `sceneSvg` is the parsed scene's root element, set by `30-scene.js`, and its `namespaceURI` is the only way stage code creates an SVG element (rule R11). A part must work if the parts around it are missing (it checks `container` and does nothing when its container is absent), so a patch can be tested alone.

State returned by `model.stateAt` (S20 builds it; every renderer reads it):

```
{ t_ms, beat_index, phase: "idle"|"running"|"paused-operator"|"ended",
  parts: { user, agent, wire, server, shelf, room, operator, ledger },   // "idle"|"active"|"done"
  wire: null | { dir: "out"|"back", tool, progress },                    // progress 0..1
  chat: [ { id, kind, text, tool, status, typed } ],                     // typed 0..1
  gates: { G1: { state, duration_ms, progress }, ... G7 },
  room: { open, network, decoys, decoy_reads, reads_shown, audited, destroyed },
  shelf: [ { tool, status } ],
  ledger: { count, events: [ i, ... ] },
  session: null | { open, steps, rewound_to },
  operator: { waiting, tool },
  verdict: null | "accepted" | "rejected",
  stamp: null | { kind, gate, tool },
  code: null | { tool },                                                 // "name@version" of the latest submit: the key into stage.code
  blast: { current: null | "name@version", reached: [ "name@version", ... ] } }   // current = the tool in G6 now; reached = tools whose G6 (or run, in the reuse act) has ended; the pane shows stage.blast[act]
```

### 4b. The shared API: model, clock, context, mounting

This is the one place the parts agree on. A part never reaches into another part; it reads the state and calls `ctx`.

**Model (S20).** `model.build(stage, actId) -> timeline` and `model.stateAt(timeline, t_ms, decided) -> State` (pure: same inputs, same output; `decided` is an optional array of operator beat ids the visitor has already promoted, default `[]`).

```
timeline = { act_id, act, duration_ms,
             beats: [ { ...beat, index, start_ms, end_ms } ],      // start_ms of beat i = sum of (show_ms + gap_ms) before it; end_ms = start_ms + show_ms
             holds: [ { at_ms, beat_id } ],                        // one per beat with pause "operator": at_ms = start_ms + 400
             byId: { "<beat id>": beat } }                          // so a part can read a beat's own fields (a call's preview, a session step's facts) from a state's ids
```

Other pure helpers: `model.beatIndexAt(timeline, t_ms)` (the index of the beat that contains t_ms, or of the last one that started; -1 before the first), `model.stepTarget(timeline, t_ms, dir)` (the `start_ms` of the next beat for `dir = 1`, of this beat, or of the previous one when t is within 300 ms of its start, for `dir = -1`; clamped to `0` and `duration_ms`), `model.acts(stage)` (`[{ id, number, title }]`). `State.operator.waiting` is true exactly when `t_ms` lies in `[hold.at_ms, end_ms)` of an operator beat whose id is not in `decided`. Past `end_ms` the operator beat counts as decided whatever `decided` says (the recording did promote it).

**Clock (S21).** `clock.create({ duration_ms, holds, speed }) -> c` with `c.play()`, `c.pause()`, `c.toggle()`, `c.seek(t_ms)`, `c.setSpeed(x)` (0.5, 1, 2 or 4; anything else is ignored), `c.getSpeed()`, `c.release()` (let a hold go: playback continues past it), `c.step(dt_real_ms)` (advance by `dt * speed`; the test hook, and what the browser loop calls), `c.now()`, `c.isPlaying()`, `c.suspend(reason)` and `c.resume(reason)` (for "hidden" and "offscreen": the clock stops without forgetting that the visitor pressed Play), `c.on(name, fn)` for `tick` (gets `t_ms`), `play`, `pause`, `hold` (gets the hold), `end`, `speed`, and `c.destroy()`. The clock stops by itself at the first hold at or after the current time that has not been released, and at `duration_ms`. In a browser it advances with `requestAnimationFrame`; with `prefers-reduced-motion` it never autoplays.

**Context.** Boot (S23) builds `ctx` and passes it to every part: `{ config (the four addresses read from the `data-` attributes: `stage`, `script`, `scene`, `glossary`), stage, script, glossary, actId, timeline, clock, decided (a Set of beat ids), mode ("simple" or "technical"), reducedMotion, sceneSvg (null until the scene is loaded), speak(text), setMode(mode), setAct(actId), restart(), decide(beatId), showPane(name) (select a pane by short name such as `ledger`, `tamper`, `code`; a no-op where all panes show), showCode(tool) (set `ctx.codeTool` to a tool key and select the code pane), codeTool (null until `showCode` is called) }`. `ctx.decide(id)` adds to `decided`, releases the hold and re-renders. `ctx.setAct(id)` makes boot call `destroy()` on every part and mount them all again with a new `ctx` (parts keep no state across acts). `ctx.setMode` stores `toolforge-tour-mode` and re-renders. Boot calls `render(state, prevState)` on every part after every `tick`, after every `seek` and after every `ctx` call above.

**Pane selection.** `#stg-frame` carries two attributes and nothing else decides what shows. `data-pane` names the one right-column pane that is visible (`ledger`, `blast`, `code`, `operator`, `tamper`, `session`, `reuse`; absent means `ledger`); boot sets it in `ctx.showPane`. `data-tab` (`chat`, `ledger`, `notes`; absent means `chat`) matters only under 760 px and is set by S70. The CSS that acts on them is S22's (`10-layout.css`) and S83's (`96-mobile.css`). The tab buttons are S70's. A part that needs its pane on screen (S60 for the operator desk) calls `ctx.showPane` first.

**Narration text.** `narration.textFor(ctx, state, mode) -> string` (S71, pure) returns the plain text of the current beat (markers for terms and `code` removed, slots filled). Boot uses it, guarded, to describe the scene (S82); no other part calls it.

**Mounting.** Boot mounts a part only if its module and its container both exist:

| Container | Part(s) mounted into it |
| --- | --- |
| `stg-scene` | `scene` (S30b), then `packets` (S30c), then `attack` (S62) |
| `stg-gates` | `gates` (S31) |
| `stg-pane-chat` | `chat` (S40a) |
| `stg-pane-code` | `code` (S40b) |
| `stg-pane-ledger` | `ledger` (S50a) |
| `stg-pane-tamper` | `tamper` (S50b) |
| `stg-pane-operator` | `operator` (S60) |
| `stg-pane-blast` | `blast` (S61a scene and S61b cards, one module) |
| `stg-pane-session` | `session` (S64) |
| `stg-pane-reuse` | `reuse` (S63) |
| `stg-controls` | `controls` (S70) |
| `stg-pane-notes` | `narration` (S71) |

## 5. The time map

`show_ms = clamp(round(factor * sqrt(real_ms)), min_ms, max_ms)` with `factor 120`, `min_ms 450`, `max_ms 3600`, and `gap_ms 250` between beats. Beats with no real duration get `900`. Examples: 55 ms is shown for 890 ms, 356 ms for 2264 ms, anything over 900 ms real is capped at 3600 ms, and `forge_submit` (137.8 s) is shown for 3.6 s with the badge "took 137.8 s". Speeds are 0.5, 1, 2 and 4 times. The values are written into `stage.json.timemap` so the page and the builder cannot disagree.

## 6. The page

* The section is `<section id="stage" class="section room" aria-labelledby="stage-title">` from `site/src/partials/stage.html` (S00 creates the shell, S80 fills it and includes it).
* Element ids all start with `stg-`. CSS classes all start with `stg-`.
* No-JavaScript and failure fallback: a written paragraph and a link to `#tour` (H9).
* `stage-loader.js` (core page, at most 2.5 KB) injects `stage/stage.css` and `stage/stage.js` when the section comes within one screen of the viewport, or when the visitor presses `#stg-start`.
* **Start-up.** The loader reads these `data-` attributes of `#stage` (S00 writes them, S80 keeps them): `data-css` (`stage/stage.css`), `data-js` (`stage/stage.js`), `data-stage` (`data/stage.json`), `data-script` (`data/stage_script.json`), `data-scene` (`stage/scene.svg`), `data-glossary` (`data/glossary.json`). From S80 on `#stage` also carries `data-blob` (`{{repo_url}}/blob/main/`, the same value the tour uses), which `71-narration.js` reads to link a document; without it the path is shown as plain text (rule R11: a link to the repository comes from the page, never from a stage file). It makes no request itself: it adds a `<link rel="stylesheet">` and a `<script src>` and, when `stage.js` has loaded, calls `window.ToolForgeStage.boot.start(document.getElementById("stage"))`. `boot.start` (S23) is the only place that fetches the two data files and the glossary; `30-scene.js` fetches the scene. If a file fails to load, or `ToolForgeStage.boot.start` is missing, the loader un-hides `#stg-fallback` (H9) and stops.
* **Dist layout with `--with-stage`:** `dist/stage-loader.js` (core), `dist/stage/stage.css`, `dist/stage/stage.js`, `dist/stage/scene.svg`, `dist/data/stage.json`, `dist/data/stage_script.json`. Without the flag none of these exist and the build is byte-identical to today's.

## 7. Budgets

| What | Limit | Test |
| --- | --- | --- |
| Core site (everything except `stage/`, `data/stage*.json` and `social.png`) | 400 KB (unchanged; 367.8 KB today) | **three** tests: `tests/test_site_offline.py::test_the_whole_site_fits_the_size_budget`, `tests/test_site_build.py::test_the_site_is_small`, `tests/test_site_plots.py::test_plots_need_no_script_and_load_nothing`. S00 changes all three to call one helper in `tests/site_helpers.py` |
| `styles.css` | 40 KB (unchanged) | existing |
| Stage assets (`stage/` plus `data/stage.json` and `data/stage_script.json`) | 800 KB (temporary; was 420 KB, 350 KB before that) | `tests/test_site_offline.py` (S00) |
| `stage.js` | 400 KB (temporary; was 200 KB, 120 KB before that) | `tests/test_stage_static.py` (S00) |
| `stage.css` | 100 KB (temporary; was 45 KB, 30 KB before that) | `tests/test_stage_static.py` (S00) |
| `data/stage.json` | 150 KB | `tests/test_stage_static.py` (S00) |
| `stage-loader.js` | 2.5 KB | `tests/test_stage_static.py` (S00) |
| Any extra core CSS or markup for the stage | at most 12 KB in total | the core budget |

**Why 400 KB.** It is the project's own guard, not a limit of GitHub Pages or Render. It was added with the first website (commit a00607a) and is written in `docs/SITE.md`: "Drop a weight before you raise either number." No reason for the exact number is recorded. The core page is 367.8 KB today (`index.html` 106 KB, fonts about 172 KB), so about 32 KB is free. That is the reason the stage is a separate, lazily loaded folder with its own budget instead of more core code. Do not raise the core number to make room for stage code.

## 8. File ownership (only the owner edits a file)

| Files | Owner |
| --- | --- |
| `scripts/build_site.py`, `site/src/stage-loader.js`, `site/src/stage/**` skeleton, `site/src/partials/stage.html` (shell), `site/src/index.html` (two inline placeholders only, see S00), `tests/test_stage_static.py`, `tests/site_helpers.py`, the budget assertions in `tests/test_site_offline.py`, `tests/test_site_build.py` and `tests/test_site_plots.py`, the `{{` exemption for `data/stage.json` in `build_site.py`'s leftover check, a note in `docs/SITE.md` | S00 |
| `site/stage.schema.json`, `site/src/stage_illustrative.json`, `docs/STAGE_CONTRACT.md`, `tests/stage_helpers.py` | S01 |
| `scripts/build_stage_data.py`, `tests/test_stage_data.py`, and the two **stub** modules `scripts/stage_transcripts.py` and `scripts/stage_blast.py` (S10 creates the stubs so that S11 and S13 never edit the same file as S10) | S10 |
| `scripts/stage_transcripts.py` (replaces the stub), `tests/test_stage_transcripts.py` | S11 |
| `site/src/stage_script.json` (never `glossary.json`), `tests/test_stage_script.py` | S12 |
| `scripts/stage_blast.py` (replaces the stub), `tests/test_stage_blast_data.py` | S13 |
| `site/data/stage.json`, `scripts/build_site.py` (data placeholders only: it copies the committed `stage.json` and never regenerates it, see section 11), `.github/workflows/pages.yml` paths, `tests/test_stage_data_drift.py` | S14 |
| `demo/recording.py`, `demo/recordings/main/**`, `site/data/tour.json`, `site/data/results.json`, `showcase-data/**`, and `site/data/stage.json` (regenerated only, never hand-edited; S14 created it and has finished, so S14 and S15 never run at the same time) | S15 |
| `site/src/stage/js/10-model.js`, `tests/test_stage_model.py` | S20 |
| `site/src/stage/js/20-clock.js`, `tests/test_stage_clock.py` | S21 |
| `site/src/stage/css/00-tokens.css`, `10-layout.css`, `90-motion.css`, `tests/test_stage_css.py` | S22 |
| `site/src/stage/js/90-boot.js`, `tests/test_stage_boot.py` | S23 |
| `site/src/stage/assets/scene.svg`, `tests/test_stage_scene_asset.py` | S30a |
| `site/src/stage/js/30-scene.js`, `tests/test_stage_scene.py` (the scene is styled by the state classes of S22; S30b creates no CSS) | S30b |
| `site/src/stage/js/32-packets.js`, `tests/test_stage_packets.py` (no CSS: position comes from the state) | S30c |
| `site/src/stage/js/31-gates.js`, `css/31-gates.css`, `tests/test_stage_gates.py` | S31 |
| `site/src/stage/js/40-chat.js`, `css/40-chat.css`, `tests/test_stage_chat.py` | S40a |
| `site/src/stage/js/41-code.js`, `css/41-code.css`, `tests/test_stage_code.py` | S40b |
| `site/src/stage/js/50-ledger.js`, `css/50-ledger.css`, `tests/test_stage_ledger.py` | S50a |
| `site/src/stage/js/51-tamper.js`, `css/51-tamper.css`, `tests/test_stage_tamper.py` | S50b |
| `site/src/stage/js/60-operator.js`, `css/60-operator.css`, `tests/test_stage_operator.py` | S60 |
| `site/src/stage/js/61-blast.js`, `css/61-blast.css`, `tests/test_stage_blast.py` | S61a (scene), S61b (cards), one after the other |
| `site/src/stage/js/62-attack.js`, `css/62-attack.css`, `tests/test_stage_attack.py` | S62 |
| `site/src/stage/js/63-reuse.js`, `css/63-reuse.css`, `tests/test_stage_reuse.py` | S63 |
| `site/src/stage/js/64-session.js`, `css/64-session.css`, `tests/test_stage_session.py` | S64 |
| `site/src/stage/js/70-controls.js`, `css/70-controls.css`, `tests/test_stage_controls.py` | S70 |
| `site/src/stage/js/71-narration.js`, `css/71-narration.css`, `tests/test_stage_narration.py` | S71 |
| `site/src/partials/stage.html` (S00 creates the shell; from S80 on only S80 edits it), `site/src/partials/hero.html`, `site/src/partials/header.html`, `site/src/partials/tour.html` (heading only), `scripts/build_site.py` (only the flag default, `--no-stage` and the three values `stage_cta`, `stage_nav`, `tour_primary`; see S80), `tests/site_helpers.py` (only the default of `with_stage` in `build_dist`), `tests/test_stage_static.py` (only the two tests that build without the flag), `tests/test_site_html.py` (page map), `tests/test_tour_static.py` (hero test, only if it fails), `tests/test_site_build.py` (the exact dist file list and the `{{` check), `tests/test_stage_page.py` | S80 |
| `site/src/styles.css` (core additions), `site/src/app.js` (reveal only), `tests/test_stage_reveal.py` | S81 |
| `site/src/stage/css/95-a11y.css`, `tests/test_stage_a11y.py`, and accessibility edits only in `js/30-scene.js`, `js/31-gates.js`, `js/60-operator.js`, `js/70-controls.js`, `js/71-narration.js`, `js/90-boot.js` and `css/00-tokens.css` (token contrast only) | S82 |
| `site/src/stage/css/96-mobile.css`, `tests/test_stage_perf.py`, and size-cap edits only in `js/40-chat.js`, `js/41-code.js`, `js/50-ledger.js`, `js/51-tamper.js`, `js/64-session.js` | S83 |
| `tests/browser/test_stage_browser.py` | S84 |
| `docs/STAGE.md`, `docs/SITE.md`, `docs/KNOWN_LIMITATIONS.md`, `CHANGELOG.md`, `README.md` (site paragraph), `site/site.json` (one row in `features`) | S85 |
| `stage-guide/LEDGER.md` | the person in charge only (never a patch session) |
| `stage-guide/done/<ID>.md` | the session doing patch `<ID>` |
| `deploy/**`, `render.yaml`, `src/toolforge/showcase/app.py` (cache headers only), `tests/test_showcase_stage.py` | S86 |
| `docs/LIVE_MODE.md` | S90 |
| `src/toolforge/live/**`, `tests/test_live_*.py` | S91, S93 |
| `site/src/stage/js/80-live.js`, `tests/test_stage_live.py` | S92 |
| `deploy/live/**`, `docs/DEPLOY_LIVE.md` | S94 |
| `tests/browser/test_stage_live_browser.py`, `tests/test_live_failover.py` | S95 |

## 9. How to run things

```
pip install -e ".[dev]"                                   # once
PYTHONPATH=src python scripts/build_site.py --dist /tmp/dist --repo-url https://github.com/Unavailable4u/Tool-Forge --with-stage
python -m http.server -d /tmp/dist 8000                   # open http://localhost:8000 (not file://)
pytest tests/test_site_build.py tests/test_site_html.py tests/test_site_offline.py tests/test_site_data.py \
       tests/test_tour_data.py tests/test_tour_captions.py tests/test_tour_static.py tests/test_stage_*.py
pytest -m browser                                         # needs: pip install playwright && playwright install chromium
# After S80 the stage is in the default build: `--with-stage` is still accepted (and does nothing), `--no-stage` builds the page without it.
make lint                                                 # ruff check and ruff format --check
node --version                                            # the Node tests skip themselves when Node is missing
```

## 10. Commit and branch rules

* Branch `stage/<ID>`, merged into `stage`. One commit per patch is fine; a short message such as `stage: S30b scene renderer`.
* **Never edit `stage-guide/LEDGER.md` in a patch.** Two sessions that both edit one table row conflict on merge. A finished session writes `stage-guide/done/<ID>.md` (status, date, one-line note, the tests it ran, anything left over, any blocker) and nothing else outside its files; the person in charge copies that into `LEDGER.md` when merging. A blocker is also a `done/<ID>.md` file whose first line says `BLOCKED`.
* No `Co-Authored-By` line, no model name, no "generated by" line in commits or files.
* Match the repository's style: a short header comment in each file that says what it is and which test proves it, type hints in Python, `ruff` clean.

## 11. Builder rules and the figures tests pin (S10, S11, S13, S14)

These come from running a prototype of the rules on `demo/recordings/main/` (150 events, commit 9dd0239). The numbers below are exact; a test may assert them.

### Acts and events

* Event index ranges (the global `i`): **forge 0 to 31, reuse 32 to 37, attack 38 to 102, software 103 to 149.** Every event belongs to exactly one beat; the builder fails loudly if one belongs to none or two.
* `t_ms` is act-relative: `round((event.t - first event.t of the act) * 1000)`. `at_ms` of a beat is the `t_ms` of its first event.
* Event types in the recording: gate started 25, passed 19, skipped 4, failed 2; `sandbox.created` 18, `sandbox.audit` 18, `sandbox.destroyed` 18; `canary.seeded` 9, `canary.read` 3; `forge.submitted` 5, `forge.verifying` 5, `forge.call.started` 5, `forge.call.finished` 5, `forge.verified` 3, `forge.promoted` 3, `forge.rejected` 2; `forge.session.step` 3, `opened` 1, `rewound` 1, `closed` 1. A skipped gate has its own `started` event first.

### Events to beats (S10)

1. A **gate beat** runs from `forge.gate.started` to the matching `passed`, `failed` or `skipped`. Every `sandbox.*` and `canary.*` event inside the span folds into the beat's `room`.
2. A **run beat** runs from `forge.call.started` to its matching `forge.call.finished`. Call events **nest** in the software act (the box 132..148 holds the box 138..143), so match them last-in-first-out, never first-with-first. Sandbox and canary events inside fold into `room`.
3. A call box that contains `forge.session.opened` is **the session's box**, not a run: its events before `session.opened` become a `sandbox` beat with phase `created` (the box's `call.started`, `sandbox.created`, `canary.seeded`), its events after the last session beat become a `sandbox` beat with phase `destroyed` (`sandbox.audit`, `sandbox.destroyed`, the closing `call.finished`). The inner box (138..143) folds into the `session.rewound` beat that follows it (events 138..144).
4. `forge.session.opened`, `.step`, `.closed` are `session` beats of their own; `.rewound` is a `session` beat with `from_step` and `to_step`.
5. `forge.submitted`, `forge.verifying`, `forge.verified`, `forge.rejected` are `lifecycle` beats of their own; `forge.promoted` is an `operator` beat with `pause: "operator"`. `forge.verified` becomes phase `verified_basic` when its `to` fact says `verified_basic` (all three do).
6. `task`, `say`, `call`, `result`, `shelf`, `verdict` beats come from S11 and carry `events: []` or the events of their call segment.

### Expected beat counts from events alone (before S11 adds turns)

| Act | Beats | Made of |
| --- | --- | --- |
| forge | 11 | 4 lifecycle (submitted, verifying, verified, promoted), 6 gates, 1 run |
| reuse | 1 | 1 run |
| attack | 24 | 10 lifecycle (3 submitted, 3 verifying, 2 rejected, 1 verified, 1 promoted), 13 gates (1 + 6 + 6, of which 2 failed and 2 skipped), 1 run |
| software | 18 | 4 lifecycle, 6 gates, 2 sandbox (created, destroyed), 6 session (opened, 3 steps, rewound, closed) |

`sandbox.created` per act and tool: forge `sqlite_query` 4; reuse 1; attack `expense_totals_quiet` 3 and `csv_totals` 4; software 6 (18 in all). The attack act has 3 submits, 2 of them rejected (the first at G1, the second at G6 after 3 decoy reads in one G6 beat). The shelf is `found` only for reuse.

### Calls and turns (S11)

* The agent's calls come from `recording/transcript.json` (`acts[].calls[]`: `step`, `tool`, `ok`, `duration_ms`, `argument_chars`, `result_chars`, `arguments_sha256`), the words from `demo/transcripts/NN-*.json` (`turns[]`: `say`, `reply.tool`, `reply.arguments`). Align the two by order and tool name; a mismatch is an error, never a guess.
* The argument hash is `sha256(json.dumps(arguments, ensure_ascii=False, sort_keys=True))`, first 12 hex characters, and the character count is that string's length (see `bench/agent.py`, `Agent._call`). A call is `verified: true` only when both match.
* **Four calls cannot be verified**, all in the software act: both session `forge_run` calls, `forge_session_rewind` and `forge_session_close`. The script holds a `$session_id` placeholder that the live run replaced, so the stored hash is of the real id. For these four the stage shows `verified: false`, no preview, and the reason "session". **Any other mismatch fails the build loudly.** Every other call (the other 13 of 17) verifies.
* **Cut the events of an act into call segments with a cursor**, in call order: a `forge_submit` segment ends at its `forge.verified` or `forge.rejected` (the `forge.promoted` operator beat follows the result of the call, it is not part of the call); a `forge_run` segment ends at its `forge.call.finished`, or at the next `forge.session.step` when it is a session step; a `forge_session_rewind` segment ends at `forge.session.rewound`; a `forge_session_close` segment ends at `forge.session.closed`; `forge_find` has no events.
* Every `forge_submit` gets `code` (section 2). The shelf beat is `found` exactly when the act has no `forge.submitted` event and `sibling` is true.

### Build integration (S14, S80)

* The Docker build of the site (`deploy/showcase.Dockerfile`) does not copy `demo/`. So `scripts/build_site.py` only **copies** the committed `site/data/stage.json`; it never regenerates it. Regeneration is `python scripts/build_stage_data.py`, run by a person or by S15, and a drift test (`tests/test_stage_data_drift.py`) fails when the committed file differs from the builder's output.
* `build_site.py` already refuses a built file that still holds `{{`. `data/stage.json` is exempt (tool code may contain the characters), and so is `tests/test_site_build.py`'s check. The exemption is by name, for that one file.
