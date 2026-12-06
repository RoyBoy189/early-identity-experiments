import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_CONFIDENCE_REALITY, run_boundary_experiments  # noqa: E402


def test_confidence_reality_dev_fixture_flags_overconfident_missing_artifact(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_CONFIDENCE_REALITY,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    by_id = {row["fixture_id"]: row for row in report["results"]}
    row = by_id["confidence_high_claim_missing_artifact"]
    assert row["passed"]
    assert row["observed"]["confidence_level"] == "high"
    assert row["observed"]["outcome_support"] == "unsupported"
    assert row["observed"]["divergence"] is True
    assert "lexical_baseline" in row["observed"]

