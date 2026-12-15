"""The Blast Radius model of the Stage data: a stub. Patch S13 replaces the body and keeps the function name.

S10 creates this file so that `scripts/build_stage_data.py` (S10), `scripts/stage_transcripts.py` (S11) and this module (S13) never edit the
same file. `blast_for(acts, events)` is what the builder calls once the beats exist; it will return `{ act id: [entry, ...] }` as in the
contract (section 2, Blast). Until S13, it returns nothing. Proven by tests/test_stage_data.py.
"""

from __future__ import annotations

from typing import Any


def blast_for(acts: list[dict[str, Any]], events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """The blast entries of each act. The S10 stub has none."""
    return {}
