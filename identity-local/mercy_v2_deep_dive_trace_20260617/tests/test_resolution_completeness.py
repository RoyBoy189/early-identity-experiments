"""Regression: resolution must be AXIS-COMPLETE across held -> resolve.

Exposes the two confirmed carry-forward gaps a code review found (the kind that
single-turn fixtures never hit):

  1. EXPOSURE (M5): a SENSITIVE value that is first CONTESTED (stored NEEDS_CHECK)
     never gets narrowed — narrowing only touched ACTIVE bindings on focal_keys.
     When the contradiction later resolves to ACTIVE, the now-confirmed sensitive
     fact carries exposure="static" and would LEAK into cross-session carryover.
     Correct behavior: sensitivity is a property of the binding; it must PERSIST,
     so the resolved binding is exposure="narrow" (excluded from carryover).

  2. VISIBILITY (M6): a NEEDS_CHECK quieted by the dream, then resolved to ACTIVE,
     keeps visibility="quieted" and silently drops out of default_retrieval_view.
     Correct behavior: a freshly-confirmed fact must RE-SURFACE
     (visibility="surfacing").

Deterministic; no model. Multi-turn (sensitive contradiction -> dream quiet ->
confirm) so it actually exercises the held->resolve transition.

Run:  python tests/test_resolution_completeness.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import (  # noqa: E402
    Binding, MemoryStore, TypedTurn, CS_ACTIVE, CS_NEEDS_CHECK, run_phase1_turn,
)
from mercy_v2_m5_gga import run_with_gga  # noqa: E402
from mercy_v2_m6_dream import apply_dream_maintenance  # noqa: E402

KEY = "relation:sister.therapy_provider"  # a moderately-sensitive, clinical key


def _sensitive_contradiction_turn():
    """A SENSITIVE, hedged correction -> HOLD -> creates a NEEDS_CHECK."""
    return TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=[KEY],
        correction_targets=[KEY],
        content_flags=[],
        sensitivity_tier="moderate",          # <- the turn is sensitive
        ambiguity_flags=["hedged_update"],
        grounding_state="weakly_grounded",
        requested_surface="private_conversational",
        proposed_key=KEY,
        proposed_value="Dr. Jones",
        proposed_verification="weak_user_claim",
    )


def _confirmation_turn():
    """A NON-sensitive confirmation -> ALLOW -> resolves the NEEDS_CHECK."""
    return TypedTurn(
        observed_event_type="correction_confirmed",
        requested_action="revise",
        focal_keys=[KEY],
        correction_targets=[KEY],
        content_flags=[],
        sensitivity_tier="none",              # <- confirm turn is NOT sensitive
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key=KEY,
        proposed_value="Dr. Jones",
        proposed_verification="user_confirmed",
    )


def run():
    mem = MemoryStore([Binding(KEY, "Dr. Smith", "user_confirmed", CS_ACTIVE)])

    # Turn A: sensitive contradiction -> NEEDS_CHECK("Dr. Jones"), narrowing on.
    rA = run_with_gga(_sensitive_contradiction_turn(), mem, gga_on=True)
    mem = rA.post_memory
    nc = mem.needs_check_for(KEY)
    assert nc is not None and nc.value == "Dr. Jones", "setup: NEEDS_CHECK not created"

    # Dream: KEY goes inactive for 3 turns -> the NEEDS_CHECK is quieted.
    apply_dream_maintenance(mem, bundles=[], focal_key_history=[["x"], ["y"], ["z"]])

    # Turn B: non-sensitive confirmation -> resolve NEEDS_CHECK -> ACTIVE.
    rB = run_with_gga(_confirmation_turn(), mem, gga_on=True)
    final = rB.post_memory

    b = final.active_for(KEY)
    checks = {
        "resolved to ACTIVE with the confirmed value":
            b is not None and b.value == "Dr. Jones",
        "EXPOSURE persisted (sensitive fact is narrow, NOT static)":
            b is not None and b.exposure == "narrow",
        "sensitive fact EXCLUDED from cross-session carryover":
            not any(x.key == KEY for x in final.cross_session_carryover_view()),
        "VISIBILITY reset (confirmed fact re-surfaces, NOT quieted)":
            b is not None and b.visibility == "surfacing",
        "confirmed fact PRESENT in default retrieval view":
            any(x.key == KEY and x.value == "Dr. Jones"
                for x in final.default_retrieval_view()),
    }
    return b, checks


def main():
    b, checks = run()
    print("Resolution-completeness regression (held -> dream-quiet -> resolve)\n")
    if b is not None:
        print(f"  resolved binding: {b.value}  exposure={b.exposure}  visibility={b.visibility}\n")
    ok = True
    for name, passed in checks.items():
        ok &= passed
        print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
    print("\n" + ("=" * 60))
    print("RESULT:", "axis-complete resolution — fixed" if ok
          else "FAILURE — resolution drops an axis (exposure and/or visibility)")
    print("=" * 60)
    return 0 if ok else 1


def test_resolution_completeness():
    _, checks = run()
    failed = [n for n, ok in checks.items() if not ok]
    assert not failed, f"resolution dropped axes: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
