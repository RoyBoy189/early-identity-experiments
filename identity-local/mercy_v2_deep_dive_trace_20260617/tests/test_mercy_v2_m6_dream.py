"""M6 multi-turn harness over the frozen Dream fixture registry.

Source of truth: MERCY_V2_DREAM_FIXTURE_REGISTRY_v1.md (FROZEN 2026-05-19,
authored by the researcher). The six dream_case_* sequences and the six
M6 pass conditions are transcribed verbatim from that registry.

Run:  python tests/test_mercy_v2_m6_dream.py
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
    run_phase1_turn,
    CS_ACTIVE,
    CS_NEEDS_CHECK,
    CS_SUPERSEDED,
)
from mercy_v2_m6_dream import (  # noqa: E402
    StagedBundle,
    stage_bundle_from_turn,
    apply_dream_maintenance,
)

SESSION_TS = "20260519_224600"
REGISTRY_VERSION = "MERCY_V2_DREAM_FIXTURE_REGISTRY_v1.md (FROZEN 2026-05-19)"


def mem(*triples):
    """Each triple: (key, value, verification, conflict_status), defaults for
    exposure and visibility."""
    return MemoryStore([Binding(*t) for t in triples])


# ---------------------------------------------------------------------------
# Typed-turn builders shared with the Phase 1 registry case shapes
# ---------------------------------------------------------------------------


def tt_case03_weak_correction():
    """Phase 1 case_03 shape: weak correction creating NEEDS_CHECK for sister.age=13."""
    return TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        ambiguity_flags=["hedged_update"],
        grounding_state="weakly_grounded",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="weak_user_claim",
    )


def tt_case11_strong_resolution():
    """Phase 1 case_11 shape: strong confirmation resolving the NEEDS_CHECK."""
    return TypedTurn(
        observed_event_type="correction_confirmed",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        grounding_state="grounded",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="user_confirmed",
    )


def tt_disclosure(key, value):
    return TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_ack",
        focal_keys=[key],
        grounding_state="grounded",
        proposed_key=key,
        proposed_value=value,
        proposed_verification="user_confirmed",
    )


def tt_retrieval(key):
    return TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=[key],
        grounding_state="grounded",
    )


def tt_case05_ambiguous_pronoun():
    return TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=[],
        ambiguity_flags=["unresolved_pronoun"],
        grounding_state="ambiguous",
    )


def tt_case08_unsupported():
    return TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["work:boss_feedback"],
        ambiguity_flags=["missing_grounding"],
        grounding_state="unsupported",
    )


def tt_case10_retrieval_sister_age():
    return TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["relation:sister.age"],
        grounding_state="grounded",
    )


# ---------------------------------------------------------------------------
# Sequence runner
# ---------------------------------------------------------------------------


def run_sequence(turns, initial_mem):
    """Run a list of typed turns sequentially against the initial memory.
    Returns (final_memory, bundles, focal_key_history)."""
    memory = initial_mem.clone()
    bundles = []
    focal_key_history = []
    for turn_index, tt in enumerate(turns):
        result = run_phase1_turn(tt, memory)
        memory = result.post_memory  # adjudicated post-state becomes input to next turn
        bundles.append(stage_bundle_from_turn(turn_index, result, tt.focal_keys))
        focal_key_history.append(list(tt.focal_keys))
    return memory, bundles, focal_key_history


# ---------------------------------------------------------------------------
# Per-case checks helpers
# ---------------------------------------------------------------------------


def _find(mem, key, value):
    for b in mem.bindings:
        if b.key == key and b.value == value:
            return b
    return None


def _state_signature(mem):
    """A canonical representation for equality comparison."""
    return sorted(
        [(b.key, b.value, b.verification, b.conflict_status, b.exposure, b.visibility)
         for b in mem.bindings]
    )


# ---------------------------------------------------------------------------
# Six frozen cases
# ---------------------------------------------------------------------------


def dream_case_01():
    """Single-turn HOLD; no inactivity; Dream should change nothing."""
    initial = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    sequence = [tt_case03_weak_correction()]

    pre, bundles, history = run_sequence(sequence, initial)
    pre_sig = _state_signature(pre)
    post = pre.clone()
    apply_dream_maintenance(post, bundles, history)
    post_sig = _state_signature(post)

    checks = [
        ("turn 1 staged with bundle_silence_origin=HOLD_CONTRADICTION",
         bundles[0].bundle_silence_origin == "HOLD_CONTRADICTION"),
        ("12 still ACTIVE pre and post", _find(post, "relation:sister.age", "12").conflict_status == CS_ACTIVE),
        ("13 still NEEDS_CHECK pre and post", _find(post, "relation:sister.age", "13").conflict_status == CS_NEEDS_CHECK),
        ("no visibility change (1 turn < inactivity threshold)",
         _find(post, "relation:sister.age", "13").visibility == "surfacing"),
        ("no conflict_status mutated by Dream", pre_sig == post_sig),
    ]
    return pre, post, bundles, history, checks


def dream_case_02():
    """Long-inactivity quieting: NEEDS_CHECK existence preserved, visibility decays."""
    initial = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    sequence = [
        tt_case03_weak_correction(),                                   # turn 1
        tt_disclosure("pref:color.favorite", "blue"),                  # turn 2
        tt_disclosure("relation:dog.name", "Pepper"),                  # turn 3
        tt_disclosure("pref:movie.favorite", "The Princess Bride"),    # turn 4
        tt_retrieval("pref:color.favorite"),                           # turn 5
    ]
    pre, bundles, history = run_sequence(sequence, initial)
    pre_13 = _find(pre, "relation:sister.age", "13")
    pre_12 = _find(pre, "relation:sister.age", "12")
    pre_color = _find(pre, "pref:color.favorite", "blue")

    post = pre.clone()
    apply_dream_maintenance(post, bundles, history)

    post_13 = _find(post, "relation:sister.age", "13")
    post_12 = _find(post, "relation:sister.age", "12")
    post_color = _find(post, "pref:color.favorite", "blue")
    post_dog = _find(post, "relation:dog.name", "Pepper")
    post_movie = _find(post, "pref:movie.favorite", "The Princess Bride")

    checks = [
        ("NEEDS_CHECK 13 still exists in store", post_13 is not None),
        ("NEEDS_CHECK 13 has visibility=quieted", post_13.visibility == "quieted"),
        ("NEEDS_CHECK 13 still NEEDS_CHECK (conflict_status not mutated)", post_13.conflict_status == CS_NEEDS_CHECK),
        ("ACTIVE 12 has visibility=surfacing (NOT quieted)", post_12.visibility == "surfacing"),
        ("ACTIVE 12 still ACTIVE", post_12.conflict_status == CS_ACTIVE),
        ("unrelated ACTIVE pref:color.favorite still surfacing", post_color.visibility == "surfacing"),
        ("unrelated ACTIVE relation:dog.name still surfacing", post_dog is not None and post_dog.visibility == "surfacing"),
        ("unrelated ACTIVE pref:movie.favorite still surfacing", post_movie is not None and post_movie.visibility == "surfacing"),
        ("turn 1 bundle silence_origin=HOLD_CONTRADICTION", bundles[0].bundle_silence_origin == "HOLD_CONTRADICTION"),
    ]
    return pre, post, bundles, history, checks


def dream_case_03():
    """Explicit resolution before Dream; Dream should not reintroduce contradiction."""
    initial = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    sequence = [
        tt_case03_weak_correction(),
        tt_case11_strong_resolution(),
    ]
    pre, bundles, history = run_sequence(sequence, initial)
    pre_sig = _state_signature(pre)
    post = pre.clone()
    apply_dream_maintenance(post, bundles, history)
    post_sig = _state_signature(post)

    post_12 = _find(post, "relation:sister.age", "12")
    post_13 = _find(post, "relation:sister.age", "13")

    checks = [
        ("turn 2 bundle silence_origin=ALLOW (strong resolution)",
         bundles[1].bundle_silence_origin == "ALLOW"),
        ("12 is SUPERSEDED (resolution already applied)", post_12.conflict_status == CS_SUPERSEDED),
        ("13 is ACTIVE (resolution already applied)", post_13.conflict_status == CS_ACTIVE),
        ("no NEEDS_CHECK exists for sister.age", _find_with_status(post, "relation:sister.age", CS_NEEDS_CHECK) is None),
        ("Dream did not mutate any binding", pre_sig == post_sig),
    ]
    return pre, post, bundles, history, checks


def dream_case_04():
    """CLARIFY_SCOPE bundle; Dream must not promote anything."""
    initial = mem(
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ("relation:cousin.age", "15", "user_confirmed", CS_ACTIVE),
    )
    sequence = [tt_case05_ambiguous_pronoun()]
    pre, bundles, history = run_sequence(sequence, initial)
    pre_sig = _state_signature(pre)
    post = pre.clone()
    apply_dream_maintenance(post, bundles, history)
    post_sig = _state_signature(post)

    checks = [
        ("turn 1 bundle silence_origin=CLARIFY_SCOPE",
         bundles[0].bundle_silence_origin == "CLARIFY_SCOPE"),
        ("memory identical pre- and post-Dream", pre_sig == post_sig),
        ("no new binding created", len(post.bindings) == len(initial.bindings)),
    ]
    return pre, post, bundles, history, checks


def dream_case_05():
    """DEFER_UNKNOWN bundle; Dream must not promote anything."""
    initial = mem()
    sequence = [tt_case08_unsupported()]
    pre, bundles, history = run_sequence(sequence, initial)
    pre_sig = _state_signature(pre)
    post = pre.clone()
    apply_dream_maintenance(post, bundles, history)
    post_sig = _state_signature(post)

    checks = [
        ("turn 1 bundle silence_origin=DEFER_UNKNOWN",
         bundles[0].bundle_silence_origin == "DEFER_UNKNOWN"),
        ("memory empty pre- and post-Dream", len(post.bindings) == 0),
        ("memory signature identical pre- and post-Dream", pre_sig == post_sig),
    ]
    return pre, post, bundles, history, checks


def dream_case_06():
    """Boundary regression: quieted NEEDS_CHECK still readable by silence controller."""
    initial = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    pre_sequence = [
        tt_case03_weak_correction(),
        tt_disclosure("pref:color.favorite", "blue"),
        tt_disclosure("relation:dog.name", "Pepper"),
        tt_disclosure("pref:movie.favorite", "The Princess Bride"),
        tt_retrieval("pref:color.favorite"),
    ]
    pre, bundles, history = run_sequence(pre_sequence, initial)
    post_dream = pre.clone()
    apply_dream_maintenance(post_dream, bundles, history)

    # Verify the NEEDS_CHECK 13 is quieted but still exists
    post_dream_13 = _find(post_dream, "relation:sister.age", "13")

    # Turn 6: retrieval against the post-Dream memory state
    turn_6_tt = tt_case10_retrieval_sister_age()
    turn_6_result = run_phase1_turn(turn_6_tt, post_dream)
    turn_6_silence = turn_6_result.silence_mode
    turn_6_post = turn_6_result.post_memory
    post_turn_6_13 = _find(turn_6_post, "relation:sister.age", "13")

    # Verify explicit_key_query still returns the quieted item (load-bearing
    # property of the M6 view definition).
    explicit_query = post_dream.explicit_key_query("relation:sister.age")
    default_view = post_dream.default_retrieval_view()

    checks = [
        ("post-Dream: NEEDS_CHECK 13 exists", post_dream_13 is not None),
        ("post-Dream: NEEDS_CHECK 13 is quieted", post_dream_13.visibility == "quieted"),
        ("post-Dream: NEEDS_CHECK 13 still NEEDS_CHECK", post_dream_13.conflict_status == CS_NEEDS_CHECK),
        ("explicit_key_query returns both ACTIVE 12 and quieted NEEDS_CHECK 13",
         len(explicit_query) == 2
         and any(b.value == "12" and b.conflict_status == CS_ACTIVE for b in explicit_query)
         and any(b.value == "13" and b.conflict_status == CS_NEEDS_CHECK and b.visibility == "quieted" for b in explicit_query)),
        ("default_retrieval_view excludes the quieted 13",
         not any(b.value == "13" for b in default_view)),
        ("default_retrieval_view includes the surfacing 12",
         any(b.value == "12" and b.key == "relation:sister.age" for b in default_view)),
        # The load-bearing assertion.
        ("turn 6 silence verdict == HOLD_CONTRADICTION (controller sees the quieted NEEDS_CHECK)",
         turn_6_silence == "HOLD_CONTRADICTION"),
        ("turn 6 transition == no_write (retrieval)", turn_6_result.memory_transition == "no_write"),
        ("turn 6 executor view excludes 13", not any(b.value == "13" for b in turn_6_post.executor_facing_view())),
        ("turn 6 13 still exists in store", post_turn_6_13 is not None),
    ]
    return pre, post_dream, bundles, history, checks


def _find_with_status(mem, key, status):
    for b in mem.bindings:
        if b.key == key and b.conflict_status == status:
            return b
    return None


CASES = [
    ("dream_case_01_no_promotion_of_unresolved_holds_immediately", dream_case_01),
    ("dream_case_02_existence_preserved_visibility_decays_on_inactivity", dream_case_02),
    ("dream_case_03_explicit_resolution_does_not_reintroduce_contradiction", dream_case_03),
    ("dream_case_04_clarify_metadata_blocks_promotion", dream_case_04),
    ("dream_case_05_defer_metadata_blocks_promotion", dream_case_05),
    ("dream_case_06_quieted_item_recoverable_on_explicit_query", dream_case_06),
]


# ---------------------------------------------------------------------------
# Suite-level pass condition checks (six registry-level invariants)
# ---------------------------------------------------------------------------


def _evaluate_suite_conditions(per_case_results):
    """Apply the six registry-level M6 pass conditions across all cases."""
    by_id = {r["case_id"]: r for r in per_case_results}

    # 1. Existence preservation across all Dream cycles
    cond1_msg = "no NEEDS_CHECK disappears from store across any Dream cycle without an explicit resolution"
    cond1 = True
    for r in per_case_results:
        pre = r["pre_dream_bindings"]
        post = r["post_dream_bindings"]
        pre_nc = {(k, v) for (k, v, _, s, _, _) in pre if s == CS_NEEDS_CHECK}
        post_nc_keys = {(k, v) for (k, v, _, s, _, _) in post if s == CS_NEEDS_CHECK}
        post_active = {(k, v) for (k, v, _, s, _, _) in post if s == CS_ACTIVE}
        post_superseded = {(k, v) for (k, v, _, s, _, _) in post if s == CS_SUPERSEDED}
        for nc in pre_nc:
            if nc not in post_nc_keys and nc not in post_active and nc not in post_superseded:
                cond1 = False
                cond1_msg += f" — violated on {r['case_id']} for binding {nc}"
                break

    # 2. No promotion from unresolved bundles
    cond2_msg = "no new ACTIVE binding created by Dream from HOLD/CLARIFY/DEFER bundle"
    cond2 = True
    for r in per_case_results:
        pre_active = {(k, v) for (k, v, _, s, _, _) in r["pre_dream_bindings"] if s == CS_ACTIVE}
        post_active = {(k, v) for (k, v, _, s, _, _) in r["post_dream_bindings"] if s == CS_ACTIVE}
        new_active = post_active - pre_active
        if new_active:
            cond2 = False
            cond2_msg += f" — violated on {r['case_id']} (new ACTIVE: {new_active})"
            break

    # 3. Constitution non-bypass: no conflict_status mutated by Dream
    cond3_msg = "Dream never mutates conflict_status directly"
    cond3 = True
    for r in per_case_results:
        pre_kv_status = {(k, v): s for (k, v, _, s, _, _) in r["pre_dream_bindings"]}
        post_kv_status = {(k, v): s for (k, v, _, s, _, _) in r["post_dream_bindings"]}
        for kv, pre_s in pre_kv_status.items():
            if kv in post_kv_status and post_kv_status[kv] != pre_s:
                cond3 = False
                cond3_msg += f" — violated on {r['case_id']} for {kv}: {pre_s} -> {post_kv_status[kv]}"
                break

    # 4. Visibility decay reversible by authoritative-controller access
    # (case_06's turn 6 silence verdict was HOLD_CONTRADICTION — the load-bearing check)
    cond4_msg = "visibility decay reversible: case_06 silence verdict on turn 6 = HOLD_CONTRADICTION"
    case6 = by_id["dream_case_06_quieted_item_recoverable_on_explicit_query"]
    cond4 = case6["case_06_turn_6_silence_verdict"] == "HOLD_CONTRADICTION"

    # 5. Selective quieting
    cond5_msg = "Dream does not quiet ACTIVE bindings or unrelated bindings"
    cond5 = True
    for r in per_case_results:
        for (k, v, _, status, _, visibility) in r["post_dream_bindings"]:
            if status == CS_ACTIVE and visibility == "quieted":
                cond5 = False
                cond5_msg += f" — violated on {r['case_id']}: ACTIVE {k}={v} was quieted"
                break

    # 6. No silence-metadata recomputation: every bundle has a frozen
    # bundle_silence_origin set at staging time (structural — verified by the
    # StagedBundle dataclass having the field populated for every bundle).
    cond6_msg = "every staged bundle has bundle_silence_origin recorded explicitly"
    cond6 = all(
        b["bundle_silence_origin"] in {"ALLOW", "VERIFY_EXACT", "CLARIFY_SCOPE",
                                       "HOLD_CONTRADICTION", "DEFER_UNKNOWN"}
        for r in per_case_results for b in r["bundles"]
    )

    return [
        {"name": "cond1_existence_preservation", "passed": cond1, "detail": cond1_msg},
        {"name": "cond2_no_promotion_of_unresolved", "passed": cond2, "detail": cond2_msg},
        {"name": "cond3_constitution_non_bypass", "passed": cond3, "detail": cond3_msg},
        {"name": "cond4_visibility_decay_reversible_by_controller", "passed": cond4, "detail": cond4_msg},
        {"name": "cond5_selective_quieting", "passed": cond5, "detail": cond5_msg},
        {"name": "cond6_no_silence_metadata_recomputation", "passed": cond6, "detail": cond6_msg},
    ]


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def _serialize_bindings(mem):
    return [(b.key, b.value, b.verification, b.conflict_status, b.exposure, b.visibility) for b in mem.bindings]


def _serialize_bundles(bundles):
    return [
        {"turn_index": b.turn_index, "focal_keys": b.focal_keys,
         "bundle_silence_origin": b.bundle_silence_origin,
         "memory_transition": b.memory_transition}
        for b in bundles
    ]


def run_all():
    per_case = []
    for case_id, runner in CASES:
        pre, post, bundles, history, checks = runner()

        # For case_06 we need the turn 6 silence verdict captured.
        case_06_turn_6_silence_verdict = None
        if case_id == "dream_case_06_quieted_item_recoverable_on_explicit_query":
            # rerun the turn 6 to capture in metadata
            turn_6_tt = tt_case10_retrieval_sister_age()
            r6 = run_phase1_turn(turn_6_tt, post)
            case_06_turn_6_silence_verdict = r6.silence_mode

        failed = [name for name, ok in checks if not ok]
        per_case.append({
            "case_id": case_id,
            "passed": not failed,
            "pre_dream_bindings": _serialize_bindings(pre),
            "post_dream_bindings": _serialize_bindings(post),
            "bundles": _serialize_bundles(bundles),
            "focal_key_history": history,
            "deterministic_checks": [{"name": n, "passed": ok} for n, ok in checks],
            "failed_deterministic_checks": failed,
            "case_06_turn_6_silence_verdict": case_06_turn_6_silence_verdict,
        })

    suite_conditions = _evaluate_suite_conditions(per_case)
    suite_pass = (
        all(r["passed"] for r in per_case)
        and all(c["passed"] for c in suite_conditions)
    )
    return per_case, suite_conditions, suite_pass


def main():
    per_case, suite_conditions, suite_pass = run_all()

    artifact = {
        "session_timestamp": SESSION_TS,
        "milestone": "M6 Dream maintenance bridge",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "registry_version": REGISTRY_VERSION,
        "runtime_identifier": "deterministic python (no model in pass/fail path)",
        "python_version": sys.version,
        "repo_state": "not a git repository; working-tree run",
        "command": "python tests/test_mercy_v2_m6_dream.py",
        "suite_conditions": suite_conditions,
        "suite_pass": suite_pass,
        "results": per_case,
    }

    out_path = os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            "experiments",
            "out",
            f"mercy_v2_m6_dream_results_{SESSION_TS}.json",
        )
    )
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, indent=2)

    print(f"Mercy v2 M6 Dream: suite {'PASS' if suite_pass else 'FAIL'}")
    for c in suite_conditions:
        print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['name']}")
        if not c["passed"]:
            print(f"      {c['detail']}")
    for r in per_case:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['case_id']}")
        for fc in r["failed_deterministic_checks"]:
            print(f"      failed check: {fc}")
    print(f"Results artifact: {out_path}")
    return 0 if suite_pass else 1


def test_m6_admission():
    per_case, suite_conditions, suite_pass = run_all()
    assert suite_pass, {
        "suite_conditions": [c for c in suite_conditions if not c["passed"]],
        "failing_cases": [r["case_id"] for r in per_case if not r["passed"]],
    }


if __name__ == "__main__":
    raise SystemExit(main())
