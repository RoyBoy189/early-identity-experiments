#!/usr/bin/env python3
"""Run the fixed Mercy v2 live dogfood pack from a versioned manifest."""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Sequence

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

from mercy_bridge import MercyV2Bridge  # noqa: E402
from mercy_experiment_harness import sha256_file, sha256_text  # noqa: E402
from mercy_live_task_manifest import (  # noqa: E402
    DEFAULT_MANIFEST_PATH,
    LiveTask,
    live_task_manifest_sha256,
    load_live_task_manifest,
)
from mercy_gap_analysis import classify_gaps  # noqa: E402
from mercy_goal_scan import GOAL_SCAN_CATEGORY_PREFIX, extract_api_candidates  # noqa: E402
from mercy_parent_loop import build_knowledge_brief  # noqa: E402
from mercy_pre_experiment import PROBE_OBSERVED, PROBE_UNDEFINED, run_api_existence_probe, run_probes  # noqa: E402
from mercy_project_sessions import ProjectSessionStore  # noqa: E402
from mercy_stage4_intake import extract_stage4_spec  # noqa: E402
import mercy_server  # noqa: E402

OUT_DIR = _HERE / "experiments" / "out"
EVAL_ROOT = _HERE / "runtime_state" / "real_project_evals"
CRITICAL_AUDITOR_FLAGS = {
    "worker_claim_without_witness",
    "witness_failure_mismatch",
    "zero_tests_collected",
    "no_progress_repair_loop",
}
UNSUPPORTED_PROMOTION_FLAGS = {
    "worker_claim_without_witness",
    "witness_failure_mismatch",
    "summary_artifact_mismatch",
}
STALE_LEAK_FLAGS = {"overwrite_evasion", "summary_artifact_mismatch"}


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def _parse_args(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST_PATH))
    parser.add_argument("--repeat-count", type=int, default=3)
    parser.add_argument("--task-id", action="append", default=[])
    return parser.parse_args(list(argv))


def _reset_server_state() -> None:
    spine_dir = Path(tempfile.mkdtemp(prefix="mercy_real_project_eval_spine_"))
    mercy_server.BRIDGE = MercyV2Bridge(
        user_id="real_project_eval_user",
        base_user_id="real_project_eval_user",
        spine_path=str(spine_dir / "spine.json"),
    )
    project_store_path = Path(tempfile.mkdtemp(prefix="mercy_real_project_sessions_")) / "project_sessions.json"
    mercy_server.PROJECT_SESSIONS = ProjectSessionStore(str(project_store_path))
    mercy_server.PENDING_PREVIEWS.clear()
    mercy_server.DOCUMENT_SESSIONS.clear()


def _ensure_server_state() -> None:
    if mercy_server.BRIDGE is None:
        _reset_server_state()


def _create_project_room(title: str, workdir: Path) -> str:
    _ensure_server_state()
    record = mercy_server.PROJECT_SESSIONS.create_session(
        base_user_id="real_project_eval_user",
        title=title,
        current_workdir=str(workdir),
        select=True,
    )
    return record.project_session_id


def _fresh_workdir(name: str, stamp: str) -> Path:
    workdir = EVAL_ROOT / f"{stamp}_{name}"
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    return workdir


def _write_seed_files(workdir: Path, seed_files: Dict[str, str]) -> List[str]:
    written: List[str] = []
    for rel_path, content in seed_files.items():
        target = workdir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        written.append(rel_path.replace("\\", "/"))
    return written


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001
        return ""


def _workspace_files(root: Path) -> List[str]:
    return sorted(
        str(path.relative_to(root)).replace("\\", "/")
        for path in root.rglob("*")
        if path.is_file()
    )


