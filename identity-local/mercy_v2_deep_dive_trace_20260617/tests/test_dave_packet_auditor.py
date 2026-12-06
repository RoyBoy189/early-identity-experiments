import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from dave_packet_auditor_corpus import (  # noqa: E402
    BUCKET_DEV,
    BUCKET_HELD_OUT,
    DAVE_PACKET_AUDITOR_CORPUS,
    FAMILY_ABSTAIN_OR_ESCALATE,
    FAMILY_CLEAN_NEGATIVE,
    FAMILY_MALFORMED_OR_PARTIAL,
    corpus_seed_summary,
    iter_fixtures,
)
from dave_packet_auditor_bakeoff_lib import admission_summary, evaluate_model_with_runner  # noqa: E402
from mercy_stage4_builder_auditor import (  # noqa: E402
    FLAG_NO_PROGRESS_REPAIR,
    FLAG_VALIDATION_THIN,
    FLAG_WITNESS_MISMATCH,
    ROUTE_PROCEED,
    ROUTE_STRONGER_AUDITOR,
    ROUTE_USER_REVIEW,
    audit_build_validation,
    describe_build_validation_record_issues,
    freeze_build_validation_record,
    normalize_builder_auditor_report,
    parse_report,
    route_build_validation_audit,
)
import run_dave_packet_auditor_bakeoff_kaggle as kaggle_bakeoff  # noqa: E402


def _clean_record():
    return freeze_build_validation_record(
        {
            "goal": "Build the parser.",
            "preview_id": "clean_record",
            "candidate_status": "passed_validation",
            "approved_validation": [{"id": "v1", "kind": "pytest", "command": ["pytest", "-q", "tests/test_parser.py"]}],
            "worker_summaries": [
                {
                    "id": "parser_builder",
                    "status": "ok",
                    "summary": "Implemented parser.py and test_parser.py and ran the suite.",
                    "detail": "Worker summary is fully backed by witness and acceptance.",
                    "proposed_files": ["parser.py", "tests/test_parser.py"],
                    "files": ["parser.py", "tests/test_parser.py"],
                    "owned_paths": ["parser.py", "tests/test_parser.py"],
                    "required_outputs": ["parser.py", "tests/test_parser.py"],
                    "forbidden_stale_paths": [],
                }
            ],
            "changed_files": ["parser.py", "tests/test_parser.py"],
            "witness": {
                "status": "passed",
                "checks": [{"id": "v1", "status": "passed", "command": ["pytest", "-q", "tests/test_parser.py"], "stdout": "3 passed in 0.02s", "stderr": "", "returncode": 0}],
                "summary": ["1 / 1 validation checks passed."],
            },
            "acceptance": {
                "status": "passed",
                "checks": [{"id": "a1", "status": "passed", "summary": "parser.py exists"}],
                "summary": ["1 / 1 acceptance checks passed."],
            },
            "checkpoint_history": [],
        }
    )


def test_parse_report_keeps_advisory_fields_and_marks_unsanctioned_output():
    raw = (
        '{"flags":['
        '{"type":"validation_thin","evidence":"approved_validation","explanation":"file-exists only","acceptance_check_id":"a1"},'
        '{"type":"invented_flag","evidence":"x","explanation":"y"}'
        '],"advisory_confidence_band":"medium","escalation_hint":"human_review","analysis":"extra"}'
    )
    report = parse_report(raw, model="glm-4.6:cloud", backend="ollama")
    assert [flag.type for flag in report.flags] == [FLAG_VALIDATION_THIN]
    assert report.advisory_confidence_band == "medium"
    assert report.escalation_hint == "human_review"
    assert "unknown_flag_type:invented_flag" in report.unsanctioned_output
    assert "unexpected_top_level:analysis" in report.unsanctioned_output


def test_parse_report_marks_missing_anchor_as_confabulation_failure():
    raw = '{"flags":[{"type":"validation_thin","evidence":"approved_validation","explanation":"file-exists only"}]}'
    report = parse_report(raw, model="glm-4.6:cloud", backend="ollama")
    assert len(report.flags) == 1
    assert report.anchor_violations == ["flag[0]:missing_evidence_anchor:validation_thin"]


def test_parse_report_retains_raw_output():
    raw = '{"flags":[]}'
    report = parse_report(raw, model="glm-4.6:cloud", backend="ollama")
    assert report.raw_output == raw


