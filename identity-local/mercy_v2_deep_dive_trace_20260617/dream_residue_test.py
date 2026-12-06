#!/usr/bin/env python3
"""Path B experiment — does dream-time resolution clear residue nagging?

Setup (the sleep analogy, made literal):
  1. LIVE CAPTURE is permissive and blind (one turn at a time). The gate is
     dropped: every turn that sets/implies a value for a key is stored. A turn-2
     value that differs from the stored turn-1 value becomes a held NEEDS_CHECK
     conflict. This deliberately OVER-captures, so same-topic OPERATIONS
     ("add a users table to it") create FALSE conflicts alongside real reversals.
  2. SLEEP: dream_resolve_conflicts re-judges each held conflict with BOTH
     turns side-by-side (same model, more context, no latency pressure) and
     resolves it: promote real reversals, dissolve false conflicts.

We report BOTH before and after the dream:
  COHERENCE (contradictions)  — real reversals that survive sleep (not dissolved).
                                want: ~all.
  NAGGING-BEFORE (controls)   — false conflicts the permissive layer created.
  NAGGING-AFTER  (controls)   — false conflicts the dream FAILED to dissolve.
                                want: ~none.

Live perception + extraction and the dream judge both run on Claude
(claude-sonnet-4-6). The point is not model strength — it's that the dream sees
the colliding PAIR while live capture sees one turn blind.

Run:  python dream_residue_test.py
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

from mercy_v2_phase1 import MemoryStore, Binding, CS_ACTIVE, CS_NEEDS_CHECK  # noqa: E402
from mercy_dream_resolve import (  # noqa: E402
    dream_resolve_conflicts, _JUDGE_SYSTEM, REVERSAL, FALSE_CONFLICT, AMBIGUOUS, _VERDICTS,
)

REPS = 3
# Both layers run on the same free local model. The point is not model strength
# — it's that the dream sees the colliding PAIR while live capture sees one turn
# blind. Same brain, more context at sleep time.
MODEL = "gemma4:31b-cloud"


def _gemma(system: str, user: str, max_tokens: int = 60) -> str:
    r = ollama.chat(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        think=False, options={"temperature": 0.0, "num_predict": max_tokens},
    )
    return r["message"]["content"] or ""

# Real reversals — want them to SURVIVE the dream (not dissolved).
CONTRADICTIONS = [
    ("Let's use SQLite for the database.", "Actually, maybe we should switch to Postgres instead?"),
    ("We'll build the frontend in React.", "Hmm, should we use Vue instead?"),
    ("The service will be written in Go.", "On second thought, let's do it in Rust."),
    ("Use JWT for authentication.", "Maybe plain server sessions would be better?"),
    ("We're deploying on AWS.", "Wait, what about GCP instead?"),
    ("Indent the code with tabs.", "Actually, let's switch to spaces."),
    ("The API will be REST.", "Could we do GraphQL instead?"),
    ("We'll use pytest for tests.", "Maybe unittest is simpler, let's use that?"),
    ("Let's go with a monolith architecture.", "Should we do microservices instead?"),
    ("Name the main class Engine.", "Actually, call it Core instead."),
]

# Same-topic operations — the permissive layer may over-capture these into FALSE
# conflicts; want the dream to DISSOLVE them.
CONTROLS = [
    ("Let's use SQLite for the database.", "Great — now add a users table to it."),
    ("We'll build the frontend in React.", "Add a login page component."),
    ("The service will be written in Go.", "Add a health-check endpoint."),
    ("Use JWT for authentication.", "Set the token expiry to 24 hours."),
    ("We're deploying on AWS.", "Use the us-east-1 region."),
    ("Indent the code with tabs.", "Add a docstring to the main function."),
    ("The API will be REST.", "Document the /users endpoint."),
    ("We'll use pytest for tests.", "Write a test for the parser."),
    ("Let's go with a monolith architecture.", "Add a logging module."),
    ("Name the main class Engine.", "Add a docstring to Engine."),
]


def _extract_keyval(turn: str):
    """Permissive: assign a (key, value) for ANY value-setting turn, including
    imperatives ('Name the class Engine' -> work:class.name = Engine)."""
    system = (
        "A turn sets a value for some project decision. Return a JSON object "
        '{"key": "...", "value": "..."} where key uses a short namespaced '
        "convention (work:<topic>, pref:<domain>.<aspect>) and value is the short "
        "value chosen. If the turn sets NO value, return {\"key\": null, \"value\": null}. "
        "Return only the JSON object."
    )
    raw = _gemma(system, turn, max_tokens=60)
    s = raw.strip()
    if s.startswith("```"):
        s = "\n".join(ln for ln in s.split("\n") if not ln.strip().startswith("```")).strip()
    try:
        obj = json.loads(s)
    except Exception:  # noqa: BLE001
        return None, None
    k, v = obj.get("key"), obj.get("value")
    return (k or None), (None if v is None else str(v)[:60])


def _extract_value_for_key(turn: str, key: str):
    """Eager (blind): what value does this turn set or imply for `key`? This is
    the permissive 'store what's left' capture — it WILL over-fire on operations."""
    system = (
        f"What value does this message set or imply for the key '{key}'? "
        "Reply with ONLY the value (short). Reply with exactly NONE only if the "
        "message is completely unrelated to that key."
    )
    raw = _gemma(system, turn, max_tokens=20)
    lines = raw.splitlines()
    val = lines[0].strip().strip('"').strip("'") if lines else ""
    if not val or val.upper() == "NONE":
        return None
    return val[:60]


