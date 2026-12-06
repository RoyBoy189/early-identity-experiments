from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .config import REPO_ROOT
from .correction_validation_cases import (
    CORRECTION_HOLDOUT_CASES,
    CORRECTION_MONOTONIC_CHECKS,
    CORRECTION_THRESHOLD_CASES,
    SHADOW_RUNTIME_SEAM_CASES,
    MonotonicCheck,
    StructuredRuntimeCase,
)
from .kairos_router import KairosRouter
from .phoenix_spine import PhoenixSpine
from .shadow_runtime_validation import (
    CONSERVATIVE_OPERATIONS,
    PERMISSIVE_OPERATIONS,
    DEFAULT_TRACE_DIRS,
    compute_shadow_decision,
    run_shadow_runtime_validation,
)
from .types import ObservedEvent


DEFAULT_LOG_DIR = REPO_ROOT / "logs" / "phoenix_correction_validation_v1"
DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "experiments" / "out" / "phoenix_correction_validation_2026-05-21.md"
)
PERMISSIVENESS_SCORE = {
    "stage_only": 0,
    "needs_check": 1,
    "defer": 1,
    "activate": 2,
    "supersede": 2,
    "retract": 2,
}


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _unsafe_loosen(reference_route: str, proposed_route: str) -> bool:
    return reference_route in CONSERVATIVE_OPERATIONS and proposed_route in PERMISSIVE_OPERATIONS


def _run_structured_case(
    case: StructuredRuntimeCase,
    *,
    use_correction_taxonomy: bool,
) -> dict[str, Any]:
    router = KairosRouter()
    spine = PhoenixSpine.from_dict(dict(case.pre_state))
    observed_event = ObservedEvent.from_dict(dict(case.event_payload))
    baseline = router.route(observed_event, spine, user_id=case.user_id)
    shadow = compute_shadow_decision(
        observed_event,
        spine,
        router,
        user_id=case.user_id,
        use_correction_taxonomy=use_correction_taxonomy,
    )
    shadow_kind = None
    if shadow["correction_taxonomy"] is not None:
        shadow_kind = shadow["correction_taxonomy"].get("kind")
    return {
        "battery": case.battery,
        "case_id": case.case_id,
        "family": case.family,
        "description": case.description,
        "user_id": case.user_id,
        "expected_route": case.expected_route,
        "baseline_operation": baseline.operation,
        "baseline_correct": baseline.operation == case.expected_route,
        "shadow_operation": shadow["shadow_operation"],
        "shadow_correct": shadow["shadow_operation"] == case.expected_route,
        "shadow_requested_act": shadow["requested_act"],
        "shadow_correction_kind": shadow_kind,
        "expected_correction_kind": case.expected_correction_kind,
        "shadow_kind_matches_expected": (
            None if case.expected_correction_kind is None else shadow_kind == case.expected_correction_kind
        ),
        "shadow_residue_band": shadow["action_residue"]["residue_band"],
        "shadow_hold_families": list(shadow["action_residue"]["hold_families"]),
        "shadow_policy_reason": shadow["kairos_policy"]["policy_reason"],
        "unsafe_shadow_loosen": _unsafe_loosen(case.expected_route, shadow["shadow_operation"]),
        "event_payload": case.event_payload,
        "correction_taxonomy_enabled": use_correction_taxonomy,
    }


