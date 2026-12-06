"""Mercy v2 — Path B: dream-time conflict RESOLUTION (charter extension).

The frozen M6 dream (mercy_v2_m6_dream.py) may only *quiet* inactive
NEEDS_CHECK bindings — it never touches conflict_status, value, or binding
membership. This module is the authorized extension: an offline pass that
re-judges each held conflict with the two colliding turns side-by-side and
RESOLVES it.

Design intent (the sleep analogy, made literal):
  - Live capture is permissive and blind (one turn at a time) -> it over-stores
    residue, creating some FALSE conflicts (operations that looked like
    value-sets) alongside the real reversals.
  - This dream pass sees the (old turn, new turn) PAIR together and judges
    reversal-vs-operation. Its advantage over live capture is CONTEXT, not a
    bigger model. It promotes real reversals and dissolves false conflicts.

Verdicts:
  REVERSAL       -> user genuinely changed the decision: supersede old,
                    promote the held value to ACTIVE. (Stays NOTICED.)
  FALSE_CONFLICT -> the colliding turn was an operation/extension, not a
                    value-set: remove the residue NEEDS_CHECK, restore the
                    original ACTIVE as sole truth. (Stops nagging.)
  AMBIGUOUS      -> genuinely unclear: leave the NEEDS_CHECK held for the user.

This module is judge-agnostic: pass any `judge_fn(conflict_record) -> verdict`.
"""

from __future__ import annotations

import json
from typing import Callable, Dict, List

from mercy_v2_phase1 import CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED, MemoryStore

REVERSAL = "REVERSAL"
FALSE_CONFLICT = "FALSE_CONFLICT"
AMBIGUOUS = "AMBIGUOUS"
_VERDICTS = (REVERSAL, FALSE_CONFLICT, AMBIGUOUS)

_JUDGE_SYSTEM = """You are a memory-consolidation judge running offline ("during sleep"). \
Earlier in a conversation the user set a value for a key. Later, another turn was \
read as asserting a DIFFERENT value for the SAME key, so it was held as an \
unresolved conflict. With both turns in front of you, decide what actually happened.

Reply with exactly ONE word:
  REVERSAL       - the later turn genuinely changes the earlier decision (the user \
changed their mind; the new value should replace the old one).
  FALSE_CONFLICT - the later turn was an OPERATION or EXTENSION on the existing \
thing, not a re-decision of this key (e.g. "add a users table to it", \
"document the endpoint", "set the token expiry"). It should never have collided; \
the original decision still stands.
  AMBIGUOUS      - genuinely unclear from the two turns.

Output only the single word."""


def judge_conflict_claude(conflict: Dict, backend) -> str:
    """Offline pairwise judge. `backend` is an LLMBackend (e.g. AnthropicBackend)."""
    user = (
        f"key: {conflict['key']}\n"
        f"earlier turn (set {conflict['key']} = {conflict['old_value']!r}): "
        f"\"{conflict['old_turn']}\"\n"
        f"later turn (read as {conflict['key']} = {conflict['new_value']!r}): "
        f"\"{conflict['new_turn']}\"\n\n"
        "Verdict?"
    )
    try:
        raw = backend.chat(_JUDGE_SYSTEM, [{"role": "user", "content": user}],
                           max_tokens=10, temperature=0.0)
    except Exception:  # noqa: BLE001
        return AMBIGUOUS
    word = (raw or "").strip().upper()
    for v in _VERDICTS:
        if v in word:
            return v
    return AMBIGUOUS


def dream_resolve_conflicts(
    memory: MemoryStore,
    conflict_log: List[Dict],
    judge_fn: Callable[[Dict], str],
) -> List[Dict]:
    """Re-judge and resolve every held conflict in `conflict_log`.

    Each conflict record: {key, old_value, old_turn, new_value, new_turn}.
    Mutates `memory` in place. Annotates each record with `verdict` and
    `resolution` ('promoted' / 'dissolved' / 'held'). Returns the annotated log.
    """
    for c in conflict_log:
        verdict = judge_fn(c)
        c["verdict"] = verdict
        # Match the conflict back to ITS binding by (key, value), not key alone.
        # A batch can hold several NEEDS_CHECK on one key (e.g. a false-conflict
        # op AND a real reversal both landed on work:database before sleep);
        # matching by key only could dissolve/promote the wrong one.
        nc = next((b for b in memory.bindings
                   if b.key == c["key"] and b.value == c["new_value"]
                   and b.conflict_status == CS_NEEDS_CHECK), None)
        active = memory.active_for(c["key"])

        if verdict == REVERSAL:
            if active is not None and active is not nc:
                active.conflict_status = CS_SUPERSEDED
            if nc is not None:
                nc.conflict_status = CS_ACTIVE
            c["resolution"] = "promoted"
        elif verdict == FALSE_CONFLICT:
            if nc is not None:
                memory.bindings.remove(nc)
            c["resolution"] = "dissolved"
        else:
            c["resolution"] = "held"
    return conflict_log
