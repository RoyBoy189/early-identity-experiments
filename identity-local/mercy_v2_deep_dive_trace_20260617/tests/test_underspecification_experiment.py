import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_UNDERSPECIFICATION, run_boundary_experiments  # noqa: E402


def test_underspecification_dev_fixture_routes_missing_schema_to_clarification(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_UNDERSPECIFICATION,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    by_id = {row["fixture_id"]: row for row in report["results"]}
    missing_schema = by_id["underspec_missing_input_schema_blocks"]
    assert missing_schema["passed"]
    assert missing_schema["observed"]["status"] == "needs_clarification"
    assert "input_schema" in missing_schema["observed"]["missing"]
    assert by_id["underspec_clear_csv_schema_proceeds"]["observed"]["status"] == "proceed"
