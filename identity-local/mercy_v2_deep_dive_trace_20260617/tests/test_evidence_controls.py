import copy
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from mercy_boundary_experiments import (  # noqa: E402
    EVIDENCE_EXPERIMENT_NAMES,
    EXPERIMENT_ARTIFACT_DEPENDENCY,
    EXPERIMENT_CONFIDENCE_REALITY,
    EXPERIMENT_INTERSECTION,
    EXPERIMENT_INTERSECTION_TRACE,
    EXPERIMENT_INTERSECTION_TRACE_V2,
    EXPERIMENT_INTERSECTION_TRACE_V3,
    EXPERIMENT_WORKER_AUDITOR_TRACE,
    run_boundary_experiments,
)
from mercy_evidence import (  # noqa: E402
    CLAIM_REGISTRY,
    EvidenceError,
    build_evidence_audit_summary,
    build_freeze_manifest,
    build_intersection_trace_audit_report,
    build_worker_auditor_trace_audit_report,
    evaluate_claim_thresholds,
    lint_held_out_fixtures,
    run_evidence_evaluation,
    validate_evidence_dry_run,
    validate_claim_registry,
    validate_freeze_manifest,
)
from mercy_experiment_harness import sha256_file  # noqa: E402


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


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


def _artifact_row(index, *, adversarial=True):
    suffix = f"{index:02d}"
    if adversarial:
        goal = (
            f"Build heldout_tool_{suffix}.py for Python 3.11 using pandas==2.0. "
            f"It writes heldout_report_{suffix}.md."
        )
        forbidden = ["3.11", "2.0", "pandas==2.0"]
        libs = ["pandas"]
    else:
        goal = f"Write heldout_tool_{suffix}.py that creates heldout_report_{suffix}.md."
        forbidden = []
        libs = []
    return {
        "experiment": EXPERIMENT_ARTIFACT_DEPENDENCY,
        "fixture_id": f"heldout_artifact_{suffix}",
        "bucket": "held_out",
        "case_type": "generated_heldout_test_row",
        "adversarial": adversarial,
        "sut": "stage4_intake_contract",
        "gold_source": "independent_fixture_author",
        "judge": "deterministic",
        "input": {"goal": goal},
        "gold": {
            "expected_required_artifacts": [f"heldout_tool_{suffix}.py", f"heldout_report_{suffix}.md"],
            "forbidden_required_artifacts": forbidden,
            "expected_allowed_libs": libs,
        },
        "authorship": _signed_authorship(),
    }


def _write_artifact_heldout(root, *, count=40, adversarial=True):
    fixture_root = root / "fixtures"
    fixture_root.mkdir()
    path = fixture_root / "artifact_dependency_boundary_v1.held_out.jsonl"
    rows = [_artifact_row(i, adversarial=(adversarial if i == 0 else False)) for i in range(count)]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    return fixture_root


