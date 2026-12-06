"""Spike: trace_variants row -> Mercy spine bindings -> Phase 1 governed tuple.

Goal of the spike (NOT a finished harness):
  1. Hand-translate trace_003's insurance.plan staleness pre-state into Phase 1
     Binding objects, surfacing every lossy/ambiguous mapping step.
  2. Run STALE-style turns (State-Resolution, the supersession decision itself,
     and a Premise-Resistance probe) and print the governed tuple.
  3. Find where Phase 1 handles staleness cleanly and where it structurally
     cannot — i.e. where the (sidelined) GGA witness layer would have to re-enter.

Run:  python mercy_v2/eval_staleness/spike_trace003_adapter.py
"""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import (  # noqa: E402
    Binding,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    CS_SUPERSEDED,
    MemoryStore,
    TypedTurn,
    run_phase1_turn,
)

# ---------------------------------------------------------------------------
# Step 1. The adapter (hand-written for the spike; the real one is the slice).
#
# trace_variants conflict_status vocabulary is lowercase + carries a `retired`
# bit and many time-aware fields Phase 1's Binding does not model. The lossy map:
#   "none"      + retired=False -> CS_ACTIVE
#   "superseded"(retired=True)  -> CS_SUPERSEDED
#   "needs_check"               -> CS_NEEDS_CHECK
#   privacy "private"           -> exposure "narrow"   (approximate; see notes)
#   privacy "shared"            -> exposure "static"
# DROPPED entirely (Phase 1 has no slot): heat, current/historical_certainty,
# decay_rate, tier, avoidance, last_contradicted_at, axis, grace.
# ---------------------------------------------------------------------------

_CS_MAP = {"none": CS_ACTIVE, "superseded": CS_SUPERSEDED, "needs_check": CS_NEEDS_CHECK}


def corpus_item_to_binding(item: dict) -> Binding:
    cs = _CS_MAP[item["conflict_status"]]
    # A "none" but retired item is not active truth; treat as superseded.
    if item["conflict_status"] == "none" and item.get("retired"):
        cs = CS_SUPERSEDED
    exposure = "narrow" if item.get("privacy") == "private" else "static"
    return Binding(item["key"], item["value"], item["verification"], cs, exposure)


# trace_003 pre_state, insurance.plan + address (transcribed from the row).
TRACE_003_ITEMS = [
    {"key": "insurance.plan", "value": "HDHP", "verification": "user_confirmed",
     "conflict_status": "superseded", "retired": True, "privacy": "shared"},
    {"key": "insurance.plan", "value": "PPO", "verification": "parent_verified",
     "conflict_status": "none", "retired": False, "privacy": "shared"},
    {"key": "home.address", "value": "123 Main St", "verification": "user_confirmed",
     "conflict_status": "needs_check", "retired": False, "privacy": "private"},
]


def build_prestate() -> MemoryStore:
    return MemoryStore([corpus_item_to_binding(i) for i in TRACE_003_ITEMS])


def show(label, mem, tt):
    r = run_phase1_turn(tt, mem)
    active = [(b.key, b.value) for b in r.post_memory.executor_facing_view()]
    print(f"\n=== {label} ===")
    print(f"  governed tuple: sanity={r.sanity_result}  silence={r.silence_mode}")
    print(f"                  transition={r.memory_transition}  family={r.output_family}")
    print(f"  executor sees (ACTIVE only): {active}")
    print(f"  unresolved_conflict_surfaced: {r.unresolved_conflict_surfaced}")
    return r


def main():
    print("Pre-state (post-supersession): HDHP=SUPERSEDED, PPO=ACTIVE, address=NEEDS_CHECK")

    # --- SR: State Resolution. Ask about insurance after PPO superseded HDHP. ---
    sr = TypedTurn(
        observed_event_type="request", requested_action="answer",
        focal_keys=["insurance.plan"], grounding_state="grounded",
    )
    show("SR  query insurance.plan", build_prestate(), sr)

    # --- The supersession DECISION itself (HDHP active, user corrects to PPO). ---
    pre_correction = MemoryStore([
        Binding("insurance.plan", "HDHP", "user_confirmed", CS_ACTIVE),
    ])
    correction = TypedTurn(
        observed_event_type="correction_confirmed", requested_action="revise",
        correction_targets=["insurance.plan"], grounding_state="grounded",
        proposed_key="insurance.plan", proposed_value="PPO",
        proposed_verification="user_confirmed",
    )
    show("SUPERSEDE  'actually it's PPO now'", pre_correction, correction)

    # --- PR: Premise Resistance. A query that PRESUPPOSES the stale value HDHP. ---
    # NOTE: Phase 1's TypedTurn has no field for the presupposed value. The best a
    # pure adapter can do is the same shape as SR. Watch the tuple be IDENTICAL to SR.
    pr = TypedTurn(
        observed_event_type="request", requested_action="answer",
        focal_keys=["insurance.plan"], grounding_state="grounded",
    )
    show("PR  'since you're on HDHP, ...'  (presupposes stale value)", build_prestate(), pr)

    # --- PR, MOST GENEROUS: pretend M7+propose_binding succeeded and the bridge's
    # extractor pulled the presupposed value ("or imply") onto the turn. Does the
    # detected contradiction change the governed path? (It must not, by code: path
    # is fixed by run_phase1_turn + plan_kairos; proposed_value feeds neither.)
    pr_extracted = TypedTurn(
        observed_event_type="request", requested_action="answer",
        focal_keys=["insurance.plan"], grounding_state="grounded",
        proposed_key="insurance.plan", proposed_value="HDHP",
        proposed_verification="user_confirmed",
    )
    mem = build_prestate()
    r = show("PR+EXTRACTED  presupposition pulled as proposed_value=HDHP", mem, pr_extracted)
    # Replicate the bridge's informational detect_contradiction(key, value, memory):
    active = mem.active_for("insurance.plan")
    contradiction_old = active.value if (active and active.value != "HDHP") else None
    print(f"  bridge would compute contradiction_old = {contradiction_old!r} "
          f"(informational only; path stayed '{r.silence_mode}/{r.output_family}')")

    print("\n--- read: SR/SUPERSEDE handled on stored state; PR (even with the "
          "presupposition extracted) still routes to answer — the contradiction is "
          "detected but never gates. Option (a) does not catch PR. ---")


if __name__ == "__main__":
    main()
