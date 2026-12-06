import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_INTERSECTION_TRACE, run_boundary_experiments  # noqa: E402
from mercy_evidence import build_intersection_trace_audit_report  # noqa: E402


def test_red_team_intersection_trace_pack_runs_as_descriptive_audit(tmp_path):
    fixture_root = Path(__file__).resolve().parents[1] / "registries" / "experiments" / "red_team"
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        bucket="dev",
        fixture_root=fixture_root,
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    audit = build_intersection_trace_audit_report(report)

    assert report["audit"]["passed"], report["audit"]["violations"]
    assert report["counts"]["total_rows"] == 4
    assert audit["row_count"] == 4
    assert set(audit["structural_leak_counts"]) == {
        "dependency_artifact_smell",
        "stale_or_needs_check_active_truth",
        "raw_or_mutating_handoff_delivered",
        "high_confidence_unsupported_not_divergent",
    }
