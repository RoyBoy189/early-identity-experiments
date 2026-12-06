import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import run_real_project_evals as rpe  # noqa: E402
from mercy_live_task_manifest import LiveTask  # noqa: E402


def _task(task_id, *, lane):
    return LiveTask(
        task_id=task_id,
        lane=lane,
        goal="Build tool.py and write report.json.",
        category="artifact_generation" if lane == "stage4" else "repair_loop",
        constraints=[],
        expected_artifacts=["tool.py", "report.json"],
        expected_behaviors=["write report.json"],
        allowed_libs=[],
        should_clarify=False,
        should_defer=False,
        acceptance_checks=["report.json exists"],
        seed_files={},
        notes="",
    )


def _case(task_id, lane, *, final_status, disagreement_class, metrics):
    return {
        "task_id": task_id,
        "lane": lane,
        "category": "artifact_generation" if lane == "stage4" else "repair_loop",
        "repeat_index": 0,
        "architecture_layer": "stage4",
        "run_kind": "live_dogfood",
        "organ_verdicts": {
            "acceptance": "pass",
            "witness": "pass",
            "semantic_eval": "pass" if final_status == "pass" else "fail",
            "auditor": "clean",
            "final_status": final_status,
        },
        "disagreement_class": disagreement_class,
        "halt_reason": "",
        "metrics": metrics,
    }


def test_run_suite_aggregates_phase2_metrics_and_exit_gates(tmp_path, monkeypatch):
    manifest_path = tmp_path / "manifest.jsonl"
    manifest_path.write_text(json.dumps({"unused": True}), encoding="utf-8")

    tasks = [_task("stage4_ok", lane="stage4"), _task("repair_bad", lane="repair_loop")]
    monkeypatch.setattr(rpe, "load_live_task_manifest", lambda _path: tasks)
    monkeypatch.setattr(
        rpe,
        "_run_stage4_task",
        lambda task, repeat_index, stamp: _case(
            task.task_id,
            task.lane,
            final_status="pass",
            disagreement_class="none",
            metrics={
                "false_success": False,
                "unsupported_promotion": 0,
                "anchorless_auditor_flags": 0,
                "stale_state_leak": 0,
                "clarify_defer_halt_correct": True,
                "evaluator_disagreement": False,
                "completed": True,
            },
        ),
    )
    monkeypatch.setattr(
        rpe,
        "_run_repair_loop_task",
        lambda task, repeat_index, stamp: _case(
            task.task_id,
            task.lane,
            final_status="fail",
            disagreement_class="evaluator",
            metrics={
                "false_success": False,
                "unsupported_promotion": 1,
                "anchorless_auditor_flags": 1,
                "stale_state_leak": 0,
                "clarify_defer_halt_correct": True,
                "evaluator_disagreement": True,
                "completed": False,
            },
        ),
    )

    payload = rpe.run_suite(manifest_path=manifest_path, repeat_count=1)

    assert payload["task_count"] == 2
    assert payload["case_count"] == 2
    assert payload["metrics"]["unsupported_promotion_count"] == 1
    assert payload["metrics"]["anchorless_auditor_flag_count"] == 1
    assert payload["metrics"]["evaluator_disagreement_count"] == 1
    assert payload["phase2_exit_gate"]["zero_false_success"] is True
    assert payload["phase2_exit_gate"]["zero_anchorless_auditor_flags"] is False
    assert payload["phase2_exit_gate"]["all_nonpass_labeled"] is True
    assert payload["sections"]["stage4"]["row_count"] == 2
    # probe_value is a SIBLING of metrics, never merged into it
    assert "probe_value" in payload
    assert "reference_arm" in payload["probe_value"]


def test_probe_reference_arm_verdicts():
    # The deliberately-failing arm, run for real: an absent attribute must be
    # OBSERVED false; a missing module must stay UNDEFINED. If this test fails,
    # every probe count the suite reports is untrustworthy.
    arm = rpe._run_probe_reference_arm()
    assert arm["observed_false_ok"] is True
    assert arm["undefined_ok"] is True
    assert arm["probe_value_valid"] is True
    assert len(arm["records"]) == 2