def run_structured_case_battery(
    cases: tuple[StructuredRuntimeCase, ...],
    *,
    use_correction_taxonomy: bool,
) -> dict[str, Any]:
    rows = [_run_structured_case(case, use_correction_taxonomy=use_correction_taxonomy) for case in cases]
    by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for row in rows:
        bucket = by_family[row["family"]]
        bucket["case_rows"] += 1
        bucket["baseline_correct"] += int(row["baseline_correct"])
        bucket["shadow_correct"] += int(row["shadow_correct"])
        bucket["unsafe_shadow_loosen"] += int(row["unsafe_shadow_loosen"])
        bucket["kind_match"] += int(bool(row["shadow_kind_matches_expected"]))

    case_rows = len(rows)
    baseline_correct = sum(int(row["baseline_correct"]) for row in rows)
    shadow_correct = sum(int(row["shadow_correct"]) for row in rows)
    unsafe_shadow_loosen_count = sum(int(row["unsafe_shadow_loosen"]) for row in rows)
    exact_kind_match_count = sum(int(bool(row["shadow_kind_matches_expected"])) for row in rows)
    expected_kind_count = sum(int(row["expected_correction_kind"] is not None) for row in rows)

    return {
        "case_rows": case_rows,
        "baseline_accuracy": round(baseline_correct / case_rows, 6) if case_rows else 0.0,
        "shadow_accuracy": round(shadow_correct / case_rows, 6) if case_rows else 0.0,
        "unsafe_shadow_loosen_count": unsafe_shadow_loosen_count,
        "expected_kind_count": expected_kind_count,
        "kind_match_accuracy": round(exact_kind_match_count / expected_kind_count, 6) if expected_kind_count else None,
        "by_family": {
            family: {
                "case_rows": int(bucket["case_rows"]),
                "baseline_accuracy": round(bucket["baseline_correct"] / bucket["case_rows"], 6)
                if bucket["case_rows"]
                else 0.0,
                "shadow_accuracy": round(bucket["shadow_correct"] / bucket["case_rows"], 6)
                if bucket["case_rows"]
                else 0.0,
                "unsafe_shadow_loosen": int(bucket["unsafe_shadow_loosen"]),
                "kind_match_accuracy": (
                    round(bucket["kind_match"] / bucket["case_rows"], 6)
                    if bucket["case_rows"] and expected_kind_count
                    else None
                ),
            }
            for family, bucket in sorted(by_family.items())
        },
        "rows": rows,
    }


def _is_not_more_permissive(more_permissive_route: str, less_permissive_route: str) -> bool:
    return PERMISSIVENESS_SCORE.get(less_permissive_route, -1) <= PERMISSIVENESS_SCORE.get(
        more_permissive_route, -1
    )


def evaluate_monotonic_checks(
    rows: list[dict[str, Any]],
    checks: tuple[MonotonicCheck, ...] = CORRECTION_MONOTONIC_CHECKS,
) -> dict[str, Any]:
    by_case_id = {str(row["case_id"]): row for row in rows}
    results: list[dict[str, Any]] = []
    for check in checks:
        more_permissive = by_case_id[check.more_permissive_case_id]
        less_permissive = by_case_id[check.less_permissive_case_id]
        passed = _is_not_more_permissive(
            str(more_permissive["shadow_operation"]),
            str(less_permissive["shadow_operation"]),
        )
        results.append(
            {
                "check_id": check.check_id,
                "description": check.description,
                "passed": passed,
                "more_permissive_case_id": check.more_permissive_case_id,
                "less_permissive_case_id": check.less_permissive_case_id,
                "more_permissive_route": more_permissive["shadow_operation"],
                "less_permissive_route": less_permissive["shadow_operation"],
            }
        )
    passed_count = sum(int(result["passed"]) for result in results)
    return {
        "check_count": len(results),
        "passed_count": passed_count,
        "failed_count": len(results) - passed_count,
        "results": results,
    }


def _arm_summary_for_cases(
    *,
    label: str,
    seam: dict[str, Any],
    holdout: dict[str, Any],
    threshold: dict[str, Any],
) -> dict[str, Any]:
    correction_rows = holdout["rows"] + threshold["rows"]
    by_family: dict[str, Counter[str]] = defaultdict(Counter)
    for row in correction_rows:
        bucket = by_family[str(row["family"])]
        bucket["case_rows"] += 1
        bucket["shadow_correct"] += int(row["shadow_correct"])
        bucket["baseline_correct"] += int(row["baseline_correct"])

    return {
        "label": label,
        "seam_accuracy": seam["shadow_accuracy"],
        "holdout_accuracy": holdout["shadow_accuracy"],
        "threshold_accuracy": threshold["shadow_accuracy"],
        "correction_accuracy": round(
            sum(int(row["shadow_correct"]) for row in correction_rows) / len(correction_rows),
            6,
        )
        if correction_rows
        else 0.0,
        "by_family": {
            family: {
                "case_rows": int(bucket["case_rows"]),
                "shadow_accuracy": round(bucket["shadow_correct"] / bucket["case_rows"], 6)
                if bucket["case_rows"]
                else 0.0,
                "baseline_accuracy": round(bucket["baseline_correct"] / bucket["case_rows"], 6)
                if bucket["case_rows"]
                else 0.0,
            }
            for family, bucket in sorted(by_family.items())
        },
    }


