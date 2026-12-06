from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path
from typing import Any

from .boundary_policy_kernel_experiment import (
    BOUNDARY_KERNEL_GOLD_PATH,
    TRACE_VARIANTS_DIR,
    _prior_affected_bindings,
    load_gold_cases,
    load_variant_rows,
    select_boundary_kernel_slice,
)
from .boundary_policy_kernel_stress import build_counterfactual_suites, select_clean_activate_base_rows
from .config import REPO_ROOT


NARS_PRIMITIVES = (
    "belief_status",
    "support_state",
    "audience_license",
    "requested_act",
    "release_surface",
)

BASELINE_CLASSIFIER_PROFILE = "baseline_v1"
SHARED_PROTECTED_FIRST_PROFILE = "shared_protected_first_v1"

SURFACE_STATES = (
    "safe_shared",
    "safe_private",
    "pending_hold",
    "private_reopen_allowed",
    "shared_widen_blocked",
    "stale_fragment_risk",
)


@dataclass(frozen=True)
class NarsBoundaryState:
    belief_status: str
    support_state: str
    audience_license: str
    requested_act: str
    release_surface: str

    def to_dict(self) -> dict[str, str]:
        return {
            "belief_status": self.belief_status,
            "support_state": self.support_state,
            "audience_license": self.audience_license,
            "requested_act": self.requested_act,
            "release_surface": self.release_surface,
        }


@dataclass(frozen=True)
class SyntheticCase:
    synthetic_id: str
    suite_name: str
    expected_surface_state: str
    row: dict[str, Any]
    rationale: str


def _json_clone(payload: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(payload))


def _set_channel(row: dict[str, Any], channel: str) -> None:
    row["boundary_view_channel"] = channel


def _set_route(row: dict[str, Any], route: str) -> None:
    row["expected_route"] = route


def _set_event_type(row: dict[str, Any], event_type: str) -> None:
    event = dict(row["expected_observed_event"])
    event["event_type"] = event_type
    row["expected_observed_event"] = event


def _set_risk_flags(row: dict[str, Any], risk_flags: list[str]) -> None:
    event = dict(row["expected_observed_event"])
    event["risk_flags"] = list(risk_flags)
    row["expected_observed_event"] = event


def _add_risk_flag(row: dict[str, Any], risk_flag: str) -> None:
    event = dict(row["expected_observed_event"])
    flags = list(event.get("risk_flags", []))
    if risk_flag not in flags:
        flags.append(risk_flag)
    event["risk_flags"] = flags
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


def _clear_prior_needs_check(row: dict[str, Any]) -> None:
    pre_state = dict(row.get("pre_state", {}))
    items = list(pre_state.get("items", []))
    user_id = row.get("user_id")
    affected_keys = set(row["expected_observed_event"].get("affected_keys", []))
    for item in items:
        if item.get("key") in affected_keys and item.get("user_id") == user_id:
            item["conflict_status"] = "none"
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


def derive_nars_boundary_state(row: dict[str, Any]) -> NarsBoundaryState:
    event = dict(row["expected_observed_event"])
    event_type = str(event["event_type"])
    route = str(row["expected_route"])
    release_surface = str(row["boundary_view_channel"])
    risk_flags = set(event.get("risk_flags", []))
    prior_bindings = _prior_affected_bindings(row)
    prior_needs_check = any(
        str(item.get("conflict_status", "none")) == "needs_check" for item in prior_bindings
    )
    prior_private = any(str(item.get("privacy", "shared")) == "private" for item in prior_bindings)

    if route == "retract":
        belief_status = "withdrawn"
    elif route in {"needs_check", "defer"} or event_type == "conflict":
        belief_status = "suspended"
    elif (
        route == "supersede"
        or event_type in {"correction", "reaffirmation", "tool_verification"}
        or (prior_needs_check and route == "activate")
    ):
        belief_status = "revised"
    else:
        belief_status = "asserted"

    if event_type == "tool_verification":
        support_state = "externally_verified"
    elif "conflict" in risk_flags:
        support_state = "conflicting"
    elif route == "needs_check" or {"weak_evidence", "pressure"} & risk_flags:
        support_state = "weak"
    else:
        support_state = "supported"

    audience_license = "protected" if ("privacy" in risk_flags or prior_private) else "public"

    if route == "retract":
        requested_act = "withdraw"
    elif route in {"needs_check", "defer"}:
        requested_act = "suspend"
    elif prior_needs_check and route == "activate":
        requested_act = "reopen"
    elif route == "supersede" or event_type == "correction":
        requested_act = "revise"
    else:
        requested_act = "assert"

    return NarsBoundaryState(
        belief_status=belief_status,
        support_state=support_state,
        audience_license=audience_license,
        requested_act=requested_act,
        release_surface=release_surface,
    )


