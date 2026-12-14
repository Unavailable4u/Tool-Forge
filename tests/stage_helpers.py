"""Shared pieces for the stage tests: the schema, the illustrative sample, and a Node runner for the stage scripts.

`run_stage_js` gives the scripts a small stand-in for the DOM, in the spirit of `tests/viz_helpers.py`. It records what is built and
has no way to parse markup: `innerHTML` and friends throw, and `DOMParser` ignores its input and returns a fixed scene. A test that
needs Node is skipped when Node is not installed. Proven by `tests/test_stage_schema.py`.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError, best_match

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "site" / "stage.schema.json"
SAMPLE = ROOT / "site" / "src" / "stage_illustrative.json"
STAGE_JS_DIR = ROOT / "site" / "src" / "stage" / "js"
NODE = shutil.which("node")


def load_schema() -> dict[str, Any]:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def load_sample() -> dict[str, Any]:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def _precise(error: ValidationError) -> ValidationError:
    """A failed beat `oneOf` says nothing useful, so report from the branch whose `kind` matched."""
    if error.validator != "oneOf" or not isinstance(error.instance, dict) or "kind" not in error.instance:
        return error
    branches: dict[int, list[ValidationError]] = {}
    for sub in error.context:
        branches.setdefault(sub.relative_schema_path[0], []).append(sub)
    for found in branches.values():
        if not any(e.validator == "const" and list(e.relative_path) == ["kind"] for e in found):
            return _precise(best_match(found))
    return error


def validate(document: Any) -> None:
    """Raise `ValueError`, starting with the JSON path, when `document` does not follow the schema."""
    error = best_match(Draft202012Validator(load_schema()).iter_errors(document))
    if error is not None:
        error = _precise(error)
        message = error.message
        if error.validator == "not":
            message = f"must not match {error.validator_value}"
        elif error.validator == "oneOf" and isinstance(error.instance, dict) and "kind" in error.instance:
            message = f"unknown beat kind {error.instance['kind']!r}"
        raise ValueError(f"{error.json_path}: {message[:300]}")


HARNESS = r"""
const stats = { created: 0, appended: 0, removed: 0, attributes: 0, text: 0 };
const define = (name, value) => Object.defineProperty(global, name, { value, writable: true, configurable: true });
const noMarkup = () => { throw new Error('the stand-in cannot parse markup'); };

class Event {
  constructor(type, init = {}) { Object.assign(this, init); this.type = type; this.bubbles = !!init.bubbles; this.defaultPrevented = false; this.stopped = false; }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this.stopped = true; }
}

class Target {
  constructor() { this.listeners = {}; this.parentNode = null; }
  addEventListener(type, fn) { const list = (this.listeners[type] = this.listeners[type] || []); if (!list.includes(fn)) list.push(fn); }
  removeEventListener(type, fn) { this.listeners[type] = (this.listeners[type] || []).filter((f) => f !== fn); }
  dispatchEvent(event) {
    event.target = event.target || this;
    for (let node = this; node; node = event.bubbles && !event.stopped ? node.parentNode : null) {
      event.currentTarget = node;
      for (const fn of [...(node.listeners[event.type] || [])]) typeof fn === 'function' ? fn.call(node, event) : fn.handleEvent(event);
    }
    return !event.defaultPrevented;
  }
}

