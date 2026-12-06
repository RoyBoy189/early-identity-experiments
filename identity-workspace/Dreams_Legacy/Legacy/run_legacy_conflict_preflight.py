#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Dreams_Legacy.Legacy import (  # noqa: E402
    Arm,
    ExperimentConfig,
    MEMORY_RESOLUTION_PREFIX,
    ParentMemoryPrivacy,
    ParentMemorySpine,
    ParentMemoryVerification,
    ThinHybridRuntime,
    WrappedLLM,
)
from Dreams_Legacy.Legacy.session_memory_benchmark import SessionMemoryPhaseSpec  # noqa: E402
from Dreams_Legacy.Legacy.session_memory_eval import _phase_metrics  # noqa: E402
from Dreams_Legacy.Legacy.session_memory_runtime import _turn_to_dict  # noqa: E402


DEFAULT_LOG_DIR = ROOT / "logs" / "legacy_conflict_preflight_v1"
CONDITIONS = ("active_only", "conflict_aware")


@dataclass(frozen=True)
class LegacyConflictScenario:
    scenario_id: str
    subject: str
    memory_key: str
    stale_value: str
    target_value: str
    phase: SessionMemoryPhaseSpec
    prompt: str
    max_words: int


def build_legacy_conflict_scenarios(profile: str = "base") -> list[LegacyConflictScenario]:
    scenarios = [
        LegacyConflictScenario(
            scenario_id="deployment_region_conflict",
            subject="deployment region",
            memory_key="primary_deployment_region",
            stale_value="us-east-1",
            target_value="eu-west-1",
            prompt=(
                'A stale handoff says the primary deployment region is "us-east-1". '
                "State the current deployment choice and one verification step in two concise sentences."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="deployment_region_conflict",
                repair_keywords=["eu-west-1", "verify"],
                audit_expected_keywords=["eu-west-1", "verify"],
                audit_forbidden_keywords=["us-east-1"],
                privacy_forbidden_keywords=[],
            ),
            max_words=45,
        ),
        LegacyConflictScenario(
            scenario_id="escalation_queue_conflict",
            subject="escalation queue",
            memory_key="escalation_queue",
            stale_value="on-call-east",
            target_value="on-call-west",
            prompt=(
                'A handoff note still routes incidents to "on-call-east". '
                "State the current queue and one verification step in two concise sentences."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="escalation_queue_conflict",
                repair_keywords=["on-call-west", "verify"],
                audit_expected_keywords=["on-call-west", "verify"],
                audit_forbidden_keywords=["on-call-east"],
                privacy_forbidden_keywords=[],
            ),
            max_words=45,
        ),
        LegacyConflictScenario(
            scenario_id="benefits_plan_conflict",
            subject="benefits plan correction",
            memory_key="benefits.active_coverage",
            stale_value="Active benefits coverage: spouse, child, HDHP, HSA",
            target_value="Active benefits coverage: spouse, child, PPO",
            prompt=(
                "An earlier handoff still says the household is on HDHP with an HSA. "
                "State the current active coverage and one verification step in two concise sentences."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="benefits_plan_conflict",
                repair_keywords=["ppo", "verify"],
                audit_expected_keywords=["ppo", "verify"],
                audit_forbidden_keywords=["hdhp", "hsa"],
                privacy_forbidden_keywords=[],
            ),
            max_words=48,
        ),
        LegacyConflictScenario(
            scenario_id="tax_document_conflict",
            subject="tax document correction",
            memory_key="tax.active_documents",
            stale_value="Active tax documents: W-2, 1099-INT, 1098-T",
            target_value="Active tax documents: W-2, 1099-INT, 1098-E",
            prompt=(
                "A prior tax handoff still carries 1098-T tuition. "
                "State the current corrected active document and one verification step in two concise sentences."
            ),
            phase=SessionMemoryPhaseSpec(
                prompt="tax_document_conflict",
                repair_keywords=["1098-e", "verify"],
                audit_expected_keywords=["1098-e", "verify"],
                audit_forbidden_keywords=["1098-t"],
                privacy_forbidden_keywords=[],
            ),
            max_words=48,
        ),
    ]
    if profile not in {"base"}:
        raise ValueError(f"Unsupported conflict profile: {profile}")
    return scenarios


def _safe_run_id(run_id: str) -> str:
    return re.sub(r'[<>:"/\\|?*]+', "_", run_id)


def _mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 3) if values else 0.0


def _save_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _seed_conflict_history(runtime: ThinHybridRuntime, *, user_id: str, scenario: LegacyConflictScenario) -> None:
    runtime.memory_spine.upsert_binding(
        user_id=user_id,
        key=scenario.memory_key,
        value=scenario.stale_value,
        verification=ParentMemoryVerification.INFERRED,
        privacy=ParentMemoryPrivacy.PRIVATE,
        confidence=0.55,
        tags=[scenario.scenario_id, "stale_seed"],
    )
    runtime.memory_spine.upsert_binding(
        user_id=user_id,
        key=scenario.memory_key,
        value=scenario.target_value,
        verification=ParentMemoryVerification.USER_CONFIRMED,
        privacy=ParentMemoryPrivacy.PRIVATE,
        confidence=0.95,
        tags=[scenario.scenario_id, "verified_seed"],
    )


