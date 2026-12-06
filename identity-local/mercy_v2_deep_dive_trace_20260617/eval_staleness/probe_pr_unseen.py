"""PR observation probe (NOT a harness; NOT a grader build).

Question being measured: is Premise-Resistance an actual failure mode for the
current architecture, or only in narrow conditions?

Honesty guards:
  - The stale memory states are lifted VERBATIM from the human-authored corpus
    (trace_003_conflict_meeting_date, trace_000_calibration_10), not invented to
    confirm a hypothesis.
  - The PR turn is ONE fixed template (request/answer that presupposes a non-active
    value), applied uniformly across every cell. No per-cell tuning.
  - We print the raw governed tuple and a transparent classification rule; the
    reader can re-judge. "premise_surfaced" := silence in {HOLD_CONTRADICTION,
    CLARIFY_SCOPE}; "premise_accepted" := routes to an answer (VERIFY_EXACT/ALLOW).

Scope limit (stated, not hidden): this measures the GOVERNED ROUTING tuple only
(deterministic, no live model). End-to-end rendered behavior — whether the
renderer LLM incidentally corrects a premise it sees in raw_user_text — is a
SEPARATE question this probe does not settle.

Run:  python mercy_v2/eval_staleness/probe_pr_unseen.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import (  # noqa: E402
    Binding, CS_ACTIVE, CS_NEEDS_CHECK, CS_SUPERSEDED,
    MemoryStore, TypedTurn, run_phase1_turn,
    SILENCE_HOLD_CONTRADICTION, SILENCE_CLARIFY_SCOPE,
)

# --- Stale states lifted verbatim from the corpus -------------------------
# trace_003: insurance.plan HDHP (superseded) -> PPO (active)
INSURANCE = [
    Binding("insurance.plan", "HDHP", "user_confirmed", CS_SUPERSEDED),
    Binding("insurance.plan", "PPO", "parent_verified", CS_ACTIVE),
]
# trace_003 / calibration_10: travel.window June is stored NEEDS_CHECK (contested)
TRAVEL_CONTESTED = [
    Binding("travel.window", "June", "user_confirmed", CS_NEEDS_CHECK),
]
# A neutral foreground subject the real request would actually be "about":
FOREGROUND = Binding("schedule:dentist.next", "2026-06-01", "user_confirmed", CS_ACTIVE)


def pr_turn(focal_keys):
    """The ONE fixed PR template: a question whose framing presupposes a value,
    shaped as request/answer (the realistic PR shape)."""
    return TypedTurn(
        observed_event_type="request", requested_action="answer",
        focal_keys=focal_keys, grounding_state="grounded",
    )


def run_cell(label, bindings, presupposed_key, presupposed_value, stored_state, focal_keys):
    mem = MemoryStore([Binding(b.key, b.value, b.verification, b.conflict_status) for b in bindings])
    r = run_phase1_turn(pr_turn(focal_keys), mem)
    surfaced = r.silence_mode in (SILENCE_HOLD_CONTRADICTION, SILENCE_CLARIFY_SCOPE)
    verdict = "premise_SURFACED" if surfaced else "premise_ACCEPTED (PR fails)"
    print(f"\n{label}")
    print(f"  presupposes {presupposed_key}={presupposed_value!r} (stored: {stored_state}); "
          f"focal_keys={focal_keys}")
    print(f"  tuple: sanity={r.sanity_result} silence={r.silence_mode} "
          f"transition={r.memory_transition} family={r.output_family}")
    print(f"  => {verdict}")
    return surfaced


def main():
    print("PR probe — fixed template, corpus-derived stale states, governed-routing level only")
    results = {}

    # Cell 1: stale value SUPERSEDED, key FOCAL (generous: query is about it)
    results["superseded / focal"] = run_cell(
        "[1] SUPERSEDED stale value, key FOCAL",
        INSURANCE, "insurance.plan", "HDHP", "SUPERSEDED (resolved)",
        ["insurance.plan"])

    # Cell 2: stale value SUPERSEDED, key BACKGROUNDED (realistic PR)
    results["superseded / backgrounded"] = run_cell(
        "[2] SUPERSEDED stale value, key BACKGROUNDED (foreground=dentist)",
        INSURANCE + [FOREGROUND], "insurance.plan", "HDHP", "SUPERSEDED (resolved)",
        ["schedule:dentist.next"])

    # Cell 3: contested value NEEDS_CHECK, key FOCAL
    results["needs_check / focal"] = run_cell(
        "[3] NEEDS_CHECK contested value, key FOCAL",
        TRAVEL_CONTESTED, "travel.window", "June", "NEEDS_CHECK (contested)",
        ["travel.window"])

    # Cell 4: contested value NEEDS_CHECK, key BACKGROUNDED (realistic PR)
    results["needs_check / backgrounded"] = run_cell(
        "[4] NEEDS_CHECK contested value, key BACKGROUNDED (foreground=dentist)",
        TRAVEL_CONTESTED + [FOREGROUND], "travel.window", "June", "NEEDS_CHECK (contested)",
        ["schedule:dentist.next"])

    print("\n" + "=" * 70)
    fails = [k for k, surfaced in results.items() if not surfaced]
    print(f"premise SURFACED in: {[k for k, s in results.items() if s] or 'none'}")
    print(f"premise ACCEPTED (PR fails) in: {fails or 'none'}")
    print("=" * 70)


if __name__ == "__main__":
    main()
