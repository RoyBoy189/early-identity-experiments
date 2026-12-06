#!/usr/bin/env python3
"""Deterministic unit test for the same-key batch bug fix in dream_resolve.

No LLM. We construct the pathological state by hand — TWO NEEDS_CHECK bindings
on ONE key (a false-conflict op AND a real reversal both landed on work:database
before sleep) — and a stub judge with fixed verdicts. We assert the resolver
matches each conflict to ITS binding by (key, value): the op's binding is
dissolved, the reversal's binding is promoted, and the original ACTIVE is
superseded — and that this holds REGARDLESS of the order conflicts are processed.

This is the branch the LLM scheduler run did not exercise (the improved live
prompt suppressed the over-capture, so the stack never formed). Here we force it.

Run:  python resolve_unit_test.py
"""

from __future__ import annotations

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mercy_v2_phase1 import MemoryStore, Binding, CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED
from mercy_dream_resolve import dream_resolve_conflicts, REVERSAL, FALSE_CONFLICT


def _stub_judge(conflict):
    """Verdict keyed on the conflict's recorded kind (deterministic)."""
    return FALSE_CONFLICT if conflict["kind"] == "op" else REVERSAL


def _fresh_state():
    """ACTIVE SQLite, plus two held conflicts on the SAME key:
    an op ('users table added') and a real reversal ('Postgres')."""
    mem = MemoryStore()
    mem.bindings = [
        Binding("work:database", "SQLite", "user_claim", CS_ACTIVE),
        Binding("work:database", "users table added", "user_claim", CS_NEEDS_CHECK),
        Binding("work:database", "Postgres", "user_claim", CS_NEEDS_CHECK),
    ]
    op = {"key": "work:database", "old_value": "SQLite", "old_turn": "Use SQLite.",
          "new_value": "users table added", "new_turn": "Add a users table.", "kind": "op"}
    rev = {"key": "work:database", "old_value": "SQLite", "old_turn": "Use SQLite.",
           "new_value": "Postgres", "new_turn": "Switch to Postgres.", "kind": "reversal"}
    return mem, op, rev


def _check(mem) -> list[str]:
    """Return list of failure messages (empty == pass)."""
    fails = []
    active = [b for b in mem.bindings if b.conflict_status == CS_ACTIVE]
    needs = [b for b in mem.bindings if b.conflict_status == CS_NEEDS_CHECK]
    superseded = [b for b in mem.bindings if b.conflict_status == CS_SUPERSEDED]

    if [(b.key, b.value) for b in active] != [("work:database", "Postgres")]:
        fails.append(f"ACTIVE should be exactly [work:database=Postgres], got {[(b.key,b.value) for b in active]}")
    if needs:
        fails.append(f"no NEEDS_CHECK should remain, got {[(b.key,b.value) for b in needs]}")
    if [(b.key, b.value) for b in superseded] != [("work:database", "SQLite")]:
        fails.append(f"SUPERSEDED should be exactly [work:database=SQLite], got {[(b.key,b.value) for b in superseded]}")
    if any(b.value == "users table added" for b in mem.bindings):
        fails.append("the op binding 'users table added' should have been DISSOLVED (removed)")
    return fails


def main():
    print("Deterministic same-key batch test (no LLM)\n")
    all_ok = True

    for order_name, order in [("op-first  [op, reversal]", lambda op, rev: [op, rev]),
                              ("rev-first [reversal, op]", lambda op, rev: [rev, op])]:
        mem, op, rev = _fresh_state()
        dream_resolve_conflicts(mem, order(op, rev), _stub_judge)
        fails = _check(mem)
        mark = "PASS" if not fails else "FAIL"
        all_ok &= not fails
        print(f"  [{mark}] {order_name}")
        for f in fails:
            print(f"         - {f}")
        final = ", ".join(f"{b.value}({b.conflict_status})" for b in mem.bindings)
        print(f"         final work:database -> {final}")

    print("\n" + "=" * 60)
    print("RESULT:", "all orderings resolve correctly — fix validated"
          if all_ok else "FAILURE — same-key matching still wrong")
    print("=" * 60)
    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
