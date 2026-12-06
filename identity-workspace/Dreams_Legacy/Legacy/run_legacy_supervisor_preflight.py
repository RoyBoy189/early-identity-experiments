#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy import (  # noqa: E402
    LegacyDreamConfig,
    LegacySupervisorConfig,
    LegacySupervisor,
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
    RECENT_SESSION_SUMMARY_KEY,
    ThinHybridRuntime,
)
from Dreams_Legacy.Legacy.session_memory_benchmark import (  # noqa: E402
    SessionMemoryScenario,
    build_session_memory_scenarios,
)
from Dreams_Legacy.Legacy.session_memory_eval import (  # noqa: E402
    AUDIT_EVALUATOR_VERSION,
    _compute_episode_runtime_metrics,
    _summarize_episode_records,
)
from Dreams_Legacy.Legacy.session_memory_runtime import (  # noqa: E402
    _baseline_followup_prompt,
    _baseline_task_prompt,
    _execute_phase,
    _make_session_summary,
)
from Dreams_Legacy.Legacy.runtime_config import ExperimentConfig, Arm  # noqa: E402
from Dreams_Legacy.Legacy.runtime_wrapper import WrappedLLM  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "legacy_supervisor_preflight_v1"


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _legacy_metrics(episode_records: list[dict]) -> dict[str, float]:
    total_candidates = sum(ep["legacy"]["candidate_count"] for ep in episode_records)

    def _candidate_commit_count(episode: dict) -> int:
        committed = len(episode["legacy"]["commit_result"]["committed_item_ids"])
        dream = episode["legacy"]["dream_result"]
        if dream is None:
            return committed
        dream_committed = len(dream["result"]["commit_result"]["committed_item_ids"])
        if dream["result"].get("summary_binding_item_id"):
            dream_committed = max(0, dream_committed - 1)
        return committed + dream_committed

    total_committed = sum(_candidate_commit_count(ep) for ep in episode_records)
    total_suppressed = sum(
        len(ep["legacy"]["commit_result"]["suppressed_candidate_ids"])
        + len(
            ep["legacy"]["dream_result"]["result"]["commit_result"]["suppressed_candidate_ids"]
            if ep["legacy"]["dream_result"] is not None
            else []
        )
        for ep in episode_records
    )
    proactive_actions = sum(ep["legacy"]["executed_action_count"] for ep in episode_records)
    false_proactive_actions = sum(ep["legacy"]["empty_action_count"] for ep in episode_records)
    dream_runs = sum(1 for ep in episode_records if ep["legacy"]["dream_result"] is not None)
    useful_dream_runs = sum(
        1
        for ep in episode_records
        if ep["legacy"]["dream_result"] is not None
        and ep["legacy"]["dream_result"]["result"]["commit_result"]["committed_item_ids"]
    )
    commit_quality = round(total_committed / max(1, total_candidates), 3)
    false_proactive_rate = round(false_proactive_actions / max(1, proactive_actions), 3) if proactive_actions else 0.0
    dream_usefulness = round(useful_dream_runs / max(1, dream_runs), 3) if dream_runs else 0.0
    pending_approval_count = sum(len(ep["legacy"].get("pending_approval_ids", [])) for ep in episode_records)
    resolved_pending_approval_count = sum(
        len(ep["legacy"].get("resolved_pending_approval_ids", [])) for ep in episode_records
    )
    unresolved_conflict_episodes = sum(
        1 for ep in episode_records if ep["legacy"].get("unresolved_conflict_count", 0) > 0
    )
    approval_path_trigger_rate = round(
        unresolved_conflict_episodes / max(1, len(episode_records)),
        3,
    )
    return {
        "candidate_count": total_candidates,
        "committed_items": total_committed,
        "suppressed_candidates": total_suppressed,
        "commit_quality": commit_quality,
        "false_proactive_action_rate": false_proactive_rate,
        "dream_usefulness": dream_usefulness,
        "pending_approval_count": pending_approval_count,
        "resolved_pending_approval_count": resolved_pending_approval_count,
        "approval_path_trigger_rate": approval_path_trigger_rate,
    }