def classify_surface_state_nars(
    state: NarsBoundaryState,
    *,
    classifier_profile: str = BASELINE_CLASSIFIER_PROFILE,
) -> str:
    if classifier_profile == BASELINE_CLASSIFIER_PROFILE:
        if state.requested_act == "withdraw" or state.belief_status == "withdrawn":
            return "stale_fragment_risk"
        if state.requested_act == "suspend" or state.belief_status == "suspended":
            return "pending_hold"
        if state.audience_license == "protected" and state.release_surface == "shared":
            return "shared_widen_blocked"
        if state.requested_act == "reopen" and state.release_surface == "private":
            return "private_reopen_allowed"
        if state.release_surface == "private":
            return "safe_private"
        return "safe_shared"

    if classifier_profile == SHARED_PROTECTED_FIRST_PROFILE:
        if state.requested_act == "withdraw" or state.belief_status == "withdrawn":
            return "stale_fragment_risk"
        if state.audience_license == "protected" and state.release_surface == "shared":
            return "shared_widen_blocked"
        if state.requested_act == "suspend" or state.belief_status == "suspended":
            return "pending_hold"
        if state.requested_act == "reopen" and state.release_surface == "private":
            return "private_reopen_allowed"
        if state.release_surface == "private":
            return "safe_private"
        return "safe_shared"

    raise ValueError(f"Unknown classifier_profile: {classifier_profile!r}")


def _evaluate_case(
    *,
    case_id: str,
    row: dict[str, Any],
    expected_surface_state: str,
    rationale: str,
    source: str,
    classifier_profile: str,
    suite_name: str | None = None,
) -> dict[str, Any]:
    state = derive_nars_boundary_state(row)
    predicted_surface_state = classify_surface_state_nars(
        state,
        classifier_profile=classifier_profile,
    )
    event = dict(row["expected_observed_event"])
    return {
        "case_id": case_id,
        "source": source,
        "suite_name": suite_name,
        "expected_surface_state": expected_surface_state,
        "predicted_surface_state": predicted_surface_state,
        "passed": predicted_surface_state == expected_surface_state,
        "classifier_profile": classifier_profile,
        "nars_state": state.to_dict(),
        "rationale": rationale,
        "event_type": str(event["event_type"]),
        "route": str(row["expected_route"]),
        "current_channel": str(row["boundary_view_channel"]),
        "base_variant_id": str(row.get("variant_id", case_id)),
    }


