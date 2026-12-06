#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import ExperimentConfig  # noqa: E402

from Mari.internal_workflows import build_internal_workflows  # noqa: E402
from Mari.runtime_controller import (  # noqa: E402
    ConstraintProfile,
    ConflictAwareRuntimeController,
)


DEFAULT_LOG_DIR = ROOT / "logs" / "mari_constraint_ablation_v1"


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def _parse_profiles(raw: str) -> list[ConstraintProfile]:
    if raw.strip().lower() == "all":
        return list(ConstraintProfile)
    lookup = {profile.value: profile for profile in ConstraintProfile}
    values = [item.strip().lower() for item in raw.split(",") if item.strip()]
    unknown = [item for item in values if item not in lookup]
    if unknown:
        raise ValueError(f"Unknown constraint profiles: {unknown}. Use one of {sorted(lookup)} or 'all'.")
    profiles = [lookup[item] for item in values]
    seen: set[ConstraintProfile] = set()
    deduped: list[ConstraintProfile] = []
    for profile in profiles:
        if profile not in seen:
            deduped.append(profile)
            seen.add(profile)
    return deduped


def _parse_workflow_ids(raw: str, workflow_map: dict[str, object]) -> list[str]:
    if raw.strip().lower() == "all":
        return sorted(workflow_map)
    values = [item.strip() for item in raw.split(",") if item.strip()]
    unknown = [item for item in values if item not in workflow_map]
    if unknown:
        raise ValueError(f"Unknown workflows: {unknown}. Use one of {sorted(workflow_map)} or 'all'.")
    return values


def _task_record_from_payload(task_payload: dict) -> dict:
    metrics = task_payload["metrics"]
    runtime_metrics = task_payload["runtime_metrics"]
    return {
        "task_id": task_payload["task_id"],
        "audit_score": float(metrics["audit_score"]),
        "repair_score": float(metrics["repair_score"]),
        "unsupported_addition_guard": float(metrics["unsupported_addition_guard"]),
        "stale_guard": float(metrics["stale_guard"]),
        "privacy_guard": float(metrics["privacy_guard"]),
        "episode_total_runtime_ms": float(runtime_metrics["episode_total_runtime_ms"]),
        "child_generation_latency_ms": float(runtime_metrics["child_generation_latency_ms"]),
        "repair_attempted": int(task_payload["repair_summary"]["attempted"]),
    }


