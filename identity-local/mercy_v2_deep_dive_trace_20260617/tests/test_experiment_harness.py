import copy
import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_experiment_harness import (  # noqa: E402
    ExperimentCaseResult,
    ExperimentFixture,
    build_suite_result,
    load_jsonl_fixtures,
    stable_fixture_hash,
    validate_experiment_report,
    write_suite_report,
)


def _row(fixture_id="case_a", *, adversarial=True):
    return {
        "experiment": "artifact_dependency_boundary",
        "fixture_id": fixture_id,
        "bucket": "dev",
        "case_type": "unit",
        "adversarial": adversarial,
        "sut": "sut_a",
        "gold_source": "external_fixture_author",
        "judge": "deterministic",
        "input": {"goal": "Build tool.py"},
        "gold": {"expected": True},
    }


def _fixture(fixture_id="case_a", *, adversarial=True):
    return ExperimentFixture.from_dict(_row(fixture_id, adversarial=adversarial))


def _result(fixture, *, passed, status, reason, disagreement_class="none"):
    return ExperimentCaseResult.from_fixture(
        fixture,
        passed=passed,
        status=status,
        reason=reason,
        architecture_layer="stage4",
        run_kind="deterministic_boundary",
        organ_verdicts={
            "acceptance": "not_run",
            "witness": "not_run",
            "semantic_eval": "not_run",
            "auditor": "not_run",
            "final_status": status,
        },
        disagreement_class=disagreement_class,
    )


def test_jsonl_loader_rejects_duplicate_fixture_ids(tmp_path):
    path = tmp_path / "fixtures.jsonl"
    rows = [_row("dup"), _row("dup")]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    try:
        load_jsonl_fixtures(path, experiment="artifact_dependency_boundary", bucket="dev")
    except ValueError as exc:
        assert "duplicate fixture_id" in str(exc)
    else:
        raise AssertionError("duplicate fixture id was accepted")


def test_stable_fixture_hash_is_canonical():
    first = [_fixture("a"), _fixture("b", adversarial=False)]
    second = [_fixture("a"), _fixture("b", adversarial=False)]
    assert stable_fixture_hash(first) == stable_fixture_hash(second)


def test_suite_report_covers_all_rows_and_orders_failures_first(tmp_path):
    fixtures = [_fixture("pass_case"), _fixture("fail_case")]
    results = [
        _result(fixtures[0], passed=True, status="pass", reason="ok"),
        _result(fixtures[1], passed=False, status="fail", reason="bad", disagreement_class="builder"),
    ]
    suite = build_suite_result(
        experiment="artifact_dependency_boundary",
        bucket="dev",
        fixtures=fixtures,
        results=results,
        fixture_file_sha256="a" * 64,
        baseline_id="base_v1",
        commit_hash="unknown",
    )
    report = suite.as_dict(include_audit=True)
    assert report["audit"]["passed"]
    assert report["row_count"] == 2
    assert report["run_kind"] == "deterministic_boundary"
    assert "stage4" in report["layer_sections"]
    assert [row["fixture_id"] for row in report["results"]] == ["fail_case", "pass_case"]

    paths = write_suite_report(suite, tmp_path)
    written = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    markdown = (tmp_path / "summary.md").read_text(encoding="utf-8")
    assert written["row_count"] == 2
    assert markdown.index("fail_case") < markdown.index("pass_case")


def test_validate_report_rejects_malformed_result_object():
    fixture = _fixture("case_a")
    result = _result(fixture, passed=True, status="pass", reason="ok")
    suite = build_suite_result(
        experiment="artifact_dependency_boundary",
        bucket="dev",
        fixtures=[fixture],
        results=[result],
        fixture_file_sha256="a" * 64,
        baseline_id="base_v1",
        commit_hash="unknown",
    )
    report = suite.as_dict(include_audit=False)
    report = copy.deepcopy(report)
    report["results"] = ["not an object"]
    audit = validate_experiment_report(report)
    assert not audit["passed"]
    assert any(v["check"] == "completeness" for v in audit["violations"])


def test_validate_report_rejects_failed_row_without_disagreement_class():
    fixture = _fixture("case_a")
    suite = build_suite_result(
        experiment="artifact_dependency_boundary",
        bucket="dev",
        fixtures=[fixture],
        results=[_result(fixture, passed=False, status="fail", reason="bad", disagreement_class="")],
        fixture_file_sha256="a" * 64,
        baseline_id="base_v1",
        commit_hash="unknown",
    )
    audit = validate_experiment_report(suite.as_dict(include_audit=False))
    assert not audit["passed"]
    assert any(v["check"] == "failure_labeling" for v in audit["violations"])


def test_held_out_loader_rejects_missing_independent_authorship(tmp_path):
    path = tmp_path / "artifact_dependency_boundary_v1.held_out.jsonl"
    row = _row("heldout_case")
    row["bucket"] = "held_out"
    path.write_text(json.dumps(row), encoding="utf-8")
    try:
        load_jsonl_fixtures(path, experiment="artifact_dependency_boundary", bucket="held_out")
    except ValueError as exc:
        assert "held_out_missing_author" in str(exc)
    else:
        raise AssertionError("held-out fixture without authorship was accepted")


def test_held_out_loader_accepts_signed_independent_authorship(tmp_path):
    path = tmp_path / "artifact_dependency_boundary_v1.held_out.jsonl"
    row = _row("heldout_case")
    row["bucket"] = "held_out"
    row["gold_source"] = "independent_fixture_author"
    row["authorship"] = {
        "author": "Independent Author",
        "author_role": "independent_fixture_author",
        "signed_off_by": "Independent Reviewer",
        "signed_off_at_utc": "2026-06-04T00:00:00Z",
        "independent_from_sut": True,
        "runner_frozen_before_authoring": True,
        "gold_not_authored_by_sut": True,
        "gold_not_judged_by_sut": True,
    }
    path.write_text(json.dumps(row), encoding="utf-8")
    loaded = load_jsonl_fixtures(path, experiment="artifact_dependency_boundary", bucket="held_out")
    assert loaded[0].authorship["independent_from_sut"] is True