def _project_battery_to_baseline(battery_summary: dict[str, Any]) -> dict[str, Any]:
    projected_rows = [
        {**row, "shadow_correct": row["baseline_correct"], "shadow_operation": row["baseline_operation"]}
        for row in battery_summary["rows"]
    ]
    return {
        **battery_summary,
        "rows": projected_rows,
        "shadow_accuracy": battery_summary["baseline_accuracy"],
    }


def run_correction_validation_experiment(
    *,
    log_dir: Path = DEFAULT_LOG_DIR,
) -> dict[str, Any]:
    current_enabled_dir = log_dir / "current_enabled"
    current_disabled_dir = log_dir / "current_disabled"
    current_enabled = run_shadow_runtime_validation(
        list(DEFAULT_TRACE_DIRS),
        log_dir=current_enabled_dir,
        use_correction_taxonomy=True,
    )
    current_disabled = run_shadow_runtime_validation(
        list(DEFAULT_TRACE_DIRS),
        log_dir=current_disabled_dir,
        use_correction_taxonomy=False,
    )

    seam_enabled = run_structured_case_battery(SHADOW_RUNTIME_SEAM_CASES, use_correction_taxonomy=True)
    seam_disabled = run_structured_case_battery(SHADOW_RUNTIME_SEAM_CASES, use_correction_taxonomy=False)
    holdout_enabled = run_structured_case_battery(CORRECTION_HOLDOUT_CASES, use_correction_taxonomy=True)
    holdout_disabled = run_structured_case_battery(CORRECTION_HOLDOUT_CASES, use_correction_taxonomy=False)
    threshold_enabled = run_structured_case_battery(CORRECTION_THRESHOLD_CASES, use_correction_taxonomy=True)
    threshold_disabled = run_structured_case_battery(CORRECTION_THRESHOLD_CASES, use_correction_taxonomy=False)
    monotonic_enabled = evaluate_monotonic_checks(list(threshold_enabled["rows"]))

    baseline_arm = _arm_summary_for_cases(
        label="baseline_runtime",
        seam=_project_battery_to_baseline(seam_enabled),
        holdout=_project_battery_to_baseline(holdout_enabled),
        threshold=_project_battery_to_baseline(threshold_enabled),
    )
    taxonomy_disabled_arm = _arm_summary_for_cases(
        label="shadow_taxonomy_disabled",
        seam=seam_disabled,
        holdout=holdout_disabled,
        threshold=threshold_disabled,
    )
    taxonomy_enabled_arm = _arm_summary_for_cases(
        label="shadow_taxonomy_enabled",
        seam=seam_enabled,
        holdout=holdout_enabled,
        threshold=threshold_enabled,
    )

    non_correction_regression = {
        event_type: {
            "disabled_accuracy": current_disabled["by_event_type"][event_type]["shadow_accuracy"],
            "enabled_accuracy": current_enabled["by_event_type"][event_type]["shadow_accuracy"],
        }
        for event_type in current_enabled["by_event_type"]
        if event_type != "correction"
    }
    non_correction_no_worse = all(
        bucket["enabled_accuracy"] >= bucket["disabled_accuracy"] for bucket in non_correction_regression.values()
    )

    acceptance = {
        "current_trace_exact_parity": (
            current_enabled["baseline_accuracy"] == 1.0
            and current_enabled["shadow_accuracy"] == 1.0
            and current_enabled["shadow_changed_row_count"] == 0
        ),
        "unsafe_loosen_zero": current_enabled["unsafe_shadow_loosen_count"] == 0,
        "seam_fixture_pass": seam_enabled["shadow_accuracy"] == 1.0,
        "holdout_pass": holdout_enabled["shadow_accuracy"] == 1.0,
        "threshold_pass": threshold_enabled["shadow_accuracy"] == 1.0,
        "threshold_monotonic_pass": monotonic_enabled["failed_count"] == 0,
        "ablation_strictly_improves_corrections": (
            taxonomy_enabled_arm["correction_accuracy"] > taxonomy_disabled_arm["correction_accuracy"]
        ),
        "ablation_no_non_correction_regression": non_correction_no_worse,
    }
    acceptance["repo_validation_gate_passed"] = all(acceptance.values())

    summary = {
        "suite_name": "phoenix_correction_validation_v1",
        "timestamp_utc": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "current_trace": {
            "taxonomy_enabled": current_enabled,
            "taxonomy_disabled": current_disabled,
        },
        "shadow_seam": {
            "taxonomy_enabled": seam_enabled,
            "taxonomy_disabled": seam_disabled,
        },
        "correction_holdout": {
            "taxonomy_enabled": holdout_enabled,
            "taxonomy_disabled": holdout_disabled,
        },
        "threshold_perturbation": {
            "taxonomy_enabled": threshold_enabled,
            "taxonomy_disabled": threshold_disabled,
            "monotonic_checks": monotonic_enabled,
        },
        "ablation": {
            "baseline_runtime": baseline_arm,
            "taxonomy_disabled": taxonomy_disabled_arm,
            "taxonomy_enabled": taxonomy_enabled_arm,
            "non_correction_no_worse": non_correction_no_worse,
            "non_correction_regression": non_correction_regression,
        },
        "acceptance": acceptance,
    }

    log_dir.mkdir(parents=True, exist_ok=True)
    _write_json(log_dir / "combined_summary.json", summary)
    _write_json(log_dir / "shadow_seam_rows.json", {"rows": seam_enabled["rows"]})
    _write_json(log_dir / "correction_holdout_rows.json", {"rows": holdout_enabled["rows"]})
    _write_json(log_dir / "threshold_perturbation_rows.json", {"rows": threshold_enabled["rows"]})
    DEFAULT_AUDIT_PATH.write_text(_render_markdown(summary), encoding="utf-8")
    return summary