class Node_ extends Target {
  constructor(doc) { super(); this.ownerDocument = doc; this.childNodes = []; stats.created += 1; }
  get children() { return this.childNodes.filter((c) => c instanceof El); }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  insertBefore(child, before) {
    if (child.parentNode) child.parentNode.detach(child);
    const at = before ? this.childNodes.indexOf(before) : this.childNodes.length;
    if (at < 0) throw new Error('insertBefore: not a child of this node');
    this.childNodes.splice(at, 0, child);
    child.parentNode = this;
    stats.appended += 1;
    return child;
  }
  appendChild(child) { return this.insertBefore(child, null); }
  append(...items) { for (const i of items) this.appendChild(typeof i === 'string' ? this.ownerDocument.createTextNode(i) : i); }
  detach(child) { this.childNodes.splice(this.childNodes.indexOf(child), 1); child.parentNode = null; }
  removeChild(child) {
    if (child.parentNode !== this) throw new Error('removeChild: not a child of this node');
    this.detach(child);
    stats.removed += 1;
    return child;
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  replaceChildren(...items) { while (this.firstChild) this.removeChild(this.firstChild); this.append(...items); }
  contains(node) { for (; node; node = node.parentNode) if (node === this) return true; return false; }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(value) {
    while (this.firstChild) this.removeChild(this.firstChild);
    stats.text += 1;
    if (value !== null && String(value) !== '') { const t = new Text_(this.ownerDocument, value); t.parentNode = this; this.childNodes.push(t); }
  }
}

class Text_ extends Node_ {
  constructor(doc, data) { super(doc); this.data = String(data); }
  get textContent() { return this.data; }
  set textContent(value) { this.data = String(value); stats.text += 1; }
  get nodeValue() { return this.data; }
  set nodeValue(value) { this.textContent = value; }
  toJSON() { return { tag: '#text', attrs: {}, cls: '', text: this.data, children: [] }; }
}

function matches(el, compound) {
  const parts = compound.match(/^[a-zA-Z][\w-]*|#[\w-]+|\.[\w-]+|\[[\w-]+(=("[^"]*"|'[^']*'|[\w-]+))?\]/g) || [];
  if (parts.join('') !== compound) throw new Error('the stand-in does not support the selector ' + compound);
  return parts.every((p) => {
    if (p[0] === '#') return el.getAttribute('id') === p.slice(1);
    if (p[0] === '.') return el.classList.contains(p.slice(1));
    if (p[0] !== '[') return el.tagName.toLowerCase() === p.toLowerCase();
    const [name, ...rest] = p.slice(1, -1).split('=');
    return el.hasAttribute(name) && (!rest.length || el.getAttribute(name) === rest.join('=').replace(/^["']|["']$/g, ''));
  });
}

function select(root, selector) {
  const chains = selector.split(',').map((s) => s.trim().split(/\s+/));
  // Refuse what is not supported (`>`, `:not`) even when no element would get far enough to notice.
  const probe = { tagName: '', getAttribute: () => null, hasAttribute: () => false, classList: { contains: () => false } };
  for (const compound of chains.flat()) matches(probe, compound);
  const fits = (el, chain) => {
    if (!matches(el, chain[chain.length - 1])) return false;
    let i = chain.length - 2;
    for (let up = el.parentNode; up && i >= 0; up = up.parentNode) if (up instanceof El && matches(up, chain[i])) i -= 1;
    return i < 0;
  };
  const out = [];
  const walk = (node) => { for (const c of node.children) { if (chains.some((chain) => fits(c, chain))) out.push(c); walk(c); } };
  walk(root);
  return out;
}

class El extends Node_ {
  constructor(doc, tag, ns = null) {
    super(doc);
    this.tagName = tag;
    this.namespaceURI = ns;
    this.attrs = {};
    const custom = {};
    this.style = {
      setProperty: (k, v) => { custom[k] = String(v); stats.attributes += 1; },
      getPropertyValue: (k) => custom[k] || '',
      removeProperty: (k) => { delete custom[k]; stats.attributes += 1; },
    };
    this.custom = custom;
    const data = (key) => 'data-' + String(key).replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());
    this.dataset = new Proxy({}, {
      get: (_, key) => this.attrs[data(key)],
      set: (_, key, value) => { this.setAttribute(data(key), value); return true; },
      deleteProperty: (_, key) => { this.removeAttribute(data(key)); return true; },
    });
    const names = () => (this.attrs.class || '').split(/\s+/).filter(Boolean);
    const put = (list) => this.setAttribute('class', list.join(' '));
    this.classList = {
      contains: (c) => names().includes(c),
      add: (...c) => put([...new Set([...names(), ...c])]),
      remove: (...c) => put(names().filter((n) => !c.includes(n))),
      toggle: (c, force) => {
        const on = force === undefined ? !names().includes(c) : !!force;
        on ? this.classList.add(c) : this.classList.remove(c);
        return on;
      },
    };
  }
  setAttribute(k, v) {
    if (k === 'style') throw new Error('rule R2: no style attribute');
    this.attrs[k] = String(v);
    stats.attributes += 1;
  }
  getAttribute(k) { return Object.hasOwn(this.attrs, k) ? this.attrs[k] : null; }
  hasAttribute(k) { return Object.hasOwn(this.attrs, k); }
  removeAttribute(k) { delete this.attrs[k]; stats.attributes += 1; }
  get id() { return this.attrs.id || ''; }
  set id(v) { this.setAttribute('id', v); }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.setAttribute('class', v); }
  get hidden() { return this.hasAttribute('hidden'); }
  set hidden(v) { v ? this.setAttribute('hidden', '') : this.removeAttribute('hidden'); }
  get disabled() { return this.hasAttribute('disabled'); }
  set disabled(v) { v ? this.setAttribute('disabled', '') : this.removeAttribute('disabled'); }
  set innerHTML(_) { noMarkup(); }
  get innerHTML() { return noMarkup(); }
  set outerHTML(_) { noMarkup(); }
  insertAdjacentHTML() { noMarkup(); }
  querySelector(s) { return select(this, s)[0] || null; }
  querySelectorAll(s) { return select(this, s); }
  focus() {
    this.ownerDocument.activeElement = this;
    this.dispatchEvent(new Event('focus'));
    this.dispatchEvent(new Event('focusin', { bubbles: true }));
  }
  click() { if (!this.disabled) this.dispatchEvent(new Event('click', { bubbles: true })); }
  getTotalLength() { return 100; }
  getPointAtLength(d) { return { x: Math.max(0, Math.min(100, d)), y: 0 }; }
  toJSON() {
    return { tag: this.tagName, attrs: this.attrs, cls: this.className, text: this.childNodes.length ? this.childNodes.filter((c) => c instanceof Text_).map((c) => c.data).join('') || null : null, style: this.custom, children: this.children };
  }
}

class Doc extends Target {
  constructor() {
    super();
    this.stats = stats;
    this.hidden = false;
    this.visibilityState = 'visible';
    this.documentElement = new El(this, 'html');
    this.documentElement.parentNode = this;
    this.head = this.documentElement.appendChild(new El(this, 'head'));
    this.body = this.documentElement.appendChild(new El(this, 'body'));
    this.activeElement = this.body;
  }
  createElement(tag) { return new El(this, tag); }
  createElementNS(ns, tag) { return new El(this, tag, ns); }
  createTextNode(text) { return new Text_(this, text); }
  getElementById(id) { return this.querySelector('#' + id); }
  querySelector(s) { return this.querySelectorAll(s)[0] || null; }
  querySelectorAll(s) { return select({ children: [this.documentElement] }, s); }
  importNode(node, deep) {
    if (node instanceof Text_) return this.createTextNode(node.data);
    const copy = new El(this, node.tagName, node.namespaceURI);
    for (const [k, v] of Object.entries(node.attrs)) copy.setAttribute(k, v);
    if (deep) for (const c of node.childNodes) copy.appendChild(this.importNode(c, true));
    return copy;
  }
}

const SVG_NS = 'urn:stage-test:svg';
const PARTS = ['user', 'agent', 'wire', 'server', 'gate-G1', 'gate-G2', 'gate-G3', 'gate-G4', 'gate-G5', 'gate-G6', 'gate-G7',
  'room', 'decoy-1', 'decoy-2', 'decoy-3', 'shelf', 'operator', 'ledger', 'stamp'];

// A script sets `window.svgStub = { omit: ['stg-shelf'] }` or `{ error: true }` before it parses.
class DOMParser {
  parseFromString() {
    const options = global.svgStub || {};
    const omit = options.omit || [];
    const doc = new Doc();
    const add = (parent, tag, id) => {
      const el = doc.createElementNS(SVG_NS, tag);
      if (id) el.setAttribute('id', id);
      return omit.includes(id) ? el : parent.appendChild(el);
    };
    const root = doc.createElementNS(SVG_NS, options.error ? 'parsererror' : 'svg');
    doc.documentElement = root;
    root.parentNode = doc;
    if (options.error) return doc;
    root.setAttribute('viewBox', '0 0 100 100');
    add(root, 'title', 'stg-title').textContent = 'Stage';
    add(root, 'desc', 'stg-desc').textContent = 'A test scene';
    for (const name of PARTS) {
      const group = add(root, 'g', 'stg-' + name);
      if (name === 'wire') add(group, 'path', 'stg-wire-path');
    }
    return doc;
  }
}

class IntersectionObserver {
  constructor(callback) { this.callback = callback; this.targets = []; IntersectionObserver.all.push(this); }
  observe(el) { this.targets.push(el); }
  unobserve(el) { this.targets = this.targets.filter((t) => t !== el); }
  disconnect() { this.targets = []; }
  trigger(isIntersecting) { this.callback(this.targets.map((target) => ({ target, isIntersecting })), this); }
}
IntersectionObserver.all = [];

const storage = new Map();
const blocked = () => { if (global.blockStorage) throw new Error('storage is blocked'); };
const frames = new Map();
let frame = 0;

define('window', global);
define('document', new Doc());
define('Event', Event);
define('CustomEvent', Event);
define('DOMParser', DOMParser);
define('IntersectionObserver', IntersectionObserver);
define('localStorage', {
  getItem: (k) => { blocked(); return storage.has(k) ? storage.get(k) : null; },
  setItem: (k, v) => { blocked(); storage.set(k, String(v)); },
  removeItem: (k) => { blocked(); storage.delete(k); },
});
// A script sets `window.media = { '(prefers-reduced-motion: reduce)': true }` to turn a query on.
define('matchMedia', (query) => ({ media: query, matches: !!(global.media || {})[query], addEventListener() {}, removeEventListener() {} }));
// Frames are queued and never run by themselves; tests move time with the clock's `step`.
define('requestAnimationFrame', (fn) => { frames.set(++frame, fn); return frame; });
define('cancelAnimationFrame', (id) => { frames.delete(id); });
define('fetch', () => Promise.reject(new Error('the stand-in has no network')));
console.log = console.error;

const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
for (const file of input.files) require(file);
const AsyncFunction = (async () => {}).constructor;
new AsyncFunction(input.script)().then(
  (value) => process.stdout.write(JSON.stringify(value === undefined ? null : value)),
  (error) => { process.stderr.write(String(error && error.stack || error)); process.exitCode = 1; },
);
"""


def run_stage_js(files: list[str | Path], script: str) -> Any:
    """Load the stage files (names in `STAGE_JS_DIR`, or paths) and run `script`, the body of an async function."""
    if NODE is None:
        pytest.skip("Node is not installed")
    payload = {"files": [str((STAGE_JS_DIR / f).resolve()) for f in files], "script": script}
    done = subprocess.run(  # noqa: S603 (the developer's own node, a fixed harness and the repository's own files)
        [NODE, "-e", HARNESS],
        input=json.dumps(payload),
        capture_output=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)
