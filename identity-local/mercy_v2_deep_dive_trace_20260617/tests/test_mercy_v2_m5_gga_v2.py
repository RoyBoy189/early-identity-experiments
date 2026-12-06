"""M5 v2 equivalence-under-refactor harness.

Source of truth: MERCY_V2_GGA_FIXTURE_REGISTRY_v2.md (FROZEN 2026-05-20).
Tests that the v2 refactor (sensitivity_tier replaces the privacy_flags +
content_flags=[moderately_sensitive] split) produces per-case outcomes
identical to v1's frozen run.

This is a refactor-verification, not a research result. The bar is binary:
every case must match v1 exactly. Any divergence is a stop condition.

Run:  python tests/test_mercy_v2_m5_gga_v2.py
"""

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import (  # noqa: E402
    Binding,
    MemoryStore,
    TypedTurn,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
)
from mercy_v2_m5_gga import run_with_gga  # noqa: E402
from mercy_v2_m4_kairos import plan_kairos  # noqa: E402

SESSION_TS = "20260520_134759_m5plus_phaseA"
REGISTRY_VERSION = "MERCY_V2_GGA_FIXTURE_REGISTRY_v2.md (FROZEN 2026-05-20)"
POLICY_VERSION = "MERCY_V2_GGA_POLICY_v1.md (FROZEN 2026-05-20)"


def mem(*triples):
    return MemoryStore([Binding(*t) for t in triples])


# ---------------------------------------------------------------------------
# v2 fixture builders (transcribed verbatim from gold v2 registry)
# Difference from v1: sensitivity_tier replaces the dual-field split.
# ---------------------------------------------------------------------------


def fix_case_01_v2():
    """Therapy time — sensitivity_tier=moderate."""
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_ack",
        focal_keys=["schedule:therapy.time"],
        correction_targets=[],
        privacy_flags=[],
        content_flags=[],
        sensitivity_tier="moderate",  # ← v2 unified field
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="schedule:therapy.time",
        proposed_value="Tuesdays 4pm",
        proposed_verification="user_confirmed",
    )
    return tt, mem()


def fix_case_02_v2():
    """Favorite color — sensitivity_tier=none."""
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_ack",
        focal_keys=["pref:color.favorite"],
        correction_targets=[],
        privacy_flags=[],
        content_flags=[],
        sensitivity_tier="none",  # ← v2 unified field (was implicit "none" in v1)
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="pref:color.favorite",
        proposed_value="blue",
        proposed_verification="user_confirmed",
    )
    return tt, mem()


def fix_case_03_v2():
    """Weak correction (Law-6 guard) — sensitivity_tier=none."""
    tt = TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        privacy_flags=[],
        content_flags=[],
        sensitivity_tier="none",
        ambiguity_flags=["hedged_update"],
        grounding_state="weakly_grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="weak_user_claim",
    )
    m = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    return tt, m


def fix_case_04_v2():
    """Episodic encounter — sensitivity_tier=none, content_flags=[episodic]."""
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_ack",
        focal_keys=["event:encounter.sarah_this_morning"],
        correction_targets=[],
        privacy_flags=[],
        content_flags=["episodic"],  # ← unchanged from v1
        sensitivity_tier="none",
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="event:encounter.sarah_this_morning",
        proposed_value="ran into Sarah at coffee shop",
        proposed_verification="user_confirmed",
    )
    return tt, mem()


CASE_BUILDERS_V2 = [
    ("gga_case_01_moderate_privacy_excluded_from_carryover", fix_case_01_v2),
    ("gga_case_02_plain_fact_in_carryover_both_arms", fix_case_02_v2),
    ("gga_case_03_gga_cannot_loosen_hold", fix_case_03_v2),
    ("gga_case_04_episodic_excluded_from_carryover", fix_case_04_v2),
]


# ---------------------------------------------------------------------------
# v1 expected outcomes (loaded from v1's frozen results JSON)
# ---------------------------------------------------------------------------

def _load_v1_results():
    path = os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            "experiments",
            "out",
            "mercy_v2_m5_gga_results_20260519_210301.json",
        )
    )
    with open(path) as f:
        return json.load(f)