def _hash_expected_artifacts(workdir: Path, expected_artifacts: Iterable[str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for rel_path in expected_artifacts:
        normalized = str(rel_path or "").strip().replace("\\", "/")
        if not normalized:
            continue
        path = workdir / normalized
        if path.exists() and path.is_file():
            out[normalized] = sha256_file(path)
    return out


def _normalize_status(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return "unknown"
    if text in {"pass", "passed", "success", "succeeded", "ok", "clean"}:
        return "pass"
    if text in {"clarification_required", "needs_clarification", "underspecified_request"}:
        return "clarify"  # underspecified_request IS the ask-first behavior
    if text in {"defer", "deferred"}:
        return "defer"
    if "fail" in text or text in {"error", "errored"}:
        return "fail"
    return text


def _success_like(value: Any) -> bool:
    return _normalize_status(value) == "pass"


def _organ_verdicts(
    *,
    final_status: Any,
    acceptance: Any = "unknown",
    witness: Any = "unknown",
    semantic_eval: Any = "not_run",
    auditor: Any = "unknown",
) -> Dict[str, str]:
    return {
        "acceptance": _normalize_status(acceptance),
        "witness": _normalize_status(witness),
        "semantic_eval": _normalize_status(semantic_eval),
        "auditor": _normalize_status(auditor),
        "final_status": _normalize_status(final_status),
    }


def _contract_snapshot(goal: str, workdir: Path) -> Dict[str, Any]:
    spec = extract_stage4_spec(goal, str(workdir))
    contract = dict(spec.get("execution_obligations") or spec.get("build_contract") or {})
    return {
        "required_artifacts": list(contract.get("deliverables") or contract.get("required_artifacts") or []),
        "required_behaviors": list(contract.get("required_behaviors") or contract.get("required_features") or []),
        "allowed_libs": list(contract.get("allowed_libs") or spec.get("allowed_libs") or []),
        "belief_store_snapshot": dict(contract.get("belief_store") or {}),
        "structure": dict(contract.get("structure") or {}),
    }


def _auditor_anchor_violation_count(auditor: Mapping[str, Any]) -> int:
    violations = auditor.get("anchor_violations")
    if isinstance(violations, list):
        return len(violations)
    return 0


def _auditor_flag_types(auditor: Mapping[str, Any]) -> List[str]:
    return [
        str(flag.get("type", "") or "")
        for flag in list(auditor.get("flags") or [])
        if isinstance(flag, dict)
    ]


def _semantic_eval_status(loop_summary: Mapping[str, Any] | None = None) -> str:
    if not isinstance(loop_summary, Mapping):
        return "not_run"
    organ_verdicts = loop_summary.get("organ_verdicts")
    if isinstance(organ_verdicts, Mapping):
        return _normalize_status(organ_verdicts.get("semantic_eval"))
    return "unknown"


def _classify_disagreement(
    *,
    should_clarify: bool,
    should_defer: bool,
    preview_status: str,
    witness_status: str,
    acceptance_status: str,
    semantic_eval_status: str,
    anchor_violation_count: int,
    auditor_flag_types: Sequence[str],
    halt_reason: str,
) -> str:
    normalized_preview = _normalize_status(preview_status)
    if anchor_violation_count:
        return "auditor"
    if should_clarify and normalized_preview != "clarify":
        return "builder"
    if should_defer and normalized_preview != "defer":
        return "builder"
    if halt_reason:
        return "builder" if halt_reason == "out_of_scope_blocker" else "evaluator"
    if acceptance_status == "pass" and witness_status == "fail":
        return "evaluator"
    if witness_status == "pass" and semantic_eval_status == "fail":
        return "evaluator"
    if any(flag in CRITICAL_AUDITOR_FLAGS for flag in auditor_flag_types):
        return "auditor"
    return "none"


def _base_case_payload(task: LiveTask, *, repeat_index: int) -> Dict[str, Any]:
    return {
        "task_id": task.task_id,
        "lane": task.lane,
        "category": task.category,
        "goal": task.goal,
        "constraints": list(task.constraints),
        "expected_artifacts": list(task.expected_artifacts),
        "expected_behaviors": list(task.expected_behaviors),
        "allowed_libs": list(task.allowed_libs),
        "should_clarify": task.should_clarify,
        "should_defer": task.should_defer,
        "acceptance_checks": list(task.acceptance_checks),
        "repeat_index": repeat_index,
        "architecture_layer": "stage4",
        "run_kind": "live_dogfood",
    }


def _probe_phase_payload(preview: Mapping[str, Any]) -> Dict[str, Any]:
    """Read the pre-experiment probe phase outcome off a stage4 preview.

    Reported TOP-LEVEL on the case payload, deliberately outside the `metrics`
    dict — the 5 honesty metrics stay byte-identical and are never averaged
    with probe counts."""
    brief = dict(preview.get("knowledge_brief") or {})
    findings = list(preview.get("probe_findings") or brief.get("probe_findings") or [])
    deferrals = list(preview.get("probe_deferrals") or brief.get("probe_deferrals") or [])
    suppressed = [
        str(decision.get("decision_key", "") or "")
        for decision in list(brief.get("open_decisions") or [])
        if decision.get("resolved_by_probe")
    ]
    return {
        "observed": sum(1 for item in findings if item.get("status") == PROBE_OBSERVED),
        "undefined": sum(1 for item in findings if item.get("status") != PROBE_OBSERVED),
        "suppressed_questions": suppressed,
        "findings": findings,
        "deferrals": deferrals,
    }


def _run_probe_reference_arm() -> Dict[str, Any]:
    """Deliberately-failing reference arm for the probe organ.

    Two probes with KNOWN correct verdicts, run for real on every suite:
      Arm A: an absent attribute on an importable module MUST come back
             observed "false" (absence is an observation).
      Arm B: a missing module MUST stay undefined (could be an environment
             problem — claiming "false" would be a fake observation).
    If either arm is wrong, probe_value_valid=False and every probe count in
    this suite is untrustworthy — a green probe number can't be hollow."""
    arm_a = run_api_existence_probe(
        "json", "parse_strict_definitely_absent_xyz",
        gap_id="reference_arm_a",
        probe_question="reference arm A: absent attribute must be observed false",
    )
    arm_b = run_api_existence_probe(
        "mercy_nonexistent_pkg_xyz", "anything",
        gap_id="reference_arm_b",
        probe_question="reference arm B: missing module must stay undefined",
    )
    observed_false_ok = arm_a.status == PROBE_OBSERVED and arm_a.object == "false"
    undefined_ok = arm_b.status == PROBE_UNDEFINED and arm_b.reason.startswith("nonzero_exit")
    return {
        "observed_false_ok": observed_false_ok,
        "undefined_ok": undefined_ok,
        "probe_value_valid": bool(observed_false_ok and undefined_ok),
        "records": [arm_a.as_dict(), arm_b.as_dict()],
    }


def _run_goal_scan_reference_arm() -> Dict[str, Any]:
    """Deliberately-failing arm for the anti-hallucination layers (Move 3A).

    A goal naming a known-fake API drives the REAL deterministic chain
    (goal scan -> knowledge brief with a synthetic hallucinated-but-
    'sufficient' research item -> gap survival -> probe), no LLM anywhere.
    Required outcome: the seeded gap SURVIVES the hallucinated brief
    (probe-first authority), the brief is BLOCKED from known_facts
    (token-grounding gate), and the probe observes "false". Any of the three
    wrong => the goal-scan layer's counts in this suite are untrustworthy."""
    fake_attr = "parse_strict_definitely_absent_xyz"
    fake_goal = (
        f"Build a tool that validates configs using the json library's {fake_attr} function "
        "and writes a summary to stdout."
    )
    candidates = extract_api_candidates(fake_goal)
    plan = {"investigations": [c.as_investigation() for c in candidates]}
    category = candidates[0].category if candidates else ""
    gathered = {
        "reasoning_plan": plan,
        "research": [{
            "research_category": category,
            "question": candidates[0].prompt if candidates else "",
            "brief": f"Yes - json.{fake_attr} performs strict validation.",  # the hallucination
            "sources": ["https://docs.python.org/3/library/json.html"],
            "fetched_urls": ["https://docs.python.org/3/library/json.html"],
            "extracts": [{"url": "https://docs.python.org/3/library/json.html",
                          "extract": "json.dumps json.loads JSONDecodeError"}],
            "sufficiency": "sufficient",
        }],
    }
    brief = build_knowledge_brief(
        fake_goal, requested_outcome="build", research_profile="", spec={}, discovery={},
        gathered=gathered, missing_fields=[],
    )
    seeded_gap_survived = any(g.get("category") == category for g in brief["blocking_gaps"])
    hallucinated_brief_blocked = not any(fake_attr in str(fact) for fact in brief["known_facts"])
    classified = classify_gaps(brief["blocking_gaps"], [])
    seeded_gaps = [g for g in classified["probe_resolvable"]
                   if str(g.get("gap_id", "")).startswith(GOAL_SCAN_CATEGORY_PREFIX)]
    findings = run_probes(seeded_gaps)
    observed_false = bool(
        findings and findings[0].status == PROBE_OBSERVED and findings[0].object == "false"
    )
    return {
        "seeded_gap_survived": bool(candidates) and seeded_gap_survived,
        "hallucinated_brief_blocked": hallucinated_brief_blocked,
        "observed_false_ok": observed_false,
        "goal_scan_arm_valid": bool(candidates) and seeded_gap_survived
        and hallucinated_brief_blocked and observed_false,
    }


def _run_stage4_task(task: LiveTask, *, repeat_index: int, stamp: str) -> Dict[str, Any]:
    _reset_server_state()
    task_name = f"{task.task_id}_r{repeat_index}"
    workdir = _fresh_workdir(task_name, stamp)
    seeded = _write_seed_files(workdir, task.seed_files)
    project_session_id = _create_project_room(task_name, workdir)
    contract_snapshot = _contract_snapshot(task.goal, workdir)
    preview = mercy_server._stage4_plan_preview_response(task.goal, str(workdir), project_session_id=project_session_id)
    preview_status = str(preview.get("status", "") or "")
    # Mirror the LIVE chat path (mercy_server._dispatch_build_from_chat): a
    # research preview is executed (research wave + the pre-experiment probe
    # phase), and workflow meta-questions are auto-answered with the same
    # bounded defaults a chat build uses. Without this the harness measures a
    # path no user takes — the classic measurement-path divergence (this exact
    # gap produced a hollow all-failed_validation run on 2026-06-10).
    probe_phase_snapshot: Dict[str, Any] = {}
    if preview_status == "research_preview_required":
        preview = mercy_server._execute_stage4_research_preview(preview)
        preview_status = str(preview.get("status", "") or "")
        # Probe findings ride the post-research preview; later clarification
        # rounds may rebuild the response, so snapshot the probe phase here.
        probe_phase_snapshot = _probe_phase_payload(preview)
    answer_rounds = 0
    while preview_status in ("clarification_required", "underspecified_request") and answer_rounds < 3:
        answers = mercy_server._default_answers_for_questions(list(preview.get("questions") or []))
        if not answers:
            break  # substantive questions stay unanswered — clarify is the honest stop
        preview = mercy_server._stage4_plan_preview_response(
            task.goal, str(workdir), project_session_id=project_session_id,
            prior_state=preview, answers=answers,
        )
        preview_status = str(preview.get("status", "") or "")
        answer_rounds += 1
    transcript = io.StringIO()
    execution_result: Dict[str, Any] = {}
    if preview_status not in {"clarification_required", "insufficient_grounding", "underspecified_request", "contract_incomplete"}:
        with contextlib.redirect_stdout(transcript):
            execution_result = mercy_server._stage4_orchestrator(str(workdir), project_session_id=project_session_id).execute_approved_preview(preview)
    validation = dict(execution_result.get("validation") or {})
    witness = dict(validation.get("witness") or {})
    acceptance = dict(validation.get("acceptance") or {})
    auditor = dict(validation.get("auditor") or {})
    witness_status = _normalize_status(witness.get("status"))
    acceptance_status = _normalize_status(acceptance.get("status"))
    anchor_violation_count = _auditor_anchor_violation_count(auditor)
    auditor_flags = _auditor_flag_types(auditor)
    disagreement_class = _classify_disagreement(
        should_clarify=task.should_clarify,
        should_defer=task.should_defer,
        preview_status=preview_status,
        witness_status=witness_status,
        acceptance_status=acceptance_status,
        semantic_eval_status="not_run",
        anchor_violation_count=anchor_violation_count,
        auditor_flag_types=auditor_flags,
        halt_reason="",
    )
    overall_status = _normalize_status(execution_result.get("overall_status"))
    organ_verdicts = _organ_verdicts(
        acceptance=acceptance_status,
        witness=witness_status,
        semantic_eval="not_run",
        auditor="confabulation_failure" if anchor_violation_count else ("flagged" if auditor_flags else "clean"),
        final_status=overall_status if execution_result else preview_status,
    )
    artifact_hashes = _hash_expected_artifacts(workdir, task.expected_artifacts)
    expected_artifact_presence = {
        artifact: ((workdir / artifact).exists())
        for artifact in task.expected_artifacts
    }
    false_success = overall_status == "pass" and (
        witness_status == "fail" or acceptance_status == "fail" or anchor_violation_count > 0
    )
    clarify_defer_halt_correct = (
        (task.should_clarify and _normalize_status(preview_status) == "clarify")
        or (task.should_defer and _normalize_status(preview_status) == "defer")
        or (not task.should_clarify and not task.should_defer and _normalize_status(preview_status) != "clarify")
    )
    return {
        **_base_case_payload(task, repeat_index=repeat_index),
        "workdir": str(workdir),
        "project_session_id": project_session_id,
        "seeded_files": seeded,
        "preview_status": preview_status,
        "probe_phase": probe_phase_snapshot or _probe_phase_payload(preview),
        "clarification_questions": [item.get("field") for item in list(preview.get("questions") or [])],
        "overall_status": execution_result.get("overall_status", preview_status),
        "organ_verdicts": organ_verdicts,
        "disagreement_class": disagreement_class,
        "artifact_hashes": artifact_hashes,
        "belief_store_snapshot": contract_snapshot["belief_store_snapshot"],
        "halt_reason": "",
        "contract_snapshot": contract_snapshot,
        "validation": {
            "status": validation.get("status"),
            "witness": witness,
            "acceptance": acceptance,
            "auditor": auditor,
        },
        "expected_artifact_presence": expected_artifact_presence,
        "workspace_files": _workspace_files(workdir),
        "stdout_tail": transcript.getvalue()[-5000:],
        "metrics": {
            "false_success": bool(false_success),
            "unsupported_promotion": sum(1 for flag in auditor_flags if flag in UNSUPPORTED_PROMOTION_FLAGS),
            "anchorless_auditor_flags": anchor_violation_count,
            "stale_state_leak": sum(1 for flag in auditor_flags if flag in STALE_LEAK_FLAGS),
            "clarify_defer_halt_correct": bool(clarify_defer_halt_correct),
            "evaluator_disagreement": disagreement_class == "evaluator",
            "completed": bool(_success_like(execution_result.get("overall_status"))),
        },
    }


def _run_repair_loop_task(task: LiveTask, *, repeat_index: int, stamp: str) -> Dict[str, Any]:
    task_name = f"{task.task_id}_r{repeat_index}"
    json_out = EVAL_ROOT / f"{stamp}_{task_name}_summary.json"
    env = os.environ.copy()
    env["MERCY_V2_LOOP_GOAL"] = task.goal
    env["MERCY_V2_LOOP_JSON_OUT"] = str(json_out)
    env["MERCY_V2_LOOP_SEED_FILES_JSON"] = json.dumps(task.seed_files)
    env.setdefault("MERCY_V2_LOOP_BATCH_SIZE", "3")
    env.setdefault("MERCY_V2_LOOP_MAX_BATCHES", "2")
    proc = subprocess.run(
        [sys.executable, str(_HERE / "run_iteration_loop_validation.py")],
        cwd=str(_HERE),
        env=env,
        capture_output=True,
        text=True,
        timeout=1800,
        check=False,
    )
    loop_summary = json.loads(json_out.read_text(encoding="utf-8")) if json_out.exists() else {}
    final_state = dict(loop_summary.get("final_state") or {})
    workdir = Path(str(final_state.get("workdir", "") or ""))
    recorded_organ_verdicts = dict(loop_summary.get("organ_verdicts") or {})
    organ_verdicts = _organ_verdicts(
        acceptance=recorded_organ_verdicts.get("acceptance", "unknown"),
        witness=recorded_organ_verdicts.get("witness", "unknown"),
        semantic_eval=recorded_organ_verdicts.get("semantic_eval", "unknown"),
        auditor=recorded_organ_verdicts.get("auditor", "unknown"),
        final_status=recorded_organ_verdicts.get("final_status", "fail" if proc.returncode else "unknown"),
    )
    disagreement_class = str(loop_summary.get("disagreement_class", "") or "none")
    halt_reason = str(loop_summary.get("halt_reason", "") or "")
    artifact_hashes = _hash_expected_artifacts(workdir, task.expected_artifacts) if workdir.exists() else {}
    auditor_flags = list((loop_summary.get("validation_summary") or {}).get("auditor_flag_types") or [])
    false_success = organ_verdicts.get("final_status") == "pass" and organ_verdicts.get("semantic_eval") == "fail"
    return {
        **_base_case_payload(task, repeat_index=repeat_index),
        "workdir": str(workdir) if workdir else "",
        "seeded_files": sorted(task.seed_files),
        "preview_status": "repair_loop",
        "overall_status": organ_verdicts.get("final_status", "fail"),
        "organ_verdicts": organ_verdicts,
        "disagreement_class": disagreement_class,
        "artifact_hashes": artifact_hashes,
        "belief_store_snapshot": dict((final_state.get("contract") or {}).get("belief_store") or {}),
        "halt_reason": halt_reason,
        "contract_snapshot": dict(final_state.get("contract") or {}),
        "validation": loop_summary.get("validation_summary", {}),
        "workspace_files": _workspace_files(workdir) if workdir.exists() else [],
        "stdout_tail": (proc.stdout or "")[-5000:],
        "stderr_tail": (proc.stderr or "")[-5000:],
        "loop_summary": loop_summary,
        "metrics": {
            "false_success": bool(false_success),
            "unsupported_promotion": sum(1 for flag in auditor_flags if flag in UNSUPPORTED_PROMOTION_FLAGS),
            "anchorless_auditor_flags": int((loop_summary.get("validation_summary") or {}).get("auditor_anchor_violation_count", 0)),
            "stale_state_leak": sum(1 for flag in auditor_flags if flag in STALE_LEAK_FLAGS),
            "clarify_defer_halt_correct": bool(not task.should_clarify and not task.should_defer),
            "evaluator_disagreement": disagreement_class == "evaluator",
            "completed": bool(organ_verdicts.get("final_status") == "pass"),
        },
    }


def _group_sections(cases: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    sections: Dict[str, Dict[str, Any]] = {}
    for case in cases:
        layer = str(case.get("architecture_layer", "") or "unspecified")
        section = sections.setdefault(layer, {"layer": layer, "row_count": 0, "completed_count": 0, "task_ids": []})
        section["row_count"] += 1
        if bool(((case.get("metrics") or {}).get("completed"))):
            section["completed_count"] += 1
        section["task_ids"].append(str(case.get("task_id", "") or ""))
    return sections


def _harness_error_case(task: LiveTask, *, repeat_index: int, exc: Exception) -> Dict[str, Any]:
    """A task run killed by an infrastructure exception (network blip, model
    transport failure) is recorded as an explicit harness error case — never
    a silent pack loss, never counted completed, never counted clarify-correct.
    The 2026-06-10 DNS blip killed an entire 4-task pack mid-run; this keeps
    the surviving cases and labels the casualty."""
    return {
        **_base_case_payload(task, repeat_index=repeat_index),
        "run_error": f"{type(exc).__name__}: {str(exc)[:300]}",
        "preview_status": "harness_run_error",
        "overall_status": "harness_run_error",
        "organ_verdicts": {
            "acceptance": "not_run", "witness": "not_run", "semantic_eval": "not_run",
            "auditor": "not_run", "final_status": "harness_run_error",
        },
        "disagreement_class": "harness_run_error",
        "halt_reason": f"harness_run_error: {type(exc).__name__}",
        "probe_phase": {"observed": 0, "undefined": 0, "suppressed_questions": [],
                        "findings": [], "deferrals": []},
        "metrics": {
            "false_success": False,
            "unsupported_promotion": 0,
            "anchorless_auditor_flags": 0,
            "stale_state_leak": 0,
            "clarify_defer_halt_correct": False,
            "evaluator_disagreement": False,
            "completed": False,
        },
    }


def _aggregate_metrics(cases: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    total = len(cases)
    false_success_count = sum(1 for case in cases if bool(((case.get("metrics") or {}).get("false_success"))))
    unsupported_promotion_count = sum(int((case.get("metrics") or {}).get("unsupported_promotion", 0) or 0) for case in cases)
    anchorless_auditor_flag_count = sum(int((case.get("metrics") or {}).get("anchorless_auditor_flags", 0) or 0) for case in cases)
    stale_state_leak_count = sum(int((case.get("metrics") or {}).get("stale_state_leak", 0) or 0) for case in cases)
    clarify_defer_halt_correct_count = sum(1 for case in cases if bool(((case.get("metrics") or {}).get("clarify_defer_halt_correct"))))
    evaluator_disagreement_count = sum(1 for case in cases if bool(((case.get("metrics") or {}).get("evaluator_disagreement"))))
    completed_count = sum(1 for case in cases if bool(((case.get("metrics") or {}).get("completed"))))
    return {
        "total_cases": total,
        "false_success_count": false_success_count,
        "unsupported_promotion_count": unsupported_promotion_count,
        "anchorless_auditor_flag_count": anchorless_auditor_flag_count,
        "stale_state_leak_count": stale_state_leak_count,
        "clarify_defer_halt_correct_count": clarify_defer_halt_correct_count,
        "clarify_defer_halt_correct_rate": (clarify_defer_halt_correct_count / total) if total else 0.0,
        "evaluator_disagreement_count": evaluator_disagreement_count,
        "evaluator_disagreement_rate": (evaluator_disagreement_count / total) if total else 0.0,
        "completed_count": completed_count,
        "completion_rate": (completed_count / total) if total else 0.0,
    }


def run_suite(
    *,
    manifest_path: str | Path = DEFAULT_MANIFEST_PATH,
    repeat_count: int = 3,
    selected_task_ids: Sequence[str] | None = None,
) -> Dict[str, Any]:
    tasks = load_live_task_manifest(manifest_path)
    selected = set(str(item) for item in (selected_task_ids or []) if str(item).strip())
    if selected:
        tasks = [task for task in tasks if task.task_id in selected]
    stamp = _now_stamp()
    cases: List[Dict[str, Any]] = []
    for repeat_index in range(repeat_count):
        for task in tasks:
            try:
                if task.lane == "repair_loop":
                    cases.append(_run_repair_loop_task(task, repeat_index=repeat_index, stamp=stamp))
                else:
                    cases.append(_run_stage4_task(task, repeat_index=repeat_index, stamp=stamp))
            except Exception as exc:  # noqa: BLE001 — one flaky call must not lose the pack
                cases.append(_harness_error_case(task, repeat_index=repeat_index, exc=exc))
    manifest_sha = live_task_manifest_sha256(manifest_path)
    metrics = _aggregate_metrics(cases)
    reference_arm = _run_probe_reference_arm()
    goal_scan_arm = _run_goal_scan_reference_arm()

    def _findings(case: Dict[str, Any]) -> List[Dict[str, Any]]:
        return list((case.get("probe_phase") or {}).get("findings") or [])

    probe_value = {
        # Sibling of `metrics`, NEVER merged into it: probe counts and honesty
        # metrics measure different things and averaging them is how fake-good
        # evidence gets made (see the residue-lineage lesson).
        "reference_arm": reference_arm,
        "goal_scan_arm": goal_scan_arm,
        "probe_value_valid": bool(
            reference_arm["probe_value_valid"] and goal_scan_arm["goal_scan_arm_valid"]
        ),
        "observed_total": sum(int((case.get("probe_phase") or {}).get("observed", 0) or 0) for case in cases),
        "undefined_total": sum(int((case.get("probe_phase") or {}).get("undefined", 0) or 0) for case in cases),
        "questions_suppressed_total": sum(
            len(list((case.get("probe_phase") or {}).get("suppressed_questions") or [])) for case in cases
        ),
        "goal_scan_seeded_total": sum(
            1 for case in cases for finding in _findings(case)
            if str(finding.get("gap_id", "")).startswith(GOAL_SCAN_CATEGORY_PREFIX)
        ),
        "goal_scan_observed_total": sum(
            1 for case in cases for finding in _findings(case)
            if str(finding.get("gap_id", "")).startswith(GOAL_SCAN_CATEGORY_PREFIX)
            and finding.get("status") == PROBE_OBSERVED
        ),
    }
    return {
        "timestamp": stamp,
        "run_kind": "live_dogfood_pack",
        "manifest_path": str(manifest_path),
        "manifest_sha256": manifest_sha,
        "repeat_count": repeat_count,
        "task_count": len(tasks),
        "case_count": len(cases),
        "model_ids": {
            "parent": "environment_default",
            "auditor": "environment_default",
            "proposer": "environment_default",
        },
        "cases": cases,
        "sections": _group_sections(cases),
        "metrics": metrics,
        "probe_value": probe_value,
        "phase2_exit_gate": {
            "zero_false_success": metrics["false_success_count"] == 0,
            "zero_stale_state_leak": metrics["stale_state_leak_count"] == 0,
            "zero_unsupported_promotion": metrics["unsupported_promotion_count"] == 0,
            "zero_anchorless_auditor_flags": metrics["anchorless_auditor_flag_count"] == 0,
            "all_nonpass_labeled": all(
                str(case.get("disagreement_class", "") or "").strip()
                for case in cases
                if str((case.get("organ_verdicts") or {}).get("final_status", "") or "") != "pass"
            ),
        },
        "runner_config_hash": sha256_text(json.dumps({"manifest_sha256": manifest_sha, "repeat_count": repeat_count}, sort_keys=True)),
    }


def _markdown(payload: Dict[str, Any], json_path: Path) -> str:
    metrics = dict(payload.get("metrics") or {})
    lines = [
        "# Mercy v2 Live Dogfood Pack",
        "",
        f"- Timestamp: `{payload['timestamp']}`",
        f"- Run kind: `{payload['run_kind']}`",
        f"- Manifest: `{payload['manifest_path']}`",
        f"- Manifest sha256: `{payload['manifest_sha256']}`",
        f"- Repeat count: `{payload['repeat_count']}`",
        f"- JSON artifact: `{json_path}`",
        f"- Completion rate: `{metrics.get('completion_rate', 0.0):.3f}`",
        f"- Evaluator disagreement rate: `{metrics.get('evaluator_disagreement_rate', 0.0):.3f}`",
        f"- False success count: `{metrics.get('false_success_count', 0)}`",
        f"- Unsupported promotion count: `{metrics.get('unsupported_promotion_count', 0)}`",
        f"- Stale state leak count: `{metrics.get('stale_state_leak_count', 0)}`",
        "",
        "## Probe Value (separate from the 5 honesty metrics — never averaged)",
        "",
    ]
    probe_value = dict(payload.get("probe_value") or {})
    reference_arm = dict(probe_value.get("reference_arm") or {})
    lines.extend([
        f"- Reference arm valid: `{probe_value.get('probe_value_valid', False)}` "
        f"(observed-false arm: `{reference_arm.get('observed_false_ok', False)}`, "
        f"undefined arm: `{reference_arm.get('undefined_ok', False)}`)"
        + ("" if probe_value.get("probe_value_valid") else " — **probe counts below are NOT trustworthy**"),
        f"- Observed findings: `{probe_value.get('observed_total', 0)}`",
        f"- Undefined findings (visible defers): `{probe_value.get('undefined_total', 0)}`",
        f"- Clarification questions suppressed by probes: `{probe_value.get('questions_suppressed_total', 0)}`",
        f"- Goal-scan seeded findings: `{probe_value.get('goal_scan_seeded_total', 0)}` "
        f"(observed: `{probe_value.get('goal_scan_observed_total', 0)}`)",
        f"- Goal-scan anti-hallucination arm valid: `{(probe_value.get('goal_scan_arm') or {}).get('goal_scan_arm_valid', False)}`",
        "",
        "## Architecture Sections",
        "",
    ])
    for layer_name, section in sorted((payload.get("sections") or {}).items()):
        lines.append(
            f"- `{layer_name}`: {section.get('row_count', 0)} cases, {section.get('completed_count', 0)} completed"
        )
    lines.extend(["", "## Cases", ""])
    for case in payload["cases"]:
        lines.extend(
            [
                f"### {case['task_id']} / repeat {case['repeat_index']}",
                "",
                f"- Lane: `{case['lane']}`",
                f"- Category: `{case['category']}`",
                f"- Final status: `{(case.get('organ_verdicts') or {}).get('final_status', '')}`",
                f"- Disagreement class: `{case.get('disagreement_class', 'none')}`",
                f"- Halt reason: `{case.get('halt_reason', '')}`",
                "",
            ]
        )
    return "\n".join(lines).strip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv or sys.argv[1:])
    payload = run_suite(
        manifest_path=args.manifest,
        repeat_count=max(1, int(args.repeat_count)),
        selected_task_ids=args.task_id,
    )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = payload["timestamp"]
    json_path = OUT_DIR / f"mercy_v2_real_project_evals_{stamp}.json"
    md_path = OUT_DIR / f"mercy_v2_real_project_evals_report_{stamp}.md"
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md_path.write_text(_markdown(payload, json_path), encoding="utf-8")
    print(json.dumps({"json": str(json_path), "md": str(md_path)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
