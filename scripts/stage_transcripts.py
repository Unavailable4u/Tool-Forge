"""The scripted turns of the Stage data: a stub. Patch S11 replaces the body and keeps the function name.

S10 creates this file so that `scripts/build_stage_data.py` (S10), this module (S11) and `scripts/stage_blast.py` (S13) never edit the same
file. `add_turns(acts, events, recording_dir, transcripts_dir)` is what the builder calls once the event beats exist; it will add the task,
say, call, result, shelf and verdict beats and the tool code. Until S11, it does nothing. Proven by tests/test_stage_data.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any


def add_turns(
    acts: list[dict[str, Any]],
    events: list[dict[str, Any]],
    recording_dir: Path | None,
    transcripts_dir: Path,
) -> None:
    """Add the turns to `acts` in place and the code to nothing yet: the S10 stub changes nothing."""
    return None