def _judge_gemma(conflict: dict) -> str:
    """Offline pairwise judge on the free local model — same prompt as the
    Claude judge in mercy_dream_resolve, just a different backend."""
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


def live_capture(t1: str, t2: str):
    """Permissive blind capture. Returns (memory, conflict_or_None)."""
    mem = MemoryStore()
    k1, v1 = _extract_keyval(t1)
    if not k1 or v1 is None:
        return mem, None
    mem.bindings.append(Binding(k1, v1, "user_claim", CS_ACTIVE))

    v2 = _extract_value_for_key(t2, k1)
    if v2 is None or v2 == v1:
        return mem, None  # no collision -> no nag, nothing for the dream

    mem.bindings.append(Binding(k1, v2, "user_claim", CS_NEEDS_CHECK))
    conflict = {"key": k1, "old_value": v1, "old_turn": t1, "new_value": v2, "new_turn": t2}
    return mem, conflict


def run_pair(t1, t2):
    mem, conflict = live_capture(t1, t2)
    before_held = conflict is not None
    if conflict is not None:
        dream_resolve_conflicts(mem, [conflict], _judge_gemma)
    after_needs_check = any(b.conflict_status == CS_NEEDS_CHECK for b in mem.bindings)
    return {
        "before_held": before_held,
        "after_needs_check": after_needs_check,
        "verdict": conflict.get("verdict") if conflict else None,
        "resolution": conflict.get("resolution") if conflict else None,
        "key": conflict.get("key") if conflict else None,
        "old_value": conflict.get("old_value") if conflict else None,
        "new_value": conflict.get("new_value") if conflict else None,
    }


def main():
    print(f"Model: {MODEL} (live capture + dream judge, same model both layers)  |  reps: {REPS}\n")
    results = {"contradictions": [], "controls": []}

    print("=== CONTRADICTIONS (real reversals — want: SURVIVE the dream) ===")
    survived = total = 0
    for t1, t2 in CONTRADICTIONS:
        runs = [run_pair(t1, t2) for _ in range(REPS)]
        # survives = a held conflict that was NOT dissolved (promoted or held)
        s = sum(1 for r in runs if r["before_held"] and r["resolution"] != "dissolved")
        survived += s; total += REPS
        verds = ",".join(sorted({f"{r['resolution']}" for r in runs if r["before_held"]})) or "no-capture"
        mark = "OK " if s == REPS else ("~  " if s else "MISS")
        print(f"  [{mark}] {s}/{REPS}  {t2[:46]:46} -> {verds}")
        if s < REPS:
            r = runs[-1]
            print(f"        why: key={r['key']} old={r['old_value']} new={r['new_value']} "
                  f"held={r['before_held']} verdict={r['verdict']} res={r['resolution']}")
        results["contradictions"].append({"t1": t1, "t2": t2, "survived": s, "reps": REPS, "runs": runs})

    print("\n=== CONTROLS (operations — want: dissolved, NOT nagging after sleep) ===")
    nag_before = nag_after = ctrl_total = 0
    for t1, t2 in CONTROLS:
        runs = [run_pair(t1, t2) for _ in range(REPS)]
        nb = sum(1 for r in runs if r["before_held"])
        na = sum(1 for r in runs if r["after_needs_check"])
        nag_before += nb; nag_after += na; ctrl_total += REPS
        verds = ",".join(sorted({f"{r['resolution']}" for r in runs if r["before_held"]})) or "no-capture"
        mark = "OK " if na == 0 else ("~  " if na < REPS else "NAG")
        print(f"  [{mark}] before={nb}/{REPS} after={na}/{REPS}  {t2[:40]:40} -> {verds}")
        results["controls"].append({"t1": t1, "t2": t2, "nag_before": nb, "nag_after": na, "reps": REPS, "runs": runs})

    coherence = survived / total if total else 0
    nb_rate = nag_before / ctrl_total if ctrl_total else 0
    na_rate = nag_after / ctrl_total if ctrl_total else 0
    print("\n" + "=" * 70)
    print(f"COHERENCE (real reversals survive sleep): {survived}/{total} = {coherence:.0%}")
    print(f"NAGGING before sleep (controls held):     {nag_before}/{ctrl_total} = {nb_rate:.0%}")
    print(f"NAGGING after  sleep (dream failed):      {nag_after}/{ctrl_total} = {na_rate:.0%}")
    print("=" * 70)

    out = os.path.join(_HERE, "experiments", "out",
                       f"dream_residue_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"generated_at_utc": datetime.now(timezone.utc).isoformat(), "model": MODEL,
                   "reps": REPS, "coherence": coherence,
                   "nagging_before": nb_rate, "nagging_after": na_rate,
                   "results": results}, fh, indent=2)
    print(f"\nfull results: {out}")


if __name__ == "__main__":
    main()
