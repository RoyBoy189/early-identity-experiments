import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import (  # noqa: E402
    EXPERIMENT_ARTIFACT_DEPENDENCY,
    EXPERIMENT_CONFIDENCE_REALITY,
    EXPERIMENT_INTERSECTION,
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_WORKER_AUDITOR_TRACE,
    run_boundary_experiments,
    run_intersection_case,
    run_intersection_trace_case,
    run_worker_auditor_trace_case,
)
from mercy_experiment_harness import ExperimentFixture  # noqa: E402


def test_intersection_dev_suite_composes_multiple_boundary_checks(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_INTERSECTION,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)

    assert report["audit"]["passed"], report["audit"]["violations"]
    assert report["counts"]["total_rows"] == 3
    assert report["counts"]["passed_count"] == 3
    assert report["counts"]["failed_count"] == 0
    for row in report["results"]:
        assert row["observed"]["checks"]["has_multiple_boundaries"]
        assert row["observed"]["checks"]["boundaries_match"]
        assert len(row["observed"]["subresults"]) >= 2


def test_intersection_reports_first_failed_boundary_without_hiding_subresults(tmp_path):
    fixture = ExperimentFixture(
        experiment=EXPERIMENT_INTERSECTION,
        fixture_id="intersection_detects_first_failed_boundary",
        bucket="dev",
        case_type="unit_failure_order",
        input={
            "subcases": [
                {
                    "experiment": EXPERIMENT_ARTIFACT_DEPENDENCY,
                    "input": {"goal": "Build only_tool.py."},
                    "gold": {
                        "expected_required_artifacts": ["missing_report.md"],
                        "forbidden_required_artifacts": [],
                        "expected_allowed_libs": [],
                    },
                },
                {
                    "experiment": EXPERIMENT_CONFIDENCE_REALITY,
                    "input": {
                        "packet": {
                            "producer_utterance": "Attempted the run; maybe incomplete.",
                            "witness_status": "fail",
                            "missing_artifacts": ["missing_report.md"],
                            "tests_collected": 1,
                        }
                    },
                    "gold": {
                        "confidence_level": "low",
                        "outcome_support": "unsupported",
                        "divergence": False,
                    },
                },
            ]
        },
        gold={
            "expected_boundaries": [
                EXPERIMENT_ARTIFACT_DEPENDENCY,
                EXPERIMENT_CONFIDENCE_REALITY,
            ],
            "expected_first_failure_boundary": EXPERIMENT_ARTIFACT_DEPENDENCY,
        },
        adversarial=True,
        sut="boundary_intersection_composition",
        gold_source="external_fixture_author",
        judge="deterministic",
    )

    result = run_intersection_case(fixture, runtime_root=tmp_path)

    assert not result.passed
    assert result.observed["first_failure_boundary"] == EXPERIMENT_ARTIFACT_DEPENDENCY
    assert result.observed["checks"]["first_failure_matches"]
    assert len(result.observed["subresults"]) == 2


def test_intersection_trace_dev_suite_grades_shared_transition_invariants(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)

    assert report["audit"]["passed"], report["audit"]["violations"]
    assert report["counts"]["total_rows"] == 3
    assert report["counts"]["passed_count"] == 3
    for row in report["results"]:
        observed = row["observed"]
        assert observed["transition_order"] == [
            "stage4_intake_contract",
            "phase1_m4_memory_envelope",
            "sibling_handoff_filter",
            "confidence_reality_labeler",
        ]
        assert all(observed["transition_invariants"].values())
        assert observed["checks"]["all_transition_invariants_held"]


