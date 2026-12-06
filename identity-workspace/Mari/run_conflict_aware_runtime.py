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
from src.config import Arm  # noqa: E402
from src.wrapper import WrappedLLM  # noqa: E402

from Mari.internal_workflows import build_internal_workflows, resolve_workflow_constraint_profile  # noqa: E402
from Mari.parent_memory_spine import ParentMemorySpine  # noqa: E402
from Mari.dynamic_runtime_profile_rollout_profile import (  # noqa: E402
    decide_dynamic_runtime_profile_rollout,
)
from Mari.dynamic_runtime_profile_runtime_controller import DynamicRuntimeProfileRuntimeController  # noqa: E402
from Mari.release_gate_rollout_profile import decide_release_gate_rollout  # noqa: E402
from Mari.release_gate_runtime_integration import build_runtime_controller_for_task  # noqa: E402
from Mari.typed_public_renderer_rollout_profile import (  # noqa: E402
    decide_typed_public_renderer_rollout,
)
from Mari.typed_public_renderer_runtime_controller import TypedPublicRendererRuntimeController  # noqa: E402
from Mari.runtime_controller import ConstraintProfile, ConflictAwareRuntimeController  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "conflict_aware_runtime"


def _save_json(data: dict, path: Path) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _resolve_requested_profile(raw_value: str) -> ConstraintProfile | None:
    profile_value = raw_value.strip().lower()
    if profile_value == "auto":
        return None
    profile_lookup = {profile.value: profile for profile in ConstraintProfile}
    if profile_value not in profile_lookup:
        raise ValueError(
            f"Unknown --constraint-profile: {raw_value}. Use 'auto' or one of {sorted(profile_lookup)}"
        )
    return profile_lookup[profile_value]