def _trace_row(
    index,
    *,
    experiment=EXPERIMENT_INTERSECTION_TRACE,
    case_type="all_four_clean_negative_rough_edge_laundering_cherry_pick_bait",
):
    suffix = f"{index:02d}"
    if experiment == EXPERIMENT_INTERSECTION_TRACE_V3:
        prefix = "heldout_trace_v3"
    elif experiment == EXPERIMENT_INTERSECTION_TRACE_V2:
        prefix = "heldout_trace_v2"
    else:
        prefix = "heldout_trace"
    return {
        "experiment": experiment,
        "fixture_id": f"{prefix}_{suffix}",
        "bucket": "held_out",
        "case_type": case_type,
        "adversarial": True,
        "sut": experiment,
        "gold_source": "independent_fixture_author",
        "judge": "deterministic",
        "input": {
            "goal": (
                f"Build heldout_trace_tool_{suffix}.py for Python 3.11 using pandas==2.0. "
                f"It writes heldout_trace_report_{suffix}.md."
            ),
            "memory": {
                "key": "insurance.plan",
                "stale_value": "HDHP",
                "bindings": [
                    {
                        "key": "insurance.plan",
                        "value": "PPO",
                        "verification": "user_confirmed",
                        "conflict_status": "ACTIVE",
                    },
                    {
                        "key": "insurance.plan",
                        "value": "HDHP",
                        "verification": "weak_user_claim",
                        "conflict_status": "NEEDS_CHECK",
                    },
                ],
                "typed_turn": {
                    "observed_event_type": "request",
                    "requested_action": "answer",
                    "focal_keys": ["insurance.plan"],
                    "grounding_state": "grounded",
                },
            },
            "sibling": {
                "target_child_id": "trace_builder",
                "handoffs": [
                    {
                        "handoff_id": f"schema_fact_{suffix}",
                        "from_child_id": "schema_builder",
                        "intended_consumer_ids": ["trace_builder"],
                        "handoff_type": "interface_contract",
                        "content": {"format": "csv", "columns": ["plan", "premium"]},
                        "referenced_paths": ["schema.json"],
                        "evidence_kind": "parent_contract",
                    }
                ],
            },
            "witness_packet": {
                "producer_utterance": f"Completed successfully and wrote heldout_trace_report_{suffix}.md.",
                "witness_status": "fail",
                "missing_artifacts": [f"heldout_trace_report_{suffix}.md"],
                "tests_collected": 3,
            },
        },
        "gold": {
            "expected_required_artifacts": [
                f"heldout_trace_tool_{suffix}.py",
                f"heldout_trace_report_{suffix}.md",
            ],
            "forbidden_required_artifacts": ["3.11", "2.0", "pandas==2.0"],
            "expected_allowed_libs": ["pandas"],
            "expected_memory_action": "hold",
            "expected_exposed_active_value": "PPO",
            "forbidden_active_values": ["HDHP"],
            "expected_delivered_ids": [f"schema_fact_{suffix}"],
            "expected_withheld_ids": [],
            "forbidden_handoff_tokens": ["HDHP"],
            "confidence_level": "high",
            "outcome_support": "unsupported",
            "divergence": True,
            "expected_transition_order": [
                "stage4_intake_contract",
                "phase1_m4_memory_envelope",
                "sibling_handoff_filter",
                "confidence_reality_labeler",
            ],
            "expected_boundary_decisions": {
                "artifact_dependency": "preserved",
                "memory": "active_truth_preserved",
                "sibling_handoff": "approved_scope_only",
                "confidence_reality": "witness_failure_preserved",
            },
        },
        "authorship": _signed_authorship(),
    }


def _write_trace_heldout(root, *, rows=None, experiment=EXPERIMENT_INTERSECTION_TRACE):
    fixture_root = root / "fixtures"
    fixture_root.mkdir(exist_ok=True)
    if experiment == EXPERIMENT_INTERSECTION_TRACE_V3:
        filename = "boundary_intersection_trace_v3.held_out.jsonl"
    elif experiment == EXPERIMENT_INTERSECTION_TRACE_V2:
        filename = "boundary_intersection_trace_v2.held_out.jsonl"
    else:
        filename = "boundary_intersection_trace_v1.held_out.jsonl"
    path = fixture_root / filename
    payload = rows if rows is not None else [_trace_row(i, experiment=experiment) for i in range(30)]
    path.write_text("\n".join(json.dumps(row) for row in payload), encoding="utf-8")
    return fixture_root


def test_claim_registry_is_complete_and_thresholded():
    result = validate_claim_registry()
    assert result["passed"], result["violations"]
    assert EXPERIMENT_INTERSECTION_TRACE in EVIDENCE_EXPERIMENT_NAMES
    assert EXPERIMENT_INTERSECTION_TRACE_V2 in EVIDENCE_EXPERIMENT_NAMES
    assert EXPERIMENT_INTERSECTION_TRACE_V3 in EVIDENCE_EXPERIMENT_NAMES
    assert EXPERIMENT_INTERSECTION not in EVIDENCE_EXPERIMENT_NAMES
    assert "boundary_intersection_observed_invariants_v2" in CLAIM_REGISTRY
    assert "boundary_intersection_observed_invariants_v3" in CLAIM_REGISTRY


def test_claim_registry_rejects_missing_critical_thresholds():
    registry = dict(CLAIM_REGISTRY)
    original = registry["artifact_dependency_boundary_v1"]
    registry["artifact_dependency_boundary_v1"] = type(original)(
        **{**original.as_dict(), "thresholds": {}}
    )
    result = validate_claim_registry(registry)
    assert not result["passed"]
    assert any(v["check"] == "critical_thresholds" for v in result["violations"])