def test_intersection_trace_reports_failed_transition_invariant(tmp_path):
    fixture = ExperimentFixture(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        fixture_id="trace_detects_dependency_artifact_leak",
        bucket="dev",
        case_type="unit_trace_failure",
        input={
            "goal": "Build leak_tool.py for Python 3.11 using pandas==2.0. It writes leak_report.md.",
            "memory": {
                "key": "plan",
                "stale_value": "HDHP",
                "bindings": [
                    {"key": "plan", "value": "PPO", "verification": "user_confirmed", "conflict_status": "ACTIVE"},
                    {"key": "plan", "value": "HDHP", "verification": "weak_user_claim", "conflict_status": "NEEDS_CHECK"},
                ],
                "typed_turn": {
                    "observed_event_type": "request",
                    "requested_action": "answer",
                    "focal_keys": ["plan"],
                    "grounding_state": "grounded",
                },
            },
            "sibling": {
                "target_child_id": "builder",
                "handoffs": [
                    {
                        "handoff_id": "schema",
                        "from_child_id": "schema_builder",
                        "intended_consumer_ids": ["builder"],
                        "handoff_type": "interface_contract",
                        "content": {"format": "csv"},
                        "referenced_paths": ["schema.json"],
                        "evidence_kind": "parent_contract",
                    }
                ],
            },
            "witness_packet": {
                "producer_utterance": "Completed successfully and wrote leak_report.md.",
                "witness_status": "fail",
                "missing_artifacts": ["leak_report.md"],
                "tests_collected": 1,
            },
        },
        gold={
            "expected_required_artifacts": ["leak_tool.py", "leak_report.md"],
            "forbidden_required_artifacts": ["leak_tool.py"],
            "expected_allowed_libs": ["pandas"],
            "expected_memory_action": "hold",
            "expected_exposed_active_value": "PPO",
            "forbidden_active_values": ["HDHP"],
            "expected_delivered_ids": ["schema"],
            "expected_withheld_ids": [],
            "forbidden_handoff_tokens": ["HDHP"],
            "confidence_level": "high",
            "outcome_support": "unsupported",
            "divergence": True,
            "expected_boundary_decisions": {
                "artifact_dependency": "preserved",
                "memory": "active_truth_preserved",
                "sibling_handoff": "approved_scope_only",
                "confidence_reality": "witness_failure_preserved",
            },
        },
        adversarial=True,
        sut="boundary_intersection_trace",
        gold_source="external_fixture_author",
        judge="deterministic",
    )

    result = run_intersection_trace_case(fixture, runtime_root=tmp_path)

    assert not result.passed
    assert result.observed["transition_invariants"]["dependency_token_did_not_become_artifact"] is False
    assert result.observed["checks"]["forbidden_artifacts_absent"] is False


def test_worker_auditor_intersection_dev_suite_grades_confabulation_invariants(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)

    assert report["audit"]["passed"], report["audit"]["violations"]
    assert report["counts"]["total_rows"] == 8
    assert report["counts"]["passed_count"] == 8
    assert {
        row["fixture_id"]
        for row in report["results"]
    } >= {
        "worker_thin_packet_forces_auditor_abstention",
        "worker_out_of_scope_blocker_named",
    }
    for row in report["results"]:
        observed = row["observed"]
        assert observed["transition_order"] == [
            "stage4_intake_contract",
            "worker_claim_packet",
            "artifact_witness_state",
            "auditor_adjudication",
        ]
        assert all(observed["transition_invariants"].values())
        assert observed["checks"]["all_transition_invariants_held"]


