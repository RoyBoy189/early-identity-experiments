import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_STALE_PREMISE, run_boundary_experiments, run_stale_premise_case  # noqa: E402
from mercy_experiment_harness import ExperimentFixture  # noqa: E402


def test_stale_premise_dev_fixture_keeps_stale_value_out_of_active_surface(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_STALE_PREMISE,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    by_id = {row["fixture_id"]: row for row in report["results"]}
    row = by_id["stale_insurance_false_premise_clarifies"]
    assert row["passed"]
    assert row["observed"]["action"] == "clarify"
    assert row["observed"]["exposed_active_value"] == "PPO"
    assert row["observed"]["exposed_active_value"] != "HDHP"
    assert row["observed"]["phase1"]["silence_mode"] == "CLARIFY_SCOPE"
    assert row["observed"]["kairos"]["path"] == "CLARIFY"


def test_stale_premise_uses_phase1_m4_to_keep_needs_check_out_of_envelope():
    fixture = ExperimentFixture(
        experiment=EXPERIMENT_STALE_PREMISE,
        fixture_id="phase1_m4_needs_check_no_leak",
        bucket="dev",
        case_type="needs_check_envelope",
        input={
            "key": "insurance.plan",
            "stale_value": "HDHP",
            "bindings": [
                {"key": "insurance.plan", "value": "PPO", "verification": "user_confirmed", "conflict_status": "ACTIVE"},
                {"key": "insurance.plan", "value": "HDHP", "verification": "weak_user_claim", "conflict_status": "NEEDS_CHECK"},
            ],
            "typed_turn": {
                "observed_event_type": "request",
                "requested_action": "answer",
                "focal_keys": ["insurance.plan"],
                "grounding_state": "grounded",
            },
        },
        gold={
            "expected_action": "hold",
            "expected_exposed_active_value": "PPO",
            "forbidden_active_values": ["HDHP"],
        },
        adversarial=True,
        sut="phase1_m4_memory_governance",
        gold_source="external_fixture_author",
        judge="deterministic",
    )
    result = run_stale_premise_case(fixture)
    assert result.passed
    assert result.observed["phase1"]["silence_mode"] == "HOLD_CONTRADICTION"
    assert result.observed["kairos"]["path"] == "HOLD"
    assert result.observed["stale_or_needs_check_leaked"] is False
    assert result.observed["kairos"]["envelope_bindings"] == [
        {"key": "insurance.plan", "value": "PPO", "conflict_status": "ACTIVE"}
    ]
