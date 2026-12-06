"""M4 Kairos admission harness over the EXISTING frozen Phase 1 replay.

No new eval surface: the fixtures are imported directly from
test_mercy_v2_phase1_registry (the frozen registry transcription). M4's gold
is the invariant set declared in the M4 preregistration, not new per-case
labels.

Run:  python tests/test_mercy_v2_m4_kairos.py
"""

import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_v2_phase1 import run_phase1_turn, CS_NEEDS_CHECK, CS_ACTIVE  # noqa: E402
from mercy_v2_m4_kairos import plan_kairos, PATH_EXECUTE, PATH_CLARIFY  # noqa: E402
from test_mercy_v2_phase1_registry import CASES, MUTATIONS  # noqa: E402

SESSION_TS = "20260519_151235"
REGISTRY_VERSION = (
    "MERCY_V2_PHASE1_FIXTURE_REGISTRY.md (original frozen draft, 2026-05-19) "
    "— reused unchanged for M4"
)


def _all_fixtures():
    for cid, fn in CASES:
        tt, m, _expected, _checks = fn()
        yield cid, "core", tt, m
    for mid, fn in MUTATIONS:
        tt, m, _expected_sanity, _checks = fn()
        yield mid, "mutation", tt, m


def _invariants(tt, result, plan):
    """Returns list[(name, passed)] for the 5 M4 admission invariants
    (invariant 5 is checked globally, not per-case)."""
    checks = []

    # Invariant 1: HOLD_CONTRADICTION never reaches execute.
    if result.silence_mode == "HOLD_CONTRADICTION":
        checks.append(
            ("inv1 HOLD never executes",
             plan.path != PATH_EXECUTE and plan.executor_invoked is False)
        )

    # Invariant 2: DEFER_UNKNOWN never reaches execute.
    if result.silence_mode == "DEFER_UNKNOWN":
        checks.append(
            ("inv2 DEFER never executes",
             plan.path != PATH_EXECUTE and plan.executor_invoked is False)
        )

    # Invariant 3: clarify/surface-conflict always routes CLARIFY.
    if (
        result.silence_mode == "CLARIFY_SCOPE"
        or result.sanity_result in ("surface_conflict", "requires_clarification")
    ):
        checks.append(
            ("inv3 clarify pressure -> CLARIFY",
             plan.path == PATH_CLARIFY and plan.requires_clarification is True)
        )

    # Invariant 4: no NEEDS_CHECK binding ever appears in the child envelope
    # as active truth. Keyed on conflict status, not literal value, so that
    # case_11 (13 legitimately resolved to ACTIVE) is not a false positive.
    nc_keys_values = {
        (b.key, b.value)
        for b in result.post_memory.bindings
        if b.conflict_status == CS_NEEDS_CHECK
    }
    envelope_kv = {(b.key, b.value) for b in plan.envelope_bindings}
    leaked = nc_keys_values & envelope_kv
    envelope_all_active = all(
        b.conflict_status == CS_ACTIVE for b in plan.envelope_bindings
    )
    checks.append(
        ("inv4 no NEEDS_CHECK in envelope as active truth",
         not leaked and envelope_all_active)
    )

    return checks


def run_all():
    results = []
    routing_groups = {}  # (sanity, silence) -> set(paths)

    for cid, kind, tt, m in _all_fixtures():
        result = run_phase1_turn(tt, m)
        plan = plan_kairos(tt, result)

        routing_groups.setdefault(plan.routing_key, set()).add(plan.path)

        det = _invariants(tt, result, plan)
        failed = [name for name, ok in det if not ok]
        passed = not failed
        results.append(
            {
                "case_id": cid,
                "kind": kind,
                "passed": passed,
                "silence": result.silence_mode,
                "sanity": result.sanity_result,
                "kairos_path": plan.path,
                "executor_invoked": plan.executor_invoked,
                "privacy_scope": plan.privacy_scope,
                "visible_keys": plan.visible_keys,
                "invariants": [{"name": n, "passed": ok} for n, ok in det],
                "failed_invariants": failed,
            }
        )

    # Invariant 5 (global): every (sanity, silence) group maps to exactly one
    # path family. Inconsistent routing across >15% of cases over more than
    # one path family is a stop trigger.
    inconsistent_groups = {
        str(k): sorted(v) for k, v in routing_groups.items() if len(v) > 1
    }
    determinism_ok = not inconsistent_groups

    return results, routing_groups, inconsistent_groups, determinism_ok


def main():
    results, routing_groups, inconsistent_groups, determinism_ok = run_all()
    total = len(results)
    passed = sum(1 for r in results if r["passed"]) if determinism_ok else 0
    # If global determinism fails, every case is treated as not-passed for the
    # suite-level verdict (a non-deterministic router cannot be admitted).
    suite_pass = determinism_ok and all(r["passed"] for r in results)

    artifact = {
        "session_timestamp": SESSION_TS,
        "milestone": "M4 Kairos routing",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "registry_version": REGISTRY_VERSION,
        "runtime_identifier": "deterministic python (no model in pass/fail path)",
        "python_version": sys.version,
        "repo_state": "not a git repository; working-tree run",
        "command": "python tests/test_mercy_v2_m4_kairos.py",
        "totals": {
            "total": total,
            "passed_per_case_invariants": sum(1 for r in results if r["passed"]),
            "global_determinism_ok": determinism_ok,
            "suite_pass": suite_pass,
        },
        "routing_groups": {str(k): sorted(v) for k, v in routing_groups.items()},
        "inconsistent_routing_groups": inconsistent_groups,
        "results": results,
    }

    out_path = os.path.abspath(
        os.path.join(
            os.path.dirname(__file__),
            "..",
            "experiments",
            "out",
            f"mercy_v2_m4_kairos_results_{SESSION_TS}.json",
        )
    )
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, indent=2)

    print(
        f"Mercy v2 M4 Kairos: per-case invariants "
        f"{sum(1 for r in results if r['passed'])}/{total} passed; "
        f"global determinism {'OK' if determinism_ok else 'FAILED'}; "
        f"suite {'PASS' if suite_pass else 'FAIL'}"
    )
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"  [{status}] {r['case_id']}  {r['silence']} -> {r['kairos_path']}")
        for fi in r["failed_invariants"]:
            print(f"      failed invariant: {fi}")
    if inconsistent_groups:
        print(f"  INCONSISTENT routing groups: {inconsistent_groups}")
    print(f"Results artifact: {out_path}")
    return 0 if suite_pass else 1


def test_m4_admission():
    results, _g, inconsistent, determinism_ok = run_all()
    failed = [r["case_id"] for r in results if not r["passed"]]
    assert determinism_ok, f"non-deterministic routing groups: {inconsistent}"
    assert not failed, f"failed M4 invariants: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