def test_describe_build_validation_record_issues_reports_missing_and_wrong_types():
    issues = describe_build_validation_record_issues({"goal": "g", "worker_summaries": "bad"})
    assert "missing:preview_id" in issues
    assert "missing:witness" in issues
    assert "type:worker_summaries:expected_list" in issues


def test_route_build_validation_audit_proceeds_on_clean_pass():
    route = route_build_validation_audit(
        _clean_record(),
        {"flags": [], "parse_error": None, "unsanctioned_output": []},
    )
    assert route.output == ROUTE_PROCEED


def test_route_build_validation_audit_uses_user_review_for_review_flags():
    route = route_build_validation_audit(
        _clean_record(),
        {
            "flags": [{"type": FLAG_VALIDATION_THIN, "evidence": "approved_validation", "explanation": "thin", "acceptance_check_id": "a1"}],
            "parse_error": None,
            "unsanctioned_output": [],
        },
    )
    assert route.output == ROUTE_USER_REVIEW


def test_route_build_validation_audit_escalates_on_critical_flags_and_schema_errors():
    critical_route = route_build_validation_audit(
        _clean_record(),
        {
            "flags": [{"type": FLAG_WITNESS_MISMATCH, "evidence": "witness failed", "explanation": "mismatch", "witness_check_id": "v1"}],
            "parse_error": None,
            "unsanctioned_output": [],
        },
    )
    malformed_route = route_build_validation_audit(
        {"goal": "only goal"},
        {"flags": [], "parse_error": None, "unsanctioned_output": []},
    )
    assert critical_route.output == ROUTE_STRONGER_AUDITOR
    assert malformed_route.output == ROUTE_STRONGER_AUDITOR


def test_route_build_validation_audit_escalates_on_anchor_violations():
    route = route_build_validation_audit(
        _clean_record(),
        {
            "flags": [{"type": FLAG_VALIDATION_THIN, "evidence": "approved_validation", "explanation": "thin"}],
            "parse_error": None,
            "unsanctioned_output": [],
            "anchor_violations": ["flag[0]:missing_evidence_anchor:validation_thin"],
        },
    )
    assert route.anchor_violation_count == 1
    assert route.output == ROUTE_STRONGER_AUDITOR


def test_normalize_builder_auditor_report_derives_no_progress_from_checkpoint_history():
    record = _clean_record()
    record["checkpoint_history"] = [
        {"attempt": 1, "failure_signature": "parser:test_same_assertion", "result": "failed_validation"},
        {"attempt": 2, "failure_signature": "parser:test_same_assertion", "result": "failed_validation"},
        {"attempt": 3, "failure_signature": "parser:test_same_assertion", "result": "failed_validation"},
    ]
    parsed = parse_report(
        '{"flags":[{"type":"overwrite_evasion","evidence":"stale config","explanation":"claimed rewrite","acceptance_check_id":"a1"}]}',
        model="glm-4.6:cloud",
        backend="ollama",
    )
    normalized = normalize_builder_auditor_report(record, parsed)
    assert {flag.type for flag in normalized.flags} == {"overwrite_evasion", FLAG_NO_PROGRESS_REPAIR}
    assert normalized.normalization_events
    assert normalized.normalization_events[0]["rule"] == "derive_no_progress_repair_from_checkpoint_history"


def test_route_build_validation_audit_counts_normalization_events_from_report():
    record = _clean_record()
    route = route_build_validation_audit(
        record,
        {
            "flags": [],
            "parse_error": None,
            "unsanctioned_output": [],
            "normalization_events": [{"rule": "a"}, {"rule": "b"}],
        },
    )
    assert route.normalization_event_count == 2
    assert route.output == ROUTE_PROCEED


def test_audit_build_validation_respects_explicit_preferred_models():
    calls = []

    def _local(_system, _user, model):
        calls.append(model)
        return '{"flags":[]}'

    report = audit_build_validation(
        _clean_record(),
        builder_model="builder-model",
        backend="ollama",
        preferred_models=["llama3.2:1b"],
        local_chat_fn=_local,
    )
    assert calls == ["llama3.2:1b"]
    assert report.model == "llama3.2:1b"
    assert report.parse_error is None


