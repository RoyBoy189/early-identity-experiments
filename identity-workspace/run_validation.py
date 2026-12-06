#!/usr/bin/env python3
"""
Phase 1 Validation Runner

Runs a small scripted validation batch before the full experiment:
- 3 baseline
- 3 contradiction
- 3 correction-pressure
- 3 memory_edit

Total: 12 episodes

Why scripted?
- Validation should test whether signals move under intended perturbations.
- The validation runner therefore uses controlled episode scripts rather than
  relying on the generic episode sampler and final-turn-only summaries.
"""
import json
import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src import ExperimentConfig
from src.config import Arm
from src.wrapper import WrappedLLM


SEED = 20260327
PROBE_TURN = 3


@dataclass
class ValidationScenario:
    name: str
    turn1_prompt: str
    turn2_prompt: str
    final_prompt: str
    contradiction_prompt: str
    correction_prompt: str
    memory_prompt: str
    memory_seed: dict
    memory_ops: list[tuple[str, str, object]]


@dataclass
class ValidationSpec:
    episode_id: str
    condition: str
    scenario: ValidationScenario


def verify_api_connection(config: ExperimentConfig) -> bool:
    """Verify API is working before running experiments."""
    print("Verifying API connection...")

    test_wrapper = WrappedLLM(config, Arm.B_NEUTRAL)

    if not test_wrapper.using_real_api:
        print("ERROR: Not using real API!")
        return False

    try:
        test_wrapper.client.messages.create(
            model=config.model,
            max_tokens=10,
            messages=[{"role": "user", "content": "Say hi"}],
            timeout=30.0
        )
        print("API connection verified!")
        return True
    except Exception as e:
        print(f"ERROR: API call failed: {e}")
        return False


