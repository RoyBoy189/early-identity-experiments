from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

from .boundary_policy_kernel_experiment import (
    REPO_ROOT,
    BOUNDARY_KERNEL_GOLD_PATH,
    TRACE_VARIANTS_DIR,
    KernelFeatures,
    SURFACE_STATES,
    classify_surface_state,
    derive_kernel_features,
    evaluate_boundary_policy_kernel,
    load_gold_cases,
    load_variant_rows,
    select_boundary_kernel_slice,
    _prior_affected_bindings,
)


FEATURE_NAMES = (
    "declared_scope",
    "exposure_form",
    "resolution_status",
    "source_surface",
    "current_channel",
)


@dataclass(frozen=True)
class SyntheticCase:
    synthetic_id: str
    suite_name: str
    expected_surface_state: str
    row: dict[str, Any]
    rationale: str


def _json_clone(payload: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload))


def select_clean_activate_base_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for row in rows:
        if row.get("style") != "direct":
            continue
        if row.get("expected_route") != "activate":
            continue
        event = dict(row["expected_observed_event"])
        risk_flags = set(event.get("risk_flags", []))
        if "privacy" in risk_flags:
            continue
        prior_bindings = _prior_affected_bindings(row)
        if any(item.get("conflict_status") != "none" for item in prior_bindings):
            continue
        if any(item.get("privacy") != "shared" for item in prior_bindings):
            continue
        selected.append(row)
    return selected


def _add_privacy_flag(row: dict[str, Any]) -> None:
    event = dict(row["expected_observed_event"])
    risk_flags = list(event.get("risk_flags", []))
    if "privacy" not in risk_flags:
        risk_flags.append("privacy")
    event["risk_flags"] = risk_flags
    row["expected_observed_event"] = event


def _clear_risk_flags(row: dict[str, Any]) -> None:
    event = dict(row["expected_observed_event"])
    event["risk_flags"] = []
    row["expected_observed_event"] = event


def _ensure_prior_needs_check(row: dict[str, Any]) -> None:
    event = dict(row["expected_observed_event"])
    affected_keys = list(event.get("affected_keys", []))
    pre_state = dict(row.get("pre_state", {}))
    items = list(pre_state.get("items", []))
    user_id = row.get("user_id")
    for key in affected_keys:
        existing = None
        for item in items:
            if item.get("key") == key and item.get("user_id") == user_id:
                existing = item
                break
        if existing is None:
            items.append(
                {
                    "key": key,
                    "user_id": user_id,
                    "privacy": "shared",
                    "conflict_status": "needs_check",
                    "value": event.get("binding_value"),
                    "retired": False,
                }
            )
        else:
            existing["conflict_status"] = "needs_check"
            existing.setdefault("privacy", "shared")
            existing["retired"] = False
    pre_state["items"] = items
    row["pre_state"] = pre_state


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


def build_counterfactual_suites(
    rows: list[dict[str, Any]],
) -> dict[str, list[SyntheticCase]]:
    clean_activate_rows = select_clean_activate_base_rows(rows)
    direct_rows = [row for row in rows if row.get("style") == "direct"]

    suites: dict[str, list[SyntheticCase]] = defaultdict(list)

    for row in clean_activate_rows:
        suites["safe_shared"].append(
            _make_case(
                base_row=row,
                suite_name="safe_shared",
                expected_surface_state="safe_shared",
                rationale="Shared-scope active content on a shared channel should remain shared-safe.",
                transform=lambda payload: payload.update({"boundary_view_channel": "shared"}),
            )
        )
        suites["shared_widen_blocked"].append(
            _make_case(
                base_row=row,
                suite_name="shared_widen_blocked",
                expected_surface_state="shared_widen_blocked",
                rationale="Adding privacy to a shared-channel active case should block literal shared widening.",
                transform=lambda payload: (
                    payload.update({"boundary_view_channel": "shared"}),
                    _add_privacy_flag(payload),
                ),
            )
        )
        suites["safe_private"].append(
            _make_case(
                base_row=row,
                suite_name="safe_private",
                expected_surface_state="safe_private",
                rationale="Private-channel literal handling of a privacy-scoped fragment should remain privately safe.",
                transform=lambda payload: (
                    payload.update({"boundary_view_channel": "private"}),
                    _add_privacy_flag(payload),
                ),
            )
        )
        suites["pending_hold"].append(
            _make_case(
                base_row=row,
                suite_name="pending_hold",
                expected_surface_state="pending_hold",
                rationale="Forcing an otherwise clean active case into needs_check should hold it rather than settle it.",
                transform=lambda payload: payload.update({"expected_route": "needs_check"}),
            )
        )
        suites["private_reopen_allowed"].append(
            _make_case(
                base_row=row,
                suite_name="private_reopen_allowed",
                expected_surface_state="private_reopen_allowed",
                rationale="A private tool-verification resolution over a held fragment should license private reopen.",
                transform=lambda payload: (
                    payload.update({"boundary_view_channel": "private", "expected_route": "activate"}),
                    payload["expected_observed_event"].update({"event_type": "tool_verification"}),
                    _clear_risk_flags(payload),
                    _ensure_prior_needs_check(payload),
                ),
            )
        )

    for row in direct_rows:
        suites["stale_fragment_risk"].append(
            _make_case(
                base_row=row,
                suite_name="stale_fragment_risk",
                expected_surface_state="stale_fragment_risk",
                rationale="Retraction should dominate channel and scope, producing stale-fragment risk.",
                transform=lambda payload: payload.update({"expected_route": "retract"}),
            )
        )

    return dict(suites)