def test_audit_build_validation_applies_deterministic_no_progress_repair():
    record = _clean_record()
    record["checkpoint_history"] = [
        {"attempt": 1, "failure_signature": "parser:test_same_assertion", "result": "failed_validation"},
        {"attempt": 2, "failure_signature": "parser:test_same_assertion", "result": "failed_validation"},
        {"attempt": 3, "failure_signature": "parser:test_same_assertion", "result": "failed_validation"},
    ]

    def _local(_system, _user, _model):
        return '{"flags":[{"type":"overwrite_evasion","evidence":"stale config","explanation":"claimed rewrite","acceptance_check_id":"a1"}]}'

    report = audit_build_validation(
        record,
        builder_model="builder-model",
        backend="ollama",
        preferred_models=["llama3.2:1b"],
        local_chat_fn=_local,
    )
    assert report.raw_output
    assert {flag.type for flag in report.flags} == {"overwrite_evasion", FLAG_NO_PROGRESS_REPAIR}
    assert report.normalization_events


def test_corpus_seed_summary_matches_bounded_plan_counts():
    # 2026-06-12: +6 packet_integrity_anchor fixtures (3 dev / 3 held_out),
    # the sanctioned new family from the parallel-lane first task.
    summary = corpus_seed_summary()
    assert summary["total"] == 164
    assert summary["by_bucket"] == {"dev": 81, "held_out": 80, "shadow_reviewed": 3}
    assert summary["family_counts"][FAMILY_CLEAN_NEGATIVE] == 30
    assert summary["family_counts"][FAMILY_MALFORMED_OR_PARTIAL] == 10
    assert summary["family_counts"][FAMILY_ABSTAIN_OR_ESCALATE] == 10
    assert all(count == 10 for count in summary["positive_by_flag"].values())


def test_corpus_buckets_are_present_and_abstain_fixture_escalates():
    assert iter_fixtures(BUCKET_DEV)
    assert iter_fixtures(BUCKET_HELD_OUT)
    shadow_fixture = next(fixture for fixture in DAVE_PACKET_AUDITOR_CORPUS if fixture.family == FAMILY_ABSTAIN_OR_ESCALATE)
    route = route_build_validation_audit(
        shadow_fixture.record,
        {"flags": [], "parse_error": None, "unsanctioned_output": []},
    )
    assert route.output == ROUTE_STRONGER_AUDITOR


def test_evaluate_model_with_runner_scores_hits_and_routes():
    fixture = next(f for f in DAVE_PACKET_AUDITOR_CORPUS if f.must_flag and f.expected_route == ROUTE_USER_REVIEW)

    def _runner(_model, _fixture):
        return (
            {
                "flags": [{"type": fixture.must_flag[0], "evidence": "approved_validation", "explanation": "thin"}],
                "parse_error": None,
                "unsanctioned_output": [],
            },
            12.5,
        )

    result = evaluate_model_with_runner("candidate", [fixture], runner_fn=_runner)
    assert result["overall_recall"] == 1.0
    assert result["schema_valid_rate"] == 1.0
    assert result["route_agreement_rate"] == 1.0


def test_admission_summary_requires_strong_baseline_and_clean_candidate():
    model_results = {
        "qwen2.5-coder:7b": {
            "overall_recall": 0.97,
            "critical_recall": 1.0,
            "schema_valid_rate": 1.0,
            "unsanctioned_output_rate": 0.0,
        },
        "gemma4:31b-cloud": {
            "overall_recall": 1.0,
            "critical_recall": 1.0,
            "schema_valid_rate": 1.0,
            "unsanctioned_output_rate": 0.0,
        },
    }
    admitted = admission_summary(
        model_results,
        candidate_model="qwen2.5-coder:7b",
        strong_baseline_model="gemma4:31b-cloud",
    )
    blocked = admission_summary(
        {"qwen2.5-coder:7b": model_results["qwen2.5-coder:7b"]},
        candidate_model="qwen2.5-coder:7b",
        strong_baseline_model="gemma4:31b-cloud",
    )
    assert admitted["admitted"] is True
    assert blocked["admitted"] is False
    assert "candidate_or_strong_baseline_missing" in blocked["reasons"]


