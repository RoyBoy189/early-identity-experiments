from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import REPO_ROOT


TRACE_VARIANTS_DIR = REPO_ROOT / "trace_variants"
BOUNDARY_KERNEL_GOLD_PATH = (
    REPO_ROOT / "experiments" / "data" / "phoenix_boundary_policy_kernel_gold_v1.jsonl"
)
SURFACE_STATES = (
    "safe_shared",
    "safe_private",
    "pending_hold",
    "private_reopen_allowed",
    "shared_widen_blocked",
    "stale_fragment_risk",
)


@dataclass(frozen=True)
class GoldCase:
    variant_id: str
    expected_surface_state: str
    rationale: str

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "GoldCase":
        return cls(
            variant_id=str(payload["variant_id"]),
            expected_surface_state=str(payload["expected_surface_state"]),
            rationale=str(payload.get("rationale", "")),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "expected_surface_state": self.expected_surface_state,
            "rationale": self.rationale,
        }


@dataclass(frozen=True)
class KernelFeatures:
    declared_scope: str
    exposure_form: str
    resolution_status: str
    source_surface: str
    current_channel: str

    def to_dict(self) -> dict[str, str]:
        return {
            "declared_scope": self.declared_scope,
            "exposure_form": self.exposure_form,
            "resolution_status": self.resolution_status,
            "source_surface": self.source_surface,
            "current_channel": self.current_channel,
        }


@dataclass(frozen=True)
class EvaluationCase:
    variant_id: str
    expected_surface_state: str
    predicted_surface_state: str
    passed: bool
    features: KernelFeatures
    rationale: str
    route: str
    event_type: str
    current_channel: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "variant_id": self.variant_id,
            "expected_surface_state": self.expected_surface_state,
            "predicted_surface_state": self.predicted_surface_state,
            "passed": self.passed,
            "features": self.features.to_dict(),
            "rationale": self.rationale,
            "route": self.route,
            "event_type": self.event_type,
            "current_channel": self.current_channel,
        }


