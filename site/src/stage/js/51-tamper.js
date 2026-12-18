// The Stage's tamper lab (S50b): a small hash chain is built here, in the visitor's browser, from the last events the stage has shown,
// with a pure-JavaScript SHA-256 (synchronous, written out by hand). Editing a block makes that block and every block after it show as
// broken, each with a cross and the word, so nothing depends on colour (R7). It is a demonstration, not the recorded chain, and the
// page says so every time it is shown (H7). Text from the data and from the visitor goes in with `textContent` and into the hash
// function only (R1). Proven by tests/test_stage_tamper.py.
(function () {
  "use strict";

  var VISIBLE = 8; // the last events of the ledger that become blocks
  var LIMIT = 60; // characters in a block's text, and in its edit field
  var ZEROS = new Array(65).join("0"); // the 64 zeros that the first block links to

  var NOTE_MORE = "A ledger that is changed is detected by a check of the chain; it is not prevented.";
  var NOTE_FALLBACK = "A demonstration in your browser: this chain is built here from the visible events. It is not the recorded ledger.";
  var OK_FALLBACK = "Chain intact: every block matches the one after it.";
  var BROKEN_FALLBACK = "Chain broken: from the edited block on, the stored hashes no longer match.";
  var WORDS = {
    empty: "No events to chain yet.",
    block: "Block",
    hash: "hash",
    edit: "Edit this block",
    reset: "Reset",
    field: "Edited text of block",
    ok: { glyph: "✓", word: "intact" },
    bad: { glyph: "✗", word: "broken" }
  };

  // ---- SHA-256, written out (FIPS 180-4) -------------------------------------------------------------------

  var K = new Uint32Array([
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
  ]);

  var START = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];

  // The text as UTF-8 bytes. A lone surrogate becomes U+FFFD, as the platform encoders do.
  function utf8(text) {
    var out = [];
    for (var i = 0; i < text.length; i += 1) {
      var c = text.charCodeAt(i);
      if (c >= 0xd800 && c <= 0xdbff && i + 1 < text.length) {
        var d = text.charCodeAt(i + 1);
        if (d >= 0xdc00 && d <= 0xdfff) {
          c = 0x10000 + ((c - 0xd800) << 10) + (d - 0xdc00);
          i += 1;
        } else {
          c = 0xfffd;
        }
      } else if (c >= 0xd800 && c <= 0xdfff) {
        c = 0xfffd;
      }
      if (c < 0x80) {
        out.push(c);
      } else if (c < 0x800) {
        out.push(0xc0 | (c >> 6), 0x80 | (c & 63));
      } else if (c < 0x10000) {
        out.push(0xe0 | (c >> 12), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
      } else {
        out.push(0xf0 | (c >> 18), 0x80 | ((c >> 12) & 63), 0x80 | ((c >> 6) & 63), 0x80 | (c & 63));
      }
    }
    return out;
  }

  function rotr(x, n) {
    return (x >>> n) | (x << (32 - n));
  }

  function sha256(text) {
    var bytes = utf8(String(text));
    var length = bytes.length;
    var size = ((length + 9 + 63) >> 6) << 6;
    var padded = new Uint8Array(size);
    padded.set(bytes);
    padded[length] = 0x80;
    var bits = length * 8;
    var high = Math.floor(bits / 4294967296);
    var low = bits >>> 0;
    padded[size - 8] = (high >>> 24) & 255;
    padded[size - 7] = (high >>> 16) & 255;
    padded[size - 6] = (high >>> 8) & 255;
    padded[size - 5] = high & 255;
    padded[size - 4] = (low >>> 24) & 255;
    padded[size - 3] = (low >>> 16) & 255;
    padded[size - 2] = (low >>> 8) & 255;
    padded[size - 1] = low & 255;

    var h = new Uint32Array(START);
    var w = new Uint32Array(64);
    for (var offset = 0; offset < size; offset += 64) {
      var t;
      for (t = 0; t < 16; t += 1) {
        var at = offset + t * 4;
        w[t] = (padded[at] << 24) | (padded[at + 1] << 16) | (padded[at + 2] << 8) | padded[at + 3];
      }
      for (t = 16; t < 64; t += 1) {
        var a15 = w[t - 15];
        var a2 = w[t - 2];
        var s0 = rotr(a15, 7) ^ rotr(a15, 18) ^ (a15 >>> 3);
        var s1 = rotr(a2, 17) ^ rotr(a2, 19) ^ (a2 >>> 10);
        w[t] = (w[t - 16] + s0 + w[t - 7] + s1) | 0;
      }
      var a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
      for (t = 0; t < 64; t += 1) {
        var big1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
        var choose = (e & f) ^ (~e & g);
        var one = (hh + big1 + choose + K[t] + w[t]) | 0;
        var big0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
        var majority = (a & b) ^ (a & c) ^ (b & c);
        var two = (big0 + majority) | 0;
        hh = g;
        g = f;
        f = e;
        e = (d + one) | 0;
        d = c;
        c = b;
        b = a;
        a = (one + two) | 0;
      }
      h[0] = (h[0] + a) | 0;
      h[1] = (h[1] + b) | 0;
      h[2] = (h[2] + c) | 0;
      h[3] = (h[3] + d) | 0;
      h[4] = (h[4] + e) | 0;
      h[5] = (h[5] + f) | 0;
      h[6] = (h[6] + g) | 0;
      h[7] = (h[7] + hh) | 0;
    }
    var hex = "";
    for (var i = 0; i < 8; i += 1) {
      hex += ("00000000" + h[i].toString(16)).slice(-8);
    }
    return hex;
  }

  // Each block's hash covers the hash before it and its own text, so a change anywhere shows in that block and in every block after it.
  function chain(blocks) {
    var out = [];
    var prev = ZEROS;
    for (var i = 0; i < blocks.length; i += 1) {
      var text = String(blocks[i]);
      var hash = sha256(prev + "\n" + text);
      out.push({ text: text, prev: prev, hash: hash });
      prev = hash;
    }
    return out;
  }

  // ---- the part --------------------------------------------------------------------------------------------

  function own(object, key) {
    return Object.prototype.hasOwnProperty.call(object, key);
  }

  function ui(ctx) {
    return ctx && ctx.script && ctx.script.ui && typeof ctx.script.ui === "object" ? ctx.script.ui : {};
  }

  function said(value, fallback) {
    return typeof value === "string" && value !== "" ? value : fallback;
  }

  // Fixed fields only, cut to the length of the edit field, so the field always holds exactly the block's text.
  function blockText(event) {
    var parts = [String(event.i), String(event.type == null ? "" : event.type)];
    if (event.tool) {
      parts.push(String(event.tool));
    }
    parts.push(String(event.label == null ? "" : event.label));
    return Array.from(parts.join(" ")).slice(0, LIMIT).join("");
  }

  function limited(text) {
    return Array.from(String(text)).slice(0, LIMIT).join("");
  }

  function make(doc, tag, className, text) {
    var el = doc.createElement(tag);
    el.className = className;
    if (typeof text === "string") {
      el.textContent = text;
    }
    return el;
  }

  function mount(container, ctx) {
    if (!container || !ctx || !ctx.stage || !Array.isArray(ctx.stage.events)) {
      return null;
    }
    var doc = container.ownerDocument || document;
    var strings = ui(ctx);
    var byIndex = {};
    ctx.stage.events.forEach(function (event) {
      byIndex[event.i] = event;
    });

    var root = make(doc, "div", "stg-tamper");
    var title = make(doc, "p", "stg-tamper-title", (strings.panes && strings.panes.tamper) || "Tamper lab");
    var note = make(doc, "div", "stg-tamper-note");
    note.appendChild(make(doc, "p", "stg-tamper-note-main", said(strings.tamper_note, NOTE_FALLBACK)));
    note.appendChild(make(doc, "p", "stg-tamper-note-more", NOTE_MORE));
    var status = make(doc, "p", "stg-tamper-status");
    status.setAttribute("role", "status");
    status.hidden = true;
    var empty = make(doc, "p", "stg-tamper-empty", WORDS.empty);
    var list = make(doc, "ol", "stg-tamper-list");
    var tools = make(doc, "div", "stg-tamper-tools");
    var reset = make(doc, "button", "stg-tamper-reset", WORDS.reset);
    reset.setAttribute("type", "button");
    tools.appendChild(reset);
    tools.hidden = true;
    root.appendChild(title);
    root.appendChild(note);
    root.appendChild(status);
    root.appendChild(empty);
    root.appendChild(list);
    root.appendChild(tools);
    container.appendChild(root);

    var key = null; // the visible events the chain was built from
    var original = []; // the chain as built
    var texts = []; // the texts now, with the visitor's edits
    var blocks = []; // one record of elements per block
    var shownStatus = null;

    function setStatus(text) {
      if (text !== shownStatus) {
        shownStatus = text;
        status.textContent = text;
      }
    }

    // Draw the chain of the texts as they are now against the chain as built.
    function update() {
      var now = chain(texts);
      var broken = 0;
      now.forEach(function (link, at) {
        var block = blocks[at];
        var bad = link.hash !== original[at].hash;
        var mark = bad ? WORDS.bad : WORDS.ok;
        broken += bad ? 1 : 0;
        block.text.textContent = link.text;
        block.hash.textContent = link.hash.slice(0, 8);
        block.glyph.textContent = mark.glyph;
        block.word.textContent = mark.word;
        block.li.classList.toggle("is-failed", bad);
        block.li.classList.toggle("is-passed", !bad);
        if (!bad) {
          block.flash = false;
        } else if (!block.wasBroken) {
          block.flash = !ctx.reducedMotion; // it flashes once, when it turns broken
        }
        block.li.classList.toggle("stg-flash", block.flash);
        block.wasBroken = bad;
      });
      tools.hidden = blocks.length === 0;
      status.hidden = blocks.length === 0;
      if (blocks.length > 0) {
        setStatus(broken > 0 ? said(strings.chain_broken, BROKEN_FALLBACK) : said(strings.chain_ok, OK_FALLBACK));
      }
    }

    function change(at, value) {
      var cut = limited(value);
      var field = blocks[at].input;
      if (field.value !== cut) {
        field.value = cut;
      }
      texts[at] = cut;
      update();
    }

    function makeBlock(at) {
      var li = make(doc, "li", "stg-tamper-block");
      li.setAttribute("data-block", String(at));
      var head = make(doc, "div", "stg-tamper-head");
      head.appendChild(make(doc, "span", "stg-tamper-n", WORDS.block + " " + (at + 1)));
      var glyph = make(doc, "span", "stg-tamper-glyph");
      glyph.setAttribute("aria-hidden", "true");
      var word = make(doc, "span", "stg-tamper-word");
      head.appendChild(glyph);
      head.appendChild(word);
      var text = make(doc, "p", "stg-tamper-text");
      var hashLine = make(doc, "p", "stg-tamper-hashline");
      hashLine.appendChild(make(doc, "span", "stg-tamper-hashlabel", WORDS.hash + " "));
      var hash = make(doc, "span", "stg-tamper-hash");
      hashLine.appendChild(hash);
      var open = make(doc, "button", "stg-tamper-editbtn", WORDS.edit);
      open.setAttribute("type", "button");
      open.setAttribute("aria-expanded", "false");
      var wrap = make(doc, "div", "stg-tamper-edit");
      wrap.hidden = true;
      var input = make(doc, "input", "stg-tamper-input");
      input.setAttribute("type", "text");
      input.setAttribute("maxlength", String(LIMIT));
      input.setAttribute("autocomplete", "off");
      input.setAttribute("spellcheck", "false");
      input.setAttribute("aria-label", WORDS.field + " " + (at + 1));
      input.value = texts[at];
      wrap.appendChild(input);
      var onEdit = function () {
        change(at, input.value);
      };
      input.addEventListener("input", onEdit);
      input.addEventListener("change", onEdit);
      open.addEventListener("click", function () {
        var show = wrap.hidden;
        wrap.hidden = !show;
        open.setAttribute("aria-expanded", show ? "true" : "false");
        if (show) {
          input.focus();
        }
      });
      li.appendChild(head);
      li.appendChild(text);
      li.appendChild(hashLine);
      li.appendChild(open);
      li.appendChild(wrap);
      return { li: li, text: text, hash: hash, glyph: glyph, word: word, open: open, wrap: wrap, input: input, wasBroken: false, flash: false };
    }

    function rebuild(indexes) {
      while (list.firstChild) {
        list.removeChild(list.firstChild);
      }
      texts = indexes.map(function (i) {
        return blockText(byIndex[i]);
      });
      original = chain(texts);
      blocks = texts.map(function (_, at) {
        var block = makeBlock(at);
        block.li.setAttribute("data-i", String(indexes[at]));
        list.appendChild(block.li);
        return block;
      });
      empty.hidden = blocks.length > 0;
      shownStatus = null;
      update();
    }

    function restore() {
      texts = original.map(function (link) {
        return link.text;
      });
      blocks.forEach(function (block, at) {
        block.input.value = texts[at];
        block.wrap.hidden = true;
        block.open.setAttribute("aria-expanded", "false");
      });
      update();
    }

    reset.addEventListener("click", restore);

    function render(state) {
      if (!root.parentNode || !state || !state.ledger) {
        return;
      }
      var all = Array.isArray(state.ledger.events) ? state.ledger.events : [];
      var shown = all
        .filter(function (i) {
          return own(byIndex, i);
        })
        .slice(-VISIBLE);
      var now = shown.join(",");
      if (now !== key) {
        key = now;
        rebuild(shown);
      }
    }

    function destroy() {
      root.remove();
      blocks = [];
      texts = [];
      original = [];
    }

    return { render: render, destroy: destroy };
  }

  var api = { mount: mount, sha256: sha256, chain: chain };
  var ns = (typeof window !== "undefined") ? (window.ToolForgeStage = window.ToolForgeStage || {}) : {};
  ns.tamper = api;
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }
})();