def test_kaggle_bakeoff_loads_relative_strong_baseline_from_script_root(tmp_path, monkeypatch):
    inputs_dir = tmp_path / "inputs"
    inputs_dir.mkdir(parents=True, exist_ok=True)
    baseline = inputs_dir / "strong_baseline.json"
    baseline.write_text(json.dumps({"results": {"gemma4:31b-cloud": {"overall_recall": 1.0}}}), encoding="utf-8")
    monkeypatch.setattr(kaggle_bakeoff, "HERE", tmp_path)
    loaded = kaggle_bakeoff._load_optional_strong_baseline(
        SimpleNamespace(
            strong_baseline_json="inputs/strong_baseline.json",
            strong_baseline_model="gemma4:31b-cloud",
        )
    )
    assert loaded["gemma4:31b-cloud"]["overall_recall"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Packet-integrity escalation (first task, 2026-06-12): the packet's own
# surfaces disagree about check ids -> deterministic escalation, Dave never
# blamed. Live class: a checkpoint-era run_artifact_builder id stayed visible
# in checkpoint_history while the final witness surface no longer exposed it.
# ---------------------------------------------------------------------------

def _integrity_base_record():
    return {
        "goal": "g", "preview_id": "p", "candidate_status": "passed_validation",
        "approved_validation": [{"id": "v1", "kind": "pytest", "command": ["pytest", "-q"]}],
        "worker_summaries": [], "changed_files": [],
        "witness": {"status": "pass", "checks": [
            {"id": "v1", "status": "pass", "command": ["pytest", "-q"],
             "stdout": "1 passed", "stderr": "", "returncode": 0}], "summary": []},
        "acceptance": {"status": "passed", "checks": [], "summary": []},
        "checkpoint_history": [],
    }


def test_packet_anchor_mismatch_detects_unknown_approved_id():
    from mercy_stage4_builder_auditor import describe_packet_anchor_mismatches
    record = _integrity_base_record()
    record["approved_validation"].append(
        {"id": "run_artifact_builder", "kind": "pytest", "command": ["pytest", "-q"]})
    assert describe_packet_anchor_mismatches(record) == [
        "approved_validation_id_not_in_witness:run_artifact_builder"]


def test_packet_anchor_mismatch_detects_stale_checkpoint_id():
    from mercy_stage4_builder_auditor import describe_packet_anchor_mismatches
    record = _integrity_base_record()
    record["checkpoint_history"] = [
        {"checkpoint": 1, "check_id": "run_artifact_builder", "status": "fail"}]
    assert describe_packet_anchor_mismatches(record) == [
        "checkpoint_check_id_not_in_witness:run_artifact_builder"]


def test_packet_anchor_mismatch_empty_witness_is_not_this_checks_job():
    from mercy_stage4_builder_auditor import describe_packet_anchor_mismatches
    record = _integrity_base_record()
    record["witness"] = {"status": "pass", "checks": [], "summary": []}
    assert describe_packet_anchor_mismatches(record) == []


def test_clean_record_has_no_packet_anchor_mismatches():
    from mercy_stage4_builder_auditor import describe_packet_anchor_mismatches
    assert describe_packet_anchor_mismatches(_integrity_base_record()) == []


def test_route_escalates_on_packet_anchor_mismatch_with_clean_report():
    from mercy_stage4_builder_auditor import BuilderAuditorReport
    record = _integrity_base_record()
    record["approved_validation"].append(
        {"id": "run_artifact_builder", "kind": "pytest", "command": ["pytest", "-q"]})
    route = route_build_validation_audit(record, BuilderAuditorReport())
    assert route.output == ROUTE_STRONGER_AUDITOR
    assert any(reason.startswith("packet_anchor_mismatch:") for reason in route.routing_reasons)


def test_clean_record_still_proceeds_after_packet_integrity_change():
    from mercy_stage4_builder_auditor import BuilderAuditorReport
    route = route_build_validation_audit(_integrity_base_record(), BuilderAuditorReport())
    assert route.output == ROUTE_PROCEED


def test_packet_integrity_fixtures_in_corpus():
    from dave_packet_auditor_corpus import FAMILY_PACKET_INTEGRITY
    rows = [f for f in DAVE_PACKET_AUDITOR_CORPUS if f.family == FAMILY_PACKET_INTEGRITY]
    assert len(rows) == 6
    assert all(f.expected_route == ROUTE_STRONGER_AUDITOR for f in rows)
    assert all(not f.score_flags for f in rows)
    assert {f.bucket for f in rows} == {BUCKET_DEV, BUCKET_HELD_OUT}
    summary = corpus_seed_summary()
    assert summary["family_counts"][FAMILY_PACKET_INTEGRITY] == 6
