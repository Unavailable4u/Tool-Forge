// The guided tour of the dashboard (the "Show me around" button). It walks the real pages: each step sets the address, waits for the part
// it is about to appear, outlines it and says what it is. Nothing is blocked, so a visitor can use the page while the panel is open, and
// Skip or Escape ends it at any time. The examples are chosen from the data this dashboard holds. When there is no approval request, the
// tour adds a made-up brief to the Approvals page, labelled as an example, and takes it away again when the step is left. It asks the
// server only through the reader app.js hands it (GET requests), and writes text with textContent only.
(() => {
  'use strict';
  const enc = encodeURIComponent;
  const WAIT_MS = 5000; // Next is held this long at most while a page loads
  const PROVIDERS = { sandcovery: 'Sandcovery', boxlite: 'BoxLite' };

  // ---- what to show ------------------------------------------------------------------------------------------------------
  // A version with a recorded second opinion is the best example (one that did check, before one that was skipped); else any tool's
  // active version, else its newest.
  async function pickVersion(get) {
    const opinions = (await get('/second-opinions')).second_opinions.filter((o) => o.in_registry);
    const checked = opinions.find((o) => o.status !== 'skipped') || opinions[0];
    if (checked) return { name: checked.name, version: checked.version, opinion: checked };
    const tools = (await get('/tools?q=&status=')).tools;
    if (!tools.length) return null;
    const tool = tools.find((t) => t.active_version) || tools[0];
    if (tool.active_version) return { name: tool.name, version: tool.active_version, opinion: null };
    const versions = (await get('/tools/' + enc(tool.name))).versions;
    return versions.length ? { name: tool.name, version: versions[0].version, opinion: null } : null;
  }
  async function pickApproval(get) {
    const all = (await get('/approvals?status=all')).approvals;
    return all.find((a) => a.status === 'pending') || all[0] || null;
  }

  function opinionText(opinion) {
    if (!opinion) return 'No second opinion is recorded for this version, and the page says so rather than showing a pass. toolforge corroborate makes one.';
    const who = PROVIDERS[opinion.provider] || opinion.provider;
    const what = opinion.status === 'skipped'
      ? who + ' was asked and could not check, so the result says “skipped”: nothing was verified there.'
      : who + ' ran the tool’s own tests again in its own sandbox and answered “' + opinion.status + '”.';
    return what + ' This result is recorded. It is evidence only and never changes the tool’s status.';
  }

  function buildSteps(version, approval, demo) {
    const label = version ? version.name + '@' + version.version : '';
    const page = version ? '#/versions/' + enc(version.name) + '/' + enc(version.version) : '';
    const steps = [{
      hash: '#/tools', target: 'flow', title: 'The registry',
      text: 'Every tool an agent has forged is listed here, with how far each version got. Choosing a stage filters the list.',
    }];
    if (version) {
      steps.push({
        hash: page, target: 'gates', title: 'The gates',
        text: 'This is ' + label + ', checked gate by gate. A gate that could not run says skipped, never passed, and the table says what each one found.',
      }, {
        hash: page, target: 'second-opinion', title: 'A second opinion', text: opinionText(version.opinion),
      });
    }
    steps.push({
      hash: '#/partners', target: 'opinions', title: 'The partners',
      text: 'Sandcovery re-checks a tool, BoxLite takes over when Sandcovery cannot, and Wellknown is asked before a tool is built. Saved second opinions are labelled recorded.',
    });
    if (demo) {
      steps.push({
        hash: '#/partners', target: 'live-run', title: 'Try it live',
        text: 'Where this server holds a partner key, this card runs the check now, with or without a simulated Sandcovery outage; otherwise it says why it cannot. You choose nothing about the tool or its code.',
      });
    }
    steps.push(approval
      ? {
        hash: '#/approvals/' + enc(approval.id), target: 'approval', title: 'The approval brief',
        text: 'A tool that asks for the network, a secret or a program waits for a person. This page says what it can do, what was checked and what is new in its permissions. The agent cannot decide.',
      }
      : {
        hash: '#/approvals', target: 'approval-example', anchor: 'approvals', build: exampleBrief, title: 'A person decides (example)',
        text: 'A tool that asks for the network, a secret or a program waits here for a person, and the agent cannot decide. No request is waiting in this data, so the outlined brief is a made-up example of what that person reads.',
      });
    if (version) {
      steps.push({
        hash: page, target: 'ledger', title: 'Check the record',
        text: 'Every step is written to a hash-chained ledger. Press “Verify the hash chain” to have it checked now: an edited line shows as broken.',
      });
    }
    return steps;
  }

  // ---- the panel ---------------------------------------------------------------------------------------------------------
  function make(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }
  const group = (tag, cls, ...kids) => { const node = make(tag, cls); node.append(...kids); return node; };
  const bullets = (lines) => group('ul', '', ...lines.map((line) => make('li', '', line)));

  // The shape of a real request's page (app.js viewApproval, views.approval_brief), with invented names on a reserved example host.
  // It has no buttons: there is nothing to decide, and nothing is sent or stored.
  function exampleBrief() {
    const box = group('div', 'card tour-example',
      group('p', 'tour-example-flag', make('strong', '', 'Example, not a real request.'), ' No tool asked for this, nothing here was run and there is nothing to approve.'),
      make('h3', '', 'Approval request (example) · example_weather@1.1.0'),
      group('p', '', make('span', 'badge s-pending', 'pending'), ' version is ', make('span', 'badge s-pending_approval', 'pending_approval')),
      make('h4', '', 'Approval brief'),
      make('p', 'tour-label', 'What this tool can do'),
      bullets(['Connect to: api.example.org', 'Use these secrets: WEATHER_TOKEN']),
      make('p', 'tour-label', 'What was checked'),
      bullets(['Passed: G1, G2, G3, G4, G6', 'G5 Challenger: skipped', 'Second sandbox: not checked']),
      make('p', '', 'Made by agent, based on version 1.0.0'),
      group('p', '', make('strong', '', 'If you approve: '), 'example_weather@1.1.0 becomes the active version, replacing example_weather@1.0.0, with the access listed here.'),
      make('h4', '', 'What it asks for (compared with 1.0.0)'),
      group('div', 'diff', make('strong', '', 'network: '), make('span', 'keep', '= api.example.org')),
      group('div', 'diff', make('strong', '', 'secrets: '), make('span', 'add', '+ WEATHER_TOKEN (new)')));
    box.dataset.tour = 'approval-example';
    return box;
  }

  let running = null; // { close } while a tour is open

  function open(steps, opener) {
    const main = document.getElementById('main');
    const panel = make('aside', 'tour');
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-labelledby', 'tour-title');
    const count = make('p', 'tour-count');
    const title = make('h2', 'tour-title');
    title.id = 'tour-title';
    title.tabIndex = -1;
    const text = make('p', 'tour-text');
    const said = make('div');
    said.setAttribute('aria-live', 'polite');
    said.append(count, title, text);
    const skip = make('button', 'tour-skip', 'Skip the tour');
    const back = make('button', '', 'Back');
    const next = make('button', 'primary', 'Next');
    for (const button of [skip, back, next]) button.type = 'button';
    const buttons = make('div', 'tour-buttons');
    buttons.append(skip, back, next);
    panel.append(said, buttons);
    document.body.append(panel);
    document.body.classList.add('touring');

    let at = 0;
    let target = null;
    let added = null; // a node the tour itself put on the page (the example brief)
    let timer = 0;

    const unmark = () => {
      if (target) target.classList.remove('tour-target');
      if (added) added.remove();
      target = null;
      added = null;
    };
    const ready = () => { clearTimeout(timer); next.disabled = false; };
    // The views draw themselves in their own time, and may draw twice: mark the part whenever it is (again) on the page.
    function mark() {
      const step = steps[at];
      if (target && target.isConnected && target.dataset.tour === step.target) return;
      unmark();
      if (step.build) {
        const anchor = main.querySelector('[data-tour="' + step.anchor + '"]');
        if (!anchor) return;
        added = step.build();
        anchor.append(added);
        target = added;
      } else {
        target = main.querySelector('[data-tour="' + step.target + '"]');
      }
      if (!target) return;
      target.classList.add('tour-target');
      const header = document.querySelector('.header');
      target.style.scrollMarginTop = ((header ? header.offsetHeight : 0) + 12) + 'px';
      target.scrollIntoView({ block: 'start' });
      ready();
    }
    function go(index) {
      at = index;
      const step = steps[at];
      unmark();
      count.textContent = 'Step ' + (at + 1) + ' of ' + steps.length;
      title.textContent = step.title;
      text.textContent = step.text;
      back.disabled = at === 0;
      next.textContent = at === steps.length - 1 ? 'Finish' : 'Next';
      // Held until the part appears, so that quick clicks do not leave an older page drawn over a newer one.
      clearTimeout(timer);
      next.disabled = true;
      timer = setTimeout(ready, WAIT_MS);
      document.body.style.paddingBottom = panel.offsetHeight + 'px'; // the last part of a page can scroll clear of the panel
      if (location.hash !== step.hash) location.hash = step.hash;
      mark();
      title.focus({ preventScroll: true });
    }

    const watcher = new MutationObserver(mark);
    watcher.observe(main, { childList: true, subtree: true });
    const onKey = (event) => { if (event.key === 'Escape') close(); };
    function close() {
      watcher.disconnect();
      clearTimeout(timer);
      unmark();
      panel.remove();
      document.body.classList.remove('touring'); // before the focus below: a hidden button cannot take it
      document.body.style.paddingBottom = '';
      document.removeEventListener('keydown', onKey);
      running = null;
      if (opener) opener.focus({ preventScroll: true });
    }
    document.addEventListener('keydown', onKey);
    skip.addEventListener('click', close);
    back.addEventListener('click', () => go(at - 1));
    next.addEventListener('click', () => { if (at === steps.length - 1) close(); else go(at + 1); });
    running = { close };
    go(0);
  }

  // On the showcase `get` keeps what it has read (app.js), so asking now for what the later steps show means Next does not wait.
  // A normal dashboard keeps nothing, and is not asked twice.
  function readAhead(get, version, approval) {
    const paths = ['/meta', '/second-opinions'];
    if (version) {
      const base = '/versions/' + enc(version.name) + '/' + enc(version.version);
      paths.push(base, base + '/report');
    }
    if (approval) paths.push('/approvals/' + enc(approval.id));
    for (const path of paths) get(path).catch(() => {}); // a step that fails says so when it is shown
  }

  // `get` reads one /api path and returns its JSON; `isDemo` says whether this is the public showcase.
  async function start({ get, isDemo, opener }) {
    if (running) running.close();
    if (opener) opener.disabled = true;
    try {
      const [version, approval] = await Promise.all([pickVersion(get), pickApproval(get)]);
      if (isDemo()) readAhead(get, version, approval);
      open(buildSteps(version, approval, isDemo()), opener);
    } finally {
      if (opener) opener.disabled = false;
    }
  }

  window.Tour = { start };
})();