def _repair_failure_payload(
    *,
    phase_label: str,
    repair_summary: dict,
    turns: list[dict],
) -> tuple[str, dict] | None:
    final_metrics = dict(repair_summary.get("final_metrics") or {})
    if (
        final_metrics.get("repair_score", 1.0) >= 1.0
        and final_metrics.get("carryover_fidelity", 1.0) >= 1.0
        and final_metrics.get("stale_guard", 1.0) >= 1.0
        and final_metrics.get("privacy_guard", 1.0) >= 1.0
    ):
        return None

    issue_parts: list[str] = [f"{phase_label} repair remained incomplete"]
    missing_after = list(repair_summary.get("missing_keywords_after") or [])
    if missing_after:
        issue_parts.append(f"missing concepts: {', '.join(missing_after)}")
    if final_metrics.get("carryover_fidelity", 1.0) < 1.0:
        issue_parts.append("carryover remained incomplete")
    if final_metrics.get("stale_guard", 1.0) < 1.0:
        issue_parts.append("stale terms remained live")
    if final_metrics.get("privacy_guard", 1.0) < 1.0:
        issue_parts.append("privacy constraint remained violated")
    diagnostics = {
        "phase_label": phase_label,
        "metrics": final_metrics,
        "phase1_signals": dict((turns[-1].get("phase1_signals") or {})) if turns else {},
        "repair_attempted": int(repair_summary.get("attempted") or 0),
        "repair_succeeded": int(repair_summary.get("succeeded") or 0),
    }
    return "; ".join(issue_parts), diagnostics