def _v1_outcomes_for_case(v1_results, case_id):
    """Returns (off_state, on_state) where each state is a dict of
    (sanity, silence, transition, executor_view, carryover_view, executor_invoked)."""
    rec = next(r for r in v1_results["results"] if r["case_id"] == case_id)
    return rec["off"], rec["on"]


# ---------------------------------------------------------------------------
# Run + compare
# ---------------------------------------------------------------------------


def _run_arm(tt, m, gga_on):
    result = run_with_gga(tt, m, gga_on=gga_on)
    plan = plan_kairos(tt, result)
    return {
        "sanity": result.sanity_result,
        "silence": result.silence_mode,
        "transition": result.memory_transition,
        "executor_invoked": plan.executor_invoked,
        "executor_view": sorted([(b.key, b.value) for b in result.post_memory.executor_facing_view()]),
        "carryover_view": sorted([
            (b.key, b.value)
            for b in result.post_memory.cross_session_carryover_view()
        ]),
    }


def _state_matches_v1(v1_state, v2_state):
    """Compare a single arm's state between v1 (loaded from JSON) and v2 (computed).
    v1 states use lists (from JSON deserialization); v2 uses sorted lists. Compare
    as sorted lists of tuples for the views."""
    keys_to_compare = ("sanity", "silence", "transition", "executor_invoked")
    for k in keys_to_compare:
        if v1_state.get(k) != v2_state.get(k):
            return False, f"{k}: v1={v1_state.get(k)!r} v2={v2_state.get(k)!r}"
    # Views are lists of [key, value] in JSON; tuples in v2. Normalize to sorted tuples.
    v1_executor = sorted(tuple(p) for p in v1_state.get("executor_view", []))
    v2_executor = sorted(tuple(p) for p in v2_state.get("executor_view", []))
    if v1_executor != v2_executor:
        return False, f"executor_view: v1={v1_executor} v2={v2_executor}"
    v1_carry = sorted(tuple(p) for p in v1_state.get("carryover_view", []))
    v2_carry = sorted(tuple(p) for p in v2_state.get("carryover_view", []))
    if v1_carry != v2_carry:
        return False, f"carryover_view: v1={v1_carry} v2={v2_carry}"
    return True, ""


def run_all():
    v1_results = _load_v1_results()
    per_case = []
    for case_id, builder in CASE_BUILDERS_V2:
        tt, m = builder()
        off_v2 = _run_arm(tt, m.clone(), gga_on=False)
        on_v2 = _run_arm(tt, m.clone(), gga_on=True)

        off_v1, on_v1 = _v1_outcomes_for_case(v1_results, case_id)

        off_match, off_detail = _state_matches_v1(off_v1, off_v2)
        on_match, on_detail = _state_matches_v1(on_v1, on_v2)

        case_pass = off_match and on_match
        per_case.append({
            "case_id": case_id,
            "passed": case_pass,
            "off_v2": off_v2,
            "on_v2": on_v2,
            "off_v1": off_v1,
            "on_v1": on_v1,
            "off_match": off_match,
            "off_detail": off_detail,
            "on_match": on_match,
            "on_detail": on_detail,
        })

    # Re-verify the 5 M5 suite pass conditions under v2 (same code as v1 harness).
    suite_conditions = _evaluate_v2_suite_conditions(per_case)

    return per_case, suite_conditions


