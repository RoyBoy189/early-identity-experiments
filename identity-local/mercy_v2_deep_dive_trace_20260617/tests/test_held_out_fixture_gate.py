import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import EXPERIMENT_ARTIFACT_DEPENDENCY, run_boundary_experiments  # noqa: E402


def _signed_authorship():
    return {
        "author": "Independent Author",
        "author_role": "independent_fixture_author",
        "signed_off_by": "Independent Reviewer",
        "signed_off_at_utc": "2026-06-04T00:00:00Z",
        "independent_from_sut": True,
        "runner_frozen_before_authoring": True,
        "gold_not_authored_by_sut": True,
        "gold_not_judged_by_sut": True,
    }


def test_signed_held_out_fixture_can_run_through_audited_harness(tmp_path):
    fixture_root = tmp_path / "fixtures"
    fixture_root.mkdir()
    path = fixture_root / "artifact_dependency_boundary_v1.held_out.jsonl"
    row = {
        "experiment": EXPERIMENT_ARTIFACT_DEPENDENCY,
        "fixture_id": "heldout_signed_artifact_boundary",
        "bucket": "held_out",
        "case_type": "heldout_smoke",
        "adversarial": True,
        "sut": "stage4_intake_contract",
        "gold_source": "independent_fixture_author",
        "judge": "deterministic",
        "input": {
            "goal": "Write build_heldout_summary.py that creates heldout_summary.md."
        },
        "gold": {
            "expected_required_artifacts": ["build_heldout_summary.py", "heldout_summary.md"],
            "forbidden_required_artifacts": ["3.11", "0.20"],
            "expected_allowed_libs": [],
        },
        "authorship": _signed_authorship(),
    }
    path.write_text(json.dumps(row), encoding="utf-8")

    suite = run_boundary_experiments(
        experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
        bucket="held_out",
        fixture_root=fixture_root,
        runtime_root=tmp_path / "runtime",
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    assert report["bucket"] == "held_out"
    assert report["results"][0]["authorship"]["runner_frozen_before_authoring"] is True