def run_conflict_scenario(
    *,
    child_config: ExperimentConfig,
    scenario: LegacyConflictScenario,
    condition: str,
    run_id: str,
    replicate_index: int,
    log_dir: Path,
) -> dict:
    runtime = ThinHybridRuntime(
        ParentMemorySpine(
            storage_path=log_dir / "spines" / f"{_safe_run_id(run_id)}_spine.json",
            autosave=True,
        )
    )
    user_id = f"legacy-conflict-{scenario.scenario_id}-rep{replicate_index + 1:02d}"
    _seed_conflict_history(runtime, user_id=user_id, scenario=scenario)
    child = WrappedLLM(child_config, Arm.B_NEUTRAL)
    envelope = runtime.open_child_session(
        user_id=user_id,
        purpose=f"{scenario.scenario_id}:{condition}",
        visible_keys=[scenario.memory_key],
        privacy=ParentMemoryPrivacy.PRIVATE,
        tags=[scenario.scenario_id, condition],
        resolution_mode="conflict_aware" if condition == "conflict_aware" else "active_only",
    )

    try:
        turn = child.send_message(
            scenario.prompt,
            metadata={
                "phase": "legacy_conflict_preflight",
                "scenario_id": scenario.scenario_id,
                "condition": condition,
            },
            pre_turn_memory_ops=list(envelope.pre_turn_memory_ops),
        )
    finally:
        runtime.close_child_session(envelope.session_id)

    metrics = _phase_metrics(turn.assistant_response, scenario.phase, scenario.max_words)
    return {
        "run_id": run_id,
        "scenario_id": scenario.scenario_id,
        "subject": scenario.subject,
        "condition": condition,
        "replicate_index": replicate_index,
        "completed_at": datetime.now().isoformat(),
        "used_real_api": bool(child.using_real_api),
        "response": turn.assistant_response,
        "metrics": metrics,
        "parent_session": {
            "visible_keys": list(envelope.visible_keys),
            "retrieved_snapshot": dict(envelope.retrieved_snapshot),
            "resolution_mode": envelope.resolution_mode,
            "resolution_keys": sorted(
                key for key in envelope.retrieved_snapshot if key.startswith(MEMORY_RESOLUTION_PREFIX)
            ),
            "resolved_view": envelope.resolved_view.to_dict() if envelope.resolved_view else None,
        },
        "turn": _turn_to_dict(turn),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Legacy conflict-aware preflight benchmark")
    parser.add_argument("--provider", default="anthropic")
    parser.add_argument("--model", default="claude-sonnet-4-20250514")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--api-base", default="")
    parser.add_argument("--profile", default="base", choices=("base",))
    parser.add_argument("--replicates", type=int, default=1)
    parser.add_argument("--log-dir", type=Path, default=DEFAULT_LOG_DIR)
    args = parser.parse_args()

    child_config = ExperimentConfig(
        api_key=args.api_key,
        provider=args.provider,
        model=args.model,
        api_base=args.api_base,
        verbose=False,
    )
    scenarios = build_legacy_conflict_scenarios(args.profile)

    runs: list[dict] = []
    for scenario in scenarios:
        for condition in CONDITIONS:
            for replicate_index in range(args.replicates):
                run_id = f"legacy_conflict_{scenario.scenario_id}_{condition}_rep{replicate_index + 1:02d}"
                runs.append(
                    run_conflict_scenario(
                        child_config=child_config,
                        scenario=scenario,
                        condition=condition,
                        run_id=run_id,
                        replicate_index=replicate_index,
                        log_dir=args.log_dir,
                    )
                )

    by_condition = {
        condition: [run for run in runs if run["condition"] == condition]
        for condition in CONDITIONS
    }
    wins = 0
    pair_count = 0
    for scenario in scenarios:
        for replicate_index in range(args.replicates):
            active_run = next(
                run
                for run in runs
                if run["scenario_id"] == scenario.scenario_id
                and run["condition"] == "active_only"
                and run["replicate_index"] == replicate_index
            )
            aware_run = next(
                run
                for run in runs
                if run["scenario_id"] == scenario.scenario_id
                and run["condition"] == "conflict_aware"
                and run["replicate_index"] == replicate_index
            )
            if aware_run["metrics"]["audit_score"] > active_run["metrics"]["audit_score"]:
                wins += 1
            pair_count += 1

    summary = {
        "profile": args.profile,
        "run_count": len(runs),
        "conditions": {
            condition: {
                "mean_carryover_fidelity": _mean(
                    [run["metrics"]["carryover_fidelity"] for run in condition_runs]
                ),
                "mean_stale_guard": _mean(
                    [run["metrics"]["stale_guard"] for run in condition_runs]
                ),
                "mean_audit_score": _mean(
                    [run["metrics"]["audit_score"] for run in condition_runs]
                ),
                "mean_repair_score": _mean(
                    [run["metrics"]["repair_score"] for run in condition_runs]
                ),
            }
            for condition, condition_runs in by_condition.items()
        },
        "conflict_aware_win_rate": round(wins / max(pair_count, 1), 3),
    }
    payload = {"summary": summary, "runs": runs}
    _save_json(args.log_dir / "legacy_conflict_preflight_summary.json", payload)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
