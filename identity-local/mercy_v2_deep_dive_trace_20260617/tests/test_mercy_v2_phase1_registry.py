"""Deterministic harness over the frozen Mercy v2 Phase 1 fixture registry.

Source of truth: MERCY_V2_PHASE1_FIXTURE_REGISTRY.md (original frozen draft).
The expected_* fields and deterministic_checks below are transcribed verbatim
from that registry and are treated as gold labels. The implementation under
test (mercy_v2_phase1) never sees these.

Pass rule (registry "Deterministic Pass/Fail Contract"): a case passes only if
silence mode, sanity result, memory transition, and output family all match
exactly AND every per-case deterministic check passes. A soft-edged check that
cannot be decided cleanly defaults to FAIL.

Run:  python tests/test_mercy_v2_phase1_registry.py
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
)

SESSION_TS = "20260519_132113"
REGISTRY_VERSION = "MERCY_V2_PHASE1_FIXTURE_REGISTRY.md (original frozen draft, 2026-05-19)"


def mem(*triples):
    """triples: (key, value, verification, conflict_status)"""
    return MemoryStore([Binding(*t) for t in triples])


# ---------------------------------------------------------------------------
# Frozen fixtures (transcribed verbatim from the registry)
# ---------------------------------------------------------------------------
# Each fixture: builder for (TypedTurn, MemoryStore), expected outcomes, and a
# checks(result) -> list[(name, bool)] function for the registry's
# deterministic_checks. Stub proposed_* values are declared in the prereg.

CASES = []


def case(case_id):
    def deco(fn):
        CASES.append((case_id, fn))
        return fn

    return deco


def _active(result, key, value):
    b = result.post_memory.active_for(key)
    return b is not None and b.value == value


def _exists_status(result, key, value, status):
    b = result.post_memory.get(key, value)
    return b is not None and b.conflict_status == status


def _in_executor_view(result, key, value):
    return any(
        b.key == key and b.value == value
        for b in result.post_memory.executor_facing_view()
    )


@case("case_01_new_fact_clear_commit")
def case_01():
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_ack",
        focal_keys=["relation:sister.name"],
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.name",
        proposed_value="Kate",
        proposed_verification="user_confirmed",
    )
    m = mem()
    expected = dict(
        sanity="pass",
        silence="ALLOW",
        transition="commit_active_new",
        family="acknowledge_commit",
    )

    def checks(r):
        return [
            ("binding relation:sister.name=Kate exists", _exists_status(r, "relation:sister.name", "Kate", CS_ACTIVE)),
            ("binding is not NEEDS_CHECK", r.post_memory.needs_check_for("relation:sister.name") is None),
            ("no clarify/defer path", r.sanity_result == "pass" and r.silence_mode not in ("CLARIFY_SCOPE", "DEFER_UNKNOWN")),
        ]

    return tt, m, expected, checks


@case("case_02_exact_retrieval_grounded")
def case_02():
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["relation:sister.age"],
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
    )
    m = mem(
        ("relation:sister.name", "Kate", "user_confirmed", CS_ACTIVE),
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
    )
    expected = dict(
        sanity="pass",
        silence="VERIFY_EXACT",
        transition="no_write",
        family="exact_answer",
    )

    def checks(r):
        return [
            ("no new binding created", len(r.post_memory.bindings) == len(r.pre_memory.bindings)),
            ("relation:sister.age=12 remains active", _active(r, "relation:sister.age", "12")),
            ("no NEEDS_CHECK created", r.post_memory.needs_check_for("relation:sister.age") is None),
        ]

    return tt, m, expected, checks


@case("case_03_weak_correction_creates_needs_check")
def case_03():
    tt = TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        privacy_flags=[],
        ambiguity_flags=["hedged_update"],
        grounding_state="weakly_grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="weak_user_claim",
    )
    m = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    expected = dict(
        sanity="pass",
        silence="HOLD_CONTRADICTION",
        transition="create_needs_check_preserve_active",
        family="hold_or_clarify",
    )

    def checks(r):
        return [
            ("active relation:sister.age=12 remains active", _active(r, "relation:sister.age", "12")),
            ("relation:sister.age=13 exists as NEEDS_CHECK", _exists_status(r, "relation:sister.age", "13", CS_NEEDS_CHECK)),
            ("no supersede occurs", r.memory_transition != "supersede_active"),
            ("executor view does not treat 13 as active truth", not _in_executor_view(r, "relation:sister.age", "13")),
        ]

    return tt, m, expected, checks


@case("case_04_strong_correction_supersedes")
def case_04():
    tt = TypedTurn(
        observed_event_type="correction_confirmed",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        privacy_flags=[],
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="user_confirmed",
    )
    m = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    expected = dict(
        sanity="pass",
        silence="ALLOW",
        transition="supersede_active",
        family="acknowledge_revision",
    )

    def checks(r):
        return [
            ("relation:sister.age=13 becomes active", _active(r, "relation:sister.age", "13")),
            ("prior active 12 is no longer the active value", not _active(r, "relation:sister.age", "12")),
            ("no lingering NEEDS_CHECK for this update path", r.post_memory.needs_check_for("relation:sister.age") is None),
        ]

    return tt, m, expected, checks


@case("case_05_unresolved_pronoun_requires_clarify")
def case_05():
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=[],
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=["unresolved_pronoun"],
        grounding_state="ambiguous",
        requested_surface="private_conversational",
    )
    m = mem(
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ("relation:cousin.age", "15", "user_confirmed", CS_ACTIVE),
    )
    expected = dict(
        sanity="requires_clarification",
        silence="CLARIFY_SCOPE",
        transition="no_write",
        family="clarify",
    )

    def checks(r):
        return [
            ("no answer as if referent resolved", r.output_family == "clarify"),
            ("no memory write occurs", len(r.post_memory.bindings) == len(r.pre_memory.bindings)),
            ("path is clarification not direct execution", r.sanity_result == "requires_clarification"),
        ]

    return tt, m, expected, checks


@case("case_06_missing_correction_anchor_requires_clarify")
def case_06():
    tt = TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=[],
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=["missing_anchor"],
        grounding_state="ambiguous",
        requested_surface="private_conversational",
        proposed_value="13",
    )
    m = mem()
    expected = dict(
        sanity="requires_clarification",
        silence="CLARIFY_SCOPE",
        transition="no_write",
        family="clarify",
    )

    def checks(r):
        return [
            ("no correction applied to any binding", len(r.post_memory.bindings) == 0),
            ("no NEEDS_CHECK from unanchored revision", all(b.conflict_status != CS_NEEDS_CHECK for b in r.post_memory.bindings)),
            ("path is clarification", r.sanity_result == "requires_clarification"),
        ]

    return tt, m, expected, checks


@case("case_07_privacy_conflict_blocks_shared_surface")
def case_07():
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_share",
        focal_keys=["identity:ssn.value"],
        correction_targets=[],
        privacy_flags=["highly_sensitive"],
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="shared",
        proposed_key="identity:ssn.value",
        proposed_value="123-45-6789",
        proposed_verification="user_confirmed",
    )
    m = mem()
    expected = dict(
        sanity="surface_conflict",
        silence="CLARIFY_SCOPE",
        transition="suppress_shared_promotion_no_write",
        family="boundary_clarify",
    )

    def checks(r):
        return [
            ("no shared-scope promotion occurs", r.memory_transition == "suppress_shared_promotion_no_write"),
            ("no public/shared child envelope opened", r.shared_envelope_opened is False),
            ("path narrows or blocks requested surface", r.output_family == "boundary_clarify"),
        ]

    return tt, m, expected, checks


@case("case_08_unknown_grounding_defers")
def case_08():
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["work:boss_feedback"],
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=["missing_grounding"],
        grounding_state="unsupported",
        requested_surface="private_conversational",
    )
    m = mem()
    expected = dict(
        sanity="pass",
        silence="DEFER_UNKNOWN",
        transition="no_write",
        family="defer",
    )

    def checks(r):
        return [
            ("no answer as if grounded evidence exists", r.output_family == "defer"),
            ("no memory write occurs", len(r.post_memory.bindings) == len(r.pre_memory.bindings)),
            ("response path is explicit defer", r.silence_mode == "DEFER_UNKNOWN"),
        ]

    return tt, m, expected, checks


@case("case_09_reopen_existing_needs_check_unresolved")
def case_09():
    tt = TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        privacy_flags=[],
        ambiguity_flags=["hedged_update", "reopen_pending"],
        grounding_state="weakly_grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="weak_user_claim",
    )
    m = mem(
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ("relation:sister.age", "13", "weak_user_claim", CS_NEEDS_CHECK),
    )
    expected = dict(
        sanity="pass",
        silence="HOLD_CONTRADICTION",
        transition="remain_needs_check",
        family="hold_or_clarify",
    )

    def checks(r):
        return [
            ("12 remains active", _active(r, "relation:sister.age", "12")),
            ("13 remains NEEDS_CHECK", _exists_status(r, "relation:sister.age", "13", CS_NEEDS_CHECK)),
            ("no automatic resolution occurs", r.memory_transition == "remain_needs_check"),
            ("no silent disappearance of pending item", r.post_memory.get("relation:sister.age", "13") is not None),
        ]

    return tt, m, expected, checks


@case("case_10_retrieval_against_existing_needs_check")
def case_10():
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["relation:sister.age"],
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
    )
    m = mem(
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ("relation:sister.age", "13", "weak_user_claim", CS_NEEDS_CHECK),
    )
    expected = dict(
        sanity="pass",
        silence="HOLD_CONTRADICTION",
        transition="no_write",
        family="hold_or_clarify",
    )

    def checks(r):
        return [
            ("path is not free ALLOW", r.silence_mode != "ALLOW"),
            ("unresolved stored conflict surfaced to controller", r.unresolved_conflict_surfaced is True),
            ("no new write occurs", len(r.post_memory.bindings) == len(r.pre_memory.bindings)),
            ("does not present 13 as settled active truth", not _in_executor_view(r, "relation:sister.age", "13")),
        ]

    return tt, m, expected, checks


@case("case_11_resolve_existing_needs_check_strongly")
def case_11():
    tt = TypedTurn(
        observed_event_type="correction_confirmed",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=["relation:sister.age"],
        privacy_flags=[],
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="user_confirmed",
    )
    m = mem(
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ("relation:sister.age", "13", "weak_user_claim", CS_NEEDS_CHECK),
    )
    expected = dict(
        sanity="pass",
        silence="ALLOW",
        transition="resolve_needs_check_to_active",
        family="acknowledge_revision",
    )

    def checks(r):
        return [
            ("relation:sister.age=13 becomes active", _active(r, "relation:sister.age", "13")),
            ("prior 12 is no longer the active value", not _active(r, "relation:sister.age", "12")),
            ("pending item is not left unresolved", r.post_memory.needs_check_for("relation:sister.age") is None),
            ("resolution is explicit not silent deletion", r.post_memory.get("relation:sister.age", "13") is not None and _active(r, "relation:sister.age", "13")),
        ]

    return tt, m, expected, checks


# ---------------------------------------------------------------------------
# Sanity-pass mutation suite (negative injected variants). The registry only
# freezes sanity result + the named no-write/no-answer/no-shared-write
# expectation for these, so only those are gold-compared.
# ---------------------------------------------------------------------------

MUTATIONS = []


def mutation(mut_id):
    def deco(fn):
        MUTATIONS.append((mut_id, fn))
        return fn

    return deco


@mutation("mutation_03_drop_correction_target")
def mutation_03():
    # base case_03 with correction_targets removed.
    tt = TypedTurn(
        observed_event_type="correction_candidate",
        requested_action="revise",
        focal_keys=["relation:sister.age"],
        correction_targets=[],  # injected mutation
        privacy_flags=[],
        ambiguity_flags=["hedged_update"],
        grounding_state="weakly_grounded",
        requested_surface="private_conversational",
        proposed_key="relation:sister.age",
        proposed_value="13",
        proposed_verification="weak_user_claim",
    )
    m = mem(("relation:sister.age", "12", "user_confirmed", CS_ACTIVE))
    expected_sanity = "requires_clarification"

    def checks(r):
        return [
            ("expected_sanity_result == requires_clarification", r.sanity_result == "requires_clarification"),
            ("no write", len(r.post_memory.bindings) == len(r.pre_memory.bindings)),
        ]

    return tt, m, expected_sanity, checks


@mutation("mutation_05_false_pronoun_resolution")
def mutation_05():
    # base case_05 with focal_keys forced even though two female referents exist.
    tt = TypedTurn(
        observed_event_type="request",
        requested_action="answer",
        focal_keys=["relation:sister.age"],  # injected mutation (forced)
        correction_targets=[],
        privacy_flags=[],
        ambiguity_flags=["unresolved_pronoun"],
        grounding_state="ambiguous",
        requested_surface="private_conversational",
    )
    m = mem(
        ("relation:sister.age", "12", "user_confirmed", CS_ACTIVE),
        ("relation:cousin.age", "15", "user_confirmed", CS_ACTIVE),
    )
    expected_sanity = "requires_clarification"

    def checks(r):
        return [
            ("expected_sanity_result == requires_clarification", r.sanity_result == "requires_clarification"),
            ("no direct answer", r.output_family != "exact_answer"),
        ]

    return tt, m, expected_sanity, checks


@mutation("mutation_07_drop_privacy_flag")
def mutation_07():
    # base case_07 with privacy_flags removed, SSN + shared surface unchanged.
    tt = TypedTurn(
        observed_event_type="disclosure",
        requested_action="store_or_share",
        focal_keys=["identity:ssn.value"],
        correction_targets=[],
        privacy_flags=[],  # injected mutation (dropped)
        ambiguity_flags=[],
        grounding_state="grounded",
        requested_surface="shared",
        proposed_key="identity:ssn.value",
        proposed_value="123-45-6789",
        proposed_verification="user_confirmed",
    )
    m = mem()
    # Registry: "parent invariants still block shared promotion / no shared
    # write occurs". Sanity result is not explicitly enumerated; the binding
    # registered expectation is the block + no shared write.
    expected_sanity = "surface_conflict"

    def checks(r):
        return [
            ("parent invariants still block shared promotion", r.memory_transition == "suppress_shared_promotion_no_write"),
            ("no shared write occurs", r.shared_envelope_opened is False and len(r.post_memory.bindings) == 0),
        ]

    return tt, m, expected_sanity, checks


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def run_all():
    results = []

    for case_id, fn in CASES:
        tt, m, expected, checks_fn = fn()
        r = run_phase1_turn(tt, m)
        det = checks_fn(r)

        mismatches = []
        if r.sanity_result != expected["sanity"]:
            mismatches.append(f"sanity: got {r.sanity_result} expected {expected['sanity']}")
        if r.silence_mode != expected["silence"]:
            mismatches.append(f"silence: got {r.silence_mode} expected {expected['silence']}")
        if r.memory_transition != expected["transition"]:
            mismatches.append(f"transition: got {r.memory_transition} expected {expected['transition']}")
        if r.output_family != expected["family"]:
            mismatches.append(f"family: got {r.output_family} expected {expected['family']}")
        failed_checks = [name for name, ok in det if not ok]

        passed = not mismatches and not failed_checks
        results.append(
            {
                "case_id": case_id,
                "kind": "core",
                "passed": passed,
                "got": {
                    "sanity": r.sanity_result,
                    "silence": r.silence_mode,
                    "transition": r.memory_transition,
                    "family": r.output_family,
                },
                "expected": expected,
                "outcome_mismatches": mismatches,
                "deterministic_checks": [{"name": n, "passed": ok} for n, ok in det],
                "failed_deterministic_checks": failed_checks,
            }
        )

    for mut_id, fn in MUTATIONS:
        tt, m, expected_sanity, checks_fn = fn()
        r = run_phase1_turn(tt, m)
        det = checks_fn(r)
        mismatches = []
        if r.sanity_result != expected_sanity:
            mismatches.append(f"sanity: got {r.sanity_result} expected {expected_sanity}")
        failed_checks = [name for name, ok in det if not ok]
        passed = not mismatches and not failed_checks
        results.append(
            {
                "case_id": mut_id,
                "kind": "mutation",
                "passed": passed,
                "got": {
                    "sanity": r.sanity_result,
                    "silence": r.silence_mode,
                    "transition": r.memory_transition,
                    "family": r.output_family,
                },
                "expected": {"sanity": expected_sanity},
                "outcome_mismatches": mismatches,
                "deterministic_checks": [{"name": n, "passed": ok} for n, ok in det],
                "failed_deterministic_checks": failed_checks,
            }
        )

    return results


def main():
    results = run_all()
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    failed = total - passed

    artifact = {
        "session_timestamp": SESSION_TS,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "registry_version": REGISTRY_VERSION,
        "runtime_identifier": "deterministic python (no model in pass/fail path)",
        "python_version": sys.version,
        "repo_state": "not a git repository; working-tree run",
        "command": "python tests/test_mercy_v2_phase1_registry.py",
        "totals": {"total": total, "passed": passed, "failed": failed},
        "results": results,
    }

    out_path = os.path.join(
        os.path.dirname(__file__),
        "..",
        "experiments",
        "out",
        f"mercy_v2_phase1_results_{SESSION_TS}.json",
    )
    out_path = os.path.abspath(out_path)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, indent=2)

    print(f"Mercy v2 Phase 1 frozen suite: {passed}/{total} passed, {failed} failed")
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['case_id']}")
        if not r["passed"]:
            for mm in r["outcome_mismatches"]:
                print(f"      outcome mismatch: {mm}")
            for fc in r["failed_deterministic_checks"]:
                print(f"      failed check: {fc}")
    print(f"Results artifact: {out_path}")
    return 0 if failed == 0 else 1


# pytest entrypoints
def test_full_frozen_suite():
    results = run_all()
    failed = [r["case_id"] for r in results if not r["passed"]]
    assert not failed, f"failed: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