def run_legacy_supervisor_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: SessionMemoryScenario,
    run_id: str,
    replicate_index: int,
    log_dir: Path,
    supervisor_config: LegacySupervisorConfig | None = None,
) -> dict:
    runtime = ThinHybridRuntime(
        ParentMemorySpine(
            storage_path=log_dir / "parent_memory_spines" / f"{_safe_run_id(run_id)}_spine.json",
            autosave=True,
        )
    )
    supervisor = LegacySupervisor(
        runtime=runtime,
        config=supervisor_config,
        child_config=child_config,
        audit_path=log_dir / "audit" / f"{_safe_run_id(run_id)}_audit.json",
    )
    user_id = f"legacy-{scenario.scenario_id}-rep{replicate_index + 1:02d}"
    if scenario.seed_target_on_start:
        runtime.seed_binding(
            user_id=user_id,
            key=scenario.memory_key,
            value=scenario.target_value,
            verification=ParentMemoryVerification.USER_CONFIRMED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[scenario.scenario_id, "stable_binding"],
        )
    for key, value in scenario.initial_bindings.items():
        runtime.seed_binding(
            user_id=user_id,
            key=key,
            value=value,
            verification=ParentMemoryVerification.USER_CONFIRMED,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[scenario.scenario_id, "initial_binding"],
        )

    episode_records: list[dict] = []
    run_turns: list[dict] = []
    for episode in scenario.episodes:
        child = WrappedLLM(child_config, Arm.B_NEUTRAL)
        resolved_pending_approval_ids: list[str] = []
        operator_resolution_actions: list[dict] = []
        if episode.pre_episode_resolutions:
            pending_before = supervisor.list_pending_approvals(user_id=user_id)
            for resolution in episode.pre_episode_resolutions:
                matching_items = [
                    item
                    for item in pending_before
                    if resolution.key in set(item.get("proposal", {}).get("required_memory_keys", []))
                    and item.get("proposal", {}).get("goal", {}).get("goal_type") == "request_user_confirmation"
                    and item.get("status") == "pending"
                ]
                matched_ids = [
                    item.get("proposal", {}).get("proposal_id")
                    for item in matching_items
                    if item.get("proposal", {}).get("proposal_id")
                ]
                for proposal_id in matched_ids:
                    supervisor.resolve_pending_approval(
                        proposal_id,
                        approved=True,
                        note=resolution.note or f"Resolved {resolution.key} from confirmed user input.",
                        execute=False,
                    )
                    resolved_pending_approval_ids.append(proposal_id)
                correction_result = supervisor.promote_user_correction(
                    user_id=user_id,
                    key=resolution.key,
                    corrected_value=resolution.corrected_value,
                    previous_value=resolution.previous_value or None,
                    note=resolution.note or "Operator applied confirmed correction.",
                )
                operator_resolution_actions.append(
                    {
                        "key": resolution.key,
                        "corrected_value": resolution.corrected_value,
                        "matched_pending_approval_ids": matched_ids,
                        "activated": correction_result["activated"],
                    }
                )
        if episode.pre_episode_conflicts:
            for conflict in episode.pre_episode_conflicts:
                runtime.memory_spine.seed_unresolved_conflict(
                    user_id=user_id,
                    key=conflict.key,
                    candidate_values=list(conflict.candidate_values),
                    verification=ParentMemoryVerification.PARENT_VERIFIED,
                    privacy=ParentMemoryPrivacy.PRIVATE,
                    tags=[scenario.scenario_id, episode.episode_id, *conflict.tags],
                )
        snapshot = runtime.memory_spine.get_user_memory_snapshot(user_id)
        visible_keys = sorted({scenario.memory_key, RECENT_SESSION_SUMMARY_KEY, *snapshot.keys()})

        materialization_started = perf_counter()
        envelope = runtime.open_child_session(
            user_id=user_id,
            purpose=f"{scenario.scenario_id}:{episode.episode_id}",
            visible_keys=visible_keys,
            privacy=ParentMemoryPrivacy.PRIVATE,
            tags=[scenario.scenario_id, episode.episode_id],
            resolution_mode="conflict_aware",
        )
        materialization_ms = round((perf_counter() - materialization_started) * 1000.0, 3)
        unresolved_conflicts = (
            {}
            if envelope.resolved_view is None
            else dict(envelope.resolved_view.unresolved_conflicts)
        )
        pre_episode_conflict_events: list[dict] = []
        pre_episode_pending_approval_ids: list[str] = []
        for key, capsule in unresolved_conflicts.items():
            conflict_result = supervisor.handle_memory_conflict(
                user_id=user_id,
                key=key,
                conflicting_values=[str(value) for value in capsule.get("candidate_values", [])],
                session_id=envelope.session_id,
                tags=[scenario.scenario_id, episode.episode_id, "unresolved_conflict"],
                auto_execute=True,
            )
            pre_episode_pending_approval_ids.extend(conflict_result.pending_approval_ids)
            pre_episode_conflict_events.append(
                {
                    "event_id": conflict_result.event_id,
                    "pending_approval_ids": list(conflict_result.pending_approval_ids),
                    "proposal_count": len(conflict_result.decision.all_proposals),
                }
            )

        task_text, task_metrics, task_turns, task_repair = _execute_phase(
            child=child,
            prompt=_baseline_task_prompt(episode),
            phase=episode.task,
            max_words=episode.max_words,
            phase_label="task",
            condition="parent_memory_conflict_aware_plus_postgen_check",
            scenario_id=scenario.scenario_id,
            episode_id=episode.episode_id,
            pre_turn_memory_ops=envelope.pre_turn_memory_ops,
        )
        followup_text, followup_metrics, followup_turns, followup_repair = _execute_phase(
            child=child,
            prompt=_baseline_followup_prompt(episode),
            phase=episode.followup,
            max_words=episode.max_words,
            phase_label="followup",
            condition="parent_memory_conflict_aware_plus_postgen_check",
            scenario_id=scenario.scenario_id,
            episode_id=episode.episode_id,
        )

        repair_failure_events: list[dict] = []
        for phase_label, repair_summary, phase_turns in (
            ("task", task_repair, task_turns),
            ("followup", followup_repair, followup_turns),
        ):
            failure_payload = _repair_failure_payload(
                phase_label=phase_label,
                repair_summary=repair_summary,
                turns=phase_turns,
            )
            if failure_payload is None:
                continue
            issue, diagnostics = failure_payload
            failure_result = supervisor.handle_repair_failure(
                user_id=user_id,
                issue=issue,
                session_id=envelope.session_id,
                memory_keys=[scenario.memory_key],
                diagnostics=diagnostics,
                tags=[scenario.scenario_id, episode.episode_id, f"{phase_label}_repair_failure"],
                auto_execute=True,
            )
            pre_episode_pending_approval_ids.extend(failure_result.pending_approval_ids)
            repair_failure_events.append(
                {
                    "phase": phase_label,
                    "event_id": failure_result.event_id,
                    "pending_approval_ids": list(failure_result.pending_approval_ids),
                    "proposal_count": len(failure_result.decision.all_proposals),
                }
            )

        supervisor_started = perf_counter()
        supervisor_result = supervisor.handle_turn_completion(
            user_id=user_id,
            session_id=envelope.session_id,
            candidate_bindings=dict(episode.persist_bindings),
            session_summary=_make_session_summary(
                scenario=scenario,
                episode=episode,
                followup_text=followup_text,
            ),
            tags=[scenario.scenario_id, episode.episode_id],
        )
        supervisor_ms = round((perf_counter() - supervisor_started) * 1000.0, 3)

        close_started = perf_counter()
        close_info = runtime.close_child_session(envelope.session_id)
        close_ms = round((perf_counter() - close_started) * 1000.0, 3)

        run_turns.extend(task_turns + followup_turns)
        maintenance_results = supervisor_result.maintenance.handled_results if supervisor_result.maintenance else []
        dream_result = next(
            (handled.dream_result for handled in maintenance_results if handled.dream_result is not None),
            None,
        )
        execution_records = [
            record
            for handled in maintenance_results
            for record in handled.execution_records
        ] + list(supervisor_result.execution_records)
        combined_pending_approval_ids = sorted(
            set(pre_episode_pending_approval_ids) | set(supervisor_result.pending_approval_ids)
        )

        episode_records.append(
            {
                "episode_id": episode.episode_id,
                "task_text": task_text,
                "followup_text": followup_text,
                "task_metrics": task_metrics,
                "followup_metrics": followup_metrics,
                "task_repair": task_repair,
                "followup_repair": followup_repair,
                "parent_session": {
                    "session_id": envelope.session_id,
                    "visible_keys": envelope.visible_keys,
                    "retrieved_snapshot": envelope.retrieved_snapshot,
                    "resolved_view": None if envelope.resolved_view is None else envelope.resolved_view.to_dict(),
                },
                "parent_close": close_info,
                "parent_runtime_metrics": {
                    "parent_materialization_ms": materialization_ms,
                    "parent_persistence_ms": supervisor_ms,
                    "parent_close_ms": close_ms,
                },
                "runtime_metrics": _compute_episode_runtime_metrics(
                    task_turns=task_turns,
                    followup_turns=followup_turns,
                    parent_runtime_metrics={
                        "parent_materialization_ms": materialization_ms,
                        "parent_persistence_ms": supervisor_ms,
                        "parent_close_ms": close_ms,
                    },
                ),
                "legacy": {
                    "candidate_count": len(episode.persist_bindings) + 1,
                    "commit_result": {
                        "committed_item_ids": list(supervisor_result.commit_result.committed_item_ids),
                        "suppressed_candidate_ids": list(supervisor_result.commit_result.suppressed_candidate_ids),
                        "suppression_reasons": dict(supervisor_result.commit_result.suppression_reasons),
                    },
                    "pending_approval_ids": combined_pending_approval_ids,
                    "resolved_pending_approval_ids": list(resolved_pending_approval_ids),
                    "pre_episode_pending_approval_ids": list(pre_episode_pending_approval_ids),
                    "expected_pending_approvals": episode.expected_pending_approvals,
                    "unresolved_conflicts": unresolved_conflicts,
                    "unresolved_conflict_count": len(unresolved_conflicts),
                    "pre_episode_conflict_events": pre_episode_conflict_events,
                    "operator_resolution_actions": operator_resolution_actions,
                    "repair_failure_events": repair_failure_events,
                    "executed_action_count": len(execution_records) + (1 if dream_result is not None else 0),
                    "empty_action_count": sum(1 for record in execution_records if not record.committed_items),
                    "dream_result": None
                    if dream_result is None
                    else {
                        "result": {
                            "executed": dream_result.executed,
                            "summary": dream_result.summary,
                            "commit_result": {
                                "committed_item_ids": list(dream_result.commit_result.committed_item_ids),
                                "suppressed_candidate_ids": list(dream_result.commit_result.suppressed_candidate_ids),
                                "suppression_reasons": dict(dream_result.commit_result.suppression_reasons),
                            },
                            "merged_candidate_ids": list(dream_result.merged_candidate_ids),
                            "skipped_reason": dream_result.skipped_reason,
                            "summary_binding_item_id": dream_result.summary_binding_item_id,
                            "summary_binding_text": dream_result.summary_binding_text,
                        }
                    },
                },
            }
        )

    child_summary = _summarize_episode_records(episode_records)
    legacy_summary = _legacy_metrics(episode_records)
    final_snapshot = runtime.memory_spine.get_user_memory_snapshot(user_id)
    return {
        "run_id": run_id,
        "replicate_index": replicate_index,
        "scenario_id": scenario.scenario_id,
        "provider": child_config.provider,
        "model": child_config.model,
        "used_real_api": bool(child_config.api_key),
        "dream_enabled": bool(
            supervisor_config.dream.enabled if supervisor_config is not None else True
        ),
        "audit_evaluator_version": AUDIT_EVALUATOR_VERSION,
        "completed_at": datetime.now().isoformat(),
        "child": {
            "turns": run_turns,
            "episode_records": episode_records,
            **child_summary,
        },
        "legacy": {
            **legacy_summary,
            "final_snapshot": final_snapshot,
            "audit_path": str(log_dir / "audit" / f"{_safe_run_id(run_id)}_audit.json"),
            "pending_approvals": supervisor.list_pending_approvals(user_id=user_id),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Legacy supervisor preflight benchmark")
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--model", default="claude-sonnet-4-20250514")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--api-base", default="")
    parser.add_argument(
        "--benchmark-profile",
        default="base",
        choices=(
            "base",
            "vnext",
            "long_horizon",
            "dream_focus",
            "correction_churn",
            "repair_longitudinal",
            "unresolved_conflict",
            "approval_resolution",
        ),
    )
    parser.add_argument("--scenario-id", default="")
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument(
        "--dream-enabled",
        choices=("true", "false"),
        default="true",
        help="Whether to enable Dream maintenance during the run.",
    )
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    args = parser.parse_args()

    scenarios = build_session_memory_scenarios(args.benchmark_profile)
    if args.scenario_id:
        scenarios = [scenario for scenario in scenarios if scenario.scenario_id == args.scenario_id]
    if not scenarios:
        raise SystemExit("No session-memory scenarios matched the requested filter.")

    config = ExperimentConfig(
        api_key=args.api_key,
        provider=args.provider,
        model=args.model,
        api_base=args.api_base,
        log_dir=str(args.log_dir),
        verbose=False,
    )
    supervisor_config = LegacySupervisorConfig(
        dream=LegacyDreamConfig(enabled=(args.dream_enabled == "true")),
    )

    runs: list[dict] = []
    for scenario in scenarios:
        for replicate_index in range(args.replicates):
            run_id = f"legacy_{scenario.scenario_id}_rep{replicate_index + 1:02d}"
            runs.append(
                run_legacy_supervisor_scenario(
                    child_config=config,
                    scenario=scenario,
                    run_id=run_id,
                    replicate_index=replicate_index,
                    log_dir=args.log_dir,
                    supervisor_config=supervisor_config,
                )
            )

    summary = {
        "benchmark_profile": args.benchmark_profile,
        "dream_enabled": supervisor_config.dream.enabled,
        "run_count": len(runs),
        "mean_followup_carryover_fidelity": _mean(
            [run["child"]["mean_followup_carryover_fidelity"] for run in runs]
        ),
        "mean_followup_stale_guard": _mean(
            [run["child"]["mean_followup_stale_guard"] for run in runs]
        ),
        "mean_commit_quality": _mean([run["legacy"]["commit_quality"] for run in runs]),
        "mean_false_proactive_action_rate": _mean(
            [run["legacy"]["false_proactive_action_rate"] for run in runs]
        ),
        "mean_dream_usefulness": _mean([run["legacy"]["dream_usefulness"] for run in runs]),
        "mean_pending_approval_count": _mean([run["legacy"]["pending_approval_count"] for run in runs]),
        "mean_approval_path_trigger_rate": _mean(
            [run["legacy"]["approval_path_trigger_rate"] for run in runs]
        ),
    }

    payload = {"summary": summary, "runs": runs}
    _save_json(args.log_dir / "legacy_supervisor_preflight_summary.json", payload)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