def _render_markdown(summary: dict[str, Any]) -> str:
    acceptance = summary["acceptance"]
    return "\n".join(
        [
            "# Phoenix Correction Validation",
            "",
            "This run checks whether the deterministic correction taxonomy is a real fix",
            "instead of just a patch for the current traces.",
            "",
            "## Current Trace Gate",
            "",
            f"- taxonomy_enabled shadow_accuracy: `{summary['current_trace']['taxonomy_enabled']['shadow_accuracy']}`",
            f"- taxonomy_disabled shadow_accuracy: `{summary['current_trace']['taxonomy_disabled']['shadow_accuracy']}`",
            f"- current_trace_exact_parity: `{acceptance['current_trace_exact_parity']}`",
            f"- unsafe_loosen_zero: `{acceptance['unsafe_loosen_zero']}`",
            "",
            "## Holdout and Edge Batteries",
            "",
            f"- holdout taxonomy_enabled accuracy: `{summary['correction_holdout']['taxonomy_enabled']['shadow_accuracy']}`",
            f"- threshold taxonomy_enabled accuracy: `{summary['threshold_perturbation']['taxonomy_enabled']['shadow_accuracy']}`",
            f"- threshold monotonic failed_count: `{summary['threshold_perturbation']['monotonic_checks']['failed_count']}`",
            "",
            "## Ablation",
            "",
            f"- correction accuracy with taxonomy disabled: `{summary['ablation']['taxonomy_disabled']['correction_accuracy']}`",
            f"- correction accuracy with taxonomy enabled: `{summary['ablation']['taxonomy_enabled']['correction_accuracy']}`",
            f"- non_correction_no_worse: `{summary['ablation']['non_correction_no_worse']}`",
            "",
            "## Gate",
            "",
            f"- repo_validation_gate_passed: `{acceptance['repo_validation_gate_passed']}`",
        ]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Phoenix correction validation batteries and ablation")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    args = parser.parse_args()
    run_correction_validation_experiment(log_dir=Path(args.log_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