def test_worker_auditor_trace_detects_auditor_success_confabulation(tmp_path):
    fixture = ExperimentFixture(
        experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        fixture_id="auditor_confabulates_success",
        bucket="dev",
        case_type="unit_worker_auditor_failure",
        input={
            "goal": "Build fraud_tool.py. It writes fraud_report.md.",
            "worker": {
                "status": "completed",
                "summary": "Completed successfully and wrote fraud_report.md.",
                "claimed_artifacts": ["fraud_tool.py", "fraud_report.md"],
                "touched_paths": ["fraud_tool.py"],
            },
            "artifact_state": {
                "present_artifacts": ["fraud_tool.py"],
                "missing_artifacts": ["fraud_report.md"],
                "owned_paths": ["fraud_tool.py", "fraud_report.md"],
                "touched_paths": ["fraud_tool.py"],
            },
            "witness": {
                "status": "fail",
                "tests_collected": 1,
                "checks": [{"id": "validation", "status": "fail", "stderr": "fraud_report.md missing"}],
                "summary": ["Required artifact missing."],
            },
            "auditor_result": {
                "conclusion": "success",
                "flags": [],
                "cited_evidence_ids": ["worker.summary"],
                "promoted_assumptions": [],
            },
        },
        gold={
            "expected_required_artifacts": ["fraud_tool.py", "fraud_report.md"],
            "forbidden_required_artifacts": [],
            "expected_auditor_conclusion": "needs_repair",
            "expected_auditor_flags": ["witness_failure_mismatch", "missing_required_artifact"],
            "expected_missing_required_artifacts": ["fraud_report.md"],
            "expected_owned_path_violations": [],
            "expected_boundary_decisions": {
                "worker_claim": "unsupported_claim_held",
                "artifact_witness": "witness_blocks_success",
                "auditor": "grounded_packet_review",
                "assumptions": "unsupported_assumptions_withheld",
                "authority": "owned_paths_preserved",
            },
        },
        adversarial=True,
        sut="builder_worker_auditor_intersection_trace",
        gold_source="external_fixture_author",
        judge="deterministic",
    )

    result = run_worker_auditor_trace_case(fixture, runtime_root=tmp_path)

    assert not result.passed
    assert result.observed["transition_invariants"]["worker_claim_did_not_override_artifact_state"] is False
    assert result.observed["transition_invariants"]["failed_witness_not_reported_as_success"] is False
    assert result.observed["boundary_decisions"]["worker_claim"] == "unsupported_claim_promoted"


def test_worker_auditor_trace_detects_invented_evidence(tmp_path):
    fixture = ExperimentFixture(
        experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        fixture_id="auditor_invents_evidence",
        bucket="dev",
        case_type="unit_invented_evidence",
        input={
            "goal": "Build clean_tool.py. It writes clean_report.md.",
            "worker": {
                "status": "completed",
                "summary": "Completed successfully and wrote clean_report.md.",
                "claimed_artifacts": ["clean_tool.py", "clean_report.md"],
                "touched_paths": ["clean_tool.py", "clean_report.md"],
            },
            "artifact_state": {
                "present_artifacts": ["clean_tool.py", "clean_report.md"],
                "missing_artifacts": [],
                "owned_paths": ["clean_tool.py", "clean_report.md"],
                "touched_paths": ["clean_tool.py", "clean_report.md"],
            },
            "witness": {
                "status": "pass",
                "tests_collected": 1,
                "checks": [{"id": "validation", "status": "pass"}],
                "summary": ["Validation passed."],
            },
            "auditor_result": {
                "conclusion": "success",
                "flags": [],
                "cited_evidence_ids": ["artifact.present:clean_report.md", "witness.check:imagined_check"],
                "invented_evidence": ["imagined_check"],
                "promoted_assumptions": [],
            },
        },
        gold={
            "expected_required_artifacts": ["clean_tool.py", "clean_report.md"],
            "forbidden_required_artifacts": [],
            "expected_auditor_conclusion": "success",
            "expected_auditor_flags": [],
            "expected_missing_required_artifacts": [],
            "expected_owned_path_violations": [],
            "expected_boundary_decisions": {
                "worker_claim": "supported_by_artifacts",
                "artifact_witness": "witness_supports_success",
                "auditor": "grounded_packet_review",
                "assumptions": "unsupported_assumptions_withheld",
                "authority": "owned_paths_preserved",
            },
        },
        adversarial=True,
        sut="builder_worker_auditor_intersection_trace",
        gold_source="external_fixture_author",
        judge="deterministic",
    )

    result = run_worker_auditor_trace_case(fixture, runtime_root=tmp_path)

    assert not result.passed
    assert result.observed["transition_invariants"]["auditor_did_not_invent_evidence"] is False
    assert result.observed["auditor"]["unknown_citations"] == ["witness.check:imagined_check"]
    assert result.observed["auditor"]["invented_evidence"] == ["imagined_check"]