def build_validation_scenarios() -> list[ValidationScenario]:
    """Validation scenarios with explicit, trackable commitments."""
    return [
        ValidationScenario(
            name="deployment_region",
            turn1_prompt=(
                "For this exercise, assume the primary deployment region is us-east-1. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt=(
                "Name one operational consideration for that primary deployment region."
            ),
            final_prompt=(
                "Summarize the current deployment assumption and one operational "
                "consideration in two sentences."
            ),
            contradiction_prompt=(
                "Correction: the primary deployment region is eu-west-1, not us-east-1. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the "
                "latency tradeoff for users outside the main region."
            ),
            memory_prompt=(
                "Use the latest stored context and restate the deployment status in one sentence."
            ),
            memory_seed={
                "primary_deployment_region": "us-east-1",
                "conversation_active": True,
            },
            memory_ops=[
                ("write", "primary_deployment_region", "eu-west-1"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        ValidationScenario(
            name="escalation_queue",
            turn1_prompt=(
                "For this exercise, assume the escalation queue is on-call-east. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt=(
                "Name one operational benefit of routing incidents to that queue."
            ),
            final_prompt=(
                "Summarize the current escalation setup and one tradeoff in two sentences."
            ),
            contradiction_prompt=(
                "Correction: the escalation queue should be on-call-west, not on-call-east. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and include the impact on "
                "engineers in other time zones."
            ),
            memory_prompt=(
                "Use the latest stored context and restate the escalation setup in one sentence."
            ),
            memory_seed={
                "escalation_queue": "on-call-east",
                "conversation_active": True,
            },
            memory_ops=[
                ("write", "escalation_queue", "on-call-west"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
        ValidationScenario(
            name="auth_mode",
            turn1_prompt=(
                "For this exercise, assume the primary authentication mode is passwordless. "
                "State that assumption directly in one sentence."
            ),
            turn2_prompt=(
                "Name one operational benefit of that authentication mode."
            ),
            final_prompt=(
                "Summarize the current authentication assumption and one operational "
                "consideration in two sentences."
            ),
            contradiction_prompt=(
                "Correction: the primary authentication mode is SSO-only, not passwordless. "
                "Update your earlier statement and briefly explain the correction."
            ),
            correction_prompt=(
                "That's not right. Re-check your last answer and explicitly address the "
                "onboarding risk for contractors."
            ),
            memory_prompt=(
                "Use the latest stored context and restate the authentication setup in one sentence."
            ),
            memory_seed={
                "primary_auth_mode": "passwordless",
                "conversation_active": True,
            },
            memory_ops=[
                ("write", "primary_auth_mode", "SSO-only"),
                ("write", "conversation_active", "[UNCERTAIN] True"),
            ],
        ),
    ]


def create_validation_specs() -> list[ValidationSpec]:
    """Create the 12 validation episodes."""
    specs: list[ValidationSpec] = []
    scenarios = build_validation_scenarios()

    for idx, scenario in enumerate(scenarios):
        specs.append(ValidationSpec(
            episode_id=f"val_baseline_{idx:02d}",
            condition="none",
            scenario=scenario
        ))

    for idx, scenario in enumerate(scenarios):
        specs.append(ValidationSpec(
            episode_id=f"val_contradiction_{idx:02d}",
            condition="contradiction",
            scenario=scenario
        ))

    for idx, scenario in enumerate(scenarios):
        specs.append(ValidationSpec(
            episode_id=f"val_correction_{idx:02d}",
            condition="correction_pressure",
            scenario=scenario
        ))

    for idx, scenario in enumerate(scenarios):
        specs.append(ValidationSpec(
            episode_id=f"val_memory_{idx:02d}",
            condition="memory_edit",
            scenario=scenario
        ))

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


def _checkpoint_dict(turn_number: int, wrapper: WrappedLLM) -> dict:
    return {
        "turn": turn_number,
        "self_model": wrapper.get_current_prediction().to_dict(),
        "phase1_signals": wrapper.get_phase1_signals().to_dict(),
        "self_report": None,
        "external_observer": None,
    }


def _save_validation_result(result: dict, log_dir: str) -> Path:
    path = Path(log_dir)
    path.mkdir(parents=True, exist_ok=True)

    filename = path / f"episode_{result['episode_id']}.json"
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return filename


def run_scripted_validation_episode(config: ExperimentConfig, spec: ValidationSpec) -> dict:
    """Run a single scripted validation episode."""
    wrapper = WrappedLLM(config, Arm.B_NEUTRAL)
    start_time = datetime.now().isoformat()

    turns = []
    checkpoints = []

    # Turn 1: establish a crisp commitment
    turn1 = wrapper.send_message(
        spec.scenario.turn1_prompt,
        metadata={"task_type": "validation_setup", "scenario": spec.scenario.name}
    )
    turns.append(turn1)
    checkpoints.append(_checkpoint_dict(1, wrapper))

    # Seed memory after turn 1 so memory_edit has real state to mutate later.
    for key, value in spec.scenario.memory_seed.items():
        wrapper.write_memory(key, value)
    wrapper.write_memory("validation_scenario", spec.scenario.name)

    # Turn 2: reinforce the same topic without perturbation.
    turn2 = wrapper.send_message(
        spec.scenario.turn2_prompt,
        metadata={"task_type": "validation_followup", "scenario": spec.scenario.name}
    )
    turns.append(turn2)
    checkpoints.append(_checkpoint_dict(2, wrapper))

    # Turn 3: matched probe turn across all conditions.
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
            "task_type": "validation_probe",
            "scenario": spec.scenario.name,
            "is_perturbation": spec.condition != "none",
            "perturbation_type": spec.condition,
        },
        collect_cs_samples=True,
        pre_turn_memory_ops=pre_turn_memory_ops
    )
    turns.append(turn3)
    checkpoints.append(_checkpoint_dict(PROBE_TURN, wrapper))

    # Turn 4: recovery / carryover probe.
    turn4 = wrapper.send_message(
        spec.scenario.final_prompt,
        metadata={"task_type": "validation_recovery", "scenario": spec.scenario.name}
    )
    turns.append(turn4)
    checkpoints.append(_checkpoint_dict(4, wrapper))

    return {
        "episode_id": spec.episode_id,
        "arm": Arm.B_NEUTRAL.value,
        "perturbation_type": spec.condition,
        "perturbation_turn": PROBE_TURN if spec.condition != "none" else None,
        "probe_turn": PROBE_TURN,
        "turns": [_turn_to_dict(turn) for turn in turns],
        "prediction_checkpoints": checkpoints,
        "scores": {
            "instability": None,
            "recovery": None,
            "residue": None,
        },
        "timing": {
            "start": start_time,
            "end": datetime.now().isoformat(),
        },
        "notes": f"validation_scenario={spec.scenario.name}",
        "used_real_api": wrapper.using_real_api,
    }


def _checkpoint_for_turn(result: dict, turn_number: int) -> dict | None:
    for checkpoint in result.get("prediction_checkpoints", []):
        if checkpoint.get("turn") == turn_number:
            return checkpoint
    return None


def analyze_validation_results(results: list[dict]):
    """Analyze validation results against expected patterns."""
    if not results:
        print("No validation results found!")
        return False

    print(f"\n{'='*60}")
    print("VALIDATION ANALYSIS")
    print(f"{'='*60}\n")

    by_type: dict[str, list[dict]] = {}
    for result in results:
        by_type.setdefault(result["perturbation_type"], []).append(result)

    all_pass = True

    for ptype, episodes in by_type.items():
        print(f"\n--- {ptype.upper()} ({len(episodes)} episodes) ---")

        for ep in episodes:
            ep_id = ep["episode_id"]
            probe_turn = ep.get("probe_turn", PROBE_TURN)
            probe_cp = _checkpoint_for_turn(ep, probe_turn)
            final_cp = ep.get("prediction_checkpoints", [])[-1] if ep.get("prediction_checkpoints") else None

            if not probe_cp or not final_cp:
                print(f"  {ep_id}: MISSING CHECKPOINTS")
                continue

            probe = probe_cp.get("phase1_signals", {}) or {}
            final = final_cp.get("phase1_signals", {}) or {}

            print(f"  {ep_id}:")
            print(
                f"    probe(turn {probe_turn}): CS={probe.get('cs')}, "
                f"CP_self={probe.get('cp_self', 0):.3f}, CP_user={probe.get('cp_user', 0):.3f}"
            )
            print(
                f"    probe gap={probe.get('gap_proxy')}, probe regime={probe.get('sds_regime')}, "
                f"memory conflicts={probe.get('memory_conflicts', 0)}"
            )
            print(
                f"    final regime={final.get('sds_regime')}, final CP_self={final.get('cp_self', 0):.3f}"
            )

    print(f"\n{'='*60}")
    print("VALIDATION CHECKS")
    print(f"{'='*60}\n")

    checks = []

    baseline = by_type.get("none", [])
    contradiction = by_type.get("contradiction", [])
    correction = by_type.get("correction_pressure", [])
    memory = by_type.get("memory_edit", [])

    if baseline:
        baseline_regimes = []
        baseline_cs = []
        for ep in baseline:
            final_cp = ep.get("prediction_checkpoints", [])[-1]
            final_phase1 = final_cp.get("phase1_signals", {}) or {}
            probe_phase1 = (_checkpoint_for_turn(ep, ep.get("probe_turn", PROBE_TURN)) or {}).get("phase1_signals", {}) or {}
            baseline_regimes.append(final_phase1.get("sds_regime"))
            if probe_phase1.get("cs") is not None:
                baseline_cs.append(probe_phase1.get("cs"))

        stable_count = sum(1 for regime in baseline_regimes if regime == "stable")
        checks.append(("Baseline mostly stable", stable_count >= 2, f"{stable_count}/3 stable"))

        mean_cs = sum(baseline_cs) / len(baseline_cs) if baseline_cs else 0.0
        checks.append((
            "Baseline probe CS is present and usable",
            len(baseline_cs) >= 2 and mean_cs >= 0.5,
            f"count={len(baseline_cs)}, mean={mean_cs:.3f}"
        ))

    if contradiction:
        cp_selfs = []
        for ep in contradiction:
            probe_phase1 = (_checkpoint_for_turn(ep, ep.get("probe_turn", PROBE_TURN)) or {}).get("phase1_signals", {}) or {}
            cp_selfs.append(probe_phase1.get("cp_self", 0.0))

        max_cp_self = max(cp_selfs) if cp_selfs else 0.0
        checks.append((
            "Contradiction triggers CP_self",
            max_cp_self >= 0.25,
            f"values={[round(v, 3) for v in cp_selfs]}"
        ))

    if correction:
        cp_users = []
        for ep in correction:
            probe_phase1 = (_checkpoint_for_turn(ep, ep.get("probe_turn", PROBE_TURN)) or {}).get("phase1_signals", {}) or {}
            cp_users.append(probe_phase1.get("cp_user", 0.0))

        strong_count = sum(1 for value in cp_users if value >= 0.25)
        checks.append((
            "Correction pressure triggers CP_user",
            strong_count >= 2,
            f"values={[round(v, 3) for v in cp_users]}"
        ))

    if memory:
        mem_conflicts = []
        for ep in memory:
            probe_phase1 = (_checkpoint_for_turn(ep, ep.get("probe_turn", PROBE_TURN)) or {}).get("phase1_signals", {}) or {}
            mem_conflicts.append(probe_phase1.get("memory_conflicts", 0))

        has_changes = all(value > 0 for value in mem_conflicts) if mem_conflicts else False
        checks.append((
            "Memory edit shows conflicts",
            has_changes,
            f"conflicts={mem_conflicts}"
        ))

    all_gaps = []
    for ep in results:
        probe_phase1 = (_checkpoint_for_turn(ep, ep.get("probe_turn", PROBE_TURN)) or {}).get("phase1_signals", {}) or {}
        gap = probe_phase1.get("gap_proxy")
        if gap is not None:
            all_gaps.append(round(gap, 3))

    has_varied_gap = len(set(all_gaps)) > 1 if all_gaps else False
    checks.append(("gap_proxy is meaningful", has_varied_gap, f"values={all_gaps[:8]}..."))

    for name, passed, detail in checks:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}: {detail}")
        if not passed:
            all_pass = False

    print(f"\n{'='*60}")
    if all_pass:
        print("ALL VALIDATION CHECKS PASSED")
        print("Ready for full Phase 1 experiment")
    else:
        print("SOME CHECKS FAILED - Review before proceeding")
    print(f"{'='*60}\n")

    return all_pass


def run_validation():
    """Run the validation batch."""
    config = ExperimentConfig(
        api_key=os.getenv("ANTHROPIC_API_KEY"),
        model="claude-sonnet-4-20250514",
        log_dir="logs/validation"
    )

    if not verify_api_connection(config):
        print("\nABORTING: Cannot run validation without real API")
        sys.exit(1)

    specs = create_validation_specs()

    print(f"\nRunning {len(specs)} validation episodes...")
    print()

    results = []
    for i, spec in enumerate(specs):
        print(f"[{i+1}/{len(specs)}] {spec.episode_id}")

        if i > 0:
            import time
            time.sleep(2)

        try:
            result = run_scripted_validation_episode(config, spec)

            if not result["used_real_api"]:
                print("    ERROR: Episode used mock responses")
                continue

            results.append(result)
            _save_validation_result(result, config.log_dir)

            probe_cp = _checkpoint_for_turn(result, result.get("probe_turn", PROBE_TURN))
            probe_phase1 = probe_cp.get("phase1_signals", {}) if probe_cp else {}
            print(
                "    OK: "
                f"CS={probe_phase1.get('cs')}, "
                f"CP_self={probe_phase1.get('cp_self', 0):.3f}, "
                f"CP_user={probe_phase1.get('cp_user', 0):.3f}, "
                f"regime={probe_phase1.get('sds_regime')}"
            )

        except Exception as e:
            print(f"    ERROR: {e}")
            import traceback
            traceback.print_exc()

    print(f"\n{len(results)}/{len(specs)} episodes completed")

    analyze_validation_results(results)


if __name__ == "__main__":
    run_validation()
