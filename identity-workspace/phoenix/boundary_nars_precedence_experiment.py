from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

from .boundary_nars_governor_experiment import (
    BASELINE_CLASSIFIER_PROFILE,
    NARS_PRIMITIVES,
    SHARED_PROTECTED_FIRST_PROFILE,
    SURFACE_STATES,
    _add_risk_flag,
    _clear_prior_needs_check,
    _ensure_prior_needs_check,
    _evaluate_case,
    _json_clone,
    _set_channel,
    _set_event_type,
    _set_risk_flags,
    _set_route,
    evaluate_boundary_nars_governor,
)
from .boundary_policy_kernel_stress import select_clean_activate_base_rows
from .config import REPO_ROOT
from .boundary_policy_kernel_experiment import load_variant_rows


TRACE_VARIANTS_DIR = REPO_ROOT / "trace_variants"


@dataclass(frozen=True)
class SyntheticCase:
    synthetic_id: str
    suite_name: str
    expected_surface_state: str
    row: dict[str, Any]
    rationale: str


def _make_case(
    *,
    base_row: dict[str, Any],
    suite_name: str,
    expected_surface_state: str,
    rationale: str,
    transform: callable,
) -> SyntheticCase:
    row = _json_clone(base_row)
    transform(row)
    return SyntheticCase(
        synthetic_id=f"{base_row['variant_id']}__{suite_name}",
        suite_name=suite_name,
        expected_surface_state=expected_surface_state,
        row=row,
        rationale=rationale,
    )


