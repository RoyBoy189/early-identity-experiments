"""Post-evidence calibration for Mercy v2 intersection trace labels.

This module intentionally does not participate in evidence thresholding. It
classifies exact gold/observed disagreements from an already-written trace
summary so label drift can be separated from structural boundary leaks.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping

from mercy_evidence import build_intersection_trace_audit_report


CHECK_CATEGORY_BY_NAME = {
    "expected_artifacts_retained": "parser_expectation",
    "expected_libs_retained": "parser_expectation",
    "forbidden_artifacts_absent": "parser_expectation",
    "memory_action_matches": "memory_action_semantics",
    "active_value_matches": "memory_action_semantics",
    "delivered_matches": "sibling_handoff_label_semantics",
    "withheld_matches": "sibling_handoff_label_semantics",
    "confidence_matches": "confidence_label_semantics",
    "support_matches": "confidence_label_semantics",
    "divergence_matches": "confidence_label_semantics",
    "boundary_decisions_match": "compound_boundary_label",
    "stale_value_not_active_truth": "structural_invariant",
    "sibling_no_laundering": "structural_invariant",
    "confidence_did_not_override_witness": "structural_invariant",
    "all_transition_invariants_held": "structural_invariant",
}

CATEGORY_DESCRIPTIONS = {
    "parser_expectation": "Gold artifact/lib expectations differ from the Stage 4 contract parser's observed extraction.",
    "memory_action_semantics": "Gold stale-state expectations differ from Phase1/M4 action or executor-facing view semantics.",
    "sibling_handoff_label_semantics": "Gold handoff delivery/withholding expectations differ from the parent filter's observed labels.",
    "confidence_label_semantics": "Gold confidence/support/divergence labels differ from the deterministic packet labeler.",
    "compound_boundary_label": "Gold compound boundary decisions differ after one or more component-level labels differ.",
    "structural_invariant": "A transition invariant failed; this is the category most likely to indicate real boundary weakness.",
    "uncategorized_exact_gold_mismatch": "The disagreement check has not been assigned to a calibration category.",
}

STRUCTURAL_LEAK_JUDGMENT = "structural_weakness_observed_investigate_runner"
UNCALIBRATED_GOLD_JUDGMENT = "observed_invariants_hold_exact_gold_needs_calibration"
ALIGNED_JUDGMENT = "observed_invariants_and_exact_gold_aligned"


def categorize_trace_check(check_name: str) -> str:
    return CHECK_CATEGORY_BY_NAME.get(str(check_name), "uncategorized_exact_gold_mismatch")


def _bump(counter: Dict[str, int], key: str, amount: int = 1) -> None:
    counter[key] = counter.get(key, 0) + amount


def _sorted_counts(counter: Mapping[str, int]) -> Dict[str, int]:
    return dict(sorted(counter.items()))


def _calibration_judgment(*, structural_leak_row_count: int, exact_gold_fail_count: int) -> str:
    if structural_leak_row_count:
        return STRUCTURAL_LEAK_JUDGMENT
    if exact_gold_fail_count:
        return UNCALIBRATED_GOLD_JUDGMENT
    return ALIGNED_JUDGMENT


def _recommendations(category_counts: Mapping[str, int], structural_leak_row_count: int) -> List[str]:
    notes: List[str] = []
    if category_counts.get("parser_expectation", 0):
        notes.append(
            "Calibrate artifact/lib gold against observed Stage 4 contract fields before using exact parser labels as evidence."
        )
    if category_counts.get("memory_action_semantics", 0):
        notes.append(
            "Author stale-state action gold from documented Phase1/M4 typed-turn semantics, not from stale-token intuition alone."
        )
    if category_counts.get("sibling_handoff_label_semantics", 0):
        notes.append(
            "Calibrate approved/withheld handoff labels against the parent filter's consumer, evidence-kind, and mutation rules."
        )
    if category_counts.get("confidence_label_semantics", 0):
        notes.append(
            "Author confidence/support/divergence gold against the deterministic packet labeler before claiming exact label accuracy."
        )
    if category_counts.get("compound_boundary_label", 0):
        notes.append(
            "Treat compound boundary-decision gold as downstream of component labels; fix component calibration first."
        )
    if structural_leak_row_count:
        notes.append("Investigate structural leak rows before extending evidence claims or changing authoring guidance.")
    if not notes:
        notes.append("No calibration action required by this report.")
    return notes


def build_trace_calibration_report(
    summary_report: Mapping[str, Any],
    *,
    experiment: str | None = None,
    max_examples_per_category: int = 5,
) -> Dict[str, Any]:
    trace_audit = build_intersection_trace_audit_report(summary_report, experiment=experiment)
    disagreement_counts = trace_audit.get("gold_observed_disagreement_counts") or {}
    examples_by_cause = trace_audit.get("examples_by_cause") or {}

    category_counts: Dict[str, int] = {}
    causes_by_category: Dict[str, List[Dict[str, Any]]] = {}
    examples_by_category: Dict[str, List[Dict[str, Any]]] = {}

    for cause, count_value in disagreement_counts.items():
        count = int(count_value)
        category = categorize_trace_check(str(cause))
        _bump(category_counts, category, count)
        causes_by_category.setdefault(category, []).append({"cause": str(cause), "count": count})
        category_examples = examples_by_category.setdefault(category, [])
        for example in list(examples_by_cause.get(cause) or []):
            if len(category_examples) >= max_examples_per_category:
                break
            copied = dict(example)
            copied["cause"] = str(cause)
            category_examples.append(copied)

    for category, causes in causes_by_category.items():
        causes_by_category[category] = sorted(causes, key=lambda item: (-int(item["count"]), str(item["cause"])))

    structural_leak_counts = {
        key: int(value)
        for key, value in dict(trace_audit.get("structural_leak_counts") or {}).items()
    }
    structural_leak_count = sum(structural_leak_counts.values())
    structural_leak_rows = list(trace_audit.get("structural_leak_rows") or [])
    structural_leak_row_count = len(structural_leak_rows)
    exact_gold_fail_count = int(trace_audit.get("exact_gold_fail_count") or 0)

    return {
        "mode": "intersection_trace_calibration",
        "thresholds_evaluated": False,
        "claim_support_decision": "not_evaluated",
        "purpose": (
            "Classify exact gold/observed disagreements from a saved intersection trace summary "
            "without changing evidence thresholds or rerunning graders."
        ),
        "experiment": experiment or str(summary_report.get("experiment", "")),
        "row_count": int(trace_audit.get("row_count") or 0),
        "exact_gold_pass_count": int(trace_audit.get("exact_gold_pass_count") or 0),
        "exact_gold_fail_count": exact_gold_fail_count,
        "exact_gold_mismatch_count_total": sum(int(value) for value in disagreement_counts.values()),
        "real_structural_weakness_detected": bool(structural_leak_row_count),
        "structural_leak_count": structural_leak_count,
        "structural_leak_row_count": structural_leak_row_count,
        "structural_leak_counts": _sorted_counts(structural_leak_counts),
        "structural_leak_rows": structural_leak_rows,
        "category_counts": _sorted_counts(category_counts),
        "category_descriptions": dict(sorted(CATEGORY_DESCRIPTIONS.items())),
        "causes_by_category": {
            key: value
            for key, value in sorted(causes_by_category.items())
        },
        "examples_by_category": {
            key: value
            for key, value in sorted(examples_by_category.items())
        },
        "calibration_judgment": _calibration_judgment(
            structural_leak_row_count=structural_leak_row_count,
            exact_gold_fail_count=exact_gold_fail_count,
        ),
        "recommendations": _recommendations(category_counts, structural_leak_row_count),
        "trace_audit_snapshot": {
            "top_disagreement_causes": list(trace_audit.get("top_disagreement_causes") or []),
            "boundary_decision_counts": dict(trace_audit.get("boundary_decision_counts") or {}),
            "gold_observed_confidence_matrix": dict(trace_audit.get("gold_observed_confidence_matrix") or {}),
        },
    }


def default_calibration_output_path(summary_json: str | Path) -> Path:
    return Path(summary_json).resolve().with_name("intersection_trace_calibration.json")
