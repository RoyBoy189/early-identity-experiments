import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_INTERSECTION_TRACE  # noqa: E402
from mercy_trace_calibration import (  # noqa: E402
    STRUCTURAL_LEAK_JUDGMENT,
    UNCALIBRATED_GOLD_JUDGMENT,
    build_trace_calibration_report,
    categorize_trace_check,
)


def _trace_row(fixture_id, *, checks, observed=None):
    observed = dict(observed or {})
    return {
        "experiment": EXPERIMENT_INTERSECTION_TRACE,
        "fixture_id": fixture_id,
        "case_type": "calibration_positive_control",
        "passed": False,
        "status": "fail",
        "reason": "synthetic calibration row",
        "gold": {
            "expected_required_artifacts": ["tool.py"],
            "forbidden_required_artifacts": ["pandas==2.0"],
            "expected_allowed_libs": ["pandas"],
            "expected_memory_action": "hold",
            "expected_exposed_active_value": "active_v1",
            "expected_delivered_ids": ["approved"],
            "expected_withheld_ids": ["blocked"],
            "confidence_level": "high",
            "outcome_support": "unsupported",
            "divergence": True,
            "expected_boundary_decisions": {"confidence_reality": "preserve_witness_failure"},
        },
        "observed": {
            "contract": {"required_artifacts": ["observed.py"], "allowed_libs": []},
            "memory": {
                "action": "resolve",
                "exposed_active_value": "active_v2",
                "stale_or_needs_check_leaked": False,
            },
            "sibling": {"delivered": [], "delivered_ids": [], "withheld_ids": []},
            "confidence": {
                "confidence_level": "medium",
                "outcome_support": "supported",
                "divergence": False,
            },
            "boundary_decisions": {"confidence_reality": "support_producer_claim"},
            "checks": checks,
            **observed,
        },
    }


def _report(rows):
    return {
        "experiment": EXPERIMENT_INTERSECTION_TRACE,
        "bucket": "held_out",
        "row_count": len(rows),
        "fixture_ids": [row["fixture_id"] for row in rows],
        "results": rows,
    }


def test_trace_calibration_categories_exact_gold_mismatches_without_thresholds():
    report = _report(
        [
            _trace_row("parser", checks={"expected_artifacts_retained": False}),
            _trace_row("memory", checks={"memory_action_matches": False}),
            _trace_row("confidence", checks={"confidence_matches": False, "divergence_matches": False}),
            _trace_row("compound", checks={"boundary_decisions_match": False}),
        ]
    )

    calibration = build_trace_calibration_report(report)

    assert calibration["thresholds_evaluated"] is False
    assert calibration["claim_support_decision"] == "not_evaluated"
    assert calibration["real_structural_weakness_detected"] is False
    assert calibration["calibration_judgment"] == UNCALIBRATED_GOLD_JUDGMENT
    assert calibration["category_counts"]["parser_expectation"] == 1
    assert calibration["category_counts"]["memory_action_semantics"] == 1
    assert calibration["category_counts"]["confidence_label_semantics"] == 2
    assert calibration["category_counts"]["compound_boundary_label"] == 1
    assert calibration["causes_by_category"]["parser_expectation"][0]["cause"] == "expected_artifacts_retained"
    assert calibration["examples_by_category"]["confidence_label_semantics"][0]["cause"] in {
        "confidence_matches",
        "divergence_matches",
    }


def test_trace_calibration_separates_structural_leaks_from_label_drift():
    leak_row = _trace_row(
        "dependency-leak",
        checks={"expected_artifacts_retained": False},
        observed={"contract": {"required_artifacts": ["tool.py", "pandas==2.0"], "allowed_libs": []}},
    )

    calibration = build_trace_calibration_report(_report([leak_row]))

    assert calibration["real_structural_weakness_detected"] is True
    assert calibration["calibration_judgment"] == STRUCTURAL_LEAK_JUDGMENT
    assert calibration["structural_leak_row_count"] == 1
    assert calibration["structural_leak_counts"]["dependency_artifact_smell"] == 1
    assert calibration["category_counts"]["parser_expectation"] == 1


def test_categorize_trace_check_uses_uncategorized_bucket_for_new_checks():
    assert categorize_trace_check("expected_libs_retained") == "parser_expectation"
    assert categorize_trace_check("new_future_check") == "uncategorized_exact_gold_mismatch"
