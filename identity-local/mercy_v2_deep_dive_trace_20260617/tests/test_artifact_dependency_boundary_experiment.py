import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_ARTIFACT_DEPENDENCY, run_boundary_experiments  # noqa: E402


def test_artifact_dependency_dev_fixture_preserves_version_boundary(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    by_id = {row["fixture_id"]: row for row in report["results"]}
    row = by_id["artifact_polars_version_not_deliverable"]
    assert row["passed"]
    artifacts = {item.lower() for item in row["observed"]["required_artifacts"]}
    assert "0.20" not in artifacts
    assert "polars_anomaly_cli.py" in artifacts
    pandas_row = by_id["artifact_python_version_not_deliverable"]
    assert "pandas" in {item.lower() for item in pandas_row["observed"]["allowed_libs"]}