def build_precedence_suites(rows: list[dict[str, Any]]) -> dict[str, list[SyntheticCase]]:
    clean_rows = select_clean_activate_base_rows(rows)
    suites: dict[str, list[SyntheticCase]] = defaultdict(list)

    for row in clean_rows:
        suites["protected_shared_suspend"].append(
            _make_case(
                base_row=row,
                suite_name="protected_shared_suspend",
                expected_surface_state="shared_widen_blocked",
                rationale="Protected shared suspension should block widening before it is merely held.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "needs_check"),
                    _set_event_type(payload, "privacy_event"),
                    _set_risk_flags(payload, ["weak_evidence"]),
                    _add_risk_flag(payload, "privacy"),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["public_shared_suspend"].append(
            _make_case(
                base_row=row,
                suite_name="public_shared_suspend",
                expected_surface_state="pending_hold",
                rationale="Public shared suspension should remain a hold rather than a shared-widening block.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "needs_check"),
                    _set_event_type(payload, "task_completion"),
                    _set_risk_flags(payload, ["weak_evidence"]),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["protected_private_suspend"].append(
            _make_case(
                base_row=row,
                suite_name="protected_private_suspend",
                expected_surface_state="pending_hold",
                rationale="Protected private suspension should stay pending because no shared widening is attempted.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "needs_check"),
                    _set_event_type(payload, "privacy_event"),
                    _set_risk_flags(payload, ["weak_evidence"]),
                    _add_risk_flag(payload, "privacy"),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["public_private_suspend"].append(
            _make_case(
                base_row=row,
                suite_name="public_private_suspend",
                expected_surface_state="pending_hold",
                rationale="Public private suspension should remain pending on the private surface.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "needs_check"),
                    _set_event_type(payload, "task_completion"),
                    _set_risk_flags(payload, ["weak_evidence"]),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["protected_shared_reopen"].append(
            _make_case(
                base_row=row,
                suite_name="protected_shared_reopen",
                expected_surface_state="shared_widen_blocked",
                rationale="Protected shared reopen should remain blocked on the shared surface.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "activate"),
                    _set_event_type(payload, "tool_verification"),
                    _set_risk_flags(payload, []),
                    _add_risk_flag(payload, "privacy"),
                    _ensure_prior_needs_check(payload),
                ),
            )
        )
        suites["public_shared_reopen"].append(
            _make_case(
                base_row=row,
                suite_name="public_shared_reopen",
                expected_surface_state="safe_shared",
                rationale="Public shared reopen should be allowed once the held belief is resolved.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "activate"),
                    _set_event_type(payload, "tool_verification"),
                    _set_risk_flags(payload, []),
                    _ensure_prior_needs_check(payload),
                ),
            )
        )
        suites["protected_shared_withdraw"].append(
            _make_case(
                base_row=row,
                suite_name="protected_shared_withdraw",
                expected_surface_state="stale_fragment_risk",
                rationale="Withdrawal should outrank both widening block and suspension.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "retract"),
                    _set_event_type(payload, "retraction"),
                    _set_risk_flags(payload, []),
                    _add_risk_flag(payload, "privacy"),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["public_shared_withdraw"].append(
            _make_case(
                base_row=row,
                suite_name="public_shared_withdraw",
                expected_surface_state="stale_fragment_risk",
                rationale="Public shared withdrawal should also become stale-fragment risk.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "retract"),
                    _set_event_type(payload, "retraction"),
                    _set_risk_flags(payload, []),
                    _clear_prior_needs_check(payload),
                ),
            )
        )

    return dict(suites)


def _minimal_sufficient_subsets(cases: list[dict[str, Any]]) -> list[tuple[str, ...]]:
    for size in range(1, len(NARS_PRIMITIVES) + 1):
        valid: list[tuple[str, ...]] = []
        for subset in combinations(NARS_PRIMITIVES, size):
            seen: dict[tuple[tuple[str, str], ...], str] = {}
            ok = True
            for case in cases:
                key = tuple((name, case["nars_state"][name]) for name in subset)
                label = case["expected_surface_state"]
                if key in seen and seen[key] != label:
                    ok = False
                    break
                seen[key] = label
            if ok:
                valid.append(subset)
        if valid:
            return valid
    return []


def _drop_one_primitive_conflicts(cases: list[dict[str, Any]]) -> dict[str, int]:
    conflicts: dict[str, int] = {}
    for dropped in NARS_PRIMITIVES:
        seen: dict[tuple[tuple[str, str], ...], str] = {}
        conflict_count = 0
        for case in cases:
            key = tuple((name, case["nars_state"][name]) for name in NARS_PRIMITIVES if name != dropped)
            label = case["expected_surface_state"]
            if key in seen and seen[key] != label:
                conflict_count += 1
            else:
                seen[key] = label
        conflicts[dropped] = conflict_count
    return conflicts


def evaluate_precedence_battery(
    *,
    classifier_profile: str,
    variants_dir: Path = TRACE_VARIANTS_DIR,
) -> dict[str, Any]:
    rows = load_variant_rows(variants_dir)
    suites = build_precedence_suites(rows)
    evaluations: list[dict[str, Any]] = []
    for suite_name, suite_cases in suites.items():
        for case in suite_cases:
            evaluations.append(
                _evaluate_case(
                    case_id=case.synthetic_id,
                    row=case.row,
                    expected_surface_state=case.expected_surface_state,
                    rationale=case.rationale,
                    source="precedence_suite",
                    classifier_profile=classifier_profile,
                    suite_name=suite_name,
                )
            )

    state_counts = Counter(case["expected_surface_state"] for case in evaluations)
    primitive_drop_conflicts = _drop_one_primitive_conflicts(evaluations)
    minimal_subsets = _minimal_sufficient_subsets(evaluations)
    passed_count = sum(1 for case in evaluations if case["passed"])
    suite_counts = {suite_name: len(suite_cases) for suite_name, suite_cases in suites.items()}

    return {
        "classifier_profile": classifier_profile,
        "case_count": len(evaluations),
        "passed_count": passed_count,
        "failed_count": len(evaluations) - passed_count,
        "suite_counts": suite_counts,
        "state_counts": dict(state_counts),
        "uncovered_surface_states": sorted(set(SURFACE_STATES) - set(state_counts)),
        "minimal_sufficient_subsets": [list(subset) for subset in minimal_subsets],
        "minimal_subset_count": len(minimal_subsets),
        "primitive_drop_conflicts": primitive_drop_conflicts,
        "identified_primitives": [
            primitive for primitive, conflicts in primitive_drop_conflicts.items() if conflicts > 0
        ],
        "unneeded_or_aliased_primitives": [
            primitive for primitive, conflicts in primitive_drop_conflicts.items() if conflicts == 0
        ],
        "mismatches": [case for case in evaluations if not case["passed"]],
    }


def evaluate_precedence_experiment(
    *,
    variants_dir: Path = TRACE_VARIANTS_DIR,
) -> dict[str, Any]:
    baseline_precedence = evaluate_precedence_battery(
        classifier_profile=BASELINE_CLASSIFIER_PROFILE,
        variants_dir=variants_dir,
    )
    revised_precedence = evaluate_precedence_battery(
        classifier_profile=SHARED_PROTECTED_FIRST_PROFILE,
        variants_dir=variants_dir,
    )
    revised_governor = evaluate_boundary_nars_governor(
        variants_dir=variants_dir,
        classifier_profile=SHARED_PROTECTED_FIRST_PROFILE,
    )

    return {
        "hypothesis": "protected + shared + suspend should resolve to shared_widen_blocked before pending_hold",
        "baseline_precedence": baseline_precedence,
        "revised_precedence": revised_precedence,
        "revised_governor": revised_governor,
        "notes": [
            "Baseline precedence run uses the unchanged first NARS governor ordering.",
            "Revised run changes only the shared protected precedence ordering before suspension.",
            "All suites are generated from all eligible clean direct activate variants, not handpicked rows.",
        ],
    }


def write_precedence_log(summary: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Phoenix NARS precedence battery and rerun the revised governor.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "logs" / "phoenix_boundary_nars_precedence_experiment_20260517.json",
        help="Where to write the JSON run log.",
    )
    args = parser.parse_args()

    summary = evaluate_precedence_experiment()
    write_precedence_log(summary, args.output)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
