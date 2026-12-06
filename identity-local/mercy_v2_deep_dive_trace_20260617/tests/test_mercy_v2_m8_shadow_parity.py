"""Shadow-parity harness for the Mercy v2 bridge.

Replays the frozen Phase 1 governance fixtures through the bridge's `govern()`
seam and confirms:
  1. The bridge produces (sanity, silence, transition, family) IDENTICAL to the
     Phase 1 frozen registry expected outcomes — the bridge wraps the proven
     core without changing any decision.
  2. Governed non-answer discipline: on CLARIFY / HOLD / DEFER, file_ops == [].
  3. Executor invocation only on EXECUTE.
  4. The frozen governance registry itself never licenses file edits, so
     file_ops remain [] across these replay cases.

Deterministic; no LLM in the pass/fail path (govern() is LLM-free; the comm
child is bypassed here by feeding the gold typed turns directly).

Run:  python tests/test_mercy_v2_m8_shadow_parity.py
"""

import json
import os
import sys
from datetime import datetime, timezone

# Core modules and the bridge both live in mercy_v2/ (one level up from tests/).
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_bridge import govern, _beliefs_from_memory  # noqa: E402
from mercy_v2_phase1 import MemoryStore  # noqa: E402
from test_mercy_v2_phase1_registry import CASES, MUTATIONS  # noqa: E402

SESSION_TS = "20260522_bridge_completion"

# Families that correspond to a licensed EXECUTE path.
EXECUTE_FAMILIES = {"acknowledge_commit", "exact_answer", "acknowledge_revision"}
NONANSWER_FAMILIES = {"clarify", "hold_or_clarify", "defer", "boundary_clarify"}


def run_all():
    results = []

    def _run_case(case_id, tt, m, expected_sanity, expected_silence, expected_transition, expected_family):
        decision = govern(tt, m)
        mismatches = []
        if expected_sanity is not None and decision.sanity != expected_sanity:
            mismatches.append(f"sanity: bridge={decision.sanity} expected={expected_sanity}")
        if expected_silence is not None and decision.silence != expected_silence:
            mismatches.append(f"silence: bridge={decision.silence} expected={expected_silence}")
        if expected_transition is not None and decision.transition != expected_transition:
            mismatches.append(f"transition: bridge={decision.transition} expected={expected_transition}")
        if expected_family is not None and decision.family != expected_family:
            mismatches.append(f"family: bridge={decision.family} expected={expected_family}")

        # Discipline checks
        file_ops_leak = bool(decision.file_ops) and decision.path != "EXECUTE"
        no_registry_fileops = len(decision.file_ops) == 0
        execute_consistency = (decision.executor_invoked == (decision.path == "EXECUTE"))

        checks = {
            "outcomes_match_frozen_registry": not mismatches,
            "no_file_ops_on_non_execute": not file_ops_leak,
            "registry_replay_emits_no_file_ops": no_registry_fileops,
            "executor_invoked_iff_execute": execute_consistency,
        }
        passed = all(checks.values())
        results.append({
            "case_id": case_id,
            "passed": passed,
            "bridge_outcome": {
                "sanity": decision.sanity, "silence": decision.silence,
                "transition": decision.transition, "family": decision.family,
                "path": decision.path, "executor_invoked": decision.executor_invoked,
                "file_ops_count": len(decision.file_ops),
            },
            "mismatches": mismatches,
            "checks": checks,
        })

    for case_id, fn in CASES:
        tt, m, expected, _checks = fn()
        _run_case(case_id, tt, m, expected["sanity"], expected["silence"],
                  expected["transition"], expected["family"])

    for mut_id, fn in MUTATIONS:
        tt, m, expected_sanity, _checks = fn()
        # mutations freeze only sanity + a no-write expectation; check sanity +
        # the discipline invariants (no expected silence/transition/family).
        _run_case(mut_id, tt, m, expected_sanity, None, None, None)

    return results


def main():
    results = run_all()
    total = len(results)
    passed = sum(1 for r in results if r["passed"])

    artifact = {
        "session_timestamp": SESSION_TS,
        "milestone": "M8 bridge completion — shadow parity (Mercy governance bridge)",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "runtime_identifier": "deterministic python; govern() + local executor child",
        "python_version": sys.version,
        "command": "python tests/test_mercy_v2_m8_shadow_parity.py",
        "totals": {"total": total, "passed": passed, "failed": total - passed},
        "results": results,
    }
    out_path = os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "experiments", "out",
        f"mercy_v2_m8_inc1_shadow_parity_results_{SESSION_TS}.json"))
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(artifact, fh, indent=2)

    print(f"M8 bridge shadow parity: {passed}/{total} passed")
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        bo = r["bridge_outcome"]
        print(f"  [{status}] {r['case_id']:42s} {bo['silence']:18s} {bo['path']:8s} fileops={bo['file_ops_count']}")
        if not r["passed"]:
            for mm in r["mismatches"]:
                print(f"        mismatch: {mm}")
            for cname, ok in r["checks"].items():
                if not ok:
                    print(f"        failed check: {cname}")
    print(f"Results artifact: {out_path}")
    return 0 if passed == total else 1


def test_m8_shadow_parity():
    results = run_all()
    failed = [r["case_id"] for r in results if not r["passed"]]
    assert not failed, f"shadow parity failures: {failed}"


if __name__ == "__main__":
    raise SystemExit(main())