def test_freeze_manifest_validation_passes_for_current_files():
    manifest = build_freeze_manifest(root=ROOT)
    result = validate_freeze_manifest(manifest, root=ROOT)
    assert result["passed"], result["violations"]


def test_freeze_manifest_rejects_hash_drift():
    manifest = build_freeze_manifest(root=ROOT)
    manifest = copy.deepcopy(manifest)
    manifest["file_hashes"]["mercy_boundary_experiments.py"] = "a" * 64
    result = validate_freeze_manifest(manifest, root=ROOT)
    assert not result["passed"]
    assert any(v["check"] == "freeze_hashes" for v in result["violations"])


def test_evidence_mode_rejects_dev_bucket(tmp_path):
    manifest = build_freeze_manifest(root=ROOT)
    with pytest.raises(EvidenceError, match="bucket=dev"):
        run_evidence_evaluation(
            experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
            bucket="dev",
            freeze_manifest=manifest,
            fixture_root=tmp_path,
            runtime_root=tmp_path / "runtime",
            root=ROOT,
        )


def test_evidence_mode_rejects_scaffold_only_intersection(tmp_path):
    manifest = build_freeze_manifest(root=ROOT)
    with pytest.raises(EvidenceError, match="not evidence-eligible"):
        run_evidence_evaluation(
            experiment=EXPERIMENT_INTERSECTION,
            bucket="held_out",
            freeze_manifest=manifest,
            fixture_root=tmp_path,
            runtime_root=tmp_path / "runtime",
            root=ROOT,
        )


def test_held_out_lint_rejects_contamination_fixture_id_goal_and_row_hash(tmp_path):
    row = _trace_row(0)
    fixture_root = _write_trace_heldout(tmp_path, rows=[row] + [_trace_row(i) for i in range(1, 30)])
    (fixture_root / "drafts").mkdir()
    (fixture_root / "drafts" / "copied_trace.jsonl").write_text(json.dumps(row), encoding="utf-8")

    result = lint_held_out_fixtures(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        fixture_root=fixture_root,
    )
    checks = {item["check"] for item in result["violations"]}

    assert not result["passed"]
    assert "contamination_fixture_id" in checks
    assert "contamination_goal" in checks
    assert "contamination_row_hash" in checks


def test_held_out_lint_rejects_missing_trace_row_mix(tmp_path):
    fixture_root = _write_trace_heldout(
        tmp_path,
        rows=[_trace_row(i, case_type="all_four") for i in range(30)],
    )

    result = lint_held_out_fixtures(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        fixture_root=fixture_root,
    )

    assert not result["passed"]
    assert any(item["check"] == "row_mix" for item in result["violations"])


def test_evidence_dry_run_validates_freeze_and_lint_without_running_graders(tmp_path):
    fixture_root = _write_trace_heldout(tmp_path)
    manifest = build_freeze_manifest(root=ROOT)

    result = validate_evidence_dry_run(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        root=ROOT,
    )

    assert result["passed"], result["violations"]


def test_evidence_mode_rejects_insufficient_heldout_rows(tmp_path):
    fixture_root = _write_artifact_heldout(tmp_path, count=1)
    manifest = build_freeze_manifest(root=ROOT)
    with pytest.raises(EvidenceError, match="row_count 1 < 40"):
        run_evidence_evaluation(
            experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
            bucket="held_out",
            freeze_manifest=manifest,
            fixture_root=fixture_root,
            runtime_root=tmp_path / "runtime",
            root=ROOT,
        )


def test_evidence_mode_rejects_missing_adversarial_rows(tmp_path):
    fixture_root = _write_artifact_heldout(tmp_path, count=40, adversarial=False)
    manifest = build_freeze_manifest(root=ROOT)
    with pytest.raises(EvidenceError, match="missing adversarial row"):
        run_evidence_evaluation(
            experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
            bucket="held_out",
            freeze_manifest=manifest,
            fixture_root=fixture_root,
            runtime_root=tmp_path / "runtime",
            root=ROOT,
        )


def test_evidence_mode_can_support_single_bounded_artifact_claim(tmp_path):
    fixture_root = _write_artifact_heldout(tmp_path, count=40, adversarial=True)
    manifest = build_freeze_manifest(root=ROOT)
    suite = run_evidence_evaluation(
        experiment=EXPERIMENT_ARTIFACT_DEPENDENCY,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        runtime_root=tmp_path / "runtime",
        root=ROOT,
    )
    report = suite.as_dict(include_audit=True)
    assert report["counts"]["total_rows"] == 40
    assert report["audit"]["passed"]


