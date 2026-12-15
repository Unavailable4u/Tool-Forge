"""The words and the proof of the Stage data: the scripted turns, the hash check and the tool code (patch S11).

`add_turns(acts, events, recording_dir, transcripts_dir)` is called by `scripts/build_stage_data.py` once the event beats exist. It

* aligns the agent's authored calls (`demo/transcripts/*.json`, `turns[]`) with the calls the recording measured
  (`recording_dir/transcript.json`, `acts[].calls[]`), by order and tool name, and **fails loudly** when they do not fit;
* checks each call's arguments against the recorded hash: `sha256(json.dumps(arguments, ensure_ascii=False, sort_keys=True))`, its first
  12 hex characters and its length. A call is `verified` only when both match. Four calls cannot be (the script holds `$session_id`, the
  recording hashed the real id); they are shown unverified with the reason `session`. Any other mismatch is an error;
* inserts, around the event beats S10 made, a `task` beat per act, a `say`, `call` and `result` beat per call, a `shelf` beat after the
  shelf lookup, and a `verdict` beat at the end, and numbers the act's beats again (`<act>-001`, ...);
* returns the `code` object: the entry file of every submitted tool, which `build_stage_data.build` stores as `data["code"]`.

The new beats carry `events: []`, so every event is still in exactly one beat (the event beats keep them). The recording and the
transcripts are **data**: the text of a turn, a preview or a code file reaches the page only after its length and shape are checked, and a
code file that matches a secret shape, holds a web address or holds `{{` is not shown (`text: null` and a reason that never quotes it).

The pure part is `weave` (data in, beats out), so the build-integration patch and the tests can call it with fixtures. The imports of
repository code (`demo`, `bench`, `toolforge`) are inside the functions that need them, so this module imports without them.
Proven by tests/test_stage_transcripts.py.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
MAX_FILE_BYTES = 8 * 1024 * 1024

SAY_MAX = 240
TASK_MAX = 400
PREVIEW_MAX = 300
CODE_MAX = 6000
TEXT_MAX = 400
#: How long a beat with no real duration is shown, and the time map of contracts section 5 (a test compares both with S10's).
NO_DURATION_MS = 900
SHOW_MIN_MS, SHOW_MAX_MS, SHOW_FACTOR, GAP_MS = 450, 3600, 120, 250

#: The meta-tools a turn may call; each has a narration key `call.<tool>` in the schema.
CALL_TOOLS = ("forge_find", "forge_submit", "forge_run", "forge_session_rewind", "forge_session_close")
#: What the authored script holds in place of the id of the session; the recording hashed the real id instead.
SESSION_PLACEHOLDER = "$session_id"
SESSION_REASON = "session"

HEX12 = re.compile(r"[0-9a-f]{12}")
ADDRESS = re.compile(r"(?i)\b(?:https?|ftp|wss?)://|\bwww\.")
ACT_IDS = ("forge", "reuse", "attack", "software")
#: Which lifecycle phase ends a `forge_submit` (the `promoted` operator beat follows the result and is not part of the call).
SUBMIT_END = frozenset({"verified", "verified_basic", "rejected"})


class TranscriptError(Exception):
    """The authored turns and the recording do not fit, or a file cannot be read. Names the act and the call; never guesses."""


# --- Small helpers ------------------------------------------------------------------------------------------------------------


def authored_digest(arguments: Any) -> tuple[str, int]:
    """`(first 12 hex characters of the hash, number of characters)` of a call's arguments, made as `bench/agent.py` (`Agent._call`) does."""
    authored = json.dumps(arguments, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(authored.encode("utf-8")).hexdigest()[:12], len(authored)


def clip(text: str, limit: int) -> str:
    """`text` at most `limit` characters: cut at a word boundary and ended with `...` when it was longer."""
    if len(text) <= limit:
        return text
    room = limit - 3
    cut = text[:room]
    boundary = cut.rfind(" ")
    if boundary >= room // 2:
        cut = cut[:boundary]
    return cut.rstrip() + "..."


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 10**10


def _count(value: Any) -> int | None:
    return value if _is_count(value) else None


def show_ms_for(real_ms: int | None) -> int:
    """The time a beat is shown for (contracts section 5), the same as `build_stage_data.show_ms_for`."""
    if not real_ms:
        return NO_DURATION_MS
    return max(SHOW_MIN_MS, min(SHOW_MAX_MS, round(SHOW_FACTOR * math.sqrt(real_ms))))


@contextmanager
def _repository_on_path() -> Iterator[None]:
    """The repository root and `src/` on `sys.path` while the repository's own code is imported, and not after."""
    added = [p for p in (str(ROOT), str(ROOT / "src")) if p not in sys.path]
    sys.path[:0] = added
    try:
        yield
    finally:
        for path in added:
            if path in sys.path:
                sys.path.remove(path)


def _read_json(path: Path) -> Any:
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            raise TranscriptError(f"{path} is larger than a transcript can be")
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as exc:
        raise TranscriptError(f"{path} cannot be read as JSON: {type(exc).__name__}") from exc


# --- The inputs ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Call:
    """One call of the agent: what the script says (`say`, `arguments`) and what the recording measured."""

    position: int  # 1-based, in call order within the act
    say: str | None
    tool: str
    arguments: Any
    step: int | None
    ok: bool | None
    duration_ms: int | None
    result_chars: int | None
    argument_chars: int | None
    sha12: str | None


def read_transcripts(directory: Path) -> dict[str, dict[str, Any]]:
    """The authored transcript of each act, by act id (`demo/transcripts/NN-act.json`; the file says which act it is)."""
    if not directory.is_dir():
        raise TranscriptError(f"there is no transcripts directory {directory}")
    found: dict[str, dict[str, Any]] = {}
    for path in sorted(directory.glob("*.json")):
        data = _read_json(path)
        act = data.get("act") if isinstance(data, dict) else None
        if act in ACT_IDS and isinstance(data.get("turns"), list) and isinstance(data.get("task"), dict):
            found.setdefault(act, data)
    return found


def read_recorded_calls(recording_dir: Path | None) -> dict[str, list[dict[str, Any]]]:
    """`acts[].calls[]` of the recording's `transcript.json`, by act id."""
    if recording_dir is None:
        raise TranscriptError("the turns need the recording directory, and none was given")
    data = _read_json(Path(recording_dir) / "transcript.json")
    entries = data.get("acts") if isinstance(data, dict) else None
    found: dict[str, list[dict[str, Any]]] = {}
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("act") in ACT_IDS and isinstance(entry.get("calls"), list):
            found.setdefault(entry["act"], [c for c in entry["calls"] if isinstance(c, dict)])
    return found


def align(act: str, transcript: Mapping[str, Any], recorded: Sequence[Mapping[str, Any]]) -> list[Call]:
    """The authored calls matched with the recorded ones by order and tool name. A different count or tool is an error that names both."""
    turns = [t for t in transcript["turns"] if isinstance(t, dict) and isinstance(t.get("reply"), dict)]
    authored = [t for t in turns if t["reply"].get("action") == "call"]
    if len(authored) != len(recorded):
        raise TranscriptError(
            f"act {act}: the transcript has {len(authored)} calls and the recording has {len(recorded)}"
        )
    calls: list[Call] = []
    for position, (turn, call) in enumerate(zip(authored, recorded, strict=True), start=1):
        tool = turn["reply"].get("tool")
        if tool != call.get("tool"):
            raise TranscriptError(
                f"act {act}: call {position} is {tool!r} in the transcript and {call.get('tool')!r} in the recording"
            )
        if tool not in CALL_TOOLS:
            raise TranscriptError(f"act {act}: call {position} is {tool!r}, which the stage has no beat for")
        say = turn.get("say")
        sha = call.get("arguments_sha256")
        calls.append(
            Call(
                position=position,
                say=say if isinstance(say, str) and say.strip() else None,
                tool=tool,
                arguments=turn["reply"].get("arguments"),
                step=_count(call.get("step")),
                ok=call.get("ok") if isinstance(call.get("ok"), bool) else None,
                duration_ms=_count(call.get("duration_ms")),
                result_chars=_count(call.get("result_chars")),
                argument_chars=_count(call.get("argument_chars")),
                sha12=sha[:12] if isinstance(sha, str) and HEX12.fullmatch(sha[:12]) else None,
            )
        )
    return calls


# --- The hash check -----------------------------------------------------------------------------------------------------------


def _holds_session_placeholder(arguments: Any) -> bool:
    return isinstance(arguments, dict) and arguments.get("session_id") == SESSION_PLACEHOLDER


def check_call(act: str, call: Call) -> tuple[bool, str | None]:
    """`(verified, reason)` of one call. Only a call that holds the session placeholder may differ from the recording."""
    sha12, chars = authored_digest(call.arguments)
    if sha12 == call.sha12 and chars == call.argument_chars:
        return True, None
    if _holds_session_placeholder(call.arguments):
        return False, SESSION_REASON
    raise TranscriptError(
        f"act {act}: call {call.position} ({call.tool}): the authored arguments do not match the recording "
        f"(hash {sha12} against {call.sha12}, {chars} characters against {call.argument_chars})"
    )


def preview_for(call: Call) -> str | None:
    """What a verified call may show of its arguments: the query of a `forge_find`, the JSON of a `forge_run`; never a `forge_submit`."""
    arguments = call.arguments
    if call.tool == "forge_find":
        query = arguments.get("query") if isinstance(arguments, dict) else None
        return (
            clip(" ".join(query.split()), PREVIEW_MAX) if isinstance(query, str) and query.strip() else None
        )
    if call.tool == "forge_run":
        return clip(json.dumps(arguments, ensure_ascii=False, sort_keys=True), PREVIEW_MAX)
    return None


# --- Beats --------------------------------------------------------------------------------------------------------------------


def _beat(kind: str, narration: str, parts: list[str], **fields: Any) -> dict[str, Any]:
    """A beat that comes from the transcript only: no events, no `at_ms`, shown for `show_ms` (900 unless it was measured)."""
    beat: dict[str, Any] = {
        "kind": kind,
        "at_ms": None,
        "events": [],
        "narration": narration,
        "pause": None,
        "parts": parts,
        "real_ms": None,
        "gap_ms": GAP_MS,
        "show_ms": NO_DURATION_MS,
    }
    beat.update(fields)
    return beat


def _call_beat(act: str, call: Call) -> dict[str, Any]:
    verified, reason = check_call(act, call)
    return _beat(
        "call",
        f"call.{call.tool}",
        ["agent", "wire", "server"],
        tool=call.tool,
        verified=verified,
        reason=reason,
        preview=preview_for(call) if verified else None,
        args={"chars": call.argument_chars, "sha12": call.sha12},
        ok=call.ok,
        duration_ms=call.duration_ms,
        step=call.step,
    )


def _result_beat(call: Call) -> dict[str, Any]:
    ok = call.ok is True
    return _beat(
        "result",
        "result.ok" if ok else "result.failed",
        ["server", "wire", "agent"],
        tool=call.tool,
        ok=ok,
        duration_ms=call.duration_ms,
        result_chars=call.result_chars,
        step=call.step,
        real_ms=call.duration_ms,
        show_ms=show_ms_for(call.duration_ms),
    )


def _segment_end(act: str, call: Call, beats: Sequence[Mapping[str, Any]], cursor: int) -> int:
    """The index after the last event beat of the call that starts at `cursor` (contracts section 11: the call-segment cursor)."""

    def first(match: Any, what: str) -> int:
        for index in range(cursor, len(beats)):
            if match(beats[index]):
                return index + 1
        raise TranscriptError(
            f"act {act}: call {call.position} ({call.tool}) finds no {what} among the beats"
        )

    def session(phase: str) -> Any:
        return lambda b: b["kind"] == "session" and b.get("phase") == phase

    if call.tool == "forge_find":
        return cursor
    if call.tool == "forge_submit":
        return first(
            lambda b: b["kind"] == "lifecycle" and b.get("phase") in SUBMIT_END, "verified or rejected beat"
        )
    if call.tool == "forge_run":
        return first(lambda b: b["kind"] == "run" or session("step")(b), "run beat or session step")
    if call.tool == "forge_session_rewind":
        return first(session("rewound"), "session rewound beat")
    # forge_session_close: the ledger writes `session.closed` after the sandbox's audit and teardown, so this segment holds those too.
    return first(session("closed"), "session closed beat")


def weave(
    act: str,
    beats: Sequence[dict[str, Any]],
    calls: Sequence[Call],
    *,
    prompt: str,
    checker: str,
    shelf_found: bool,
) -> list[dict[str, Any]]:
    """The act's beats with the turns woven in, in order and numbered `<act>-001`, ...: data in, beats out.

    Per call: `say`, `call`, the call's event beats, `result`, then the operator beats that follow the result (a promotion is not part of
    the call). A `shelf` beat follows the `forge_find` result. `task` opens the act and `verdict` closes it. Every beat S10 made is kept,
    once, in its place; a beat left over, or a call with no events to match, is an error.
    """
    out: list[dict[str, Any]] = [_beat("task", "task.prompt", ["user", "agent"], text=prompt)]
    cursor = 0
    for call in calls:
        if call.say:
            out.append(_beat("say", "say.agent", ["agent"], text=clip(call.say.strip(), SAY_MAX)))
        out.append(_call_beat(act, call))
        end = _segment_end(act, call, beats, cursor)
        out.extend(beats[cursor:end])
        cursor = end
        out.append(_result_beat(call))
        if call.tool == "forge_find":
            outcome = "found" if shelf_found else "empty"
            out.append(_beat("shelf", f"shelf.{outcome}", ["server", "shelf"], outcome=outcome))
        while cursor < len(beats) and beats[cursor]["kind"] == "operator":
            out.append(beats[cursor])
            cursor += 1
    if cursor != len(beats):
        raise TranscriptError(f"act {act}: {len(beats) - cursor} beats after the last call belong to no call")
    out.append(_beat("verdict", f"verdict.{checker}", ["agent", "user"], checker=checker))
    for number, beat in enumerate(out, start=1):
        beat["id"] = f"{act}-{number:03d}"
    return out


# --- The tool code ------------------------------------------------------------------------------------------------------------


def _withheld(text: str, name: str) -> str | None:
    """Why a code file may not be shown, or `None` when it may. Says what kind of thing it holds, never the thing itself."""
    reasons: list[str] = []
    with _repository_on_path():
        from toolforge.verify import (
            secretscan,
        )

        if secretscan.scan(text, name):
            reasons.append("it holds a string shaped like a secret")
    if ADDRESS.search(text):
        reasons.append("it holds a web address")
    if "{{" in text:
        reasons.append("it holds the characters {{")
    if not reasons:
        return None
    return "Not shown: " + " and ".join(reasons) + "."


def _cut_to_lines(text: str, limit: int) -> str:
    """`text` cut to at most `limit` characters at the end of a line."""
    cut = text[:limit]
    boundary = cut.rfind("\n")
    return cut[: boundary + 1] if boundary > 0 else cut


def _names(values: Any) -> list[str]:
    return [clip(v, TEXT_MAX) for v in values if isinstance(v, str)][:20] if isinstance(values, list) else []


def code_for(act: str, call: Call) -> tuple[str, dict[str, Any]]:
    """`(name@version, code entry)` of one `forge_submit`: its entry file and a summary of its manifest. The text comes from the script."""
    package = call.arguments.get("package") if isinstance(call.arguments, dict) else None
    manifest = package.get("manifest") if isinstance(package, dict) else None
    files = package.get("files") if isinstance(package, dict) else None
    if not isinstance(manifest, dict) or not isinstance(files, dict):
        raise TranscriptError(
            f"act {act}: call {call.position} (forge_submit) has no package with a manifest and files"
        )
    name, version = manifest.get("name"), manifest.get("version")
    entrypoint = manifest.get("entrypoint")
    if not (isinstance(name, str) and isinstance(version, str) and isinstance(entrypoint, str)):
        raise TranscriptError(
            f"act {act}: call {call.position}: the manifest needs a name, a version and an entrypoint"
        )
    file = entrypoint.split(":", 1)[0]
    source = files.get(file)
    if not isinstance(source, str):
        raise TranscriptError(f"act {act}: call {call.position}: the entry file {file} is not in the package")
    reason = _withheld(source, file)
    entry: dict[str, Any]
    if reason:
        entry = {"file": file, "text": None, "withheld": reason}
    else:
        shown = _cut_to_lines(source, CODE_MAX) if len(source) > CODE_MAX else source
        entry = {"file": file, "text": shown, "truncated": shown != source}
    permissions = manifest.get("permissions") if isinstance(manifest.get("permissions"), dict) else {}
    summary: dict[str, Any] = {"name": name, "version": version}
    for key in ("kind", "entrypoint"):
        if isinstance(manifest.get(key), str):
            summary[key] = clip(manifest[key], 100 if key == "entrypoint" else 40)
    if isinstance(manifest.get("description"), str):
        summary["description"] = clip(" ".join(manifest["description"].split()), TEXT_MAX)
    summary["permissions"] = {
        "network": _names(permissions.get("network")),
        "secrets": _names(permissions.get("secrets")),
        "inputs": permissions.get("inputs") is True,
        "browser": permissions.get("browser") is True,
    }
    return f"{name}@{version}", {"files": [entry], "manifest": summary}


# --- The task prompt ----------------------------------------------------------------------------------------------------------


def task_prompt(act: str, task: Mapping[str, Any]) -> str:
    """The prompt the agent was given in this act (the benchmark's own, as `demo/acts.py` finds and generates it), at most 400 characters."""
    seed, sibling = task.get("seed"), task.get("sibling")
    if not (_is_count(seed) and isinstance(sibling, bool)):
        raise TranscriptError(f"act {act}: the transcript's task needs a seed and a sibling flag")
    try:
        with _repository_on_path():
            from bench import tasks as bench_tasks
            from demo import acts as demo_acts

            definition = demo_acts.get(act)
            if definition.task != task.get("id"):
                raise TranscriptError(
                    f"act {act}: the transcript's task is {task.get('id')!r}, the act's is {definition.task!r}"
                )
            prompt = bench_tasks.prompt_for(demo_acts.task_for(definition).generate(seed, sibling))
    except TranscriptError:
        raise
    except (
        Exception
    ) as exc:  # a task that cannot be generated is a broken checkout, not a reason to invent a prompt
        raise TranscriptError(f"act {act}: the task prompt cannot be made: {type(exc).__name__}") from exc
    return clip(" ".join(prompt.split()), TASK_MAX)


# --- The entry point ----------------------------------------------------------------------------------------------------------


def add_turns(
    acts: list[dict[str, Any]],
    events: list[dict[str, Any]],
    recording_dir: Path | None,
    transcripts_dir: Path,
) -> dict[str, dict[str, Any]]:
    """Weave the turns into `acts` in place and return the `code` object (`name@version` to code entry).

    `acts` are S10's acts (event beats only); each gets its `task.prompt` and its beats replaced by the woven ones. An empty `acts` is
    left alone. Anything that does not fit raises `TranscriptError`, and `acts` may then be half changed: the build stops.
    """
    code: dict[str, dict[str, Any]] = {}
    if not acts:
        return code
    transcripts = read_transcripts(Path(transcripts_dir))
    recorded = read_recorded_calls(recording_dir)
    for act in acts:
        act_id = act["id"]
        if act_id not in transcripts or act_id not in recorded:
            raise TranscriptError(f"act {act_id}: there is no transcript or no recorded calls for it")
        transcript = transcripts[act_id]
        calls = align(act_id, transcript, recorded[act_id])
        task = transcript["task"]
        if task.get("id") != act["task"]["id"]:
            raise TranscriptError(
                f"act {act_id}: the transcript's task is {task.get('id')!r}, the recording's is {act['task']['id']!r}"
            )
        sibling = task.get("sibling")
        if sibling is not act["result"]["sibling"]:
            raise TranscriptError(
                f"act {act_id}: the transcript and transcript.json disagree about the sibling"
            )
        submitted = any(e.get("act") == act_id and e.get("type") == "forge.submitted" for e in events)
        prompt = task_prompt(act_id, task)
        act["task"]["prompt"] = prompt
        act["beats"] = weave(
            act_id,
            act["beats"],
            calls,
            prompt=prompt,
            checker=act["result"]["checker"],
            shelf_found=bool(sibling) and not submitted,
        )
        for call in calls:
            if call.tool == "forge_submit":
                key, entry = code_for(act_id, call)
                code.setdefault(key, entry)
    return code