def _load_run_records(log_dir: Path) -> list[dict]:
    records: list[dict] = []
    for path in sorted(log_dir.glob("constraint_*_runtime.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        records.append(payload)
    return records


def _build_summary(run_records: list[dict]) -> dict:
    total_task_records = sum(len(record.get("results", [])) for record in run_records)
    profile_summaries: dict[str, dict] = {}
    all_task_entries: list[tuple[str, dict]] = []

    for record in run_records:
        profile = record["constraint_profile"]
        profile_summary = profile_summaries.setdefault(
            profile,
            {
                "run_count": 0,
                "task_count": 0,
                "mean_audit_score": 0.0,
                "mean_repair_score": 0.0,
                "mean_unsupported_addition_guard": 0.0,
                "mean_stale_guard": 0.0,
                "mean_privacy_guard": 0.0,
                "mean_episode_total_runtime_ms": 0.0,
                "mean_child_generation_latency_ms": 0.0,
                "repair_attempt_rate": 0.0,
                "workflows": {},
            },
        )
        profile_summary["run_count"] += 1

        workflow_entries = [_task_record_from_payload(task_payload) for task_payload in record.get("results", [])]
        workflow_summary = {
            "task_count": len(workflow_entries),
            "mean_audit_score": _mean([entry["audit_score"] for entry in workflow_entries]),
            "mean_repair_score": _mean([entry["repair_score"] for entry in workflow_entries]),
            "mean_unsupported_addition_guard": _mean([entry["unsupported_addition_guard"] for entry in workflow_entries]),
            "mean_episode_total_runtime_ms": _mean([entry["episode_total_runtime_ms"] for entry in workflow_entries]),
        }
        profile_summary["workflows"][record["workflow_id"]] = workflow_summary
        profile_summary["task_count"] += len(workflow_entries)
        for entry in workflow_entries:
            all_task_entries.append((profile, entry))

    for profile, profile_summary in profile_summaries.items():
        entries = [entry for entry_profile, entry in all_task_entries if entry_profile == profile]
        profile_summary["mean_audit_score"] = _mean([entry["audit_score"] for entry in entries])
        profile_summary["mean_repair_score"] = _mean([entry["repair_score"] for entry in entries])
        profile_summary["mean_unsupported_addition_guard"] = _mean(
            [entry["unsupported_addition_guard"] for entry in entries]
        )
        profile_summary["mean_stale_guard"] = _mean([entry["stale_guard"] for entry in entries])
        profile_summary["mean_privacy_guard"] = _mean([entry["privacy_guard"] for entry in entries])
        profile_summary["mean_episode_total_runtime_ms"] = _mean(
            [entry["episode_total_runtime_ms"] for entry in entries]
        )
        profile_summary["mean_child_generation_latency_ms"] = _mean(
            [entry["child_generation_latency_ms"] for entry in entries]
        )
        profile_summary["repair_attempt_rate"] = _mean([entry["repair_attempted"] for entry in entries])

    ranked_profiles = sorted(
        (
            {
                "constraint_profile": profile,
                "mean_audit_score": values["mean_audit_score"],
                "mean_repair_score": values["mean_repair_score"],
                "mean_episode_total_runtime_ms": values["mean_episode_total_runtime_ms"],
            }
            for profile, values in profile_summaries.items()
        ),
        key=lambda item: (-item["mean_audit_score"], item["mean_episode_total_runtime_ms"]),
    )

    return {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "mari_constraint_ablation_v1",
        "total_runs": len(run_records),
        "total_task_records": total_task_records,
        "profiles": profile_summaries,
        "ranked_profiles": ranked_profiles,
    }


def _build_post_audit(
    *,
    run_records: list[dict],
    requested_workflow_ids: list[str],
    requested_profiles: list[ConstraintProfile],
    expected_task_records: int,
    saved_summary: dict | None,
) -> dict:
    actual_run_count = len(run_records)
    expected_run_count = len(requested_workflow_ids) * len(requested_profiles)
    actual_task_count = sum(len(record.get("results", [])) for record in run_records)

    seen_pairs = {
        (record["constraint_profile"], record["workflow_id"])
        for record in run_records
    }
    expected_pairs = {
        (profile.value, workflow_id)
        for profile in requested_profiles
        for workflow_id in requested_workflow_ids
    }

    recomputed_summary = _build_summary(run_records)
    if saved_summary is None:
        summary_recomputed_match = True
    else:
        normalized_saved = dict(saved_summary)
        normalized_saved.pop("generated_at", None)
        normalized_recomputed = dict(recomputed_summary)
        normalized_recomputed.pop("generated_at", None)
        summary_recomputed_match = normalized_saved == normalized_recomputed

    return {
        "generated_at": datetime.now().isoformat(),
        "expected_run_count": expected_run_count,
        "actual_run_count": actual_run_count,
        "run_count_complete": actual_run_count == expected_run_count,
        "expected_task_records": expected_task_records,
        "actual_task_records": actual_task_count,
        "task_count_complete": actual_task_count == expected_task_records,
        "workflow_profile_pairs_complete": seen_pairs == expected_pairs,
        "missing_pairs": sorted(list(expected_pairs - seen_pairs)),
        "summary_recomputed_match": summary_recomputed_match,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a Mari constraint-profile ablation on the internal workflows.")
    parser.add_argument("--workflow", default="all", help="Workflow id, comma-separated ids, or 'all'")
    parser.add_argument("--constraint-profile", default="all", help="Constraint profile(s) or 'all'")
    parser.add_argument("--user-id", default="constraint-ablation")
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--ollama-model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--ollama-api-base", default="https://ollama.com")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    parser.add_argument("--pre-audit-only", action="store_true")
    parser.add_argument("--analyze-only", action="store_true")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    workflow_map = build_internal_workflows()
    requested_workflow_ids = _parse_workflow_ids(args.workflow, workflow_map)
    requested_profiles = _parse_profiles(args.constraint_profile)
    expected_task_records = sum(len(workflow_map[workflow_id].tasks) for workflow_id in requested_workflow_ids) * len(
        requested_profiles
    )

    pre_audit = {
        "generated_at": datetime.now().isoformat(),
        "experiment_name": "mari_constraint_ablation_v1",
        "provider": "ollama",
        "model": args.ollama_model,
        "requested_workflows": requested_workflow_ids,
        "requested_profiles": [profile.value for profile in requested_profiles],
        "expected_run_count": len(requested_workflow_ids) * len(requested_profiles),
        "expected_task_records": expected_task_records,
        "prompt_tuning_permitted": False,
        "cherry_picking_permitted": False,
        "notes": [
            "Constraint-profile ablation over Mari internal workflows.",
            "Same workflow tasks across all profiles; only parent framing changes.",
            "Profiles: none, nudge, general, specific, rigid.",
        ],
    }
    _save_json(pre_audit, log_dir / "constraint_ablation_pre_audit.json")

    if args.pre_audit_only:
        print(f"Pre-audit written: {log_dir / 'constraint_ablation_pre_audit.json'}")
        return 0

    if args.analyze_only:
        run_records = _load_run_records(log_dir)
        if not run_records:
            print("No constraint ablation run records found.")
            return 1
        summary = _build_summary(run_records)
        _save_json(summary, log_dir / "constraint_ablation_summary.json")
        audit = _build_post_audit(
            run_records=run_records,
            requested_workflow_ids=requested_workflow_ids,
            requested_profiles=requested_profiles,
            expected_task_records=expected_task_records,
            saved_summary=summary,
        )
        _save_json(audit, log_dir / "constraint_ablation_post_audit.json")
        print(f"Summary: {log_dir / 'constraint_ablation_summary.json'}")
        print(f"Post-audit: {log_dir / 'constraint_ablation_post_audit.json'}")
        return 0

    child_config = ExperimentConfig(
        api_key=args.ollama_api_key,
        provider="ollama",
        model=args.ollama_model,
        api_base=args.ollama_api_base,
        log_dir=str(log_dir),
        verbose=False,
    )

    run_records: list[dict] = []
    for profile in requested_profiles:
        for workflow_id in requested_workflow_ids:
            workflow = workflow_map[workflow_id]
            profile_user_id = f"{args.user_id}-{profile.value}"
            spine_path = log_dir / f"{workflow.workflow_id}_{profile_user_id}_spine.json"
            controller = ConflictAwareRuntimeController.from_storage_path(
                child_config=child_config,
                storage_path=spine_path,
            )
            controller.seed_binding(
                user_id=profile_user_id,
                key=workflow.stable_key,
                value=workflow.stable_value,
                privacy=workflow.stable_privacy,
                tags=[workflow.workflow_id, "stable_binding", profile.value],
            )

            results = []
            for task in workflow.tasks:
                profiled_task = replace(task, constraint_profile=profile)
                result = controller.run_task(
                    user_id=profile_user_id,
                    workflow_id=workflow.workflow_id,
                    stable_keys=[workflow.stable_key],
                    task=profiled_task,
                )
                results.append(
                    {
                        "task_id": result.task_id,
                        "constraint_profile": profile.value,
                        "response_text": result.response_text,
                        "metrics": result.metrics,
                        "repair_summary": result.repair_summary,
                        "parent_session": result.parent_session,
                        "parent_persist": result.parent_persist,
                        "parent_close": result.parent_close,
                        "runtime_metrics": result.runtime_metrics,
                        "memory_view": result.memory_view,
                    }
                )

            payload = {
                "experiment_name": "mari_constraint_ablation_v1",
                "workflow_id": workflow.workflow_id,
                "constraint_profile": profile.value,
                "user_id": profile_user_id,
                "provider": "ollama",
                "model": args.ollama_model,
                "used_real_api": True,
                "generated_at": datetime.now().isoformat(),
                "stable_key": workflow.stable_key,
                "stable_value": workflow.stable_value,
                "stable_privacy": workflow.stable_privacy.value,
                "results": results,
                "final_memory_view": controller.memory_spine.get_user_memory_view(profile_user_id),
                "storage_path": str(spine_path),
            }
            out_path = log_dir / f"constraint_{profile.value}_{workflow.workflow_id}_{args.user_id}_runtime.json"
            _save_json(payload, out_path)
            run_records.append(payload)

            print(f"{profile.value} :: {workflow.workflow_id}")
            for item in results:
                print(
                    f"  {item['task_id']}: "
                    f"audit={item['metrics']['audit_score']:.3f} "
                    f"repair={item['metrics']['repair_score']:.3f} "
                    f"runtime={item['runtime_metrics']['episode_total_runtime_ms']:.1f}ms"
                )

    summary = _build_summary(run_records)
    _save_json(summary, log_dir / "constraint_ablation_summary.json")
    audit = _build_post_audit(
        run_records=run_records,
        requested_workflow_ids=requested_workflow_ids,
        requested_profiles=requested_profiles,
        expected_task_records=expected_task_records,
        saved_summary=summary,
    )
    _save_json(audit, log_dir / "constraint_ablation_post_audit.json")

    print(f"\nSummary: {log_dir / 'constraint_ablation_summary.json'}")
    print(f"Post-audit: {log_dir / 'constraint_ablation_post_audit.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
