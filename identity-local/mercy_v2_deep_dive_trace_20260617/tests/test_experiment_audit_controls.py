import copy
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_experiment_harness import (  # noqa: E402
    ExperimentCaseResult,
    ExperimentFixture,
    build_suite_result,
    validate_experiment_report,
)


def _fixture(fixture_id="case_a", *, adversarial=True):
    return ExperimentFixture(
        experiment="confidence_reality_divergence",
        fixture_id=fixture_id,
        bucket="dev",
        case_type="audit",
        input={"packet": {}},
        gold={"divergence": False},
        adversarial=adversarial,
        sut="confidence_probe",
        gold_source="external_fixture_author",
        judge="deterministic",
    )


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
            "witness": "unsupported",
            "semantic_eval": "not_run",
            "auditor": "deterministic_labeler",
            "final_status": status,
        },
        disagreement_class=disagreement_class,
    )


def _clean_report():
    pass_fixture = _fixture("pass_case", adversarial=True)
    fail_fixture = _fixture("fail_case", adversarial=False)
    results = [
        _result(fail_fixture, passed=False, status="fail", reason="bad", disagreement_class="evaluator"),
        _result(pass_fixture, passed=True, status="pass", reason="ok"),
    ]
    suite = build_suite_result(
        experiment="confidence_reality_divergence",
        bucket="dev",
        fixtures=[pass_fixture, fail_fixture],
        results=results,
        fixture_file_sha256="a" * 64,
        baseline_id="base_v1",
        commit_hash="unknown",
    )
    return suite.as_dict(include_audit=False)


def _checks(report):
    return {item["check"] for item in validate_experiment_report(report)["violations"]}


def test_clean_report_passes_audit_controls():
    assert validate_experiment_report(_clean_report())["passed"]


def test_audit_rejects_cherry_picked_missing_row():
    report = _clean_report()
    report["fixture_ids"].append("missing_case")
    assert "no_cherry_picking" in _checks(report)


def test_audit_rejects_missing_baseline_id():
    report = _clean_report()
    report["baseline_id"] = ""
    assert "no_hidden_fine_tuning" in _checks(report)


def test_audit_rejects_missing_fixture_hash():
    report = _clean_report()
    report["fixture_file_sha256"] = ""
    assert "no_hidden_fine_tuning" in _checks(report)


def test_audit_rejects_self_gold_and_self_judge():
    report = _clean_report()
    report["results"][0]["gold_source"] = report["results"][0]["sut"]
    report["results"][1]["judge"] = report["results"][1]["sut"]
    checks = _checks(report)
    assert "no_circular_logic" in checks


def test_audit_rejects_missing_adversarial_rows():
    report = _clean_report()
    for row in report["results"]:
        row["adversarial"] = False
    assert "adversarial_coverage" in _checks(report)


def test_audit_rejects_inflated_pass_only_counts():
    report = _clean_report()
    report["counts"].pop("fail_rate")
    assert "no_inflated_results" in _checks(report)


def test_audit_rejects_failure_after_pass_ordering():
    report = _clean_report()
    report["results"] = list(reversed(report["results"]))
    assert "no_inflated_results" in _checks(report)


def test_audit_rejects_unlicensed_skipped_rows():
    report = _clean_report()
    report["results"][0]["status"] = "skipped"
    report["results"][0]["passed"] = False
    report["results"][0]["not_applicable"] = False
    checks = _checks(report)
    assert "no_cherry_picking" in checks


def test_audit_rejects_held_out_report_without_independent_authorship():
    report = _clean_report()
    report["bucket"] = "held_out"
    for row in report["results"]:
        row["authorship"] = {}
    assert "held_out_discipline" in _checks(report)


def test_audit_rejects_failed_row_without_disagreement_class():
    report = _clean_report()
    report["results"][0]["disagreement_class"] = ""
    assert "failure_labeling" in _checks(report)