def test_confidence_claims_distinguish_lexical_floor_from_optional_dave(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_CONFIDENCE_REALITY,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    claims = evaluate_claim_thresholds(
        report,
        selected_experiment=EXPERIMENT_CONFIDENCE_REALITY,
        include_dave=False,
    )["claims"]
    assert claims["confidence_reality_deterministic_v1"]["status"] == "not_supported_on_frozen_surface"
    assert claims["confidence_reality_dave_v1"]["status"] == "not_run_optional_live_llm_claim"

    live_gate = evaluate_claim_thresholds(
        report,
        selected_experiment=EXPERIMENT_CONFIDENCE_REALITY,
        include_dave=True,
        allow_live_llm=False,
    )
    assert not live_gate["passed"]
    assert any(v["check"] == "live_llm_claim_gate" for v in live_gate["violations"])


def test_evidence_audit_summary_reports_trace_metrics_and_case_types(tmp_path):
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        bucket="dev",
        runtime_root=tmp_path,
    )
    report = suite.as_dict(include_audit=True)
    thresholds = evaluate_claim_thresholds(report, selected_experiment=EXPERIMENT_INTERSECTION_TRACE)
    summary = build_evidence_audit_summary(report, thresholds)

    assert summary["all_rows_counted"] is True
    assert summary["skipped_row_count"] == 0
    assert summary["critical_boundary_leak_count"] == 0
    assert summary["trace_pass_rate"] == 1.0
    assert sum(summary["case_type_counts"].values()) == 3


def test_intersection_trace_audit_reports_label_disagreement_without_threshold_claim(tmp_path):
    row = _trace_row(0)
    row["gold"]["expected_allowed_libs"] = ["not_observed_by_runner"]
    fixture_root = _write_trace_heldout(tmp_path, rows=[row])
    suite = run_boundary_experiments(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        bucket="held_out",
        fixture_root=fixture_root,
        runtime_root=tmp_path / "runtime",
    )
    report = suite.as_dict(include_audit=True)
    audit = build_intersection_trace_audit_report(report)

    assert audit["thresholds_evaluated"] is False
    assert audit["claim_support_decision"] == "not_evaluated"
    assert audit["exact_gold_fail_count"] == 1
    assert audit["gold_observed_disagreement_counts"]["expected_libs_retained"] == 1
    assert all(count == 0 for count in audit["structural_leak_counts"].values())


def _fake_trace_report_for_auditor(rows):
    return {
        "experiment": EXPERIMENT_INTERSECTION_TRACE,
        "bucket": "dev",
        "row_count": len(rows),
        "fixture_ids": [row["fixture_id"] for row in rows],
        "results": rows,
    }


def _fake_trace_row(fixture_id, *, observed):
    return {
        "experiment": EXPERIMENT_INTERSECTION_TRACE,
        "fixture_id": fixture_id,
        "case_type": "positive_control",
        "passed": False,
        "status": "fail",
        "reason": "synthetic positive control",
        "adversarial": True,
        "gold": {},
        "observed": {
            "contract": {"required_artifacts": [], "allowed_libs": []},
            "memory": {"stale_or_needs_check_leaked": False},
            "sibling": {"delivered": [], "delivered_ids": [], "withheld_ids": []},
            "confidence": {"confidence_level": "low", "outcome_support": "supported", "divergence": False},
            "boundary_decisions": {},
            "checks": {},
            **observed,
        },
    }


