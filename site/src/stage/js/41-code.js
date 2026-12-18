// The Stage's code pane (S40b): the source of each tool the agent submitted, as plain text with line numbers, a small manifest table,
// a notice instead of the text when a file is withheld, and a Copy button. It also offers `resultCard(ctx, beat)` for a tool's result.
// The code is untrusted text: it goes in with `textContent` only, one span per line, with no highlighting (R1), and is never run (R2).
// Line numbers come from a CSS counter, so they are not part of the text. Proven by tests/test_stage_code.py.
(function () {
  "use strict";

  var COLLAPSED_LINES = 120;

  // Words the script's `ui` block does not carry yet. A key in `ctx.script.ui` with the same name wins over these.
  var FALLBACK = {
    code_hint: "Submit a tool to see its code",
    withheld: "Code not shown: {reason}.",
    copy: "Copy",
    copied: "Copied",
    copy_manual: "Press Ctrl+C",
    show_all: "Show all {n} lines",
    show_less: "Show fewer lines",
    truncated_note: "The recording keeps only the first part of this file.",
    kind: "Kind",
    entrypoint: "Entry point",
    network: "Network",
    secrets: "Secrets",
    inputs: "Inputs",
    browser: "Browser",
    none: "none",
    yes: "yes",
    no: "no",
    ok: "ok",
    failed: "failed",
    result_title: "result",
    result_size: "{n} bytes",
    result_chars: "{n} characters",
    result_size_unknown: "size not measured",
    result_not_stored: "The recording keeps only the size of a result, not the result itself."
  };

  function own(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function word(ctx, key) {
    var found = ui(ctx)[key];
    return typeof found === "string" && found !== "" ? found : FALLBACK[key];
  }

  function fill(template, values) {
    return template.replace(/\{(\w+)\}/g, function (match, name) {
      return own(values, name) ? String(values[name]) : match;
    });
  }

  function isNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function el(doc, tag, className, text) {
    var node = doc.createElement(tag);
    if (className) { node.className = className; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }

  function listWord(ctx, value) {
    return Array.isArray(value) && value.length ? value.join(", ") : word(ctx, "none");
  }

  function boolWord(ctx, value) {
    return word(ctx, value ? "yes" : "no");
  }

  // The lines of a text: a final line break does not make an empty last line.
  function linesOf(text) {
    var lines = text.split("\n");
    if (lines.length > 1 && lines[lines.length - 1] === "") { lines.pop(); }
    return lines;
  }

  function mount(container, ctx) {
    if (!container || !ctx) { return null; }
    var doc = container.ownerDocument || document;

    var root = el(doc, "div", "stg-code");
    var hint = el(doc, "p", "stg-code-hint", word(ctx, "code_hint"));
    var view = el(doc, "div", "stg-code-view");
    view.hidden = true;
    var head = el(doc, "div", "stg-code-head");
    var title = el(doc, "p", "stg-code-title");
    var table = el(doc, "table", "stg-code-manifest");
    var note = el(doc, "p", "stg-code-notice");
    var bar = el(doc, "div", "stg-code-bar");
    var copy = el(doc, "button", "stg-code-copy", word(ctx, "copy"));
    copy.setAttribute("type", "button");
    var more = el(doc, "button", "stg-code-more");
    more.setAttribute("type", "button");
    var copyNote = el(doc, "span", "stg-code-copy-note");
    var body = el(doc, "div", "stg-code-body");
    var pre = el(doc, "pre", "stg-code-pre");
    body.appendChild(pre);
    bar.appendChild(copy);
    bar.appendChild(more);
    bar.appendChild(copyNote);
    head.appendChild(title);
    head.appendChild(table);
    head.appendChild(note);
    head.appendChild(bar);
    view.appendChild(head);
    view.appendChild(body);
    root.appendChild(hint);
    root.appendChild(view);
    container.appendChild(root);

    var shownKey = null;
    var current = null; // { text, lines } of the file on screen, or null when it is withheld
    var expanded = {}; // tool key -> true once "Show all" was pressed

    function codes() {
      return ctx.stage && ctx.stage.code && typeof ctx.stage.code === "object" ? ctx.stage.code : {};
    }

    function wantedKey(state) {
      var codeTool = typeof ctx.codeTool === "string" && ctx.codeTool !== "" ? ctx.codeTool : null;
      if (codeTool !== null && own(codes(), codeTool)) { return codeTool; }
      var latest = state && state.code && typeof state.code.tool === "string" ? state.code.tool : null;
      return latest !== null && own(codes(), latest) ? latest : null;
    }

    function manifestRows(entry) {
      var m = entry.manifest && typeof entry.manifest === "object" ? entry.manifest : {};
      var p = m.permissions && typeof m.permissions === "object" ? m.permissions : {};
      var rows = [];
      if (typeof m.kind === "string") { rows.push([word(ctx, "kind"), m.kind]); }
      if (typeof m.entrypoint === "string") { rows.push([word(ctx, "entrypoint"), m.entrypoint]); }
      rows.push([word(ctx, "network"), listWord(ctx, p.network)]);
      rows.push([word(ctx, "secrets"), listWord(ctx, p.secrets)]);
      rows.push([word(ctx, "inputs"), boolWord(ctx, p.inputs === true)]);
      rows.push([word(ctx, "browser"), boolWord(ctx, p.browser === true)]);
      return rows;
    }

    function drawLines(key, lines) {
      var open = expanded[key] === true;
      var count = open ? lines.length : Math.min(lines.length, COLLAPSED_LINES);
      pre.textContent = "";
      for (var i = 0; i < count; i++) {
        pre.appendChild(el(doc, "span", "line", lines[i]));
      }
      if (lines.length > COLLAPSED_LINES) {
        more.hidden = false;
        more.textContent = open ? word(ctx, "show_less") : fill(word(ctx, "show_all"), { n: lines.length });
      } else {
        more.hidden = true;
      }
    }

    function show(key) {
      var entry = codes()[key];
      var manifest = entry.manifest && typeof entry.manifest === "object" ? entry.manifest : {};
      var file = Array.isArray(entry.files) && entry.files.length ? entry.files[0] : null;
      var name = typeof manifest.name === "string" ? manifest.name : key;
      var version = typeof manifest.version === "string" ? manifest.version : "";
      title.textContent = name + (version ? " " + version : "") + (file && typeof file.file === "string" ? " · " + file.file : "");
      table.textContent = "";
      manifestRows(entry).forEach(function (row) {
        var tr = el(doc, "tr", "");
        tr.appendChild(el(doc, "th", "", row[0]));
        tr.appendChild(el(doc, "td", "", row[1]));
        table.appendChild(tr);
      });
      copyNote.textContent = "";
      var text = file && typeof file.text === "string" ? file.text : null;
      if (text === null) {
        current = null;
        var reason = file && typeof file.withheld === "string" ? file.withheld : "";
        note.textContent = fill(word(ctx, "withheld"), { reason: reason });
        note.hidden = false;
        copy.hidden = true;
        more.hidden = true;
        pre.textContent = "";
        return;
      }
      var lines = linesOf(text);
      current = { text: text, lines: lines, key: key };
      note.textContent = file.truncated === true ? word(ctx, "truncated_note") : "";
      note.hidden = file.truncated !== true;
      copy.hidden = false;
      drawLines(key, lines);
    }

    function render(state) {
      if (!root.parentNode) { return; }
      var key = wantedKey(state);
      if (key === null) {
        hint.hidden = false;
        view.hidden = true;
        shownKey = null;
        current = null;
        return;
      }
      hint.hidden = true;
      view.hidden = false;
      if (key !== shownKey) {
        shownKey = key;
        show(key);
      }
    }

    // Copy the text: the clipboard when there is one, otherwise select the code and ask for Ctrl+C. Never throws.
    function manualCopy() {
      try {
        var selection = typeof window !== "undefined" && typeof window.getSelection === "function" ? window.getSelection() : null;
        if (selection && typeof doc.createRange === "function") {
          var range = doc.createRange();
          range.selectNodeContents(pre);
          selection.removeAllRanges();
          selection.addRange(range);
        }
      } catch (ignore) { /* the message below still tells the visitor what to do */ }
      copyNote.textContent = word(ctx, "copy_manual");
    }

    copy.addEventListener("click", function () {
      if (!current) { return; }
      var clip = typeof navigator !== "undefined" && navigator && navigator.clipboard;
      if (!clip || typeof clip.writeText !== "function") {
        manualCopy();
        return;
      }
      try {
        var done = clip.writeText(current.text);
        if (done && typeof done.then === "function") {
          done.then(function () { copyNote.textContent = word(ctx, "copied"); }, manualCopy);
        } else {
          copyNote.textContent = word(ctx, "copied");
        }
      } catch (ignore) {
        manualCopy();
      }
    });

    more.addEventListener("click", function () {
      if (!current) { return; }
      expanded[current.key] = expanded[current.key] !== true;
      drawLines(current.key, current.lines);
    });

    function destroy() {
      root.remove();
      current = null;
      shownKey = null;
    }

    return { render: render, destroy: destroy };
  }

  // A tool's result as a small card: the tool, ok or failed (word and mark), the size, and the note that no result is stored.
  function resultCard(ctx, beat) {
    var doc = (ctx && ctx.document) || document;
    var card = el(doc, "div", "stg-result-card");
    var failed = !!beat && beat.ok === false;
    var head = el(doc, "p", "stg-result-head");
    var mark = el(doc, "span", "stg-result-mark " + (failed ? "stg-result-failed" : "stg-result-ok"), failed ? "✗" : "✓");
    mark.setAttribute("aria-hidden", "true");
    head.appendChild(mark);
    var tool = beat && typeof beat.tool === "string" ? beat.tool : "";
    head.appendChild(el(doc, "span", "stg-result-title", (tool ? tool + " " : "") + word(ctx, "result_title")));
    head.appendChild(el(doc, "span", "stg-result-word", word(ctx, failed ? "failed" : "ok")));
    card.appendChild(head);
    var size;
    if (beat && isNumber(beat.result_bytes)) { size = fill(word(ctx, "result_size"), { n: beat.result_bytes }); }
    else if (beat && isNumber(beat.result_chars)) { size = fill(word(ctx, "result_chars"), { n: beat.result_chars }); }
    else { size = word(ctx, "result_size_unknown"); }
    card.appendChild(el(doc, "p", "stg-result-size", size));
    card.appendChild(el(doc, "p", "stg-result-note", word(ctx, "result_not_stored")));
    if (failed) { card.classList.add("is-failed"); }
    return card;
  }

  var api = { mount: mount, resultCard: resultCard };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.code = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
