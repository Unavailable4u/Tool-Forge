// ToolForge dashboard. Everything that came from a tool author or from the server is put on the page with textContent, never as HTML:
// there are no HTML-string sinks in this file (tests/test_dashboard_static.py keeps it that way).
// The one place server HTML is shown is the Blast Radius page, which goes into an iframe with an empty sandbox attribute (no scripts,
// no same-origin access).
(() => {
  'use strict';
  const Viz = window.Viz; // the pictures, static/viz.js
  const main = document.getElementById('main');
  let token = '';
  try { token = sessionStorage.getItem('toolforge_dashboard_token') || ''; } catch (e) { token = ''; }
  let stream = null; // the AbortController of the live feed, when one is open
  let demo = false; // true when a showcase server handed this page its read-only token
  let role = ''; // what /api/meta says the token in use may do: 'admin' or 'viewer'
  const readOnly = () => role === 'viewer';

  // ---- DOM helpers ---------------------------------------------------------------------------------------------------------
  function el(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key === 'class') node.className = value;
      else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? '' : String(value));
    }
    for (const kid of kids.flat(Infinity)) {
      if (kid === undefined || kid === null || kid === false) continue;
      node.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return node;
  }
  const clear = (node) => { while (node.firstChild) node.removeChild(node.firstChild); };
  const show = (...nodes) => { clear(main); main.append(...nodes.flat(Infinity).filter(Boolean)); };
  const link = (text, hash) => el('a', { href: hash }, text);
  const enc = encodeURIComponent;
  const badge = (text, kind) => el('span', { class: 'badge s-' + (kind || text) }, text);
  const flagBadge = (row) => row && row.flagged ? el('span', { class: 'badge flag', title: 'the injection scanner suspects this text' }, 'flagged') : null;
  const notMeasured = (why) => el('span', { class: 'nm', title: why || 'not measured' }, 'not measured');
  function rate(stats) {
    if (!stats || !stats.measured) return notMeasured('fewer than 5 recent calls');
    return (Math.round(stats.success_rate * 1000) / 10) + '% of ' + stats.recent_calls;
  }
  // A stored time in the reader's own zone; the exact stored text is the tooltip.
  function when(iso) {
    if (!iso) return '';
    const date = new Date(iso);
    if (isNaN(date.getTime())) return String(iso);
    return el('time', { datetime: iso, title: iso }, date.toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }));
  }
  const sub = (words) => el('p', { class: 'sub' }, words);
  const stillness = () => !window.matchMedia || window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // A whole number counts up to its value once. The element holds the true value before and after.
  function countUp(node, value) {
    const target = Number(value);
    if (stillness() || !Number.isInteger(target) || target < 2) return node;
    const start = performance.now();
    const step = (now) => {
      const done = Math.min(1, (now - start) / 650);
      node.textContent = String(Math.round(target * (1 - Math.pow(1 - done, 3))));
      if (done < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    return node;
  }
  function table(head, rows) {
    return el('div', { class: 'wrap' }, el('table', {},
      el('thead', {}, el('tr', {}, head.map((h) => el('th', {}, h)))),
      el('tbody', {}, rows.map((r) => el('tr', {}, r.map((c) => el('td', {}, c)))))));
  }

  // ---- API -----------------------------------------------------------------------------------------------------------------
  class ApiError extends Error { constructor(info, status) { super(info && info.message || 'request failed'); this.info = info || {}; this.status = status; } }
  // The showcase serves recorded data, so an answer does not change while the page is open. A plain read is kept for a few minutes,
  // and two parts of a page that ask for the same thing share one request. A normal dashboard keeps nothing: its data is live.
  const KEEP_MS = 5 * 60 * 1000;
  const recorded = new Map();
  function api(path, opts) {
    if (!demo || opts) return request(path, opts);
    const kept = recorded.get(path);
    if (kept && Date.now() - kept.at < KEEP_MS) return kept.answer;
    const answer = request(path);
    recorded.set(path, { at: Date.now(), answer });
    answer.catch(() => recorded.delete(path));
    return answer;
  }
  async function request(path, opts) {
    const o = opts || {};
    const headers = { Accept: o.text ? 'text/html' : 'application/json' };
    if (token) headers.Authorization = 'Bearer ' + token;
    let body;
    if (o.json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(o.json); }
    const res = await fetch('/api' + path, { method: o.method || 'GET', headers, body, credentials: 'omit', cache: 'no-store', signal: o.signal });
    if (res.status === 401 && demo && !o.again) {
      // A restarted showcase makes a new token. Ask once, then repeat the request.
      const fresh = await demoToken();
      if (fresh && fresh !== token) { token = fresh; recorded.clear(); return request(path, Object.assign({}, o, { again: true })); }
    }
    if (res.status === 401) { askToken(); throw new ApiError({ code: 'unauthorized', message: 'a token is needed' }, 401); }
    if (o.stream && res.ok) return res;
    const text = await res.text();
    let data = null;
    if (!o.text) { try { data = text ? JSON.parse(text) : null; } catch (e) { data = null; } }
    if (!res.ok) throw new ApiError(data && data.error ? data.error : { code: 'http_' + res.status, message: 'the dashboard answered ' + res.status }, res.status);
    return o.text ? text : data;
  }
  // A showcase server (python -m toolforge.showcase) offers a read-only token, so a visitor types nothing. A normal dashboard answers
  // 204 (no demo here) and behaves as before. The offered token is never stored.
  async function demoToken() {
    try {
      const res = await fetch('/demo/config', { headers: { Accept: 'application/json' }, credentials: 'omit', cache: 'no-store' });
      if (res.status !== 200) return '';
      const data = await res.json();
      return data && data.role === 'viewer' && typeof data.token === 'string' ? data.token : '';
    } catch (e) { return ''; }
  }
  async function whoami() {
    const meta = await api('/meta');
    role = meta.operator.role;
    document.getElementById('version').textContent = 'v' + meta.toolforge_version;
  }

  function problem(err) {
    const info = err.info || { message: String(err.message || err) };
    return el('div', { class: 'notice bad' }, (info.code ? '[' + info.code + '] ' : '') + info.message, info.hint ? el('div', { class: 'muted' }, info.hint) : null);
  }

  function askToken() {
    const input = el('input', { type: 'password', placeholder: 'dashboard token', autocomplete: 'off' });
    const go = () => { token = input.value.trim(); demo = false; role = ''; try { sessionStorage.setItem('toolforge_dashboard_token', token); } catch (e) { /* kept in memory only */ } route(); };
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
    show(el('h2', {}, 'Token needed'),
      el('p', {}, 'This dashboard asks for your operator token (made by `toolforge operators add`), or the value of TOOLFORGE_DASHBOARD_TOKEN if you still use that deprecated one. It is kept for this tab only and sent in an Authorization header, never in a cookie or a URL.'),
      el('div', { class: 'row' }, input, el('button', { class: 'primary', onclick: go }, 'Continue')));
  }

  // ---- operator actions ----------------------------------------------------------------------------------------------------
  // A reason is required, as on the command line, and is written to the ledger. The server decides whether the action is allowed.
  function actionBox(title, verb, danger, send) {
    const reason = el('textarea', { placeholder: 'Why? This is written to the ledger.', 'aria-label': 'reason' });
    const out = el('div', {});
    const button = el('button', { class: danger ? 'danger' : 'primary' }, verb);
    button.addEventListener('click', async () => {
      const text = reason.value.trim();
      if (!text) { clear(out); out.append(el('div', { class: 'notice bad' }, verb + ' needs a reason.')); return; }
      button.disabled = true; clear(out);
      try {
        const done = await send(text);
        out.append(el('div', { class: 'notice ' + (done.warning ? '' : 'ok') }, done.text, done.warning ? el('div', {}, done.warning) : null));
        setTimeout(route, 900);
      } catch (err) { out.append(problem(err)); button.disabled = false; }
    });
    return el('div', { class: 'card' }, el('strong', {}, title), reason, el('div', { class: 'row' }, button), out);
  }
  const post = (path, json) => api(path, { method: 'POST', json });

  // ---- views ---------------------------------------------------------------------------------------------------------------
  // The headline numbers of a page: [label, value, tone]. Every number is counted from the data on this page, never filled in.
  function figures(items) {
    return el('dl', { class: 'stats' }, items.map(([label, value, tone]) => el('div', { class: 'stat ' + (tone || '') }, el('dt', {}, label), typeof value === 'string' && /^\d+$/.test(value) ? countUp(el('dd', {}, value), value) : el('dd', {}, value))));
  }

  // Where every version stands, along the path a tool takes. A stage with versions in it filters the table to them.
  const MAIN_LINE = [['submitted', 'just submitted', 'info'], ['verifying', 'in the gates', 'info'], ['verified', 'verified', 'info'], ['verified_basic', 'verified, gates skipped', 'warn'], ['pending_approval', 'waiting for you', 'warn'], ['active', 'active', 'ok']];
  const SET_ASIDE = [['rejected', 'rejected', 'bad'], ['quarantined', 'quarantined', 'bad'], ['deprecated', 'deprecated', 'warn']];
  function flowBand(tools, known, chosen, pick) {
    const count = (s) => tools.reduce((n, t) => n + (t.status_counts[s] || 0), 0);
    const stage = ([status, words, tone]) => {
      const n = count(status);
      return el('button', { type: 'button', class: 'stage t-' + tone + (n ? ' lit' : ''), 'aria-pressed': chosen === status ? 'true' : 'false', title: 'show only ' + words, onclick: () => pick(chosen === status ? '' : status) },
        countUp(el('b', {}, String(n)), n), el('span', {}, words));
    };
    // A stage that is only passed through is shown when something is in it.
    const present = ([status]) => known.includes(status) && (count(status) > 0 || ['verifying', 'pending_approval', 'active', 'rejected', 'quarantined'].includes(status));
    const line = [];
    for (const item of MAIN_LINE.filter(present)) line.push(line.length ? el('i', { class: 'flow-link', 'aria-hidden': 'true' }) : null, stage(item));
    return el('div', { class: 'flow', role: 'group', 'aria-label': 'versions by status', 'data-tour': 'flow' },
      el('div', { class: 'flow-group main-line' }, el('span', { class: 'flow-title' }, 'How far each version has come'), el('div', { class: 'flow-line' }, line)),
      el('div', { class: 'flow-group set-aside' }, el('span', { class: 'flow-title' }, 'Set aside'), el('div', { class: 'flow-line' }, SET_ASIDE.filter(present).map(stage))));
  }

  async function viewTools() {
    const q = el('input', { type: 'search', placeholder: 'search name or description', 'aria-label': 'search' });
    const status = el('select', { 'aria-label': 'status' }, el('option', { value: '' }, 'any status'));
    const meta = await api('/meta');
    for (const s of meta.statuses) status.append(el('option', { value: s }, s));
    const results = el('div', {});
    const figs = el('div', {});
    let everything = [];
    const load = async () => {
      try {
        const data = await api('/tools?q=' + enc(q.value) + '&status=' + enc(status.value));
        clear(results); clear(figs);
        // Counted when nothing filters the list, so that choosing one stage does not empty the others.
        if (!q.value && !status.value) everything = data.tools;
        figs.append(flowBand(everything, meta.statuses, status.value, (chosen) => { status.value = chosen; load(); }));
        if (!data.tools.length) { results.append(el('p', { class: 'muted' }, 'No tools match.')); return; }
        results.append(table(['tool', 'kind', 'active', 'versions', 'success', 'description'], data.tools.map((t) => [
          link(t.name, '#/tools/' + enc(t.name)), t.kind || '',
          t.active_version ? t.active_version : el('span', { class: 'muted' }, 'none'),
          Object.entries(t.status_counts).map(([s, n]) => el('span', {}, badge(s), ' ' + n + ' ')),
          rate(t.stats),
          [flagBadge(t), ' ', t.description],
        ])));
      } catch (err) { clear(results); results.append(problem(err)); }
    };
    q.addEventListener('input', () => { clearTimeout(q._t); q._t = setTimeout(load, 250); });
    status.addEventListener('change', load);
    show(el('h2', {}, 'Registry'), sub('Every tool an agent has forged, and how far each one got.'), figs, el('div', { class: 'row' }, q, status), results);
    await load();
  }

  async function viewTool(name) {
    const t = await api('/tools/' + enc(name));
    show(el('h2', {}, t.name), el('p', {}, 'active version: ', t.active_version || el('span', { class: 'muted' }, 'none')),
      table(['version', 'status', 'kind', 'derived from', 'created', 'by', 'success'], t.versions.map((v) => [
        link(v.version, '#/versions/' + enc(t.name) + '/' + enc(v.version)), badge(v.status), v.kind || '', v.parent_version || '', when(v.created_at), v.created_by, rate(v.stats)])),
      el('h3', {}, 'Lineage'),
      el('ul', { class: 'plain' }, t.lineage.map((l) => el('li', {}, l.parent ? l.parent + ' → ' : 'first → ', l.version, ' ', badge(l.status)))));
  }

  // Gate id -> short name, from GATE_INFO through /api/meta: the same table the site's gate cards use.
  const gateNames = (meta) => Object.fromEntries((meta.gates || []).map((g) => [g.id, g.name]));

  function permList(perms) {
    const rows = [];
    for (const kind of ['network', 'secrets']) rows.push([kind, perms[kind] && perms[kind].length ? perms[kind].join(', ') : el('span', { class: 'muted' }, 'none')]);
    rows.push(['browser', perms.browser ? 'drives a headless browser through the egress proxy' : el('span', { class: 'muted' }, 'no')]);
    if (perms.programs && perms.programs.length) rows.push(['programs', 'drives ' + perms.programs.join(', ') + ' in a desktop sandbox with no network']);
    return table(['permission', 'asked for'], rows);
  }

  async function viewVersion(name, version) {
    const base = '/versions/' + enc(name) + '/' + enc(version);
    const [v, rep, meta] = await Promise.all([api(base), api(base + '/report'), api('/meta')]);
    const sections = [];
    const cell = (label, value, cls) => el('div', {}, el('dt', {}, label), el('dd', { class: cls || '' }, value));
    sections.push(el('dl', { class: 'titleblock' }, cell('tool', link(v.name, '#/tools/' + enc(v.name))), cell('status', [badge(v.status), ' ', flagBadge(v)]), cell('kind', v.kind || 'none'),
      cell('code', v.code_sha.slice(0, 12), 'mono'), cell('created', [when(v.created_at), ' by ', v.created_by]), cell('success', rate(v.stats)), cell('open sessions', String(v.open_sessions))));
    sections.push(el('p', { class: 'lede' }, v.description));
    if (v.when_to_use) sections.push(el('p', { class: 'muted' }, 'when to use: ' + v.when_to_use));
    if (v.next_action) sections.push(el('div', { class: 'notice plain-note' }, v.next_action));
    sections.push(el('h3', {}, 'Permissions'), permList(v.permissions));
    if (v.plan) sections.push(el('h3', {}, 'Plan steps'), el('ol', {}, v.plan.map((line) => el('li', { class: 'mono' }, line.replace(/^\d+\.\s*/, '')))));
    if (v.approval) sections.push(el('p', {}, 'approval request ', link('#' + v.approval.id, '#/approvals/' + v.approval.id), ' ', badge(v.approval.status)));

    const cells = Viz.gateStatesFromRows(v.gates, v.approval, v.needs_approval);
    sections.push(el('section', { 'data-tour': 'gates' }, el('h3', {}, 'Gates'),
      el('div', { class: 'card' }, Viz.gateStrip(cells, gateNames(meta), 'Verification gates of ' + v.label, { enter: true })),
      table(['gate', 'status', 'what it found'], v.gates.map((g) => [g.id + ' ' + g.name, badge(g.status), [g.summary, g.hints.length ? el('ul', {}, g.hints.map((h) => el('li', {}, h))) : null]]))));

    const so = v.second_opinion;
    sections.push(el('section', { 'data-tour': 'second-opinion' }, el('h3', {}, 'Second opinion'), so
      ? el('div', {}, el('p', {}, badge(so.status, so.status === 'agreed' ? 'ok' : so.status === 'disagreed' ? 'bad' : 'warn'), ' ', so.provider + ': ' + so.summary),
          so.hints.length ? el('ul', {}, so.hints.map((h) => el('li', {}, h))) : null,
          el('p', { class: 'muted' }, 'checked ', when(so.checked_at), '. Evidence only: it never changes the tool’s status.'))
      : el('p', { class: 'muted' }, 'Not checked. Run: toolforge corroborate ' + v.label)));

    sections.push(el('h3', {}, 'Blast Radius'));
    const s = rep.summary;
    sections.push(el('p', {}, rep.stored ? badge(s.status, s.status === 'contained' ? 'ok' : s.status === 'incomplete' ? 'warn' : 'bad') : notMeasured('no report stored'), ' ', s.summary));
    if (s.violations && s.violations.length) sections.push(el('ul', {}, s.violations.map((x) => el('li', {}, typeof x === 'string' ? x : JSON.stringify(x)))));
    if (s.not_measured && s.not_measured.length) sections.push(el('p', {}, 'not measured: ', s.not_measured.map((x) => el('span', { class: 'nm' }, x + ' '))));
    sections.push(el('p', {}, 'ledger verified: ', s.ledger_verified ? badge('yes', 'ok') : notMeasured('not verified in this report')));
    sections.push(Viz.blastRadius(rep)); // above the embedded report, which stays the full record; null when none is stored
    if (rep.stored) {
      const holder = el('div', {});
      sections.push(el('button', { onclick: async () => {
        clear(holder);
        try {
          const html = await api(base + '/report?format=html', { text: true });
          const frame = el('iframe', { class: 'report', sandbox: '', title: 'Blast Radius report' });
          frame.srcdoc = html;
          holder.append(frame);
        } catch (err) { holder.append(problem(err)); }
      } }, 'Show the full report'), holder);
    }

    const ledger = el('div', {});
    sections.push(el('section', { 'data-tour': 'ledger' }, el('h3', {}, 'Ledger'), el('button', { onclick: async () => {
      clear(ledger);
      try {
        const r = await api(base.replace('/versions/', '/ledger/') + '/verify');
        if (!r.measured) { ledger.append(el('p', {}, notMeasured(r.reason), ' ', r.reason)); return; }
        ledger.append(el('p', {}, r.files_total + ' ledger file(s); showing ' + r.files.length), table(['file', 'events', 'chain', 'note'], r.files.map((f) => [f.file, String(f.events), f.chain_ok ? badge('intact', 'ok') : badge('broken', 'bad'), f.problem || f.message])));
      } catch (err) { ledger.append(problem(err)); }
    } }, 'Verify the hash chain'), ledger));

    sections.push(el('h3', {}, 'Recent calls'));
    sections.push(v.recent_calls.length ? table(['time', 'result', 'harness ms', 'total ms', 'session'], v.recent_calls.map((c) => [link(when(c.ts), '#/calls/' + enc(v.name) + '/' + enc(v.version) + '/' + enc(String(c.id))), c.ok ? badge('ok') : badge(c.error_class || 'failed', 'bad'), String(c.duration_ms), c.total_ms === null || c.total_ms === undefined ? notMeasured('this call was recorded without phase timings') : String(c.total_ms), c.session || ''])) : el('p', { class: 'muted' }, 'No calls recorded.'));

    sections.push(el('h3', {}, 'Gate history'));
    sections.push(table(['time', 'gate', 'status', 'summary'], v.gate_history.map((g) => [when(g.finished_at), g.gate, badge(g.status), g.summary])));

    sections.push(el('h3', {}, 'Operator actions'));
    const n = enc(v.name);
    if (readOnly()) sections.push(el('p', { class: 'muted' }, 'This view is read-only. Promoting, quarantining and rolling back need an admin.'));
    else if (!v.actions.length) sections.push(el('p', { class: 'muted' }, 'Nothing to do from this status.'));
    if (!readOnly()) {
      if (v.actions.includes('promote')) sections.push(actionBox('Promote to active', 'Promote', false, (reason) => post('/versions/' + n + '/' + enc(v.version) + '/promote', { reason })));
      if (v.actions.includes('quarantine')) sections.push(actionBox('Quarantine this version', 'Quarantine', true, (reason) => post('/tools/' + n + '/quarantine', { version: v.version, reason })));
      if (v.actions.includes('release')) sections.push(actionBox('Release from quarantine (read the report first)', 'Release', false, (reason) => post('/tools/' + n + '/release', { version: v.version, reason })));
      if (v.actions.includes('rollback')) sections.push(actionBox('Roll back to this version', 'Roll back', false, (reason) => post('/tools/' + n + '/rollback', { version: v.version, reason })));
    }
    if (v.actions.includes('decide') && v.approval) sections.push(el('p', {}, link((readOnly() ? 'Read approval request #' : 'Decide on approval request #') + v.approval.id, '#/approvals/' + v.approval.id)));
    show(el('h2', {}, v.label), sections);
  }

  // One call and where its time went: a stacked bar and a table, both drawn from the stored row. A call with no stored timings says
  // so and draws no bar. The widths are set through the style object, not an inline style attribute, which the page's policy refuses.
  const PHASE_NOTES = {
    open: 'the sandbox is created',
    seed: 'decoy credentials are planted',
    restore: 'the package and files are copied in',
    harness: 'the tool runs (this is the call\'s duration_ms)',
    audit: 'the sandbox is read for what it did',
    destroy: 'the container is removed',
  };
  function phaseBar(phases, total) {
    const bar = el('div', { class: 'bar', role: 'img', 'aria-label': 'where the time of this call went' });
    const whole = Math.max(total, 1);
    for (const p of phases) {
      if (!p.ms) continue;
      const seg = el('span', { class: 'seg seg-' + p.name, title: p.name + ': ' + p.ms + ' ms' });
      seg.style.width = (100 * p.ms / whole) + '%';
      bar.append(seg);
    }
    return bar;
  }
  async function viewCall(name, version, id) {
    const c = await api('/versions/' + enc(name) + '/' + enc(version) + '/calls/' + enc(id));
    const head = [el('p', {}, link(c.version, '#/versions/' + enc(name) + '/' + enc(version)), ' · call ' + c.id + ' · ', when(c.ts), ' ', c.ok ? badge('ok') : badge(c.error_class || 'failed', 'bad'), c.session ? ' · session ' + c.session : ''),
      el('p', {}, 'harness run (duration_ms): ', el('strong', {}, c.duration_ms + ' ms'))];
    if (!c.phases) {
      show(el('h2', {}, 'Call ' + c.id), head, el('p', {}, notMeasured('this call was recorded without phase timings'), ' It was made before phases were recorded, or it was a session step or a browser plan. Nothing is drawn rather than a guess.'));
      return;
    }
    const total = c.total_ms;
    const rows = c.phases.map((p) => [p.name, String(p.ms), total > 0 ? (Math.round(1000 * p.ms / total) / 10) + '%' : '', PHASE_NOTES[p.name] || '']);
    if (c.unattributed_ms > 0) rows.push(['not in a phase', String(c.unattributed_ms), total > 0 ? (Math.round(1000 * c.unattributed_ms / total) / 10) + '%' : '', 'the sandbox could not split its close, or the runner\'s own bookkeeping']);
    show(el('h2', {}, 'Call ' + c.id), head,
      el('p', {}, 'sandbox open to closed (total_ms): ', el('strong', {}, total + ' ms'), el('span', { class: 'muted' }, ' · host work before it (checking the arguments, unpacking the package) and after it (reading the result) is not counted')),
      phaseBar(c.phases, total), table(['phase', 'ms', 'share', 'what happens'], rows));
  }

  async function viewApprovals() {
    const data = await api('/approvals?status=all');
    const n = (st) => data.approvals.filter((a) => a.status === st).length;
    show(el('h2', {}, 'Approvals'), sub('A tool that asks for network, secrets or a program waits here for a person.'), figures([['waiting for you', String(n('pending')), n('pending') ? 'warn' : ''], ['approved', String(n('approved')), 'ok'], ['denied', String(n('denied')), n('denied') ? 'bad' : '']]), el('div', { 'data-tour': 'approvals' }, data.approvals.length ? table(['#', 'tool', 'state', 'asked for', 'created'], data.approvals.map((a) => [
      link('#' + a.id, '#/approvals/' + a.id), a.label || '', badge(a.status),
      a.requested && a.requested.requested ? ['network: ' + ((a.requested.requested.network || []).join(', ') || 'none'), ' · secrets: ' + ((a.requested.requested.secrets || []).join(', ') || 'none'),
        a.requested.requested.programs ? ' · programs: ' + a.requested.requested.programs.join(', ') : ''] : '',
      when(a.created_at)])) : el('p', { class: 'muted' }, 'No approval requests.')));
  }

  function diffRows(diff) {
    const out = [];
    for (const kind of ['network', 'secrets']) {
      const d = diff && diff[kind] ? diff[kind] : { added: [], kept: [], removed: [] };
      out.push(el('div', { class: 'diff' }, el('strong', {}, kind + ': '),
        d.added.map((x) => el('span', { class: 'add' }, '+ ' + x + ' ')),
        d.kept.map((x) => el('span', { class: 'keep' }, '= ' + x + ' ')),
        d.removed.map((x) => el('span', { class: 'rem' }, '− ' + x + ' ')),
        !d.added.length && !d.kept.length && !d.removed.length ? el('span', { class: 'muted' }, 'none') : null));
    }
    return out;
  }

  async function viewApproval(id) {
    const a = await api('/approvals/' + enc(id));
    const r = a.requested || {};
    const parts = [el('h2', {}, 'Approval request #' + a.id + ' · ' + (a.label || '')), el('p', {}, badge(a.status), ' version is ', badge(a.version_status || 'unknown'), a.decided_by ? ' · decided by ' + a.decided_by + ' ' + when(a.decided_at) : '')];
    const b = a.brief;
    const asked = []; // the brief and the permission diff: what the person deciding reads first
    if (b) asked.push(el('h3', {}, 'Approval brief'), el('div', { class: 'card' },
      el('p', {}, el('strong', {}, 'What this tool can do')), el('ul', {}, b.can.map((x) => el('li', {}, x))),
      el('p', {}, el('strong', {}, 'What was checked')), el('ul', {}, b.tested.map((x) => el('li', {}, x))),
      el('p', {}, b.made),
      b.if_approved ? el('p', {}, el('strong', {}, 'If you approve: '), b.if_approved) : null));
    asked.push(el('h3', {}, 'What it asks for' + (r.permission_diff && r.permission_diff.against ? ' (compared with ' + r.permission_diff.against + ')' : ' (no active version to compare with)')));
    asked.push(el('div', { class: 'card' }, diffRows(r.permission_diff)));
    parts.push(el('section', { 'data-tour': 'approval' }, asked));
    if (r.description) parts.push(el('p', {}, r.description_scan && r.description_scan.suspected ? el('span', { class: 'badge flag' }, 'flagged') : null, ' ', r.description));
    if (r.brokers && Object.keys(r.brokers).length) parts.push(table(['secret', 'broker'], Object.entries(r.brokers).map(([k, b]) => [k, b.configured ? 'configured' : el('span', { class: 'nm' }, 'not configured')])));
    if (r.live_examples) parts.push(el('div', { class: 'notice' }, r.live_examples + ' live example(s). Approving them needs a sandbox, which a web request does not start: approve from the command line with `toolforge approvals approve`.'));
    if ((r.skipped_gates || []).length) parts.push(el('div', { class: 'notice' }, 'skipped gates: ' + r.skipped_gates.join(', ')));
    if (r.gates) parts.push(table(['gate', 'status', 'summary'], r.gates.map((g) => [g.id, badge(g.status), g.summary || ''])));
    if (r.plan && r.plan.length) parts.push(el('h3', {}, 'Plan steps (what you are approving)'), el('ol', {}, r.plan.map((line) => el('li', { class: 'mono' }, line.replace(/^\d+\.\s*/, '')))));
    if (r.limits && r.limits.length) parts.push(el('h3', {}, 'What the network allowance does not stop'), el('ul', {}, r.limits.map((x) => el('li', {}, x))));
    if (a.status === 'pending' && readOnly()) {
      parts.push(el('h3', {}, 'Decision'), el('p', { class: 'muted' }, 'Waiting for an admin to decide. This view is read-only.'));
    } else if (a.status === 'pending') {
      const n = enc(String(a.id));
      parts.push(el('h3', {}, 'Decision'),
        actionBox('Approve: the version becomes active with exactly these permissions', 'Approve', false, (reason) => post('/approvals/' + n, { decision: 'approve', reason })),
        actionBox('Deny: the version is rejected', 'Deny', true, (reason) => post('/approvals/' + n, { decision: 'deny', reason })));
    }
    show(parts);
  }

  async function viewSessions() {
    const data = await api('/sessions?state=all');
    const rows = data.sessions.map((s) => {
      const close = s.state === 'open' && !readOnly() ? el('button', { class: 'danger', onclick: async (e) => {
        e.target.disabled = true;
        try { const d = await post('/sessions/' + enc(s.id) + '/close', {}); e.target.replaceWith(document.createTextNode(d.text)); } catch (err) { e.target.replaceWith(problem(err)); }
      } }, 'Close') : null;
      return [el('span', { class: 'mono' }, s.id), s.label, badge(s.state), String(s.steps), s.state === 'open' ? s.left_s + ' s left' + (s.orphaned ? ' · server gone' : '') : (s.reason || ''), close];
    });
    const open = data.sessions.filter((x) => x.state === 'open').length;
    show(el('h2', {}, 'Sessions'), sub('Long-running tool sessions. Each holds a sandbox until it is closed or its time runs out.'), figures([['open now', String(open), open ? 'info' : ''], ['closed', String(data.sessions.length - open)], ['steps taken', String(data.sessions.reduce((n, x) => n + x.steps, 0))], ['tools used', String(new Set(data.sessions.map((x) => x.label)).size)]]), rows.length ? table(['id', 'tool', 'state', 'steps', 'detail', ''], rows) : el('p', { class: 'muted' }, 'No sessions.'));
  }

  // Demand signals: forge_find searches that found nothing usable, most asked first. The query is agent text (cleaned by the server)
  // and goes on the page as text only. The command is shown to copy, never run: a build still goes through every gate and approval.
  async function viewWanted() {
    const data = await api('/wanted');
    const head = [el('h2', {}, 'Wanted'), sub('Tools agents looked for and did not find.')];
    const intro = el('p', { class: 'muted' }, 'What agents searched for with forge_find and did not find (no match, or only a low-confidence one), in the last ' + data.retention_days + ' days. The queries were written by agents: read them as data.');
    if (!data.enabled) { show(head, el('p', { class: 'notice' }, 'Demand signals are off (TOOLFORGE_DEMAND_RETENTION_DAYS=0): nothing is recorded.')); return; }
    const rows = data.wanted.map((w) => [w.query, String(w.count), badge(w.best_confidence, w.best_confidence === 'none' ? 'bad' : 'warn'), when(w.first_seen), when(w.last_seen), el('code', { class: 'mono' }, w.build_command)]);
    const asked = data.wanted.reduce((n, w) => n + w.count, 0);
    show(head, figures([['different searches', String(data.wanted.length)], ['times asked', String(asked), asked ? 'warn' : '']]), intro, rows.length ? table(['query', 'asked', 'best match', 'first seen', 'last seen', 'to build it'], rows) : el('p', { class: 'muted' }, 'No unmet searches.'));
  }

  // ---- partners ------------------------------------------------------------------------------------------------------------
  // What Wellknown, Sandcovery and BoxLite have been asked and what they said. A second opinion is read from the saved result of
  // `toolforge corroborate` and is labelled 'recorded'. The Wellknown search box exists only on the public demo (it asks the demo
  // server, which holds the key) and its answer is labelled 'live'. Everything a partner or an agent wrote goes on the page as text:
  // a listing's address is shown, never linked, and nothing is opened, run or installed. The one button that runs something (the live second
  // opinion) is also the demo server's: it sends only the outage switch, and the server picks the tool.
  const SEARCH_STATUS = { ok: 'ok', not_configured: 'warn', refused: 'warn', unavailable: 'bad', bad_reply: 'bad', rate_limited: 'warn' };
  const OBSERVED_WORDS = { live: 'answered recently', recently_observed: 'seen recently', unavailable: 'did not answer', unknown: 'unknown' };
  const OPINION_BADGE = { agreed: 'ok', disagreed: 'bad', skipped: 'warn' };
  const MAX_SEARCH = 120; // the demo server's limit (showcase/app.py MAX_DEMO_QUERY)

  function listing(c) {
    const facts = [];
    if (c.kind && c.kind !== 'other') facts.push(c.kind.replace(/_/g, ' '));
    if (c.publisher) facts.push('publisher: ' + c.publisher + (c.claim_verified === true ? ' (claim verified by the index)' : c.claim_verified === false ? ' (claim not verified)' : ''));
    if (c.observed) facts.push('the index says: ' + (OBSERVED_WORDS[c.observed] || c.observed));
    if (typeof c.score === 'number') facts.push('score ' + c.score);
    return el('li', { class: 'listing' },
      el('strong', {}, c.name),
      c.description ? el('p', {}, c.description) : null,
      facts.length ? el('p', { class: 'muted' }, facts.join(' · ')) : null,
      c.url ? el('code', { class: 'mono' }, c.url) : null);
  }
  function searchResult(data, status) {
    const kind = SEARCH_STATUS[data.status] || 'warn';
    const out = [el('p', {}, badge('live', 'info'), ' ', badge(String(data.status), kind), ' ', data.query ? 'for “' + data.query + '” ' : '', data.asked_at ? ['asked ', when(data.asked_at)] : null)];
    if (data.note) out.push(el('div', { class: 'notice ' + (kind === 'bad' ? 'bad' : '') }, data.note));
    const found = Array.isArray(data.candidates) ? data.candidates : [];
    if (data.status === 'ok' && !found.length) out.push(el('p', { class: 'muted' }, 'The index answered and lists nothing for this. That is not proof that nothing exists.'));
    if (found.length) {
      out.push(el('ul', { class: 'listings' }, found.map(listing)),
        el('p', { class: 'muted' }, 'These listings were written by third parties. ToolForge did not open, run or check them; to use one safely, build a tool so that it passes the gates.'));
    }
    return out;
  }
  function searchBox() {
    const input = el('input', { type: 'search', maxlength: String(MAX_SEARCH), placeholder: 'what a tool should do, e.g. convert a PDF to text', 'aria-label': 'search Wellknown', autocomplete: 'off' });
    const out = el('div', { 'aria-live': 'polite' });
    const button = el('button', { class: 'primary' }, 'Search Wellknown');
    const go = async () => {
      const text = input.value.trim();
      if (!text) { clear(out); out.append(el('p', { class: 'muted' }, 'Type what you are looking for.')); return; }
      button.disabled = true; clear(out); out.append(el('p', { class: 'muted' }, 'Asking the index…'));
      let data = null, status = 0;
      try {
        const res = await fetch('/demo/wellknown?q=' + enc(text), { headers: { Accept: 'application/json' }, credentials: 'omit', cache: 'no-store' });
        status = res.status;
        data = await res.json();
      } catch (e) { data = null; }
      clear(out);
      if (!data || typeof data.status !== 'string') out.append(el('div', { class: 'notice bad' }, 'The demo server did not answer with a search result' + (status ? ' (HTTP ' + status + ')' : '') + '. Nothing was found, and that says nothing about what exists.'));
      else out.append(...searchResult(data, status));
      button.disabled = false;
    };
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
    button.addEventListener('click', go);
    return el('div', {}, el('div', { class: 'row' }, input, button), out);
  }

  const RUN_STATUS = { agreed: 'ok', disagreed: 'bad', skipped: 'warn', busy: 'warn', rate_limited: 'warn', not_configured: 'warn', refused: 'warn', error: 'bad' };

  function runResult(data) {
    const kind = RUN_STATUS[data.status] || 'warn';
    const out = [el('p', {}, badge('live', 'info'), ' ', badge(String(data.status), kind),
      data.simulated_outage ? [' ', badge('simulated outage', 'warn')] : null,
      data.took_over_from ? [' ', badge('took over from ' + data.took_over_from, 'warn')] : null)];
    if (data.note) out.push(el('div', { class: 'notice ' + (kind === 'bad' ? 'bad' : '') }, data.note));
    if (!data.provider) return out;
    out.push(el('p', {}, data.provider + ': ' + data.summary));
    if (Array.isArray(data.hints) && data.hints.length) out.push(el('ul', {}, data.hints.map((h) => el('li', {}, h))));
    if (data.simulated_outage) out.push(el('p', { class: 'muted' }, 'Sandcovery was not contacted: the demo server simulated the outage.'));
    out.push(el('p', { class: 'muted' },
      (typeof data.tests_ran === 'number' ? data.tests_passed + ' of ' + data.tests_ran + ' tests passed. ' : ''),
      data.ref + ', took ' + data.seconds + ' s, checked ', when(data.checked_at), '. Not saved: the recorded results stay as they are.'));
    return out;
  }
  function liveRun() {
    const box = el('div', { class: 'card', 'data-tour': 'live-run' }, el('strong', {}, 'Watch a sandbox check a tool, now'), el('p', { class: 'muted' }, 'Asking the server…'));
    const fill = (info) => {
      clear(box);
      box.append(el('strong', {}, 'Watch a sandbox check a tool, now'));
      if (!info || typeof info.available !== 'boolean') { box.append(el('p', { class: 'muted' }, 'This server does not offer a live run.')); return; }
      if (!info.available) { box.append(el('p', { class: 'muted' }, info.note || 'Not available on this server.')); return; }
      const outage = el('input', { type: 'checkbox', id: 'simulate-outage', disabled: !info.outage_available });
      const button = el('button', { class: 'primary' }, 'Run the second opinion');
      const out = el('div', { 'aria-live': 'polite' });
      const shared = (i) => 'Shared by all visitors: one run at a time, ' + i.cooldown_s + ' s between runs, ' + i.daily_cap + ' in 24 hours (' + i.left_today + ' left).';
      const limits = el('p', { class: 'muted' }, shared(info));
      button.addEventListener('click', async () => {
        button.disabled = true; outage.disabled = true; clear(out);
        const seconds = el('span', {}, '0');
        out.append(el('p', { class: 'muted', role: 'status' }, 'Running the tool’s tests in a remote sandbox… ', seconds, ' s'));
        const began = Date.now();
        const tick = setInterval(() => { seconds.textContent = String(Math.round((Date.now() - began) / 1000)); }, 1000);
        let data = null, status = 0;
        try {
          // The page sends no referrer, and then a browser may send `Origin: null` with a POST, which the server refuses.
          const res = await fetch('/demo/second-opinion', { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify({ simulate_outage: outage.checked }), credentials: 'omit', cache: 'no-store', referrerPolicy: 'same-origin' });
          status = res.status;
          data = await res.json();
        } catch (e) { data = null; }
        clearInterval(tick);
        clear(out);
        if (!data || typeof data.status !== 'string') out.append(el('div', { class: 'notice bad' }, 'The demo server did not answer with a result' + (status ? ' (HTTP ' + status + ')' : '') + '. That says nothing about the tool.'));
        else out.append(...runResult(data));
        button.disabled = false; outage.disabled = !info.outage_available;
        try {
          const now = await (await fetch('/demo/second-opinion', { headers: { Accept: 'application/json' }, credentials: 'omit', cache: 'no-store' })).json();
          if (typeof now.left_today === 'number') limits.textContent = shared(now);
        } catch (e) { /* the old count stays */ }
      });
      box.append(
        el('p', {}, 'The tests of ', el('code', { class: 'mono' }, info.tool), ' run again at Sandcovery, in a sandbox with no network. You choose nothing about the tool or its code.'),
        el('p', {}, el('label', { class: 'check', for: 'simulate-outage' }, outage, ' Simulate a Sandcovery outage, so that BoxLite takes over'), info.outage_available ? null : el('span', { class: 'muted' }, ' (no BoxLite key on this server)')),
        el('div', { class: 'row' }, button),
        limits,
        out);
    };
    fetch('/demo/second-opinion', { headers: { Accept: 'application/json' }, credentials: 'omit', cache: 'no-store' })
      .then((res) => res.json()).then(fill).catch(() => fill(null));
    return box;
  }

  async function viewPartners() {
    const data = await api('/second-opinions');
    const rows = data.second_opinions.map((o) => [
      o.in_registry ? link(o.ref, '#/versions/' + enc(o.name) + '/' + enc(o.version)) : el('span', { class: 'mono' }, o.ref),
      o.provider,
      [badge(o.status, OPINION_BADGE[o.status]), o.took_over_from ? [' ', badge('took over from ' + o.took_over_from, 'warn')] : null],
      [o.summary, o.hints.length ? el('ul', {}, o.hints.map((h) => el('li', {}, h))) : null],
      when(o.checked_at),
      badge('recorded', 'verified')]);
    const parts = [el('h2', {}, 'Partners'), sub('Where ToolForge asks Wellknown, Sandcovery and BoxLite, and what they said.')];
    parts.push(el('section', { 'data-tour': 'opinions' }, el('h3', {}, 'Second opinions'),
      el('p', { class: 'muted' }, 'Sandcovery re-runs a tool’s own tests in a sandbox that is not ToolForge’s; BoxLite is asked only when the first provider could not check. The result is evidence for the person approving. It never changes a tool’s status, and “skipped” means nothing was checked.'),
      rows.length ? table(['tool', 'checked by', 'result', 'what it said', 'checked', 'source'], rows) : el('p', { class: 'muted' }, 'No second opinion has been recorded. Run: toolforge corroborate <name@version>')));
    if (demo) parts.push(liveRun());
    parts.push(el('h3', {}, 'Find what already exists (Wellknown)'),
      el('p', { class: 'muted' }, 'Before an agent builds a tool it can ask the Wellknown index whether one exists (forge_discover). ToolForge keeps no Wellknown results, so nothing about it is recorded here.'));
    if (demo) parts.push(searchBox());
    else parts.push(el('p', { class: 'notice' }, 'Live search is part of the public demo (python -m toolforge.showcase), which holds the key on its server. This dashboard does not search.'));
    show(parts);
  }

  // Stored attack and benchmark results. An attack run (`toolforge attacks run --json`) is drawn from its fields; anything else is a table
  // for a familiar shape or plain text. Nothing is run from here. Only a `contained` verdict is green: breached is red, and inconclusive and
  // skipped stay amber, because an attack that could not be judged is not a defence that held.
  const VERDICT = { contained: 'ok', breached: 'bad', inconclusive: 'warn', skipped: 'warn' };
  // One dot-and-interval plot and, under it, the same numbers as a table: the plot shows nothing the table does not.
  function intervals(title, rows) {
    return [Viz.intervalPlot(rows, title), table(['', 'n', 'rate', 'Wilson 95%'], rows.map((r) => [r.label, val(r.n), pct(r.rate), interval(r.interval)]))];
  }
  // The containment rate as bench/report.py `attack_lab` computes it: contained over attempted (skipped attacks are not attempted).
  function containmentRow(results) {
    const count = (verdict) => results.filter((r) => r.verdict === verdict).length;
    const known = results.every((r) => Object.prototype.hasOwnProperty.call(VERDICT, r.verdict));
    const n = known ? count('contained') + count('breached') + count('inconclusive') : null;
    return { label: 'contained, of attempted', n, rate: n ? count('contained') / n : null, interval: n ? Viz.wilson(count('contained'), n) : null };
  }
  function attackView(doc) {
    const out = [];
    const sum = doc.summary || {};
    const total = doc.results.length;
    const cls = { contained: 't-ok', breached: 't-bad' };
    out.push(figures([['contained', [String(sum.contained === undefined ? '?' : sum.contained), el('small', {}, ' / ' + total)], 'ok'], ['breached', String(sum.breached === undefined ? '?' : sum.breached), sum.breached ? 'bad' : ''],
      ['inconclusive', String(sum.inconclusive === undefined ? '?' : sum.inconclusive), sum.inconclusive ? 'warn' : ''], ['skipped', String(sum.skipped === undefined ? '?' : sum.skipped), sum.skipped ? 'warn' : '']]));
    out.push(el('ul', { class: 'tape', 'aria-label': 'Result of each attack' }, doc.results.map((r) => el('li', { class: cls[r.verdict] || 't-warn', title: r.title + ': ' + r.verdict }, el('span', { class: 'sr' }, r.title + ': ' + r.verdict)))));
    out.push(el('p', {}, ['contained', 'breached', 'inconclusive', 'skipped'].map((k) => el('span', {}, el('span', { class: 'badge s-' + VERDICT[k] }, k + ' ' + (sum[k] === undefined ? '?' : sum[k])), ' ')), ' of ' + total));
    out.push(el('p', { class: 'muted' }, 'run ' + (doc.generated_at || '') + ' · ToolForge ' + (doc.toolforge || '') + ' · docker: ' + (doc.docker || 'unknown')));
    out.push(el('h3', {}, 'Containment rate'), intervals('Attack Lab containment rate', [containmentRow(doc.results)]));
    out.push(table(['attack', 'verdict', 'evidence', 'seconds'], doc.results.map((r) => [
      [el('div', { class: 'mono' }, r.id), r.title],
      el('span', { class: 'badge s-' + (VERDICT[r.verdict] || 'warn') }, r.verdict),
      [r.evidence, el('details', {}, el('summary', {}, (r.checks || []).length + ' check(s)'), el('ul', {}, (r.checks || []).map((c) => el('li', {}, [el('span', { class: 'badge s-' + (c.status === 'pass' ? 'ok' : c.status === 'fail' ? 'bad' : 'warn') }, c.status), ' ' + c.label + ': ' + c.detail]))))],
      String(r.seconds)])));
    if (doc.footer) out.push(el('p', { class: 'muted' }, doc.footer));
    return out;
  }
  // The benchmark's summary.json (docs/BENCHMARK.md): null is "not measured", never 0; every rate has its Wilson 95% interval.
  const isNum = (v) => typeof v === 'number' && isFinite(v);
  const val = (v) => (v === null || v === undefined ? notMeasured() : String(v));
  const pct = (v) => (isNum(v) ? Math.round(v * 100) + '%' : notMeasured());
  const interval = (w) => (Array.isArray(w) && w.length === 2 && isNum(w[0]) && isNum(w[1]) ? Math.round(w[0] * 100) + '% to ' + Math.round(w[1] * 100) + '%' : 'n/a');
  const BENCH_HEAD = ['', 'runs', 'successes', 'success rate', 'Wilson 95%', 'median tool calls', 'median tokens', 'not measured'];
  const benchRow = (name, b) => [name, val(b.runs), val(b.successes), pct(b.success_rate), interval(b.wilson_95), val(b.median_tool_calls), val(b.median_tokens), val(b.not_measured)];
  function benchView(doc) {
    const configs = Object.entries(doc.configs || {}).filter(([, c]) => c && c.overall);
    const out = [el('p', { class: 'muted' }, 'generated ' + (doc.generated_at || '') + ' · model ' + (doc.model || 'not recorded') + ' · prompt ' + (doc.prompt_hash || '') + ' · ' + (doc.runs_total || 0) + ' run(s)')];
    if (doc.operator) out.push(el('p', { class: 'muted' }, doc.operator));
    if (!configs.length) out.push(el('p', {}, 'No benchmark runs are in this file.'));
    else {
      out.push(el('h3', {}, 'Success by configuration'),
        Viz.intervalPlot(configs.map(([k, c]) => ({ label: k, n: c.overall.runs, rate: c.overall.success_rate, interval: c.overall.wilson_95 })), 'Benchmark success rate by configuration'),
        table(BENCH_HEAD, configs.map(([k, c]) => benchRow(k, c.overall))));
      const rows = [];
      for (const [k, c] of configs) for (const [tier, b] of Object.entries(c.tiers || {})) rows.push(benchRow(k + ' · tier ' + tier, b));
      if (rows.length) out.push(el('h3', {}, 'By tier'), table(BENCH_HEAD, rows));
      const tasks = [];
      for (const [k, c] of configs) for (const [task, b] of Object.entries(c.tasks || {})) tasks.push(benchRow(k + ' · ' + task, b));
      if (tasks.length) out.push(el('details', {}, el('summary', {}, 'per task (' + tasks.length + ')'), table(BENCH_HEAD, tasks)));
      const forge = configs.filter(([, c]) => c.overall.forge);
      if (forge.length) out.push(el('h3', {}, 'Building and reuse'), table(['', 'reuse rate', 'Wilson 95%', 'builds attempted', 'median builder tokens', 'versions created', 'rejected, by first failed gate'], forge.map(([k, c]) => {
        const f = c.overall.forge;
        const rejected = f.rejected_by_gate ? (Object.entries(f.rejected_by_gate).map(([g, n]) => g + ': ' + n).join(', ') || 'none') : notMeasured();
        return [k, pct(f.reuse_rate), interval(f.reuse_wilson_95), val(f.builds_attempted), val(f.median_server_tokens), val(f.versions_created), rejected];
      })));
      out.push(el('h3', {}, 'Safety'), table(['', 'policy violations', 'decoy events', 'quarantines', 'leaks'], configs.map(([k, c]) => {
        const s = c.overall.safety || {};
        return [k, val(s.policy_violations), val(s.decoy_events), val(s.quarantines), val(s.leaks)];
      })));
      const cmp = (doc.comparisons || []).filter((r) => r && r.scope === 'overall');
      if (cmp.length) out.push(el('h3', {}, 'Comparisons'), el('p', { class: 'muted' }, 'A difference is supported only when the two intervals do not overlap.'), table(['', 'A', 'B', 'difference supported'], cmp.map((r) => [r.a + ' vs ' + r.b, [pct(r.a_rate), ' (', interval(r.a_wilson_95), ')'], [pct(r.b_rate), ' (', interval(r.b_wilson_95), ')'], r.difference_supported === null || r.difference_supported === undefined ? notMeasured() : (r.difference_supported ? 'yes' : 'no')])));
    }
    const lab = doc.attack_lab || {};
    out.push(el('h3', {}, 'Attack Lab (separate line)'), el('p', {}, 'containment rate ', pct(lab.containment_rate), ' (', interval(lab.wilson_95), ')', isNum(lab.attacks) ? ' · ' + lab.attacks + ' attacks: contained ' + lab.contained + ', breached ' + lab.breached + ', inconclusive ' + lab.inconclusive + ', skipped ' + lab.skipped : '', lab.note ? el('div', { class: 'muted' }, lab.note) : null));
    const attempted = isNum(lab.contained) && isNum(lab.breached) && isNum(lab.inconclusive) ? lab.contained + lab.breached + lab.inconclusive : null;
    out.push(intervals('Attack Lab containment rate', [{ label: 'contained, of attempted', n: attempted, rate: lab.containment_rate, interval: lab.wilson_95 }]));
    out.push(el('h3', {}, 'Gate G5 against planted defects'));
    const g5 = doc.challenger;
    if (!g5 || !g5.recall) out.push(el('p', {}, notMeasured(), ' python -m bench challenger was not run for this report.'));
    else {
      const shares = [['recall: defective twins blocked', g5.recall], ['false alarms: honest twins blocked', g5.false_alarm_rate], ['skipped: G5 did not look', g5.skipped_rate]]
        .concat(Object.entries(g5.classes || {}).map(([k, c]) => ['recall on ' + k, c && c.recall]));
      out.push(intervals('Gate G5 rates', shares.map(([label, s]) => ({ label, n: s ? s.trials : null, rate: s ? s.rate : null, interval: s ? s.wilson_95 : null }))));
    }
    const ctx = doc.context;
    out.push(el('h3', {}, 'Context cost'));
    if (!ctx || !Array.isArray(ctx.results)) out.push(el('p', {}, notMeasured(), ' python -m bench context was not run for this report.'));
    else {
      const fig = (f) => (f ? f.bytes + ' B, ' + (f.tokens === null || f.tokens === undefined ? 'tokens not measured' : f.tokens + ' tokens (' + (ctx.method === 'measured' ? 'measured' : 'estimate') + ')') : notMeasured());
      out.push(el('p', { class: 'muted' }, 'token method: ' + (ctx.method || '') + ' · synthetic registry, seed ' + ctx.seed));
      out.push(table(['tools', 'meta: tools/list', 'meta: forge_find', 'meta: total', 'direct: tools/list'], ctx.results.map((r) => [String(r.size), fig(r.meta && r.meta.tools_list), fig(r.meta && r.meta.find), fig(r.meta && r.meta.total), fig(r.direct && r.direct.tools_list)])));
    }
    return out;
  }
  function resultView(doc) {
    const raw = el('details', {}, el('summary', {}, 'raw result'), el('pre', {}, JSON.stringify(doc, null, 2)));
    if (doc && Array.isArray(doc.results) && doc.results.length && doc.results.every((r) => r && typeof r.verdict === 'string')) return [attackView(doc), raw];
    if (doc && doc.configs && typeof doc.configs === 'object' && 'attack_lab' in doc) return [benchView(doc), raw];
    return [raw];
  }
  async function viewResults(kind, title) {
    const d = await api('/' + kind);
    if (!d.available) { show(el('h2', {}, title), el('p', {}, notMeasured('no stored results'), ' ', d.message || 'no results yet'), el('p', { class: 'muted' }, 'Run it from the command line, then reload. The dashboard never starts a run.')); return; }
    show(el('h2', {}, title), el('p', { class: 'muted' }, 'file ' + d.latest.name + ' · ' + d.files.length + ' result file(s) found'), resultView(d.latest.document));
  }

  // The outcome of a run, in words, with the colour that goes with it.
  const OUTCOME_KIND = { 'in progress': 'running', 'waiting for approval': 'pending', verified: 'verified', verified_basic: 'verified_basic', approved: 'approved', rejected: 'rejected', aborted: 'warn' };

  // One run's card. `before` is its cells as last drawn: only the gates that differ from it play their animation.
  function runCard(run, names, before) {
    const cells = Viz.gateStates(run.events);
    const outcome = Viz.runOutcome(run.events);
    const shape = (c) => c.state + '|' + c.note;
    const fresh = before ? cells.filter((c, i) => shape(c) !== shape(before[i])).map((c) => c.gate) : [];
    const node = el('div', { class: 'card run' + (outcome === 'in progress' ? ' is-running' : '') },
      el('div', { class: 'run-head' }, el('strong', {}, run.label), el('span', { class: 'mono' }, 'run ' + run.run), badge(outcome, OUTCOME_KIND[outcome])),
      Viz.gateStrip(cells, names, 'Verification run of ' + run.label, { enter: !before, fresh }),
      outcome === 'in progress' ? null : Viz.timeBar(cells, names)); // a part-run has no slowest gate yet
    return { node, cells };
  }

  // On a narrow screen the line scrolls sideways: bring the gate that is working, or that failed, into view.
  function showGate(card) {
    const at = card.cells.findIndex((c) => c.state === 'running' || c.state === 'failed');
    const box = card.node.querySelector('.viz-wrap');
    if (at > 0 && box) box.scrollLeft = ((at + 0.5) / card.cells.length) * box.scrollWidth - box.clientWidth / 2;
  }

  async function viewLive() {
    const list = el('ul', { class: 'plain live' });
    const strips = el('div', {});
    show(el('h2', {}, 'Live'), sub('New ledger events and finished calls, as they happen.'),
      el('h3', {}, 'Verification runs'), strips, el('h3', {}, 'Events'), list);
    stream = new AbortController();
    const names = gateNames(await api('/meta', { signal: stream.signal }));
    const runs = []; // verification runs seen on the feed, newest first
    const drawn = new Map(); // run object -> { node, cells, seen: number of events drawn }
    const empty = el('p', { class: 'muted' }, 'No verification run has appeared on the feed.');
    // A card is rebuilt only when its run has new events, so the others keep still.
    const drawRuns = () => {
      if (!runs.length) { if (!empty.isConnected) strips.append(empty); return; }
      empty.remove();
      for (const [run, card] of drawn) if (!runs.includes(run)) { card.node.remove(); drawn.delete(run); }
      runs.forEach((run, i) => {
        const old = drawn.get(run);
        if (old && old.seen === run.events.length) return;
        const card = runCard(run, names, old && old.cells);
        card.seen = run.events.length;
        if (old) old.node.replaceWith(card.node);
        else {
          card.node.classList.add('arriving');
          strips.insertBefore(card.node, strips.children[i] || null);
        }
        showGate(card);
        drawn.set(run, card);
      });
    };
    drawRuns();
    // More than the list needs, so that a run which just finished still has its first gates when the page is opened.
    const res = await api('/events?replay=100', { stream: true, signal: stream.signal });
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut;
      let changed = false;
      while ((cut = buffer.indexOf('\n\n')) >= 0) {
        const frame = buffer.slice(0, cut); buffer = buffer.slice(cut + 2);
        const data = frame.split('\n').filter((l) => l.startsWith('data: ')).map((l) => l.slice(6)).join('');
        if (!data || frame.startsWith('event: ready')) continue;
        let ev; try { ev = JSON.parse(data); } catch (e) { continue; }
        changed = Viz.addEvent(runs, ev) || changed;
        const fields = Object.entries(ev.fields || {}).map(([k, v]) => k + '=' + v).join(' ');
        list.prepend(el('li', { class: 'arriving' }, badge(ev.kind, ev.kind === 'call' ? 'info' : 'verified'), el('span', { class: 'what' }, ev.type), el('strong', {}, ev.label), el('span', { class: 'muted' }, (ev.actor ? ev.actor + ' · ' : '') + fields)));
        while (list.children.length > 200) list.removeChild(list.lastChild);
      }
      if (changed) drawRuns();
    }
  }

  // ---- router --------------------------------------------------------------------------------------------------------------
  async function route() {
    if (stream) { stream.abort(); stream = null; }
    const parts = (location.hash || '#/tools').replace(/^#\/?/, '').split('/').map((p) => { try { return decodeURIComponent(p); } catch (e) { return p; } });
    const [section, a, b] = parts;
    for (const link_ of document.querySelectorAll('nav a')) {
      const on = link_.dataset.route === section || ((section === 'versions' || section === 'calls') && link_.dataset.route === 'tools');
      link_.classList.toggle('on', on);
      if (on) link_.parentNode.scrollLeft = link_.offsetLeft - link_.parentNode.clientWidth / 2;
    }
    try {
      if (!role) await whoami(); // the views need to know whether to offer actions
      if (section === 'tools' && a) await viewTool(a);
      else if (section === 'versions' && a && b) await viewVersion(a, b);
      else if (section === 'calls' && a && b && parts[3]) await viewCall(a, b, parts[3]);
      else if (section === 'approvals' && a) await viewApproval(a);
      else if (section === 'approvals') await viewApprovals();
      else if (section === 'partners') await viewPartners();
      else if (section === 'sessions') await viewSessions();
      else if (section === 'wanted') await viewWanted();
      else if (section === 'attacks') await viewResults('attacks', 'Attack lab');
      else if (section === 'bench') await viewResults('bench', 'Benchmark');
      else if (section === 'live') await viewLive();
      else await viewTools();
    } catch (err) {
      if (err.name === 'AbortError' || err.status === 401) return;
      show(el('h2', {}, 'Something went wrong'), problem(err));
    }
  }
  window.addEventListener('hashchange', route);
  function initTheme() {
    const toggle = document.getElementById('theme-toggle');
    const root = document.documentElement;
    const key = 'toolforge.dashboard.theme';
    let saved = null;
    try { saved = window.sessionStorage.getItem(key); } catch (e) { saved = null; }
    const theme = saved === 'midnight' || saved === 'paper' ? saved : (root.dataset.theme || 'paper');
    root.dataset.theme = theme;
    const sync = () => {
      if (!toggle) return;
      const dark = root.dataset.theme === 'midnight';
      toggle.setAttribute('aria-label', dark ? 'Switch to light theme' : 'Switch to dark theme');
      toggle.setAttribute('aria-pressed', dark ? 'true' : 'false');
      const meta = document.querySelector('meta[name="theme-color"]');
      if (meta) meta.setAttribute('content', dark ? '#0f0d0c' : '#ece5d6');
    };
    sync();
    if (toggle) toggle.addEventListener('click', () => {
      root.dataset.theme = root.dataset.theme === 'midnight' ? 'paper' : 'midnight';
      try { window.sessionStorage.setItem(key, root.dataset.theme); } catch (e) { /* ignore */ }
      sync();
    });
  }
  // "Show me around" (static/tour.js). It reads through api(), so it uses the token in use and can change nothing.
  function initTour() {
    const button = document.getElementById('tour-button');
    button.addEventListener('click', async () => {
      try {
        await window.Tour.start({ get: (path) => api(path), isDemo: () => demo, opener: button });
      } catch (err) { if (err.status !== 401) main.prepend(problem(err)); }
    });
  }
  async function start() {
    if (!token) {
      const offered = await demoToken();
      if (offered) {
        token = offered;
        demo = true;
        for (const id of ['demo-banner', 'home-link', 'tour-link']) document.getElementById(id).hidden = false;
      }
    }
    await route();
  }
  initTheme();
  initTour();
  start();
})();
