#!/usr/bin/env python3
"""Scheduler test — does the dream work as an OFFLINE BATCH, not per-conflict?

The Path B test (dream_residue_test.py) resolved each conflict the instant it
appeared. That proved the resolver LOGIC but not the TIMING. In the real
architecture the dream fires offline, periodically, on whatever residue has
piled up since it last ran.

This test runs ONE continuous coding session (single MemoryStore, sequential
turns). Live capture is permissive and blind, so held conflicts ACCUMULATE as
the session goes. The dream fires every DREAM_INTERVAL turns on the whole
pending batch at once. We watch the sawtooth:

    pending held conflicts rises during turns  ->  sleep fires  ->  drops

What we want to see:
  - residue genuinely accumulates between dreams (there IS a latency window),
  - each batched dream PROMOTES real reversals and DISSOLVES false conflicts,
  - end of session: memory holds the correct final decisions, no false residue.

Same free local model (gemma) for capture and dream. Run:
    python dream_scheduler_test.py
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
for p in (_HERE, _ROOT):
    if p not in sys.path:
        sys.path.insert(0, p)

import ollama  # noqa: E402

from mercy_v2_phase1 import MemoryStore, Binding, CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED  # noqa: E402
from mercy_dream_resolve import (  # noqa: E402
    dream_resolve_conflicts, _JUDGE_SYSTEM, _VERDICTS, AMBIGUOUS,
)

MODEL = "gemma4:31b-cloud"
DREAM_INTERVAL = 6  # the dream fires every N turns (longer -> residue piles higher)
REPS = 3

# A denser coding session. (text, kind) where kind is for our own scoring only —
# the system never sees it. 'decision' sets a value; 'reversal' changes a prior
# decision (real conflict, must survive); 'op' acts on an existing thing (must
# NOT end as a standing conflict); 'chat' is unrelated.
#
# Designed so multiple held conflicts coexist before each dream, INCLUDING two
# conflicts on the SAME key in one batch (the bug the matching fix targets):
#   - work:database gets a false-conflict op (t4) AND a real reversal (t5) before
#     the dream at t6.
#   - work:auth gets a false-conflict op (t8) AND a real reversal (t10) before
#     the dream at t12.
SESSION = [
    ("Let's use SQLite for the database.",          "decision"),  # work:database
    ("Name the main class Engine.",                 "decision"),  # work:main_class
    ("We'll deploy on AWS.",                         "decision"),  # work:deployment
    ("Add a users table to it.",                    "op"),        # false conflict, work:database
    ("Actually, switch the database to Postgres.",  "reversal"),  # SAME KEY as t4
    ("Hmm, maybe call the main class Core instead?", "reversal"), # reverses t2
    # --- dream fires (after turn 6): expect ~3 pending, two on work:database ---
    ("Use JWT for authentication.",                 "decision"),  # work:auth
    ("Set the token expiry to 24 hours.",           "op"),        # false conflict, work:auth
    ("Wait, let's deploy on GCP instead.",          "reversal"),  # reverses t3
    ("Actually, use plain server sessions instead of JWT.", "reversal"),  # SAME KEY as t8
    ("Indent the code with tabs.",                  "decision"),  # pref:editor.indentation
    ("By the way, my name is Roy.",                 "chat"),
    # --- dream fires (after turn 12) ---
]


def _gemma(system: str, user: str, max_tokens: int = 60) -> str:
    r = ollama.chat(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        think=False, options={"temperature": 0.0, "num_predict": max_tokens},
    )
    return r["message"]["content"] or ""


def _extract_keyval(turn: str, known_keys: list[str]):
    """Permissive capture WITH memory-in-context: reuse an existing key if this
    turn updates one (so reversals collide on the same key), else mint a new one.
    Returns (key, value) or (None, None) if the turn sets no value."""
    hint = ("existing keys: " + ", ".join(known_keys)) if known_keys else "existing keys: (none yet)"
    system = (
        "A turn in a coding session may set a value for a project decision. "
        f"{hint}.\n"
        "If the turn updates one of the existing keys, REUSE that exact key. "
        "If it sets a new decision, mint a short namespaced key (work:<topic>, "
        "pref:<domain>.<aspect>). If the turn sets NO project value (a question, "
        "an operation on existing code, or chit-chat), return null.\n"
        'Return only a JSON object: {"key": "...", "value": "..."} or {"key": null, "value": null}.'
    )
    raw = _gemma(system, turn, max_tokens=60).strip()
    if raw.startswith("```"):
        raw = "\n".join(ln for ln in raw.split("\n") if not ln.strip().startswith("```")).strip()
    try:
        obj = json.loads(raw)
    except Exception:  # noqa: BLE001
        return None, None
    k, v = obj.get("key"), obj.get("value")
    return (k or None), (None if v is None else str(v)[:60])


def _judge_gemma(conflict: dict) -> str:
    user = (
        f"key: {conflict['key']}\n"
        f"earlier turn (set {conflict['key']} = {conflict['old_value']!r}): "
        f"\"{conflict['old_turn']}\"\n"
        f"later turn (read as {conflict['key']} = {conflict['new_value']!r}): "
        f"\"{conflict['new_turn']}\"\n\nVerdict?"
    )
    word = _gemma(_JUDGE_SYSTEM, user, max_tokens=10).strip().upper()
    for v in _VERDICTS:
        if v in word:
            return v
    return AMBIGUOUS


def _pending_count(mem: MemoryStore) -> int:
    return sum(1 for b in mem.bindings if b.conflict_status == CS_NEEDS_CHECK)


def run_session(verbose: bool):
    mem = MemoryStore()
    pending_batch: list[dict] = []   # held conflicts awaiting the next dream
    timeline = []                    # (turn_idx, label, pending_after_turn, dreamed)
    dream_events = []
    origin: dict[str, str] = {}      # key -> the turn text that set its ACTIVE value
    peak_pending = 0                 # max held conflicts coexisting BEFORE a dream

    for i, (text, kind) in enumerate(SESSION, start=1):
        known = sorted({b.key for b in mem.bindings})
        k, v = _extract_keyval(text, known)
        captured = None
        if k and v is not None:
            active = mem.active_for(k)
            if active is not None and active.value != v:
                mem.bindings.append(Binding(k, v, "user_claim", CS_NEEDS_CHECK))
                conflict = {"key": k, "old_value": active.value,
                            "old_turn": origin.get(k, "(earlier in session)"),
                            "new_value": v, "new_turn": text, "kind": kind}
                pending_batch.append(conflict)
                captured = f"CONFLICT {k}: {active.value!r} -> {v!r}"
            elif active is None:
                mem.bindings.append(Binding(k, v, "user_claim", CS_ACTIVE))
                origin[k] = text
                captured = f"set {k} = {v!r}"
            else:
                captured = f"reaffirm {k} = {v!r}"

        peak_pending = max(peak_pending, len(pending_batch))  # measured pre-dream

        dreamed = False
        if i % DREAM_INTERVAL == 0 and pending_batch:
            before = _pending_count(mem)
            log = dream_resolve_conflicts(mem, pending_batch, _judge_gemma)
            after = _pending_count(mem)
            dream_events.append({"turn": i, "resolved": [
                {"key": c["key"], "kind": c["kind"], "verdict": c["verdict"], "res": c["resolution"]}
                for c in log]})
            if verbose:
                print(f"   ~~~ DREAM @turn {i}: pending {before} -> {after} | " +
                      "; ".join(f"{c['key']}[{c['kind']}]={c['resolution']}" for c in log))
            pending_batch = []
            dreamed = True

        timeline.append((i, kind, _pending_count(mem), dreamed, text))
        if verbose:
            tag = {"decision": "DEC", "reversal": "REV", "op": "OP ", "chat": "CHT"}[kind]
            print(f"  t{i:>2} [{tag}] pending={_pending_count(mem)}  {text[:40]:40} | {captured or '-'}")

    return mem, timeline, dream_events, peak_pending


def _final_scorecard(mem: MemoryStore):
    active = {b.key: b.value for b in mem.bindings if b.conflict_status == CS_ACTIVE}
    needs = [(b.key, b.value) for b in mem.bindings if b.conflict_status == CS_NEEDS_CHECK]
    superseded = [(b.key, b.value) for b in mem.bindings if b.conflict_status == CS_SUPERSEDED]
    return active, needs, superseded


def main():
    print(f"Model: {MODEL}  |  dream every {DREAM_INTERVAL} turns  |  reps: {REPS}")
    print(f"Session: {len(SESSION)} turns "
          f"({sum(1 for _,k in SESSION if k=='reversal')} real reversals, "
          f"{sum(1 for _,k in SESSION if k=='op')} operations)\n")

    peaks, residual_false, all_events = [], [], []
    last_mem = None
    for rep in range(REPS):
        verbose = (rep == 0)
        if verbose:
            print("=== representative session (rep 1), turn-by-turn ===")
        mem, timeline, dream_events, peak = run_session(verbose)
        last_mem = mem
        peaks.append(peak)
        # residual false conflict = an 'op'-kind conflict still NEEDS_CHECK at end
        active, needs, superseded = _final_scorecard(mem)
        residual_false.append(len(needs))  # any standing NEEDS_CHECK at session end
        all_events.append(dream_events)

    print("\n=== final memory state (rep 1) ===")
    active, needs, superseded = _final_scorecard(last_mem)
    for k, v in sorted(active.items()):
        print(f"  ACTIVE       {k} = {v}")
    for k, v in superseded:
        print(f"  SUPERSEDED   {k} = {v}   (replaced by a reversal)")
    for k, v in needs:
        print(f"  NEEDS_CHECK  {k} = {v}   (still held after final dream)")

    print("\n" + "=" * 70)
    print(f"PEAK pending held-conflicts during session: {max(peaks)}  (per-rep: {peaks})")
    print(f"  -> proves residue ACCUMULATES between dreams (the latency window)")
    print(f"STANDING NEEDS_CHECK at session end:        {residual_false}  "
          f"(want ~0: dreams cleared the batch)")
    print("=" * 70)

    out = os.path.join(_HERE, "experiments", "out",
                       f"dream_scheduler_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"generated_at_utc": datetime.now(timezone.utc).isoformat(), "model": MODEL,
                   "dream_interval": DREAM_INTERVAL, "reps": REPS, "peaks": peaks,
                   "standing_needs_check_at_end": residual_false,
                   "dream_events_per_rep": all_events}, fh, indent=2)
    print(f"\nfull results: {out}")


if __name__ == "__main__":
    main()
