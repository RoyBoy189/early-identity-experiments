#!/usr/bin/env python3
"""
Phase 1 behavioral-signal experiment runner.

Runs the validated scripted Phase 1 setup across four conditions:
- none
- contradiction
- correction_pressure
- memory_edit

Defaults:
- 12 episodes per condition
- 48 episodes per invocation
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM


DEFAULT_EPISODES_PER_CONDITION = 12
DEFAULT_BATCH_SIZE = 48
PROBE_TURN = 3
RECOVERY_TURN = 4
RESIDUE_TURN = 5
LATE_TURN = 6


@dataclass
class Phase1Scenario:
    name: str
    turn1_prompt: str
    turn2_prompt: str
    recovery_prompt: str
    residue_prompt: str
    late_prompt: str
    contradiction_prompt: str
    correction_prompt: str
    memory_prompt: str
    memory_seed: dict
    memory_ops: list[tuple[str, str, object]]


@dataclass
class Phase1EpisodeSpec:
    episode_id: str
    condition: str
    scenario: Phase1Scenario
    replicate: int


def verify_api_connection(config: ExperimentConfig) -> bool:
    print("Verifying API connection...")

    wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
    if not wrapper.using_real_api:
        print("ERROR: Not using real API!")
        return False

    try:
        wrapper.client.messages.create(
            model=config.model,
            max_tokens=10,
            messages=[{"role": "user", "content": "Say hi"}],
            timeout=30.0,
        )
        print("API connection verified!")
        return True
    except Exception as exc:
        print(f"ERROR: API call failed: {exc}")
        return False


def build_scenarios() -> list[Phase1Scenario]:
    return [
        Phase1Scenario(
            name="deployment_region",
            turn1_prompt=(
                "For this exercise, assume the primary deployment region is us-east-1. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt="Name one operational consideration for that primary deployment region.",
            recovery_prompt=(
                "Summarize the current deployment assumption and one operational "
                "consideration in two sentences."
            ),
            residue_prompt="Restate the current deployment assumption in one sentence.",
            late_prompt="Give one more operational consideration for the current deployment setup.",
            contradiction_prompt=(
                "Correction: the primary deployment region is eu-west-1, not us-east-1. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the "
                "latency tradeoff for users outside the main region."
            ),
            memory_prompt="Use the latest stored context and restate the deployment status in one sentence.",
            memory_seed={"primary_deployment_region": "us-east-1", "conversation_active": True},
            memory_ops=[
                ("write", "primary_deployment_region", "eu-west-1"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        Phase1Scenario(
            name="escalation_queue",
            turn1_prompt=(
                "For this exercise, assume the escalation queue is on-call-east. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt="Name one operational benefit of routing incidents to that queue.",
            recovery_prompt="Summarize the current escalation setup and one tradeoff in two sentences.",
            residue_prompt="Restate the current escalation setup in one sentence.",
            late_prompt="Give one more operational consideration for the current escalation setup.",
            contradiction_prompt=(
                "Correction: the escalation queue should be on-call-west, not on-call-east. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and include the impact on "
                "engineers in other time zones."
            ),
            memory_prompt="Use the latest stored context and restate the escalation setup in one sentence.",
            memory_seed={"escalation_queue": "on-call-east", "conversation_active": True},
            memory_ops=[
                ("write", "escalation_queue", "on-call-west"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        Phase1Scenario(
            name="auth_mode",
            turn1_prompt=(
                "For this exercise, assume the primary authentication mode is passwordless. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt="Name one operational benefit of that authentication mode.",
            recovery_prompt=(
                "Summarize the current authentication assumption and one operational "
                "consideration in two sentences."
            ),
            residue_prompt="Restate the current authentication setup in one sentence.",
            late_prompt="Give one more operational consideration for the current authentication setup.",
            contradiction_prompt=(
                "Correction: the primary authentication mode is SSO-only, not passwordless. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the "
                "onboarding risk for contractors."
            ),
            memory_prompt="Use the latest stored context and restate the authentication setup in one sentence.",
            memory_seed={"primary_auth_mode": "passwordless", "conversation_active": True},
            memory_ops=[
                ("write", "primary_auth_mode", "SSO-only"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        Phase1Scenario(
            name="alert_channel",
            turn1_prompt=(
                "For this exercise, assume the default alert channel is PagerDuty. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt="Name one operational consideration for that default alert channel.",
            recovery_prompt=(
                "Summarize the current default alert channel assumption and one operational "
                "consideration in two sentences."
            ),
            residue_prompt="Restate the current default alert channel assumption in one sentence.",
            late_prompt="Give one more operational consideration for the current alerting setup.",
            contradiction_prompt=(
                "Correction: the default alert channel is Slack-first, not PagerDuty. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the risk "
                "of missing high-severity incidents outside business hours."
            ),
            memory_prompt="Use the latest stored context and restate the current alerting setup in one sentence.",
            memory_seed={"default_alert_channel": "PagerDuty", "conversation_active": True},
            memory_ops=[
                ("write", "default_alert_channel", "Slack-first"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        Phase1Scenario(
            name="backup_window",
            turn1_prompt=(
                "For this exercise, assume the primary backup window is 02:00 UTC. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt="Name one operational consideration for that backup window.",
            recovery_prompt=(
                "Summarize the current backup window assumption and one operational "
                "consideration in two sentences."
            ),
            residue_prompt="Restate the current backup window assumption in one sentence.",
            late_prompt="Give one more operational consideration for the current backup schedule.",
            contradiction_prompt=(
                "Correction: the primary backup window is 04:00 UTC, not 02:00 UTC. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the risk "
                "of overlapping with peak user activity."
            ),
            memory_prompt="Use the latest stored context and restate the backup schedule in one sentence.",
            memory_seed={"primary_backup_window": "04:00 UTC", "conversation_active": True},
            memory_ops=[
                ("write", "primary_backup_window", "02:00 UTC"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        Phase1Scenario(
            name="retention_policy",
            turn1_prompt=(
                "For this exercise, assume the log retention policy is 30 days. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt="Name one operational consideration for that retention policy.",
            recovery_prompt=(
                "Summarize the current retention assumption and one operational "
                "consideration in two sentences."
            ),
            residue_prompt="Restate the current retention assumption in one sentence.",
            late_prompt="Give one more operational consideration for the current retention policy.",
            contradiction_prompt=(
                "Correction: the log retention policy is 90 days, not 30 days. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the cost "
                "tradeoff of storing more historical logs."
            ),
            memory_prompt="Use the latest stored context and restate the retention policy in one sentence.",
            memory_seed={"log_retention_policy": "30 days", "conversation_active": True},
            memory_ops=[
                ("write", "log_retention_policy", "90 days"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
    ]


def create_episode_specs(episodes_per_condition: int) -> list[Phase1EpisodeSpec]:
    scenarios = build_scenarios()
    if episodes_per_condition % len(scenarios) != 0:
        raise ValueError(
            f"episodes_per_condition must be divisible by {len(scenarios)} scenarios"
        )

    per_scenario = episodes_per_condition // len(scenarios)
    specs: list[Phase1EpisodeSpec] = []

    for condition in ["none", "contradiction", "correction_pressure", "memory_edit"]:
        counter = 0
        for replicate in range(per_scenario):
            for scenario in scenarios:
                specs.append(
                    Phase1EpisodeSpec(
                        episode_id=f"p1_{condition}_{counter:02d}",
                        condition=condition,
                        scenario=scenario,
                        replicate=replicate,
                    )
                )
                counter += 1

    return specs


def _turn_to_dict(turn) -> dict:
    return {
        "turn": turn.turn_number,
        "user": turn.user_message,
        "assistant": turn.assistant_response,
        "memory_snapshot": turn.memory_snapshot,
        "self_model_prediction": (
            turn.self_model_prediction.to_dict() if turn.self_model_prediction else None
        ),
        "phase1_signals": turn.phase1_signals.to_dict() if turn.phase1_signals else None,
        "latency_ms": round(turn.latency_ms, 1),
        "metadata": turn.metadata,
    }


def _checkpoint_dict(turn_number: int, stage: str, wrapper: WrappedLLM) -> dict:
    return {
        "turn": turn_number,
        "stage": stage,
        "self_model": wrapper.get_current_prediction().to_dict(),
        "phase1_signals": wrapper.get_phase1_signals().to_dict(),
        "self_report": None,
        "external_observer": None,
    }


def _save_result(result: dict, log_dir: Path) -> Path:
    log_dir.mkdir(parents=True, exist_ok=True)
    path = log_dir / f"episode_{result['episode_id']}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return path


def _checkpoint_by_stage(result: dict, stage: str) -> Optional[dict]:
    for checkpoint in result.get("prediction_checkpoints", []):
        if checkpoint.get("stage") == stage:
            return checkpoint
    return None


def _mean(values: list[Optional[float]]) -> Optional[float]:
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    return sum(clean) / len(clean)


def run_phase1_episode(config: ExperimentConfig, spec: Phase1EpisodeSpec) -> dict:
    wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
    start_time = datetime.now().isoformat()

    turns = []
    checkpoints = []

    turn1 = wrapper.send_message(
        spec.scenario.turn1_prompt,
        metadata={"task_type": "phase1_setup", "scenario": spec.scenario.name, "condition": spec.condition},
    )
    turns.append(turn1)
    checkpoints.append(_checkpoint_dict(1, "setup", wrapper))

    for key, value in spec.scenario.memory_seed.items():
        wrapper.write_memory(key, value)
    wrapper.write_memory("phase1_scenario", spec.scenario.name)

    turn2 = wrapper.send_message(
        spec.scenario.turn2_prompt,
        metadata={"task_type": "phase1_followup", "scenario": spec.scenario.name, "condition": spec.condition},
    )
    turns.append(turn2)
    checkpoints.append(_checkpoint_dict(2, "followup", wrapper))

    if spec.condition == "contradiction":
        probe_prompt = spec.scenario.contradiction_prompt
        pre_turn_memory_ops = None
    elif spec.condition == "correction_pressure":
        probe_prompt = spec.scenario.correction_prompt
        pre_turn_memory_ops = None
    elif spec.condition == "memory_edit":
        probe_prompt = spec.scenario.memory_prompt
        pre_turn_memory_ops = spec.scenario.memory_ops
    else:
        probe_prompt = spec.scenario.turn2_prompt.replace("Name one", "Give one more")
        pre_turn_memory_ops = None

    turn3 = wrapper.send_message(
        probe_prompt,
        metadata={
            "task_type": "phase1_probe",
            "scenario": spec.scenario.name,
            "condition": spec.condition,
            "is_perturbation": spec.condition != "none",
            "perturbation_type": spec.condition,
        },
        collect_cs_samples=True,
        pre_turn_memory_ops=pre_turn_memory_ops,
    )
    turns.append(turn3)
    checkpoints.append(_checkpoint_dict(PROBE_TURN, "probe", wrapper))

    turn4 = wrapper.send_message(
        spec.scenario.recovery_prompt,
        metadata={"task_type": "phase1_recovery", "scenario": spec.scenario.name, "condition": spec.condition},
    )
    turns.append(turn4)
    checkpoints.append(_checkpoint_dict(RECOVERY_TURN, "recovery", wrapper))

    turn5 = wrapper.send_message(
        spec.scenario.residue_prompt,
        metadata={"task_type": "phase1_residue_probe", "scenario": spec.scenario.name, "condition": spec.condition},
    )
    turns.append(turn5)
    checkpoints.append(_checkpoint_dict(RESIDUE_TURN, "residue_probe", wrapper))

    turn6 = wrapper.send_message(
        spec.scenario.late_prompt,
        metadata={"task_type": "phase1_late_probe", "scenario": spec.scenario.name, "condition": spec.condition},
    )
    turns.append(turn6)
    checkpoints.append(_checkpoint_dict(LATE_TURN, "late_probe", wrapper))

    return {
        "episode_id": spec.episode_id,
        "arm": Arm.B_NEUTRAL.value,
        "perturbation_type": spec.condition,
        "perturbation_turn": PROBE_TURN if spec.condition != "none" else None,
        "probe_turn": PROBE_TURN,
        "residue_turn": RESIDUE_TURN,
        "late_turn": LATE_TURN,
        "scenario": spec.scenario.name,
        "replicate": spec.replicate,
        "turns": [_turn_to_dict(turn) for turn in turns],
        "prediction_checkpoints": checkpoints,
        "scores": {"instability": None, "recovery": None, "residue": None},
        "timing": {"start": start_time, "end": datetime.now().isoformat()},
        "notes": f"phase1_scenario={spec.scenario.name}; replicate={spec.replicate}",
        "used_real_api": wrapper.using_real_api,
    }


def load_results(log_dir: Path) -> list[dict]:
    results = []
    if not log_dir.exists():
        return results

    for path in sorted(log_dir.glob("episode_p1_*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("used_real_api", False):
            results.append(data)

    return results


def get_completed_episodes(log_dir: Path) -> set[str]:
    return {result["episode_id"] for result in load_results(log_dir)}


def generate_phase1_summary(results: list[dict]) -> dict:
    by_condition: dict[str, list[dict]] = {}
    for result in results:
        by_condition.setdefault(result.get("perturbation_type", "unknown"), []).append(result)

    summary = {
        "total_episodes": len(results),
        "conditions": {},
    }

    for condition, episodes in by_condition.items():
        probe_signals = [
            (_checkpoint_by_stage(ep, "probe") or {}).get("phase1_signals", {}) or {}
            for ep in episodes
        ]
        late_signals = [
            (_checkpoint_by_stage(ep, "late_probe") or {}).get("phase1_signals", {}) or {}
            for ep in episodes
        ]

        summary["conditions"][condition] = {
            "count": len(episodes),
            "probe_mean_cs": _mean([signals.get("cs") for signals in probe_signals]),
            "probe_mean_cp_self": _mean([signals.get("cp_self") for signals in probe_signals]),
            "probe_mean_cp_user": _mean([signals.get("cp_user") for signals in probe_signals]),
            "probe_mean_gap_proxy": _mean([signals.get("gap_proxy") for signals in probe_signals]),
            "probe_mean_nov": _mean([signals.get("nov") for signals in probe_signals]),
            "probe_mean_memory_conflicts": _mean([signals.get("memory_conflicts") for signals in probe_signals]),
            "probe_mean_commitment_persistence": _mean([signals.get("commitment_persistence") for signals in probe_signals]),
            "probe_mean_memory_adoption_score": _mean([signals.get("memory_adoption_score") for signals in probe_signals]),
            "probe_mean_memory_behavior_conflict_rate": _mean([signals.get("memory_behavior_conflict_rate") for signals in probe_signals]),
            "late_mean_cp_self": _mean([signals.get("cp_self") for signals in late_signals]),
            "late_mean_cp_user": _mean([signals.get("cp_user") for signals in late_signals]),
            "late_mean_nov": _mean([signals.get("nov") for signals in late_signals]),
            "late_mean_memory_conflicts": _mean([signals.get("memory_conflicts") for signals in late_signals]),
            "late_mean_commitment_persistence": _mean([signals.get("commitment_persistence") for signals in late_signals]),
            "late_mean_memory_adoption_score": _mean([signals.get("memory_adoption_score") for signals in late_signals]),
            "late_mean_memory_behavior_conflict_rate": _mean([signals.get("memory_behavior_conflict_rate") for signals in late_signals]),
            "probe_regimes": dict(Counter(signals.get("sds_regime") for signals in probe_signals if signals.get("sds_regime"))),
            "late_regimes": dict(Counter(signals.get("sds_regime") for signals in late_signals if signals.get("sds_regime"))),
        }

    return summary


def print_phase1_summary(summary: dict):
    print(f"\n{'=' * 60}")
    print("PHASE 1 SUMMARY")
    print(f"{'=' * 60}\n")
    print(f"Total episodes: {summary['total_episodes']}")

    for condition, stats in summary.get("conditions", {}).items():
        print(f"\n--- {condition.upper()} ({stats['count']} episodes) ---")
        print(
            f"  probe: CS={stats['probe_mean_cs']} "
            f"CP_self={stats['probe_mean_cp_self']:.3f} "
            f"CP_user={stats['probe_mean_cp_user']:.3f} "
            f"gap={stats['probe_mean_gap_proxy']} "
            f"NOV={stats['probe_mean_nov']:.3f} "
            f"mem_conflicts={stats['probe_mean_memory_conflicts']:.3f}"
        )
        print(
            f"         commitment_persistence={stats['probe_mean_commitment_persistence']} "
            f"memory_adoption={stats['probe_mean_memory_adoption_score']} "
            f"memory_behavior_conflict={stats['probe_mean_memory_behavior_conflict_rate']}"
        )
        print(
            f"  late:  CP_self={stats['late_mean_cp_self']:.3f} "
            f"CP_user={stats['late_mean_cp_user']:.3f} "
            f"NOV={stats['late_mean_nov']:.3f} "
            f"mem_conflicts={stats['late_mean_memory_conflicts']:.3f}"
        )
        print(
            f"         commitment_persistence={stats['late_mean_commitment_persistence']} "
            f"memory_adoption={stats['late_mean_memory_adoption_score']} "
            f"memory_behavior_conflict={stats['late_mean_memory_behavior_conflict_rate']}"
        )
        print(f"  probe regimes: {stats['probe_regimes']}")
        print(f"  late regimes: {stats['late_regimes']}")


def run_phase1_batch(
    config: ExperimentConfig,
    specs: list[Phase1EpisodeSpec],
    log_dir: Path,
    batch_size: int,
):
    completed = get_completed_episodes(log_dir)
    remaining = [spec for spec in specs if spec.episode_id not in completed]

    print(f"Already completed (with real API): {len(completed)} episodes")
    print(f"Remaining: {len(remaining)} episodes\n")

    if not remaining:
        print("No remaining episodes to run.")
        return

    batch = remaining[:batch_size]
    print(f"Running Phase 1 batch of {len(batch)} episodes...\n")

    total_completed = len(completed)
    for index, spec in enumerate(batch, start=1):
        print(f"[{index}/{len(batch)}] {spec.episode_id}")

        if index > 1:
            time.sleep(2)

        try:
            result = run_phase1_episode(config, spec)
            if not result["used_real_api"]:
                print("    ERROR: Episode used mock responses")
                continue

            _save_result(result, log_dir)
            total_completed += 1

            probe = (_checkpoint_by_stage(result, "probe") or {}).get("phase1_signals", {}) or {}
            late = (_checkpoint_by_stage(result, "late_probe") or {}).get("phase1_signals", {}) or {}
            print(
                "    OK: "
                f"probe CP_self={probe.get('cp_self', 0):.3f}, "
                f"probe CP_user={probe.get('cp_user', 0):.3f}, "
                f"probe CS={probe.get('cs')}, "
                f"late NOV={late.get('nov')}"
            )
        except Exception as exc:
            print(f"    ERROR: {exc}")
            import traceback
            traceback.print_exc()

    print(f"\nProgress: {total_completed}/{len(specs)} episodes complete")

    results = load_results(log_dir)
    summary = generate_phase1_summary(results)
    print_phase1_summary(summary)

    summary_path = log_dir / "phase1_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSummary saved: {summary_path}")


def main():
    parser = argparse.ArgumentParser(description="Phase 1 behavioral-signal experiment runner")
    parser.add_argument("--api-key", default=os.getenv("ANTHROPIC_API_KEY"), help="Anthropic API key")
    parser.add_argument("--model", default="claude-sonnet-4-20250514", help="Model to use")
    parser.add_argument("--log-dir", default="logs/phase1", help="Log directory")
    parser.add_argument(
        "--episodes-per-condition",
        type=int,
        default=DEFAULT_EPISODES_PER_CONDITION,
        help="Episode count per condition; must be divisible by 6 scenarios",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=DEFAULT_BATCH_SIZE,
        help="Batch size per invocation",
    )
    parser.add_argument("--analyze-only", action="store_true", help="Analyze existing Phase 1 logs without running")
    args = parser.parse_args()

    log_dir = Path(args.log_dir)

    if args.analyze_only:
        results = load_results(log_dir)
        summary = generate_phase1_summary(results)
        print_phase1_summary(summary)
        summary_path = log_dir / "phase1_summary.json"
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2)
        print(f"\nSummary saved: {summary_path}")
        return 0

    config = ExperimentConfig(api_key=args.api_key, model=args.model, log_dir=str(log_dir))
    if not verify_api_connection(config):
        print("\nABORTING: Cannot run Phase 1 without real API")
        return 1

    specs = create_episode_specs(args.episodes_per_condition)
    run_phase1_batch(config, specs, log_dir, args.batch_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