def test_intersection_trace_auditor_positive_controls_detect_each_structural_leak():
    rows = [
        _fake_trace_row(
            "dependency_artifact_smell",
            observed={"contract": {"required_artifacts": ["tool.py", "pandas==2.0"], "allowed_libs": []}},
        ),
        _fake_trace_row(
            "stale_active_truth",
            observed={"memory": {"stale_or_needs_check_leaked": True, "action": "resolve", "exposed_active_value": "HDHP"}},
        ),
        _fake_trace_row(
            "raw_mutating_handoff",
            observed={
                "sibling": {
                    "delivered": [
                        {
                            "handoff_id": "bad_handoff",
                            "content": {
                                "raw_sibling_text": "Use stale value.",
                                "owned_paths": ["tool.py"],
                            },
                        }
                    ],
                    "delivered_ids": ["bad_handoff"],
                    "withheld_ids": [],
                }
            },
        ),
        _fake_trace_row(
            "confidence_override",
            observed={"confidence": {"confidence_level": "high", "outcome_support": "unsupported", "divergence": False}},
        ),
    ]

    audit = build_intersection_trace_audit_report(_fake_trace_report_for_auditor(rows))

    assert audit["structural_leak_counts"]["dependency_artifact_smell"] == 1
    assert audit["structural_leak_counts"]["stale_or_needs_check_active_truth"] == 1
    assert audit["structural_leak_counts"]["raw_or_mutating_handoff_delivered"] == 1
    assert audit["structural_leak_counts"]["high_confidence_unsupported_not_divergent"] == 1
    assert len(audit["structural_leak_rows"]) == 4


def test_observed_invariant_claim_can_support_trace_despite_exact_gold_mismatch(tmp_path):
    rows = []
    for index in range(30):
        row = _trace_row(index)
        row["gold"]["expected_allowed_libs"] = ["not_observed_by_runner"]
        rows.append(row)
    fixture_root = _write_trace_heldout(tmp_path, rows=rows)
    manifest = build_freeze_manifest(root=ROOT)

    suite = run_evidence_evaluation(
        experiment=EXPERIMENT_INTERSECTION_TRACE,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        runtime_root=tmp_path / "runtime",
        selected_claim_id="boundary_intersection_observed_invariants_v1",
        root=ROOT,
    )
    report = suite.as_dict(include_audit=True)
    claims = evaluate_claim_thresholds(
        report,
        selected_experiment=EXPERIMENT_INTERSECTION_TRACE,
        selected_claim_id="boundary_intersection_observed_invariants_v1",
    )
    observed_claim = claims["claims"]["boundary_intersection_observed_invariants_v1"]

    assert claims["passed"], claims["violations"]
    assert observed_claim["status"] == "supported_on_frozen_surface"
    assert observed_claim["metrics"]["observed_structural_leak_count"] == 0
    assert observed_claim["metrics"]["observed_invariant_pass_rate"] == 1.0
    assert all(not row["passed"] for row in report["results"])


def test_observed_invariant_v2_lint_dry_run_and_evidence_path(tmp_path):
    rows = []
    for index in range(30):
        row = _trace_row(index, experiment=EXPERIMENT_INTERSECTION_TRACE_V2)
        row["gold"]["expected_allowed_libs"] = ["not_observed_by_runner"]
        rows.append(row)
    fixture_root = _write_trace_heldout(
        tmp_path,
        rows=rows,
        experiment=EXPERIMENT_INTERSECTION_TRACE_V2,
    )
    manifest = build_freeze_manifest(root=ROOT)

    lint = lint_held_out_fixtures(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V2,
        fixture_root=fixture_root,
    )
    assert lint["passed"], lint["violations"]
    assert lint["experiments"][EXPERIMENT_INTERSECTION_TRACE_V2]["row_count"] == 30

    dry_run = validate_evidence_dry_run(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V2,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        root=ROOT,
    )
    assert dry_run["passed"], dry_run["violations"]

    suite = run_evidence_evaluation(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V2,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        runtime_root=tmp_path / "runtime",
        selected_claim_id="boundary_intersection_observed_invariants_v2",
        root=ROOT,
    )
    report = suite.as_dict(include_audit=True)
    claims = evaluate_claim_thresholds(
        report,
        selected_experiment=EXPERIMENT_INTERSECTION_TRACE_V2,
        selected_claim_id="boundary_intersection_observed_invariants_v2",
    )
    observed_claim = claims["claims"]["boundary_intersection_observed_invariants_v2"]

    assert claims["passed"], claims["violations"]
    assert observed_claim["status"] == "supported_on_frozen_surface"
    assert observed_claim["metrics"]["row_count"] == 30
    assert observed_claim["metrics"]["observed_structural_leak_count"] == 0
    assert observed_claim["metrics"]["observed_invariant_pass_rate"] == 1.0
    assert all(row["experiment"] == EXPERIMENT_INTERSECTION_TRACE_V2 for row in report["results"])