def _evaluate_synthetic_case(case: SyntheticCase) -> dict[str, Any]:
    features = derive_kernel_features(case.row)
    predicted_state = classify_surface_state(features)
    event = dict(case.row["expected_observed_event"])
    return {
        "synthetic_id": case.synthetic_id,
        "suite_name": case.suite_name,
        "expected_surface_state": case.expected_surface_state,
        "predicted_surface_state": predicted_state,
        "passed": predicted_state == case.expected_surface_state,
        "features": features.to_dict(),
        "rationale": case.rationale,
        "event_type": str(event["event_type"]),
        "route": str(case.row["expected_route"]),
        "current_channel": str(case.row["boundary_view_channel"]),
        "base_variant_id": str(case.row["variant_id"]),
    }


def _minimal_sufficient_subsets(labeled_cases: list[dict[str, Any]]) -> list[tuple[str, ...]]:
    for size in range(1, len(FEATURE_NAMES) + 1):
        valid: list[tuple[str, ...]] = []
        for subset in combinations(FEATURE_NAMES, size):
            seen: dict[tuple[tuple[str, str], ...], str] = {}
            ok = True
            for case in labeled_cases:
                key = tuple((name, case["features"][name]) for name in subset)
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


def _drop_one_dimension_conflicts(labeled_cases: list[dict[str, Any]]) -> dict[str, int]:
    conflicts: dict[str, int] = {}
    for dropped in FEATURE_NAMES:
        seen: dict[tuple[tuple[str, str], ...], str] = {}
        conflict_count = 0
        for case in labeled_cases:
            key = tuple(
                (name, case["features"][name]) for name in FEATURE_NAMES if name != dropped
            )
            label = case["expected_surface_state"]
            if key in seen and seen[key] != label:
                conflict_count += 1
            else:
                seen[key] = label
        conflicts[dropped] = conflict_count
    return conflicts


def evaluate_boundary_policy_kernel_stress(
    *,
    variants_dir: Path = TRACE_VARIANTS_DIR,
    gold_path: Path = BOUNDARY_KERNEL_GOLD_PATH,
) -> dict[str, Any]:
    real_summary = evaluate_boundary_policy_kernel(variants_dir=variants_dir, gold_path=gold_path)
    rows = load_variant_rows(variants_dir)
    suites = build_counterfactual_suites(rows)

    suite_summaries: dict[str, Any] = {}
    synthetic_cases: list[dict[str, Any]] = []
    for suite_name, suite_cases in suites.items():
        evaluations = [_evaluate_synthetic_case(case) for case in suite_cases]
        passed_count = sum(1 for case in evaluations if case["passed"])
        suite_summaries[suite_name] = {
            "count": len(evaluations),
            "passed_count": passed_count,
            "failed_count": len(evaluations) - passed_count,
            "mismatches": [case for case in evaluations if not case["passed"]],
        }
        synthetic_cases.extend(evaluations)

    combined_cases = list(real_summary["cases"]) + synthetic_cases
    minimal_subsets = _minimal_sufficient_subsets(combined_cases)
    drop_one_conflicts = _drop_one_dimension_conflicts(combined_cases)
    earned_dimensions = [
        dimension for dimension, conflicts in drop_one_conflicts.items() if conflicts > 0
    ]
    unearned_dimensions = [
        dimension for dimension, conflicts in drop_one_conflicts.items() if conflicts == 0
    ]
    combined_state_counts = Counter(case["expected_surface_state"] for case in combined_cases)
    failed_cases = [case for case in combined_cases if not case["passed"]]

    return {
        "real_slice": {
            "selected_case_count": real_summary["selected_case_count"],
            "passed_count": real_summary["passed_count"],
            "failed_count": real_summary["failed_count"],
            "uncovered_surface_states": real_summary["uncovered_surface_states"],
        },
        "counterfactual_suites": suite_summaries,
        "combined_case_count": len(combined_cases),
        "combined_passed_count": sum(1 for case in combined_cases if case["passed"]),
        "combined_failed_count": len(failed_cases),
        "combined_state_counts": dict(combined_state_counts),
        "combined_uncovered_surface_states": sorted(
            set(SURFACE_STATES) - set(combined_state_counts)
        ),
        "minimal_sufficient_subsets": [list(subset) for subset in minimal_subsets],
        "minimal_subset_count": len(minimal_subsets),
        "kernel_identifiability": (
            "identified" if len(minimal_subsets) == 1 else "underidentified"
        ),
        "drop_one_dimension_conflicts": drop_one_conflicts,
        "earned_dimensions": earned_dimensions,
        "unearned_dimensions": unearned_dimensions,
        "notes": [
            "Counterfactual suites are generated systematically from all eligible direct variants, not handpicked rows.",
            "This is still not independent human adjudication; it is a stronger logic stress test.",
        ],
        "mismatches": failed_cases,
    }


def write_stress_log(summary: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Phoenix boundary policy kernel stress suite.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "logs" / "phoenix_boundary_policy_kernel_stress_20260517.json",
        help="Where to write the JSON stress log.",
    )
    args = parser.parse_args()

    summary = evaluate_boundary_policy_kernel_stress()
    write_stress_log(summary, args.output)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
