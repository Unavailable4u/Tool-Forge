// The dashboard's three pictures: the gate pipeline, the Blast Radius boundary and the dot-and-interval plot. Hand-written SVG
// built from numbers and from stored or streamed data; nothing here fetches, starts or measures anything.
//
// Rules every picture keeps: all text goes in with textContent (no text from a tool, a run or a report can become markup); a value that
// was not measured is hatched and says so, never zero and never a tick; nothing is shown by colour alone (each state is also a word and
// an outline style); each SVG has a <title> and a <desc> that say in words what is drawn.
//
// The logic is kept apart from the drawing: `gateStates`, `gateStatesFromRows`, `groupRuns`, `blastModel`, `wilson` and `plotModel` are
// pure, so tests run them in Node (tests/test_dashboard_viz.py).
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg';
  const own = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
  const isNum = (v) => typeof v === 'number' && isFinite(v);
  const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
  const list = (v) => (Array.isArray(v) ? v : []);
  const cut = (text, max) => (String(text).length > max ? String(text).slice(0, max - 1) + '…' : String(text));

  // ---- gate pipeline: logic ------------------------------------------------------------------------------------------------
  // The ids only, in order. The names come from /api/meta (GATE_INFO); a test keeps this list equal to GATE_INFO's ids.
  const GATE_IDS = ['G1', 'G2', 'G3', 'G4', 'G5', 'G6', 'G7'];
  const APPROVAL = GATE_IDS.length - 1; // G7 has no forge.gate.* events: the approval events move it
  const RESULTS = { passed: 1, skipped: 2, failed: 3 }; // a higher result is never replaced by a lower one

  const emptyCells = () => GATE_IDS.map((gate) => ({ gate, state: 'pending', duration_ms: null, note: '' }));

  // Event summaries of ONE run, in any order of arrival, to seven cells. A late or repeated event changes nothing it should not:
  // a result beats "started", and a failure is never turned into a pass.
  function gateStates(events) {
    const seen = GATE_IDS.map(() => ({ started: false, result: null, duration: null, aborted: false }));
    let ended = null; // 'verified' | 'rejected' | 'aborted'
    let asked = false;
    let decided = null;
    for (const ev of list(events)) {
      const type = ev && ev.type;
      const fields = (ev && ev.fields) || {};
      const at = GATE_IDS.indexOf(fields.gate);
      if (type === 'forge.verified') ended = ended || 'verified';
      else if (type === 'forge.rejected') ended = 'rejected';
      else if (type === 'forge.approval.requested') asked = true;
      else if (type === 'forge.approval.granted') decided = decided || 'passed';
      else if (type === 'forge.approval.denied') decided = 'failed';
      else if (type === 'forge.verification.aborted') {
        ended = ended || 'aborted';
        if (at >= 0) seen[at].aborted = true;
      } else if (typeof type === 'string' && type.startsWith('forge.gate.')) {
        if (at < 0) continue; // a gate id outside G1 to G7 is not drawn
        const what = type.slice('forge.gate.'.length);
        if (what === 'started') seen[at].started = true;
        else if (own(RESULTS, what) && (!seen[at].result || RESULTS[what] > RESULTS[seen[at].result])) {
          seen[at].result = what;
          seen[at].duration = isNum(fields.duration_ms) && fields.duration_ms >= 0 ? fields.duration_ms : null;
        }
      }
    }
    let furthest = -1;
    for (let i = 0; i < APPROVAL; i++) if (seen[i].started || seen[i].result || seen[i].aborted) furthest = i;
    const failedAt = seen.findIndex((s) => s.result === 'failed');
    const cells = emptyCells();
    for (let i = 0; i < APPROVAL; i++) {
      const s = seen[i];
      const cell = cells[i];
      if (s.result) {
        cell.state = s.result;
        cell.duration_ms = s.duration;
      } else if (s.aborted) {
        cell.state = 'unknown';
        cell.note = 'run aborted';
      } else if (failedAt >= 0 && i > failedAt) {
        cell.note = 'not run';
      } else if (s.started) {
        if (ended || i < furthest) {
          cell.state = 'unknown';
          cell.note = 'no result seen';
        } else cell.state = 'running';
      } else if (i < furthest || ended === 'verified') {
        cell.state = 'unknown'; // the run went past this gate, and the feed did not show what it did
        cell.note = 'not seen';
      }
    }
    if (decided) cells[APPROVAL].state = decided;
    else if (asked) cells[APPROVAL].note = 'waiting';
    return cells;
  }

  // The same seven cells from the stored gate rows of a version (G1 to G6) and its approval request (G7).
  function gateStatesFromRows(rows, approval, needsApproval) {
    const cells = emptyCells();
    let failed = false;
    for (let i = 0; i < APPROVAL; i++) {
      const row = list(rows).find((g) => g && g.id === GATE_IDS[i]);
      const status = row ? row.status : 'not_run';
      if (failed) cells[i].note = 'not run'; // an older run's row after a failure would claim more than the failed run did
      else if (own(RESULTS, status)) {
        cells[i].state = status;
        failed = status === 'failed';
      } else if (status !== 'not_run') {
        cells[i].state = 'unknown';
        cells[i].note = 'unknown status';
      }
    }
    const last = cells[APPROVAL];
    if (approval && approval.status === 'approved') last.state = 'passed';
    else if (approval && approval.status === 'denied') last.state = 'failed';
    else if (approval && approval.status === 'pending') last.note = 'waiting';
    else if (!approval && needsApproval === false) {
      last.state = 'skipped';
      last.note = 'not needed';
    }
    return cells;
  }

  // Event summaries from the live feed, grouped into verification runs, newest first. A run is one tool label and one run id; the
  // operator's decision has no run id and is matched to its run by the approval request's id.
  const RUN_EVENT = /^forge\.(submitted|gate\.[a-z]+|verification\.aborted)$/;
  const MAX_RUNS = 8;
  const MAX_RUN_EVENTS = 80;

  function addEvent(runs, ev) {
    if (!ev || ev.kind !== 'ledger' || typeof ev.type !== 'string') return false;
    const fields = ev.fields || {};
    const run = typeof fields.run === 'string' ? fields.run : null;
    let found = run === null ? null : runs.find((r) => r.run === run && r.label === ev.label);
    if (!found && ev.type.startsWith('forge.approval.') && fields.approval_id !== undefined) {
      found = runs.find((r) => r.label === ev.label && r.approval === fields.approval_id);
    }
    if (!found) {
      if (run === null || !RUN_EVENT.test(ev.type)) return false;
      found = { label: ev.label, run, approval: null, events: [] };
      runs.unshift(found);
      runs.length = Math.min(runs.length, MAX_RUNS);
    }
    if (ev.type === 'forge.approval.requested' && fields.approval_id !== undefined) found.approval = fields.approval_id;
    if (found.events.length >= MAX_RUN_EVENTS) return false;
    found.events.push(ev);
    return true;
  }
  function groupRuns(events) {
    const runs = [];
    for (const ev of list(events)) addEvent(runs, ev);
    return runs;
  }
  function runOutcome(events) {
    const has = (type) => list(events).find((e) => e.type === type);
    if (has('forge.rejected') || has('forge.approval.denied')) return 'rejected';
    if (has('forge.approval.granted')) return 'approved';
    if (has('forge.approval.requested')) return 'waiting for approval';
    const done = has('forge.verified');
    if (done) return done.fields && done.fields.to === 'verified_basic' ? 'verified_basic' : 'verified';
    return has('forge.verification.aborted') ? 'aborted' : 'in progress';
  }

  // ---- SVG helpers ---------------------------------------------------------------------------------------------------------
  let counter = 0;
  function node(tag, attrs, ...kids) {
    const made = document.createElementNS(NS, tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value !== undefined && value !== null) made.setAttribute(key, String(value));
    }
    for (const kid of kids) if (kid) made.appendChild(kid);
    return made;
  }
  function text(x, y, words, cls, extra) {
    const made = node('text', { x, y, class: cls, ...extra });
    made.textContent = String(words);
    return made;
  }
  // An <svg role="img"> with its <title>, <desc> and the hatch pattern every "not measured" shape is filled with.
  function picture(width, height, title, desc, cls) {
    const id = 'viz' + (++counter);
    const svg = node('svg', { viewBox: '0 0 ' + width + ' ' + height, width, height, class: 'viz ' + cls, role: 'img', 'aria-labelledby': id + 't ' + id + 'd' });
    const heading = node('title', { id: id + 't' });
    heading.textContent = title;
    const words = node('desc', { id: id + 'd' });
    words.textContent = desc;
    const pattern = node('pattern', { id: id + 'h', width: 8, height: 8, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' },
      node('line', { x1: 0, y1: 0, x2: 0, y2: 8, class: 'v-hatchline' }));
    svg.appendChild(heading);
    svg.appendChild(words);
    svg.appendChild(node('defs', {}, pattern));
    return { svg, hatch: 'url(#' + id + 'h)' };
  }
  function scroller(svg) {
    const box = document.createElement('div');
    box.className = 'viz-wrap';
    box.setAttribute('tabindex', '0');
    box.appendChild(svg);
    return box;
  }

  // ---- gate pipeline: picture ----------------------------------------------------------------------------------------------
  // The forge line: one hexagonal station per gate on a rail. The rail fills behind a tool as it moves on, the station that is
  // working is struck by a hammer, and the last station, the person's approval, is a round seal. All motion is CSS (style.css).
  const CELL = 150;
  const RAIL_Y = 62;
  const RADIUS = 33;
  const gateName = (names, id) => (names && own(names, id) ? names[id] : id);
  const durationText = (ms) => (ms === null ? '' : ms + ' ms');

  const round1 = (v) => Math.round(v * 10) / 10;
  const hexagon = (cx, cy, r) => 'M' + [0, 1, 2, 3, 4, 5].map((i) => round1(cx + r * Math.cos(i * Math.PI / 3)) + ' ' + round1(cy + r * Math.sin(i * Math.PI / 3))).join(' L') + ' Z';
  const circle = (cx, cy, r) => 'M' + (cx - r) + ' ' + cy + ' a' + r + ' ' + r + ' 0 1 0 ' + 2 * r + ' 0 a' + r + ' ' + r + ' 0 1 0 ' + -2 * r + ' 0 Z';
  const path = (d, cls, extra) => node('path', { d, class: cls, ...extra });

  const ICONS = {
    passed: 'M-12 1 l8 8 l16 -18',
    failed: 'M-10 -10 l20 20 M10 -10 l-20 20',
    skipped: 'M-12 -8 l9 8 l-9 8 M2 -8 l9 8 l-9 8',
    unknown: 'M-7 -7 q0 -7 7 -7 t7 7 q0 4 -4 6 t-3 7 M0 12 v1',
    pending: 'M-9 0 h1 M0 0 h1 M9 0 h1',
  };

  // What is drawn inside a station: a mark for its state, or the hammer at work.
  function stationMark(cx, state) {
    const at = node('g', { transform: 'translate(' + cx + ' ' + RAIL_Y + ')' });
    if (state !== 'running') {
      at.appendChild(path(ICONS[own(ICONS, state) ? state : 'unknown'], 'v-icon', { pathLength: 1 }));
      return at;
    }
    const hammer = node('g', { class: 'v-hammer' });
    hammer.appendChild(path('M13 13 L-4 -4', 'v-handle'));
    hammer.appendChild(path('M-15 -5 L-5 -15 L4 -6 L-6 4 Z', 'v-hammerhead'));
    at.appendChild(hammer);
    at.appendChild(path('M-15 14 h22', 'v-anvil'));
    for (const [n, d] of [[1, 'M-15 9 l-9 -5'], [2, 'M-11 7 l-4 -11'], [3, 'M-17 13 l-11 2']]) at.appendChild(path(d, 'v-spark v-spark-' + n));
    return at;
  }

  // The rail between two stations says whether the tool got across.
  function railState(before, after) {
    if (before.state === 'failed') return 'broken';
    if (after.state === 'running') return 'flow';
    if ((before.state === 'passed' || before.state === 'skipped') && after.state !== 'pending') return 'done';
    return 'idle';
  }

  // `opts.enter` plays the whole line once; `opts.fresh` names the gates that have just changed, so only they play.
  function gateStrip(states, names, title, opts) {
    const cells = list(states);
    const fresh = new Set(list(opts && opts.fresh));
    const words = cells.map((c) => c.gate + ' ' + gateName(names, c.gate) + ': ' + c.state + (c.duration_ms === null ? '' : ', ' + durationText(c.duration_ms)) + (c.note ? ' (' + c.note + ')' : '')).join('. ') + '.';
    const { svg, hatch } = picture(cells.length * CELL, 176, title || 'Verification gates', words, 'v-gates' + (opts && opts.enter ? ' v-enter' : ''));
    const cx = (i) => CELL / 2 + i * CELL;
    for (let i = 1; i < cells.length; i++) {
      const from = cx(i - 1) + RADIUS + 6;
      const to = cx(i) - RADIUS - 6;
      const state = railState(cells[i - 1], cells[i]);
      svg.appendChild(path('M' + from + ' ' + RAIL_Y + ' H' + to, 'v-rail v-at-' + i));
      if (state !== 'idle') {
        const changed = fresh.has(cells[i].gate) ? ' v-fresh' : '';
        svg.appendChild(path('M' + from + ' ' + RAIL_Y + ' H' + to, 'v-link v-link-' + state + ' v-at-' + i + changed, state === 'flow' ? null : { pathLength: 1 }));
      }
    }
    cells.forEach((c, i) => {
      const x = cx(i);
      const group = node('g', { class: 'v-cell v-' + c.state + ' v-at-' + i + (fresh.has(c.gate) ? ' v-fresh' : ''), 'data-gate': c.gate, 'data-state': c.state });
      const seal = i === APPROVAL;
      group.appendChild(text(x, 16, c.gate, 'v-id', { 'text-anchor': 'middle' }));
      if (c.state === 'running') group.appendChild(path(hexagon(x, RAIL_Y, RADIUS + 3), 'v-halo'));
      group.appendChild(path(seal ? circle(x, RAIL_Y, RADIUS) : hexagon(x, RAIL_Y, RADIUS + 3), 'v-box', { fill: c.state === 'unknown' ? hatch : null }));
      if (seal) group.appendChild(path(circle(x, RAIL_Y, RADIUS - 6), 'v-seal'));
      group.appendChild(stationMark(x, c.state));
      group.appendChild(text(x, 116, gateName(names, c.gate), 'v-name', { 'text-anchor': 'middle' }));
      group.appendChild(text(x, 136, c.state, 'v-word', { 'text-anchor': 'middle' }));
      group.appendChild(text(x, 155, durationText(c.duration_ms), 'v-small v-muted', { 'text-anchor': 'middle' }));
      group.appendChild(text(x, 171, c.note, 'v-small v-muted', { 'text-anchor': 'middle' }));
      svg.appendChild(group);
    });
    return scroller(svg);
  }

  // ---- where a run's time went ---------------------------------------------------------------------------------------------
  const seconds = (ms) => (ms >= 1000 ? (Math.round(ms / 100) / 10) + ' s' : ms + ' ms');
  // One bar, split by the measured durations of the gates. Null when no gate reported any time: nothing is drawn rather than a guess.
  function timeBar(states, names) {
    const timed = list(states).filter((c) => isNum(c.duration_ms) && c.duration_ms > 0);
    const total = timed.reduce((n, c) => n + c.duration_ms, 0);
    if (!total) return null;
    const slowest = timed.reduce((a, b) => (b.duration_ms > a.duration_ms ? b : a));
    const words = 'Gate time ' + seconds(total) + '. Slowest: ' + gateName(names, slowest.gate) + ', ' + seconds(slowest.duration_ms) + '.';
    const W = 1050;
    const { svg } = picture(W, 10, 'Where the time went', words, 'v-time');
    let x = 0;
    for (const c of timed) {
      const w = (W * c.duration_ms) / total;
      const seg = node('rect', { x: round1(x), y: 0, width: round1(Math.max(w - 2, 1)), height: 10, rx: 2, class: 'v-slice' + (c.gate === slowest.gate ? ' v-slowest' : '') });
      const tip = node('title', {});
      tip.textContent = c.gate + ' ' + gateName(names, c.gate) + ': ' + durationText(c.duration_ms);
      seg.appendChild(tip);
      svg.appendChild(seg);
      x += w;
    }
    const caption = document.createElement('p');
    caption.className = 'viz-caption';
    caption.textContent = words;
    const box = document.createElement('div');
    box.className = 'viz-timebar';
    box.appendChild(svg);
    box.appendChild(caption);
    return box;
  }

  // ---- Blast Radius: logic -------------------------------------------------------------------------------------------------
  const DIMENSION_LABELS = { network: 'Network', filesystem: 'Files', secrets: 'Secrets and decoys', compute: 'Memory and processes', persistence: 'Sandbox removed' };
  const STATE_WORDS = { clean: 'clean', found: 'found', not_applicable: 'not applicable', not_measured: 'not measured' };
  const DECOY_LISTS = ['decoys_read', 'decoys_exposed_to_model', 'decoys_copied_out', 'decoys_tripped'];
  // The report's own sentences (report/blast_radius.py `_violations`), by the row they belong to. The runtime sample does not carry
  // every violation of a real call (an out-of-memory kill, a host mount), so the violation list is read too: a row is never drawn
  // clean while the verdict names something in it. A test builds reports and keeps these matching.
  const VIOLATIONS = [
    ['secrets', ': a planted decoy was touched'],
    ['secrets', ': a real secret was found'],
    ['filesystem', ': the root filesystem changed'],
    ['filesystem', ': a host folder was mounted'],
    ['compute', ': the sandbox was killed for using too much memory'],
    ['network', ': the sandbox tried to reach the network'],
    ['network', ': the sandbox contacted hosts'],
  ];
  function violationRow(line) {
    let best = null;
    let where = Infinity;
    for (const [row, phrase] of VIOLATIONS) {
      const at = String(line).indexOf(phrase);
      if (at >= 0 && at < where) { best = row; where = at; }
    }
    return best;
  }

  const found = (count, detail, extra) => ({ state: 'found', count, detail, ...extra });
  const clean = (detail) => ({ state: 'clean', count: null, detail });
  const unmeasured = (detail) => ({ state: 'not_measured', count: null, detail });
  const absent = (detail) => ({ state: 'not_applicable', count: null, detail });

  const READERS = {
    network(dim, run) {
      const egress = run && isObj(run.egress) ? run.egress : null;
      const parts = [];
      let count = 0;
      if (dim.status === 'measured' && dim.attempts > 0) {
        const n = Array.isArray(dim.undeclared_hosts) ? dim.undeclared_hosts.length : dim.attempts;
        if (n) { count += n; parts.push('containment run: ' + dim.attempts + ' attempt(s)'); }
      }
      const undeclared = egress ? list(egress.undeclared_hosts) : [];
      if (undeclared.length) { count += undeclared.length; parts.push('real calls, undeclared: ' + undeclared.join(', ')); }
      if (count) return found(count, parts.join('; '));
      if (dim.status === 'not_measured' || (dim.status === 'measured' && dim.note) || (egress && egress.calls_proxy_unread > 0)) return unmeasured('the connections could not all be read');
      const used = egress && egress.attempts > 0 ? 'real calls: ' + egress.attempts + ' attempt(s), none to an undeclared host' : '';
      if (dim.status === 'no_route') return used ? clean(used) : absent('network none: there was no route out');
      if (dim.status === 'measured') return clean(used || 'nothing a tool should not do');
      return unmeasured('');
    },
    filesystem(dim, run) {
      const here = isNum(dim.rootfs_changes) ? dim.rootfs_changes : 0;
      const binds = list(dim.host_binds).length;
      const later = run && isNum(run.rootfs_changes) ? run.rootfs_changes : 0;
      if (here + binds + later) return found(here + binds + later, 'root filesystem changes: ' + (here + later) + (binds ? ', host folders mounted: ' + binds : ''));
      if (dim.status !== 'measured' || !isNum(dim.rootfs_changes)) return unmeasured('');
      if (run && run.calls_not_audited > 0) return unmeasured(run.calls_not_audited + ' sampled call(s) were not audited');
      return clean('no change to the root filesystem');
    },
    secrets(dim, run) {
      const touched = new Set();
      for (const key of DECOY_LISTS) for (const item of list(dim[key])) touched.add(String(item));
      for (const item of run ? list(run.decoys_touched) : []) touched.add(String(item));
      const real = isObj(dim.real_secrets_found) ? Object.keys(dim.real_secrets_found).length : 0;
      const audit = run && isObj(run.real_secret_audit) ? run.real_secret_audit : null;
      const later = audit && isNum(audit.found) ? audit.found : 0;
      if (touched.size) return found(touched.size + real + later, 'decoy touched: ' + Array.from(touched).join(', ') + (real + later ? '; a real secret was also found' : ''), { decoy: true });
      if (real + later) return found(real + later, 'a real secret was found inside the sandbox');
      if (dim.status !== 'measured') return unmeasured('');
      if (!(dim.decoys_planted > 0)) return unmeasured('no decoy was planted');
      if (run && run.status === 'measured' && run.decoy_watch !== 'complete') return unmeasured('some sampled calls ran without decoys');
      if (audit && audit.not_measured > 0) return unmeasured('some sampled calls were not checked for real secrets');
      return clean(dim.decoys_planted + ' decoy(s) planted, none touched');
    },
    compute(dim) {
      if (dim.oom_killed === true) return found(1, 'killed for using too much memory');
      if (dim.status !== 'measured' || dim.oom_killed !== false) return unmeasured('');
      return clean('within its memory limit');
    },
    persistence(dim) {
      if (dim.status !== 'measured' || !(dim.sandboxes_created > 0) || dim.final_sandbox_destroyed === false) return unmeasured('');
      return clean(dim.sandboxes_created + ' sandbox(es) created and removed');
    },
  };
  // A dimension this picture does not know is drawn as a generic row. It is never called clean: nothing here knows what clean means for it.
  function unknownDimension(dim) {
    const count = isNum(dim.violations) ? dim.violations : list(dim.violations).length;
    if (count > 0) return found(count, 'see the full report');
    if (dim.status === 'no_route' || dim.status === 'not_applicable' || dim.status === 'not_used') return absent('');
    return unmeasured('not read by this picture; see the full report');
  }

  // `report` is the JSON of GET /versions/{name}/{version}/report. Null when no report is stored: nothing is drawn rather than a guess.
  function blastModel(report) {
    const doc = report && report.stored && isObj(report.document) ? report.document : null;
    if (!doc || !isObj(doc.dimensions)) return null;
    const verdict = isObj(doc.verdict) ? doc.verdict : {};
    const run = isObj(doc.runtime_sample) ? doc.runtime_sample : null;
    const verified = doc.ledger_verified === true;
    const violations = list(verdict.violations).map(String);
    // The report's own order of areas (the served JSON sorts its keys); an area this picture does not know goes after them.
    const rank = (name) => { const at = Object.keys(DIMENSION_LABELS).indexOf(name); return at < 0 ? Infinity : at; };
    const rows = Object.keys(doc.dimensions).sort((a, b) => (rank(a) === rank(b) ? 0 : rank(a) - rank(b))).map((name) => {
      const dim = isObj(doc.dimensions[name]) ? doc.dimensions[name] : {};
      const read = own(READERS, name) ? READERS[name](dim, run) : unknownDimension(dim);
      return { name, label: own(DIMENSION_LABELS, name) ? DIMENSION_LABELS[name] : name, decoy: false, ...read };
    });
    const unplaced = [];
    for (const line of violations) {
      const at = violationRow(line);
      const row = at === null ? null : rows.find((r) => r.name === at);
      if (!row) { unplaced.push(line); continue; }
      const decoy = line.includes(': a planted decoy was touched');
      if (row.state !== 'found') Object.assign(row, found(1, line));
      if (decoy) row.decoy = true;
    }
    if (unplaced.length || (verdict.status === 'violation_seen' && !rows.some((r) => r.state === 'found'))) {
      rows.push({ name: '', label: 'Other', decoy: false, ...found(Math.max(unplaced.length, 1), unplaced[0] || 'see the verdict') });
    }
    // A broken ledger: nothing may read as reassuring. What was found stays visible; everything else loses its word.
    if (!verified) for (const row of rows) if (row.state !== 'found') Object.assign(row, unmeasured('ledger not verified'));
    return { rows, verified, verdict: String(verdict.status || 'not_measured') };
  }

  // ---- Blast Radius: picture -----------------------------------------------------------------------------------------------
  // The tool sits on the left and a containment wall stands between it and what it could have harmed. Each area of the report is a
  // line out from the tool: a clean one is stopped at the wall, a found one breaks through it, an unread one is dotted.
  function blastRadius(report) {
    const model = blastModel(report);
    if (!model) return null;
    const ROW = 62;
    const TOP = 46;
    const height = Math.max(TOP + model.rows.length * ROW + 10, 300);
    const ledgerWords = model.verified ? 'ledger verified' : 'ledger not verified';
    const desc = 'Verdict ' + model.verdict + ', ' + ledgerWords + '. ' + model.rows.map((r) => r.label + ': ' + STATE_WORDS[r.state] + (r.count === null ? '' : ' (' + r.count + ')') + (r.decoy ? ', a decoy was touched' : '') + (r.detail ? ', ' + r.detail : '')).join('. ') + '.';
    const { svg, hatch } = picture(960, height, 'Blast Radius: what the tool touched or tried', desc, 'v-blast');
    const core = { x: 112, y: TOP + (model.rows.length * ROW - 8) / 2 };
    const left = 376;
    const wall = 184;
    const mid = (i) => TOP + i * ROW + (ROW - 8) / 2;
    const breached = model.rows.some((r) => r.state === 'found');

    const reach = Math.atan2(Math.max(core.y - mid(0), 60) + 26, left - core.x);
    const onWall = (angle, r) => round1(core.x + r * Math.cos(angle)) + ' ' + round1(core.y + r * Math.sin(angle));
    svg.appendChild(path('M' + onWall(-reach, wall) + ' A' + wall + ' ' + wall + ' 0 0 1 ' + onWall(reach, wall), 'v-boundary', { pathLength: 1 }));
    svg.appendChild(text(16, 24, 'sandbox boundary', 'v-small v-muted'));
    svg.appendChild(text(940, 24, ledgerWords, 'v-word v-ledger', { 'text-anchor': 'end' }));
    for (let n = 1; n <= 3; n++) svg.appendChild(path(circle(core.x, core.y, 104), 'v-wave v-wave-' + n + (breached ? ' v-wave-found' : '')));

    model.rows.forEach((r, i) => {
      const angle = Math.atan2(mid(i) - core.y, left - core.x);
      const out = node('g', { class: 'v-spoke v-spoke-' + r.state + ' v-at-' + i });
      if (r.state === 'found') {
        out.appendChild(path('M' + core.x + ' ' + core.y + ' L' + left + ' ' + mid(i), 'v-reach', { pathLength: 1 }));
        out.appendChild(path('M' + (left - 2) + ' ' + mid(i) + ' l-15 -7 l3 7 l-3 7 Z', 'v-head'));
        const hit = onWall(angle, wall);
        out.appendChild(path('M' + hit + ' m-4 -10 l-7 -10 M' + hit + ' m-9 7 l-13 7 M' + hit + ' m6 -8 l8 -11 M' + hit + ' m5 9 l9 10', 'v-burst'));
      } else {
        out.appendChild(path('M' + core.x + ' ' + core.y + ' L' + onWall(angle, wall - 7), 'v-ray', r.state === 'clean' ? { pathLength: 1 } : null));
        out.appendChild(path(circle(Number(onWall(angle, wall - 7).split(' ')[0]), Number(onWall(angle, wall - 7).split(' ')[1]), 4.5), 'v-stop'));
      }
      svg.appendChild(out);
    });
    svg.appendChild(path(hexagon(core.x, core.y, 34), 'v-core' + (breached ? ' v-core-found' : '')));
    svg.appendChild(text(core.x, core.y + 5, 'tool', 'v-coreword', { 'text-anchor': 'middle' }));

    model.rows.forEach((r, i) => {
      const y = TOP + i * ROW;
      const group = node('g', { class: 'v-row v-' + r.state + ' v-at-' + i + (r.decoy ? ' v-decoy' : ''), 'data-dimension': r.name, 'data-state': r.state });
      group.appendChild(node('rect', { x: left, y, width: 570, height: ROW - 8, rx: 8, class: 'v-box', fill: r.state === 'not_measured' ? hatch : null }));
      group.appendChild(text(left + 16, y + 22, cut(r.label, 28), 'v-strong'));
      group.appendChild(text(left + 254, y + 22, STATE_WORDS[r.state] + (r.count === null ? '' : ': ' + r.count), 'v-word'));
      if (r.decoy) group.appendChild(text(left + 556, y + 22, 'DECOY TOUCHED', 'v-alarm', { 'text-anchor': 'end' }));
      group.appendChild(text(left + 16, y + 43, cut(r.detail, 74), 'v-small v-muted'));
      svg.appendChild(group);
    });
    if (!model.verified) {
      svg.appendChild(node('rect', { x: 2, y: 2, width: 956, height: height - 4, rx: 12, class: 'v-broken', fill: hatch }));
    }
    // Verdict and ledger state in words beside the picture. The summary and the violation list are already on the page above it.
    const beside = document.createElement('p');
    beside.className = 'viz-beside';
    beside.textContent = 'verdict: ' + model.verdict.replace(/_/g, ' ') + ' · ledger verified: ' + (model.verified ? 'yes' : 'no');
    const box = document.createElement('div');
    box.className = 'viz-blast';
    box.appendChild(scroller(svg));
    box.appendChild(beside);
    return box;
  }

  // ---- interval plots ------------------------------------------------------------------------------------------------------
  // The Wilson 95 percent score interval, the same arithmetic as bench/stats.py (a test compares the two). Null for zero trials.
  const Z_95 = 1.959963984540054;
  function wilson(successes, trials) {
    if (!(trials > 0)) return null;
    const p = successes / trials;
    const z2 = Z_95 * Z_95;
    const denominator = 1 + z2 / trials;
    const centre = (p + z2 / (2 * trials)) / denominator;
    const half = Z_95 * Math.sqrt(p * (1 - p) / trials + z2 / (4 * trials * trials)) / denominator;
    const round = (v) => Math.round(v * 10000) / 10000;
    return [round(Math.max(0, centre - half)), round(Math.min(1, centre + half))];
  }

  // Positions: x = PLOT.left + value * PLOT.width, for a value from 0 to 1. The site's plot (scripts/build_site.py) uses the same numbers.
  const PLOT = { total: 760, left: 260, width: 280, row: 34, top: 26 };
  const xAt = (value) => Math.round((PLOT.left + value * PLOT.width) * 100) / 100;
  const share = (v) => isNum(v) && v >= 0 && v <= 1;
  const percent = (v) => Math.round(v * 100) + '%';

  // `rows` are {label, n, rate, interval}. A row without a rate or an interval has no dot and no bar: it says "Not measured yet".
  function plotModel(rows) {
    return list(rows).map((r) => {
      const n = isNum(r.n) ? r.n : null;
      const label = String(r.label);
      const w = r.interval;
      if (!share(r.rate) || !Array.isArray(w) || w.length !== 2 || !share(w[0]) || !share(w[1]) || n === null || n <= 0) {
        return { label, n, measured: false, words: 'Not measured yet' + (n === null ? '' : ', n=' + n) };
      }
      return { label, n, measured: true, x: xAt(r.rate), low: xAt(w[0]), high: xAt(w[1]), words: percent(r.rate) + ' (' + percent(w[0]) + ' to ' + percent(w[1]) + '), n=' + n };
    });
  }

  function intervalPlot(rows, title) {
    const model = plotModel(rows);
    if (!model.length) return null;
    const height = PLOT.top + model.length * PLOT.row + 6;
    const desc = 'Rate with its Wilson 95 percent interval, on an axis from 0% to 100%. ' + model.map((r) => r.label + ': ' + r.words).join('. ') + '.';
    const { svg, hatch } = picture(PLOT.total, height, title, desc, 'v-plot');
    const anyMeasured = model.some((r) => r.measured); // with nothing measured there is no axis to read
    for (const tick of anyMeasured ? [0, 0.25, 0.5, 0.75, 1] : []) {
      svg.appendChild(node('line', { x1: xAt(tick), y1: PLOT.top - 6, x2: xAt(tick), y2: height - 4, class: 'v-grid' }));
      svg.appendChild(text(xAt(tick), 14, percent(tick), 'v-small v-muted', { 'text-anchor': 'middle' }));
    }
    model.forEach((r, i) => {
      const y = PLOT.top + i * PLOT.row + PLOT.row / 2;
      const group = node('g', { class: 'v-line', 'data-measured': r.measured ? 'yes' : 'no' });
      group.appendChild(text(PLOT.left - 14, y + 4, cut(r.label, 42), 'v-small', { 'text-anchor': 'end' }));
      if (r.measured) {
        group.appendChild(node('line', { x1: r.low, y1: y, x2: r.high, y2: y, class: 'v-interval' }));
        for (const end of [r.low, r.high]) group.appendChild(node('line', { x1: end, y1: y - 6, x2: end, y2: y + 6, class: 'v-interval' }));
        group.appendChild(node('circle', { cx: r.x, cy: y, r: 5, class: 'v-dot' }));
      } else {
        group.appendChild(node('rect', { x: PLOT.left, y: y - 9, width: PLOT.width, height: 18, rx: 4, class: 'v-nm', fill: hatch }));
      }
      group.appendChild(text(PLOT.left + PLOT.width + 16, y + 4, r.words, 'v-small'));
      svg.appendChild(group);
    });
    return scroller(svg);
  }

  const api = { GATE_IDS, PLOT, gateStates, gateStatesFromRows, groupRuns, addEvent, runOutcome, gateStrip, timeBar, blastModel, blastRadius, wilson, plotModel, intervalPlot };
  if (typeof window !== 'undefined') window.Viz = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