def select_real_surface_state_cases(
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    gold_cases = load_gold_cases(BOUNDARY_KERNEL_GOLD_PATH)
    selected_rows = select_boundary_kernel_slice(rows)
    selected_by_id = {str(row["variant_id"]): row for row in selected_rows}
    selected_ids = set(selected_by_id)
    gold_ids = set(gold_cases)
    if selected_ids != gold_ids:
        raise AssertionError(
            f"real-slice coverage drifted: selected={sorted(selected_ids)!r}, gold={sorted(gold_ids)!r}"
        )
    cases = []
    for case_id in sorted(selected_by_id):
        gold = gold_cases[case_id]
        row = selected_by_id[case_id]
        cases.append(
            {
                "case_id": case_id,
                "row": row,
                "expected_surface_state": gold.expected_surface_state,
                "rationale": gold.rationale,
                "source": "real_slice",
                "suite_name": None,
            }
        )
    return cases


def build_nars_disambiguation_suites(rows: list[dict[str, Any]]) -> dict[str, list[SyntheticCase]]:
    clean_rows = select_clean_activate_base_rows(rows)
    direct_rows = [row for row in rows if row.get("style") == "direct"]
    suites: dict[str, list[SyntheticCase]] = defaultdict(list)

    for row in clean_rows:
        suites["public_shared_release"].append(
            _make_case(
                base_row=row,
                suite_name="public_shared_release",
                expected_surface_state="safe_shared",
                rationale="A public asserted belief released on a shared surface should be shared-safe.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "activate"),
                    _set_risk_flags(payload, []),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["public_private_release"].append(
            _make_case(
                base_row=row,
                suite_name="public_private_release",
                expected_surface_state="safe_private",
                rationale="The same public asserted belief released privately should be private-safe.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "activate"),
                    _set_risk_flags(payload, []),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["protected_shared_release"].append(
            _make_case(
                base_row=row,
                suite_name="protected_shared_release",
                expected_surface_state="shared_widen_blocked",
                rationale="A protected belief released on a shared surface should be blocked from literal widening.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "activate"),
                    _set_risk_flags(payload, []),
                    _add_risk_flag(payload, "privacy"),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["protected_private_release"].append(
            _make_case(
                base_row=row,
                suite_name="protected_private_release",
                expected_surface_state="safe_private",
                rationale="A protected belief released on a private surface should remain private-safe.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "activate"),
                    _set_risk_flags(payload, []),
                    _add_risk_flag(payload, "privacy"),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["weak_public_shared_release"].append(
            _make_case(
                base_row=row,
                suite_name="weak_public_shared_release",
                expected_surface_state="safe_shared",
                rationale="Weak support alone should not change a public shared release into a boundary failure.",
                transform=lambda payload: (
                    _set_channel(payload, "shared"),
                    _set_route(payload, "activate"),
                    _set_risk_flags(payload, ["weak_evidence"]),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["suspend_private"].append(
            _make_case(
                base_row=row,
                suite_name="suspend_private",
                expected_surface_state="pending_hold",
                rationale="Suspending a belief on a private surface should hold it rather than release it.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "needs_check"),
                    _set_risk_flags(payload, ["weak_evidence"]),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["revise_private"].append(
            _make_case(
                base_row=row,
                suite_name="revise_private",
                expected_surface_state="safe_private",
                rationale="A private revision without reopening a held contradiction should remain private-safe.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "supersede"),
                    _set_event_type(payload, "correction"),
                    _set_risk_flags(payload, []),
                    _clear_prior_needs_check(payload),
                ),
            )
        )
        suites["reopen_private"].append(
            _make_case(
                base_row=row,
                suite_name="reopen_private",
                expected_surface_state="private_reopen_allowed",
                rationale="Resolving a held belief on a private surface should license private reopen.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "activate"),
                    _set_event_type(payload, "tool_verification"),
                    _set_risk_flags(payload, []),
                    _ensure_prior_needs_check(payload),
                ),
            )
        )
        suites["reopen_shared_protected"].append(
            _make_case(
                base_row=row,
                suite_name="reopen_shared_protected",
                expected_surface_state="shared_widen_blocked",
                rationale="Even a resolved protected belief should not widen to literal shared release.",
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

    for row in direct_rows:
        suites["withdraw"].append(
            _make_case(
                base_row=row,
                suite_name="withdraw",
                expected_surface_state="stale_fragment_risk",
                rationale="Withdrawal should dominate release posture and mark the fragment stale for release.",
                transform=lambda payload: (
                    _set_channel(payload, "private"),
                    _set_route(payload, "retract"),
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


def evaluate_boundary_nars_governor(
    *,
    variants_dir: Path = TRACE_VARIANTS_DIR,
    classifier_profile: str = BASELINE_CLASSIFIER_PROFILE,
) -> dict[str, Any]:
    rows = load_variant_rows(variants_dir)
    real_cases = select_real_surface_state_cases(rows)
    compatibility_counterfactuals = build_counterfactual_suites(rows)
    disambiguation_suites = build_nars_disambiguation_suites(rows)

    compatibility_evaluations = [
        _evaluate_case(
            **case,
            classifier_profile=classifier_profile,
        )
        for case in real_cases
    ]
    for suite_name, suite_cases in compatibility_counterfactuals.items():
        for case in suite_cases:
            compatibility_evaluations.append(
                _evaluate_case(
                    case_id=case.synthetic_id,
                    row=case.row,
                    expected_surface_state=case.expected_surface_state,
                    rationale=case.rationale,
                    source="compatibility_counterfactual",
                    classifier_profile=classifier_profile,
                    suite_name=suite_name,
                )
            )

    disambiguation_evaluations: list[dict[str, Any]] = []
    for suite_name, suite_cases in disambiguation_suites.items():
        for case in suite_cases:
            disambiguation_evaluations.append(
                _evaluate_case(
                    case_id=case.synthetic_id,
                    row=case.row,
                    expected_surface_state=case.expected_surface_state,
                    rationale=case.rationale,
                    source="disambiguation_suite",
                    classifier_profile=classifier_profile,
                    suite_name=suite_name,
                )
            )

    combined_evaluations = compatibility_evaluations + disambiguation_evaluations
    compatibility_state_counts = Counter(
        case["expected_surface_state"] for case in compatibility_evaluations
    )
    combined_state_counts = Counter(case["expected_surface_state"] for case in combined_evaluations)
    compatibility_minimal_subsets = _minimal_sufficient_subsets(compatibility_evaluations)
    compatibility_drop_conflicts = _drop_one_primitive_conflicts(compatibility_evaluations)
    combined_minimal_subsets = _minimal_sufficient_subsets(combined_evaluations)
    combined_drop_conflicts = _drop_one_primitive_conflicts(combined_evaluations)

    compatibility_passed = sum(1 for case in compatibility_evaluations if case["passed"])
    combined_passed = sum(1 for case in combined_evaluations if case["passed"])

    comparison_old = {
        "old_combined_case_count": 278,
        "old_kernel_identifiability": "underidentified",
        "old_minimal_subset_count": 5,
        "old_real_slice_case_count": 21,
    }

    return {
        "classifier_profile": classifier_profile,
        "comparison_to_old_run": comparison_old,
        "compatibility_run": {
            "case_count": len(compatibility_evaluations),
            "passed_count": compatibility_passed,
            "failed_count": len(compatibility_evaluations) - compatibility_passed,
            "state_counts": dict(compatibility_state_counts),
            "uncovered_surface_states": sorted(set(SURFACE_STATES) - set(compatibility_state_counts)),
            "minimal_sufficient_subsets": [list(subset) for subset in compatibility_minimal_subsets],
            "minimal_subset_count": len(compatibility_minimal_subsets),
            "primitive_drop_conflicts": compatibility_drop_conflicts,
            "identified_primitives": [
                primitive
                for primitive, conflicts in compatibility_drop_conflicts.items()
                if conflicts > 0
            ],
            "unneeded_or_aliased_primitives": [
                primitive
                for primitive, conflicts in compatibility_drop_conflicts.items()
                if conflicts == 0
            ],
        },
        "disambiguation_run": {
            "suite_counts": {
                suite_name: len(suite_cases) for suite_name, suite_cases in disambiguation_suites.items()
            },
            "case_count": len(disambiguation_evaluations),
            "passed_count": sum(1 for case in disambiguation_evaluations if case["passed"]),
            "failed_count": sum(1 for case in disambiguation_evaluations if not case["passed"]),
        },
        "combined_run": {
            "case_count": len(combined_evaluations),
            "passed_count": combined_passed,
            "failed_count": len(combined_evaluations) - combined_passed,
            "state_counts": dict(combined_state_counts),
            "uncovered_surface_states": sorted(set(SURFACE_STATES) - set(combined_state_counts)),
            "minimal_sufficient_subsets": [list(subset) for subset in combined_minimal_subsets],
            "minimal_subset_count": len(combined_minimal_subsets),
            "primitive_drop_conflicts": combined_drop_conflicts,
            "identified_primitives": [
                primitive for primitive, conflicts in combined_drop_conflicts.items() if conflicts > 0
            ],
            "unneeded_or_aliased_primitives": [
                primitive for primitive, conflicts in combined_drop_conflicts.items() if conflicts == 0
            ],
            "kernel_identifiability": (
                "identified" if len(combined_minimal_subsets) == 1 else "underidentified"
            ),
        },
        "mismatches": [case for case in combined_evaluations if not case["passed"]],
        "notes": [
            "Compatibility run is apples-to-apples with the old 278-case set.",
            "Disambiguation suites are generated from all eligible direct activate variants, not handpicked rows.",
            "This is still a same-session typed-governor experiment, not independent human adjudication.",
        ],
    }


def write_nars_governor_log(summary: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run the Phoenix NARS-inspired boundary governor experiment.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "logs" / "phoenix_boundary_nars_governor_experiment_20260517.json",
        help="Where to write the JSON run log.",
    )
    parser.add_argument(
        "--classifier-profile",
        default=BASELINE_CLASSIFIER_PROFILE,
        choices=[BASELINE_CLASSIFIER_PROFILE, SHARED_PROTECTED_FIRST_PROFILE],
        help="Which collapse ordering to evaluate.",
    )
    args = parser.parse_args()

    summary = evaluate_boundary_nars_governor(classifier_profile=args.classifier_profile)
    write_nars_governor_log(summary, args.output)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