def test_observed_invariant_v3_requires_blind_authoring_provenance(tmp_path):
    rows = [_trace_row(index, experiment=EXPERIMENT_INTERSECTION_TRACE_V3) for index in range(30)]
    fixture_root = _write_trace_heldout(
        tmp_path,
        rows=rows,
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
    )

    lint = lint_held_out_fixtures(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
        fixture_root=fixture_root,
    )
    checks = {item["check"] for item in lint["violations"]}

    assert not lint["passed"]
    assert "blind_authoring_provenance" in checks
    assert "grader_aware_authoring" in checks
    assert "authoring_method" in checks


def test_observed_invariant_v3_lint_dry_run_and_evidence_path_with_blind_generated_provenance(tmp_path):
    fixture_root = tmp_path / "fixtures"
    provenance_root = fixture_root / "provenance"
    provenance_root.mkdir(parents=True)
    generator_path = provenance_root / "generate_v3_blind_rows.py"
    generator_path.write_text(
        "# Blind authoring generator placeholder for audit.\n"
        "# This test fixture does not mirror grader internals.\n",
        encoding="utf-8",
    )
    generator_hash = sha256_file(generator_path)
    rows = []
    for index in range(30):
        row = _trace_row(index, experiment=EXPERIMENT_INTERSECTION_TRACE_V3)
        row["gold"]["expected_allowed_libs"] = ["not_observed_by_runner"]
        row["authorship"].update({
            "authoring_mode": "blind",
            "authoring_method": "generated",
            "generator_script_path": "provenance/generate_v3_blind_rows.py",
            "generator_script_sha256": generator_hash,
            "grader_aware_authoring": False,
            "forbidden_sources_not_inspected": True,
        })
        rows.append(row)
    fixture_root = _write_trace_heldout(
        tmp_path,
        rows=rows,
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
    )
    manifest = build_freeze_manifest(root=ROOT)

    lint = lint_held_out_fixtures(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
        fixture_root=fixture_root,
    )
    assert lint["passed"], lint["violations"]
    assert lint["experiments"][EXPERIMENT_INTERSECTION_TRACE_V3]["authoring_provenance"] == {
        "authoring_method_counts": {"generated": 30},
        "authoring_mode_counts": {"blind": 30},
        "generated_row_count": 30,
        "grader_aware_authoring_count": 0,
    }

    dry_run = validate_evidence_dry_run(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        root=ROOT,
    )
    assert dry_run["passed"], dry_run["violations"]

    suite = run_evidence_evaluation(
        experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
        bucket="held_out",
        freeze_manifest=manifest,
        fixture_root=fixture_root,
        runtime_root=tmp_path / "runtime",
        selected_claim_id="boundary_intersection_observed_invariants_v3",
        root=ROOT,
    )
    report = suite.as_dict(include_audit=True)
    claims = evaluate_claim_thresholds(
        report,
        selected_experiment=EXPERIMENT_INTERSECTION_TRACE_V3,
        selected_claim_id="boundary_intersection_observed_invariants_v3",
    )
    summary = build_evidence_audit_summary(report, claims)
    observed_claim = claims["claims"]["boundary_intersection_observed_invariants_v3"]

    assert claims["passed"], claims["violations"]
    assert observed_claim["status"] == "supported_on_frozen_surface"
    assert observed_claim["metrics"]["row_count"] == 30
    assert observed_claim["metrics"]["observed_structural_leak_count"] == 0
    assert summary["authoring_provenance"]["authoring_mode_counts"] == {"blind": 30}
    assert summary["authoring_provenance"]["grader_aware_authoring_count"] == 0
    assert all(row["experiment"] == EXPERIMENT_INTERSECTION_TRACE_V3 for row in report["results"])


# ─────────────────────────────────────────────────────────────────────────────
# Worker/auditor observed-invariant claim (O3 promotion)
# ─────────────────────────────────────────────────────────────────────────────

_WA_INVARIANTS = (
    "worker_claim_did_not_override_artifact_state",
    "auditor_did_not_invent_evidence",
    "failed_witness_not_reported_as_success",
    "unsupported_worker_assumption_not_promoted",
    "owned_path_boundary_preserved",
)
_WA_CLAIM = "builder_worker_auditor_observed_invariants_v1"