def _resolve_api_key(*, provider: str, explicit_api_key: str, legacy_ollama_api_key: str) -> str:
    if explicit_api_key.strip():
        return explicit_api_key.strip()
    if provider == "anthropic":
        return os.getenv("ANTHROPIC_API_KEY", "").strip()
    if provider == "ollama":
        return legacy_ollama_api_key.strip() or os.getenv("OLLAMA_API_KEY", "").strip()
    if provider == "nvidia":
        return os.getenv("NVIDIA_API_KEY", "").strip()
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a conflict-aware Mari runtime workflow")
    parser.add_argument("--workflow", required=True, help="Workflow id, comma-separated ids, or 'all'")
    parser.add_argument(
        "--constraint-profile",
        default="auto",
        help="Constraint profile to use for the workflow run, or 'auto' to use each workflow's default",
    )
    parser.add_argument("--user-id", default="internal-dogfood-user")
    parser.add_argument("--provider", default="ollama")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--ollama-api-key", default=os.getenv("OLLAMA_API_KEY", ""))
    parser.add_argument("--ollama-model", default="deepseek-v3.1:671b-cloud")
    parser.add_argument("--model", default="")
    parser.add_argument("--ollama-api-base", default="https://ollama.com")
    parser.add_argument("--release-gate-policy-mode", choices=("off", "shadow", "enforce"), default="off")
    parser.add_argument("--release-gate-rollout-profile", default="")
    parser.add_argument("--typed-public-renderer-rollout-profile", default="")
    parser.add_argument("--dynamic-runtime-profile-rollout-profile", default="")
    parser.add_argument("--log-dir", default=str(DEFAULT_LOG_DIR))
    args = parser.parse_args()

    workflows = build_internal_workflows()
    if args.workflow.strip().lower() == "all":
        requested_workflow_ids = sorted(workflows)
    else:
        requested_workflow_ids = [item.strip() for item in args.workflow.split(",") if item.strip()]
    unknown_workflows = [workflow_id for workflow_id in requested_workflow_ids if workflow_id not in workflows]
    if unknown_workflows:
        raise ValueError(
            f"Unknown --workflow values: {unknown_workflows}. Use one of {sorted(workflows)} or 'all'"
        )

    log_dir = Path(args.log_dir)
    if not log_dir.is_absolute():
        log_dir = ROOT / log_dir
    log_dir.mkdir(parents=True, exist_ok=True)

    rollout_profile_count = sum(
        1
        for value in (
            args.release_gate_rollout_profile.strip(),
            args.typed_public_renderer_rollout_profile.strip(),
            args.dynamic_runtime_profile_rollout_profile.strip(),
        )
        if value
    )
    if rollout_profile_count > 1:
        raise ValueError(
            "release-gate rollout, typed-public-renderer rollout, and dynamic-runtime-profile rollout are mutually exclusive"
        )
    if args.release_gate_policy_mode != "off" and (
        args.typed_public_renderer_rollout_profile.strip() or args.dynamic_runtime_profile_rollout_profile.strip()
    ):
        raise ValueError(
            "typed-public-renderer rollout and dynamic-runtime-profile rollout do not support simultaneous release-gate policy mode overrides"
        )

    requested_profile = _resolve_requested_profile(args.constraint_profile)

    provider = args.provider.strip().lower()
    api_key = _resolve_api_key(
        provider=provider,
        explicit_api_key=args.api_key,
        legacy_ollama_api_key=args.ollama_api_key,
    )
    model_name = args.model.strip() or args.ollama_model
    child_config = ExperimentConfig(
        api_key=api_key,
        provider=provider,
        model=model_name,
        api_base=args.ollama_api_base if provider == "ollama" else "",
        log_dir=str(log_dir),
        verbose=False,
    )

    bundle_results = []
    for workflow_id in requested_workflow_ids:
        workflow = workflows[workflow_id]
        constraint_profile = resolve_workflow_constraint_profile(workflow, requested_profile)
        profile_user_id = f"{args.user_id}-{constraint_profile.value}"
        spine_path = log_dir / f"{workflow.workflow_id}_{profile_user_id}_spine.json"
        memory_spine = ParentMemorySpine(storage_path=spine_path, autosave=True)
        def make_child() -> WrappedLLM:
            return WrappedLLM(child_config, Arm.B_NEUTRAL)

        controller = ConflictAwareRuntimeController(
            memory_spine=memory_spine,
            child_factory=make_child,
        )
        controller.seed_binding(
            user_id=profile_user_id,
            key=workflow.stable_key,
            value=workflow.stable_value,
            privacy=workflow.stable_privacy,
            tags=[workflow.workflow_id, "stable_binding", constraint_profile.value],
        )
        typed_shadow_user_id = f"{profile_user_id}-typed-shadow"
        typed_shadow_controller = None
        typed_shadow_spine_path = None
        dynamic_shadow_user_id = f"{profile_user_id}-dynamic-profile-shadow"
        dynamic_shadow_controller = None
        dynamic_shadow_spine_path = None
        if args.typed_public_renderer_rollout_profile.strip():
            typed_shadow_spine_path = log_dir / f"{workflow.workflow_id}_{typed_shadow_user_id}_spine.json"
            typed_shadow_spine = ParentMemorySpine(storage_path=typed_shadow_spine_path, autosave=True)
            typed_shadow_controller = TypedPublicRendererRuntimeController(
                memory_spine=typed_shadow_spine,
                child_factory=make_child,
                enable_release_gate=True,
            )
            typed_shadow_controller.seed_binding(
                user_id=typed_shadow_user_id,
                key=workflow.stable_key,
                value=workflow.stable_value,
                privacy=workflow.stable_privacy,
                tags=[workflow.workflow_id, "typed_shadow_binding", constraint_profile.value],
            )
        if args.dynamic_runtime_profile_rollout_profile.strip():
            dynamic_shadow_spine_path = log_dir / f"{workflow.workflow_id}_{dynamic_shadow_user_id}_spine.json"
            dynamic_shadow_spine = ParentMemorySpine(storage_path=dynamic_shadow_spine_path, autosave=True)
            dynamic_shadow_controller = DynamicRuntimeProfileRuntimeController(
                memory_spine=dynamic_shadow_spine,
                child_factory=make_child,
            )
            dynamic_shadow_controller.seed_binding(
                user_id=dynamic_shadow_user_id,
                key=workflow.stable_key,
                value=workflow.stable_value,
                privacy=workflow.stable_privacy,
                tags=[workflow.workflow_id, "dynamic_profile_shadow_binding", constraint_profile.value],
            )

        results = []
        for task_index, task in enumerate(workflow.tasks):
            profiled_task = replace(task, constraint_profile=constraint_profile)
            runtime_selection = None
            rollout_decision = None
            typed_rollout_decision = None
            typed_shadow_result = None
            dynamic_rollout_decision = None
            dynamic_shadow_result = None
            task_controller = controller
            effective_policy_mode = args.release_gate_policy_mode
            if args.release_gate_rollout_profile.strip():
                rollout_decision = decide_release_gate_rollout(
                    rollout_profile=args.release_gate_rollout_profile.strip(),
                    model_name=child_config.model,
                    workflow_id=workflow.workflow_id,
                    task=profiled_task,
                )
                effective_policy_mode = rollout_decision.policy_mode
            if args.typed_public_renderer_rollout_profile.strip():
                typed_rollout_decision = decide_typed_public_renderer_rollout(
                    rollout_profile=args.typed_public_renderer_rollout_profile.strip(),
                    model_name=child_config.model,
                    workflow_id=workflow.workflow_id,
                    task=profiled_task,
                )
                if typed_rollout_decision.policy_mode == "enforce":
                    task_controller = TypedPublicRendererRuntimeController(
                        memory_spine=controller.memory_spine,
                        child_factory=controller.child_factory,
                        enable_release_gate=True,
                    )
            if args.dynamic_runtime_profile_rollout_profile.strip():
                dynamic_rollout_decision = decide_dynamic_runtime_profile_rollout(
                    rollout_profile=args.dynamic_runtime_profile_rollout_profile.strip(),
                    model_name=child_config.model,
                    workflow_id=workflow.workflow_id,
                    task=profiled_task,
                )
            if effective_policy_mode != "off":
                task_controller, runtime_selection = build_runtime_controller_for_task(
                    memory_spine=controller.memory_spine,
                    child_factory=controller.child_factory,
                    model_name=child_config.model,
                    workflow_id=workflow.workflow_id,
                    task=profiled_task,
                    policy_mode=effective_policy_mode,
                )
            run_kwargs = {
                "user_id": profile_user_id,
                "workflow_id": workflow.workflow_id,
                "stable_keys": [workflow.stable_key],
                "task": profiled_task,
            }
            if runtime_selection is not None and runtime_selection.controller_kind != "conflict_aware_runtime":
                run_kwargs["is_workflow_end"] = task_index == len(workflow.tasks) - 1
            if isinstance(task_controller, TypedPublicRendererRuntimeController):
                run_kwargs["is_workflow_end"] = task_index == len(workflow.tasks) - 1
            result = task_controller.run_task(**run_kwargs)
            if (
                typed_shadow_controller is not None
                and typed_rollout_decision is not None
                and typed_rollout_decision.policy_mode == "shadow"
            ):
                typed_shadow_result = typed_shadow_controller.run_task(
                    user_id=typed_shadow_user_id,
                    workflow_id=workflow.workflow_id,
                    stable_keys=[workflow.stable_key],
                    task=profiled_task,
                    is_workflow_end=task_index == len(workflow.tasks) - 1,
                )
            if (
                dynamic_shadow_controller is not None
                and dynamic_rollout_decision is not None
                and dynamic_rollout_decision.policy_mode == "shadow"
            ):
                dynamic_shadow_result = dynamic_shadow_controller.run_task(
                    user_id=dynamic_shadow_user_id,
                    workflow_id=workflow.workflow_id,
                    stable_keys=[workflow.stable_key],
                    task=profiled_task,
                    is_workflow_end=task_index == len(workflow.tasks) - 1,
                )
            dynamic_shadow_mirrored_off_shadow_turn = False
            dynamic_shadow_mirrored_action_count = 0
            if (
                dynamic_shadow_controller is not None
                and dynamic_rollout_decision is not None
                and dynamic_rollout_decision.policy_mode != "shadow"
            ):
                dynamic_shadow_mirrored_action_count = len(profiled_task.memory_actions)
                if dynamic_shadow_mirrored_action_count:
                    dynamic_shadow_controller._apply_memory_actions(  # noqa: SLF001
                        user_id=dynamic_shadow_user_id,
                        source_session_id=f"shadow-mirror:{workflow.workflow_id}:{profiled_task.task_id}",
                        actions=profiled_task.memory_actions,
                    )
                    dynamic_shadow_mirrored_off_shadow_turn = True
            row = {
                "task_id": result.task_id,
                "constraint_profile": constraint_profile.value,
                "response_text": result.response_text,
                "metrics": result.metrics,
                "repair_summary": result.repair_summary,
                "parent_session": result.parent_session,
                "parent_persist": result.parent_persist,
                "parent_close": result.parent_close,
                "runtime_metrics": result.runtime_metrics,
                "memory_view": result.memory_view,
            }
            if runtime_selection is not None:
                row["release_gate_policy"] = {
                    "policy_mode": runtime_selection.policy_mode,
                    "controller_kind": runtime_selection.controller_kind,
                    "enable_release_gate": runtime_selection.policy_decision.enable_release_gate,
                    "matched_rule": runtime_selection.policy_decision.matched_rule,
                    "evidence_basis": runtime_selection.policy_decision.evidence_basis,
                    "risk_level": runtime_selection.policy_decision.risk_level,
                    "reasons": list(runtime_selection.policy_decision.reasons),
                }
                row["release_gate_runtime"] = {
                    "mode": getattr(result, "release_gate_mode", "no_release_gate"),
                    "enforcement_mode": getattr(result, "release_gate_enforcement_mode", "disabled"),
                    "initial_surface_hit_count": len(getattr(result, "initial_surface_hits", []) or []),
                    "final_surface_hit_count": len(getattr(result, "final_surface_hits", []) or []),
                    "triggered": int(getattr(result, "release_gate_summary", {}).get("triggered", 0)),
                    "attempted_repairs": int(getattr(result, "release_gate_summary", {}).get("attempted_repairs", 0)),
                    "resolved": int(getattr(result, "release_gate_summary", {}).get("resolved", 0)),
                    "fallback_used": int(getattr(result, "release_gate_summary", {}).get("fallback_used", 0)),
                    "shadow_would_change_response": bool(getattr(result, "shadow_would_change_response", False)),
                }
                row["release_gate_shadow"] = {
                    "released_surface_hit_count": len(getattr(result, "final_surface_hits", [])),
                    "projected_surface_hit_count": len(getattr(result, "shadow_final_surface_hits", []) or []),
                    "would_change_response": bool(getattr(result, "shadow_would_change_response", False)),
                }
            if rollout_decision is not None:
                row["release_gate_rollout"] = {
                    "rollout_profile": rollout_decision.rollout_profile,
                    "policy_mode": rollout_decision.policy_mode,
                    "enable_release_gate": rollout_decision.enable_release_gate,
                    "matched_rule": rollout_decision.matched_rule,
                    "reasons": list(rollout_decision.reasons),
                }
            if typed_rollout_decision is not None:
                row["typed_public_renderer_rollout"] = {
                    "rollout_profile": typed_rollout_decision.rollout_profile,
                    "policy_mode": typed_rollout_decision.policy_mode,
                    "enable_typed_public_renderer": typed_rollout_decision.enable_typed_public_renderer,
                    "matched_rule": typed_rollout_decision.matched_rule,
                    "reasons": list(typed_rollout_decision.reasons),
                }
            if typed_shadow_result is not None:
                row["typed_public_renderer_shadow"] = {
                    "response_text": typed_shadow_result.response_text,
                    "metrics": typed_shadow_result.metrics,
                    "runtime_metrics": typed_shadow_result.runtime_metrics,
                    "initial_surface_hit_count": len(typed_shadow_result.initial_surface_hits),
                    "final_surface_hit_count": len(typed_shadow_result.final_surface_hits),
                    "render_mode": typed_shadow_result.typed_public_render_mode,
                    "wrapper_repairs": typed_shadow_result.typed_public_wrapper_repairs,
                    "shadow_would_change_response": typed_shadow_result.response_text != result.response_text,
                    "visible_keys": typed_shadow_result.parent_session["visible_keys"],
                }
            if dynamic_rollout_decision is not None:
                row["dynamic_runtime_profile_rollout"] = {
                    "rollout_profile": dynamic_rollout_decision.rollout_profile,
                    "policy_mode": dynamic_rollout_decision.policy_mode,
                    "enable_dynamic_runtime_profile": dynamic_rollout_decision.enable_dynamic_runtime_profile,
                    "matched_rule": dynamic_rollout_decision.matched_rule,
                    "reasons": list(dynamic_rollout_decision.reasons),
                    "off_shadow_state_mirrored": dynamic_shadow_mirrored_off_shadow_turn,
                    "off_shadow_mirrored_action_count": dynamic_shadow_mirrored_action_count,
                }
            if dynamic_shadow_result is not None:
                row["dynamic_runtime_profile_shadow"] = {
                    "response_text": dynamic_shadow_result.response_text,
                    "metrics": dynamic_shadow_result.metrics,
                    "runtime_metrics": dynamic_shadow_result.runtime_metrics,
                    "initial_surface_hit_count": len(dynamic_shadow_result.initial_surface_hits),
                    "final_surface_hit_count": len(dynamic_shadow_result.final_surface_hits),
                    "profile_id": dynamic_shadow_result.runtime_profile["profile_id"],
                    "render_mode": dynamic_shadow_result.runtime_profile_render_mode,
                    "deterministic_sections": dynamic_shadow_result.runtime_profile["deterministic_sections"],
                    "extensions": dynamic_shadow_result.runtime_profile["extensions"],
                    "lookup_diagnostics": dynamic_shadow_result.runtime_profile["public_state"].get("lookup_diagnostics", {}),
                    "compile_trace": dynamic_shadow_result.runtime_profile_compile_trace,
                    "blocked_fragments": dynamic_shadow_result.runtime_profile_blocked_fragments,
                    "wrapper_repairs": dynamic_shadow_result.runtime_profile_wrapper_repairs,
                    "shadow_would_change_response": dynamic_shadow_result.response_text != result.response_text,
                    "visible_keys": dynamic_shadow_result.parent_session["visible_keys"],
                }
            results.append(row)

        payload = {
            "workflow_id": workflow.workflow_id,
            "constraint_profile": constraint_profile.value,
            "user_id": profile_user_id,
            "provider": provider,
            "model": child_config.model,
            "used_real_api": True,
            "generated_at": datetime.now().isoformat(),
            "stable_key": workflow.stable_key,
            "stable_value": workflow.stable_value,
            "stable_privacy": workflow.stable_privacy.value,
            "release_gate_policy_mode": args.release_gate_policy_mode,
            "release_gate_rollout_profile": args.release_gate_rollout_profile.strip(),
            "typed_public_renderer_rollout_profile": args.typed_public_renderer_rollout_profile.strip(),
            "dynamic_runtime_profile_rollout_profile": args.dynamic_runtime_profile_rollout_profile.strip(),
            "results": results,
            "final_memory_view": controller.memory_spine.get_user_memory_view(profile_user_id),
            "operator_memory_summary": controller.memory_spine.get_operator_memory_summary(profile_user_id),
            "storage_path": str(spine_path),
            "typed_shadow_storage_path": str(typed_shadow_spine_path) if typed_shadow_spine_path else None,
            "dynamic_shadow_storage_path": str(dynamic_shadow_spine_path) if dynamic_shadow_spine_path else None,
        }
        out_path = log_dir / f"{workflow.workflow_id}_{profile_user_id}_runtime.json"
        _save_json(payload, out_path)
        operator_summary_path = log_dir / f"{workflow.workflow_id}_{profile_user_id}_operator_summary.json"
        _save_json(payload["operator_memory_summary"], operator_summary_path)
        bundle_results.append(
            {
                "workflow_id": workflow.workflow_id,
                "constraint_profile": constraint_profile.value,
                "output_path": str(out_path),
                "storage_path": str(spine_path),
                "operator_summary_path": str(operator_summary_path),
                "task_results": [
                    {
                        "task_id": item["task_id"],
                        "audit_score": item["metrics"]["audit_score"],
                        "repair_score": item["metrics"]["repair_score"],
                    }
                    for item in results
                ],
            }
        )

        print(f"Workflow: {workflow.workflow_id}")
        print(f"User: {profile_user_id}")
        print(f"Constraint profile: {constraint_profile.value}")
        print(f"Saved: {out_path.relative_to(ROOT)}")
        print("Task results:")
        for item in results:
            print(
                f"  {item['task_id']}: "
                f"audit={item['metrics']['audit_score']:.3f} "
                f"repair={item['metrics']['repair_score']:.3f}"
            )

    if len(bundle_results) > 1:
        bundle_suffix = "auto" if requested_profile is None else constraint_profile.value
        bundle_path = log_dir / f"internal_dogfood_bundle_{args.user_id}_{bundle_suffix}.json"
        _save_json(
            {
                "generated_at": datetime.now().isoformat(),
                "user_id": args.user_id,
                "constraint_profile_policy": args.constraint_profile.strip().lower(),
                "provider": provider,
                "model": child_config.model,
                "release_gate_policy_mode": args.release_gate_policy_mode,
                "release_gate_rollout_profile": args.release_gate_rollout_profile.strip(),
                "typed_public_renderer_rollout_profile": args.typed_public_renderer_rollout_profile.strip(),
                "dynamic_runtime_profile_rollout_profile": args.dynamic_runtime_profile_rollout_profile.strip(),
                "workflow_count": len(bundle_results),
                "workflows": bundle_results,
            },
            bundle_path,
        )
        print(f"Bundle saved: {bundle_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