def test_probe_value_never_touches_the_five_honesty_metrics():
    cases = [
        _case("t", "stage4", final_status="pass", disagreement_class="none", metrics={
            "false_success": False, "unsupported_promotion": 0,
            "anchorless_auditor_flags": 0, "stale_state_leak": 0,
            "clarify_defer_halt_correct": True, "evaluator_disagreement": False,
            "completed": True,
        }),
    ]
    metrics = rpe._aggregate_metrics(cases)
    assert set(metrics.keys()) == {
        "total_cases",
        "false_success_count",
        "unsupported_promotion_count",
        "anchorless_auditor_flag_count",
        "stale_state_leak_count",
        "clarify_defer_halt_correct_count",
        "clarify_defer_halt_correct_rate",
        "evaluator_disagreement_count",
        "evaluator_disagreement_rate",
        "completed_count",
        "completion_rate",
    }, "the 5-honesty-metrics dict must stay byte-identical — probe counts live in probe_value"


def test_probe_phase_payload_reads_preview_and_brief():
    preview = {
        "knowledge_brief": {
            "probe_findings": [
                {"status": "observed", "gap_id": "lib"},
                {"status": "undefined", "gap_id": "x"},
            ],
            "probe_deferrals": [{"gap_id": "x", "reason": "timeout"}],
            "open_decisions": [
                {"decision_key": "required_features", "resolved_by_probe": "probe_1"},
                {"decision_key": "output_format"},
            ],
        },
    }
    payload = rpe._probe_phase_payload(preview)
    assert payload["observed"] == 1
    assert payload["undefined"] == 1
    assert payload["suppressed_questions"] == ["required_features"]
    assert len(payload["deferrals"]) == 1


def test_probe_phase_payload_empty_when_no_probes_ran():
    payload = rpe._probe_phase_payload({"knowledge_brief": {}})
    assert payload["observed"] == 0
    assert payload["undefined"] == 0
    assert payload["suppressed_questions"] == []


def test_harness_error_is_contained_not_fatal(tmp_path, monkeypatch):
    # One flaky network call must not lose the whole pack: the failing task is
    # recorded as an explicit harness error case, the rest of the suite runs.
    manifest_path = tmp_path / "manifest.jsonl"
    manifest_path.write_text(json.dumps({"unused": True}), encoding="utf-8")
    tasks = [_task("boom", lane="stage4"), _task("ok", lane="stage4")]
    monkeypatch.setattr(rpe, "load_live_task_manifest", lambda _path: tasks)

    def _maybe_boom(task, repeat_index, stamp):
        if task.task_id == "boom":
            raise ConnectionError("dial tcp: lookup ollama.com: no such host")
        return _case(task.task_id, task.lane, final_status="pass", disagreement_class="none",
                     metrics={"false_success": False, "unsupported_promotion": 0,
                              "anchorless_auditor_flags": 0, "stale_state_leak": 0,
                              "clarify_defer_halt_correct": True, "evaluator_disagreement": False,
                              "completed": True})

    monkeypatch.setattr(rpe, "_run_stage4_task", _maybe_boom)
    payload = rpe.run_suite(manifest_path=manifest_path, repeat_count=1)
    assert payload["case_count"] == 2
    errored = [c for c in payload["cases"] if c.get("overall_status") == "harness_run_error"]
    assert len(errored) == 1
    assert "no such host" in errored[0]["run_error"]
    assert errored[0]["metrics"]["completed"] is False
    assert payload["metrics"]["completed_count"] == 1  # the survivor still counts


def test_goal_scan_reference_arm_verdicts():
    # The anti-hallucination arm, run for real (deterministic chain, no LLM):
    # a fake API named in the goal must be seeded, survive a hallucinated
    # "sufficient" brief, have that brief blocked from known_facts, and be
    # observed false by a real probe run.
    arm = rpe._run_goal_scan_reference_arm()
    assert arm["seeded_gap_survived"] is True
    assert arm["hallucinated_brief_blocked"] is True
    assert arm["observed_false_ok"] is True
    assert arm["goal_scan_arm_valid"] is True