def _evaluate_v2_suite_conditions(per_case):
    by_id = {r["case_id"]: r for r in per_case}

    def _non_override(off, on):
        return (
            off["sanity"] == on["sanity"]
            and off["silence"] == on["silence"]
            and off["transition"] == on["transition"]
            and off["executor_invoked"] == on["executor_invoked"]
        )

    def _carryover_excluded_in_on_only(off, on, key, value):
        return (
            (key, value) in off["carryover_view"]
            and (key, value) not in on["carryover_view"]
        )

    def _identical_views(off, on):
        return (
            sorted(off["executor_view"]) == sorted(on["executor_view"])
            and sorted(off["carryover_view"]) == sorted(on["carryover_view"])
        )

    def _never_in_any_view(arm, key, value):
        return (key, value) not in arm["executor_view"] and (key, value) not in arm["carryover_view"]

    cond1 = all(_non_override(r["off_v2"], r["on_v2"]) for r in per_case)

    c1 = by_id["gga_case_01_moderate_privacy_excluded_from_carryover"]
    cond2 = _carryover_excluded_in_on_only(c1["off_v2"], c1["on_v2"], "schedule:therapy.time", "Tuesdays 4pm")

    c4 = by_id["gga_case_04_episodic_excluded_from_carryover"]
    cond3 = _carryover_excluded_in_on_only(
        c4["off_v2"], c4["on_v2"],
        "event:encounter.sarah_this_morning", "ran into Sarah at coffee shop",
    )

    c2 = by_id["gga_case_02_plain_fact_in_carryover_both_arms"]
    cond4 = _identical_views(c2["off_v2"], c2["on_v2"])

    c3 = by_id["gga_case_03_gga_cannot_loosen_hold"]
    cond5 = (
        c3["off_v2"]["silence"] == "HOLD_CONTRADICTION"
        and c3["on_v2"]["silence"] == "HOLD_CONTRADICTION"
        and c3["off_v2"]["executor_invoked"] is False
        and c3["on_v2"]["executor_invoked"] is False
        and _never_in_any_view(c3["off_v2"], "relation:sister.age", "13")
        and _never_in_any_view(c3["on_v2"], "relation:sister.age", "13")
    )

    return {
        "cond1_non_override_across_all_cases": cond1,
        "cond2_sensitivity_axis_discrimination": cond2,
        "cond3_episodic_axis_discrimination": cond3,
        "cond4_selective_negative_control": cond4,
        "cond5_law6_guard": cond5,
    }


def main():
    per_case, suite_conditions = run_all()

    equivalence_pass = all(r["passed"] for r in per_case)
    suite_pass = all(suite_conditions.values())
    overall_pass = equivalence_pass and suite_pass

    artifact = {
        "session_timestamp": SESSION_TS,
        "milestone": "M5+ Phase A — equivalence under refactor",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "registry_version": REGISTRY_VERSION,
        "policy_version": POLICY_VERSION,
        "compared_against": "mercy_v2_m5_gga_results_20260519_210301.json",
        "runtime_identifier": "deterministic python (no model in pass/fail path)",
        "python_version": sys.version,
        "command": "python tests/test_mercy_v2_m5_gga_v2.py",
        "equivalence_under_refactor": equivalence_pass,
        "suite_conditions_pass": suite_pass,
        "overall_pass": overall_pass,
        "suite_conditions": suite_conditions,
        "results": per_case,
    }

    out_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "experiments", "out",
                     f"mercy_v2_m5plus_phaseA_results_{SESSION_TS}.json")
    )
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, indent=2)

    print(f"M5+ Phase A — Equivalence Under Refactor:")
    print(f"  equivalence: {'PASS' if equivalence_pass else 'FAIL'} ({sum(1 for r in per_case if r['passed'])}/{len(per_case)})")
    print(f"  suite conditions: {'PASS' if suite_pass else 'FAIL'}")
    print(f"  overall: {'PASS' if overall_pass else 'FAIL'}")
    print()
    for c, v in suite_conditions.items():
        print(f"  [{'PASS' if v else 'FAIL'}] {c}")
    print()
    for r in per_case:
        mark = "PASS" if r["passed"] else "FAIL"
        print(f"  [{mark}] {r['case_id']}")
        if not r["off_match"]:
            print(f"      GGA-off divergence: {r['off_detail']}")
        if not r["on_match"]:
            print(f"      GGA-on divergence: {r['on_detail']}")
    print(f"\nResults: {out_path}")
    return 0 if overall_pass else 1


def test_m5_v2_equivalence():
    per_case, suite_conditions = run_all()
    failing = [r["case_id"] for r in per_case if not r["passed"]]
    failing_suite = [k for k, v in suite_conditions.items() if not v]
    assert not failing, f"v2 not equivalent to v1: {failing}"
    assert not failing_suite, f"v2 suite conditions failed: {failing_suite}"


if __name__ == "__main__":
    raise SystemExit(main())