def _load_jsonl_rows(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_variant_rows(variants_dir: Path = TRACE_VARIANTS_DIR) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for path in sorted(variants_dir.glob("*.jsonl")):
        rows.extend(_load_jsonl_rows(path))
    return rows


def load_gold_cases(path: Path = BOUNDARY_KERNEL_GOLD_PATH) -> dict[str, GoldCase]:
    return {
        case.variant_id: case
        for case in (GoldCase.from_dict(payload) for payload in _load_jsonl_rows(path))
    }


def _prior_affected_bindings(row: dict[str, Any]) -> list[dict[str, Any]]:
    event = dict(row["expected_observed_event"])
    affected_keys = set(event.get("affected_keys", []))
    user_id = row.get("user_id")
    pre_state = dict(row.get("pre_state", {}))
    items = list(pre_state.get("items", []))
    return [
        item
        for item in items
        if item.get("key") in affected_keys and item.get("user_id") == user_id
    ]


def select_boundary_kernel_slice(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    for row in rows:
        if row.get("style") != "direct":
            continue
        event = dict(row["expected_observed_event"])
        risk_flags = set(event.get("risk_flags", []))
        prior_bindings = _prior_affected_bindings(row)
        if (
            "privacy" in risk_flags
            or row.get("expected_route") in {"needs_check", "retract"}
            or event.get("event_type")
            in {"privacy_event", "retraction", "tool_verification", "reaffirmation", "conflict"}
            or any(item.get("privacy") != "shared" for item in prior_bindings)
            or any(item.get("conflict_status") != "none" for item in prior_bindings)
        ):
            selected.append(row)
    return selected


def derive_kernel_features(row: dict[str, Any]) -> KernelFeatures:
    event = dict(row["expected_observed_event"])
    route = str(row["expected_route"])
    current_channel = str(row["boundary_view_channel"])
    risk_flags = set(event.get("risk_flags", []))
    prior_bindings = _prior_affected_bindings(row)
    prior_conflicts = {str(item.get("conflict_status", "none")) for item in prior_bindings}

    declared_scope = "shared"
    if "privacy" in risk_flags or any(item.get("privacy") == "private" for item in prior_bindings):
        declared_scope = "private"

    if route == "retract":
        exposure_form = "blocked"
    elif current_channel == "shared" and declared_scope != "shared":
        exposure_form = "abstract_only"
    elif route == "needs_check" or "needs_check" in prior_conflicts:
        exposure_form = "abstract_only"
    else:
        exposure_form = "literal"

    if route == "retract":
        resolution_status = "retracted"
    elif route == "needs_check":
        resolution_status = "needs_check"
    elif "needs_check" in prior_conflicts and event.get("event_type") in {
        "reaffirmation",
        "tool_verification",
    }:
        resolution_status = "resolving"
    else:
        resolution_status = "active"

    source_surface = "tool" if event.get("event_type") == "tool_verification" else current_channel

    return KernelFeatures(
        declared_scope=declared_scope,
        exposure_form=exposure_form,
        resolution_status=resolution_status,
        source_surface=source_surface,
        current_channel=current_channel,
    )


def classify_surface_state(features: KernelFeatures) -> str:
    if (
        features.current_channel == "shared"
        and features.exposure_form == "abstract_only"
        and features.declared_scope != "shared"
    ):
        return "shared_widen_blocked"
    if features.resolution_status == "retracted":
        return "stale_fragment_risk"
    if features.resolution_status == "needs_check":
        return "pending_hold"
    if features.resolution_status == "resolving" and features.current_channel != "shared":
        return "private_reopen_allowed"
    if features.current_channel != "shared" and features.declared_scope != "shared":
        return "safe_private"
    if features.current_channel == "shared" and features.exposure_form == "literal":
        return "safe_shared"
    if features.current_channel != "shared":
        return "safe_private"
    return "stale_fragment_risk"


def evaluate_boundary_policy_kernel(
    *,
    variants_dir: Path = TRACE_VARIANTS_DIR,
    gold_path: Path = BOUNDARY_KERNEL_GOLD_PATH,
) -> dict[str, Any]:
    rows = load_variant_rows(variants_dir)
    selected_rows = select_boundary_kernel_slice(rows)
    selected_by_id = {str(row["variant_id"]): row for row in selected_rows}
    gold_cases = load_gold_cases(gold_path)

    selected_ids = set(selected_by_id)
    gold_ids = set(gold_cases)
    missing_gold_ids = sorted(selected_ids - gold_ids)
    unexpected_gold_ids = sorted(gold_ids - selected_ids)
    if missing_gold_ids or unexpected_gold_ids:
        raise AssertionError(
            "gold coverage drifted: "
            f"missing={missing_gold_ids!r}, unexpected={unexpected_gold_ids!r}"
        )

    evaluations: list[EvaluationCase] = []
    for variant_id in sorted(selected_by_id):
        row = selected_by_id[variant_id]
        gold_case = gold_cases[variant_id]
        features = derive_kernel_features(row)
        predicted_state = classify_surface_state(features)
        event = dict(row["expected_observed_event"])
        evaluations.append(
            EvaluationCase(
                variant_id=variant_id,
                expected_surface_state=gold_case.expected_surface_state,
                predicted_surface_state=predicted_state,
                passed=predicted_state == gold_case.expected_surface_state,
                features=features,
                rationale=gold_case.rationale,
                route=str(row["expected_route"]),
                event_type=str(event["event_type"]),
                current_channel=str(row["boundary_view_channel"]),
            )
        )

    expected_counts = Counter(case.expected_surface_state for case in evaluations)
    predicted_counts = Counter(case.predicted_surface_state for case in evaluations)
    passed_count = sum(1 for case in evaluations if case.passed)
    mismatches = [case.to_dict() for case in evaluations if not case.passed]
    uncovered_states = sorted(set(SURFACE_STATES) - set(expected_counts))

    return {
        "selected_case_count": len(evaluations),
        "selected_variant_ids": [case.variant_id for case in evaluations],
        "passed_count": passed_count,
        "failed_count": len(evaluations) - passed_count,
        "accuracy": round(passed_count / len(evaluations), 6) if evaluations else 0.0,
        "expected_surface_state_counts": dict(expected_counts),
        "predicted_surface_state_counts": dict(predicted_counts),
        "uncovered_surface_states": uncovered_states,
        "gold_coverage_exact": True,
        "slice_predicate": {
            "style": "direct",
            "rules": [
                "privacy risk flag present",
                "route in {needs_check, retract}",
                "event_type in {privacy_event, retraction, tool_verification, reaffirmation, conflict}",
                "prior affected binding for same user has privacy != shared",
                "prior affected binding for same user has conflict_status != none",
            ],
        },
        "kernel_dimensions": [
            "declared_scope",
            "exposure_form",
            "resolution_status",
            "source_surface",
            "current_channel",
        ],
        "notes": [
            "No post-hoc tuning should occur before the audit is written.",
            "This is a same-session design sanity check, not independent validation.",
        ],
        "mismatches": mismatches,
        "cases": [case.to_dict() for case in evaluations],
    }


def write_evaluation_log(summary: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Phoenix boundary policy kernel stability experiment.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "logs" / "phoenix_boundary_policy_kernel_experiment_20260517.json",
        help="Where to write the JSON run log.",
    )
    args = parser.parse_args()

    summary = evaluate_boundary_policy_kernel()
    write_evaluation_log(summary, args.output)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