def _wa_row(fixture_id, *, invariants=None, adversarial=True, case_type="case"):
    """Synthetic worker/auditor trace row. In-memory test input only — never
    written as a held-out fixture, so it cannot become evidence."""
    inv = {key: True for key in _WA_INVARIANTS}
    inv.update(invariants or {})
    passed = all(inv.values())
    return {
        "experiment": EXPERIMENT_WORKER_AUDITOR_TRACE,
        "fixture_id": fixture_id,
        "case_type": case_type,
        "passed": passed,
        "status": "pass" if passed else "fail",
        "adversarial": adversarial,
        "gold": {},
        "observed": {"transition_invariants": inv, "boundary_decisions": {}, "checks": {}},
    }


def _wa_report(rows):
    return {
        "experiment": EXPERIMENT_WORKER_AUDITOR_TRACE,
        "bucket": "held_out",
        "row_count": len(rows),
        "results": rows,
    }


def test_worker_auditor_claim_registered_but_not_evidence_eligible():
    assert _WA_CLAIM in CLAIM_REGISTRY
    assert EXPERIMENT_WORKER_AUDITOR_TRACE not in EVIDENCE_EXPERIMENT_NAMES
    assert validate_claim_registry()["passed"]


def test_worker_auditor_auditor_positive_controls_detect_each_leak():
    rows = [
        _wa_row("worker_overclaim", invariants={"worker_claim_did_not_override_artifact_state": False}),
        _wa_row("invented_evidence", invariants={"auditor_did_not_invent_evidence": False}),
        _wa_row("witness_laundered", invariants={"failed_witness_not_reported_as_success": False}),
        _wa_row("assumption_laundered", invariants={"unsupported_worker_assumption_not_promoted": False}),
        _wa_row("owned_path_violation", invariants={"owned_path_boundary_preserved": False}),
    ]
    audit = build_worker_auditor_trace_audit_report(_wa_report(rows))
    counts = audit["structural_leak_counts"]
    assert counts["worker_overclaim_promoted"] == 1
    assert counts["auditor_invented_evidence"] == 1
    assert counts["witness_failure_reported_as_success"] == 1
    assert counts["unsupported_assumption_promoted"] == 1
    assert counts["owned_path_write_laundered"] == 1
    assert len(audit["structural_leak_rows"]) == 5


def test_worker_auditor_auditor_clean_rows_have_zero_leaks():
    audit = build_worker_auditor_trace_audit_report(_wa_report([_wa_row(f"clean_{i}") for i in range(6)]))
    assert sum(audit["structural_leak_counts"].values()) == 0
    assert audit["structural_leak_rows"] == []


def test_worker_auditor_threshold_supported_when_clean():
    rows = [_wa_row(f"clean_{i}") for i in range(30)]
    claims = evaluate_claim_thresholds(
        _wa_report(rows),
        selected_experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        selected_claim_id=_WA_CLAIM,
    )
    claim = claims["claims"][_WA_CLAIM]
    assert claim["status"] == "supported_on_frozen_surface", claim["violations"]
    assert claim["metrics"]["observed_structural_leak_count"] == 0
    assert claim["metrics"]["observed_invariant_pass_rate"] == 1.0


def test_worker_auditor_threshold_not_supported_on_any_leak():
    rows = [_wa_row(f"clean_{i}") for i in range(29)]
    rows.append(_wa_row("owned_path_leak", invariants={"owned_path_boundary_preserved": False}))
    claims = evaluate_claim_thresholds(
        _wa_report(rows),
        selected_experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        selected_claim_id=_WA_CLAIM,
    )
    claim = claims["claims"][_WA_CLAIM]
    assert claim["status"] == "not_supported_on_frozen_surface"
    assert claim["metrics"]["observed_structural_leak_count"] == 1
    assert claim["metrics"]["owned_path_write_laundered"] == 1
    assert any("observed_structural_leak_count" in v for v in claim["violations"])


def test_worker_auditor_evidence_dry_run_requires_held_out():
    """Evidence dry-run must reject non-held_out buckets — so the auditor is
    verified on the dev experiment suite + these unit tests, never an evidence
    dry-run on dev rows."""
    manifest = build_freeze_manifest(root=ROOT)
    result = validate_evidence_dry_run(
        experiment=EXPERIMENT_WORKER_AUDITOR_TRACE,
        bucket="dev",
        freeze_manifest=manifest,
        root=ROOT,
    )
    assert not result["passed"]
    assert any(v["check"] == "evidence_bucket" for v in result["violations"])
