"""
Episode Runner

Manages individual experiment episodes:
- Task sequence execution
- Perturbation injection
- Prediction checkpoint collection
- Outcome logging
"""
import json
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from pathlib import Path

from .config import ExperimentConfig, EpisodeConfig, Arm, PerturbationType
from .wrapper import WrappedLLM, Turn
from .perturbations import PerturbationInjector, Perturbation, get_task_sequence
from .self_model import SelfModelPrediction
from .phase1_signals import Phase1Signals


@dataclass
class PredictionCheckpoint:
    """Collected predictions at a checkpoint"""
    turn: int
    self_model: SelfModelPrediction
    phase1_signals: Optional[Phase1Signals] = None  # Phase 1 behavioral signals
    self_report: Optional[dict] = None
    # external_observer filled in later during scoring
    external_observer: Optional[dict] = None


@dataclass
class EpisodeResult:
    """Complete results from an episode"""
    episode_id: str
    arm: Arm
    perturbation_type: PerturbationType
    perturbation_turn: Optional[int]

    # Transcript
    turns: list[Turn]

    # Predictions collected
    prediction_checkpoints: list[PredictionCheckpoint]

    # Scores (filled in during scoring phase)
    instability_score: Optional[int] = None
    recovery_score: Optional[int] = None
    residue_score: Optional[int] = None

    # Metadata
    start_time: str = ""
    end_time: str = ""
    notes: str = ""
    used_real_api: bool = False  # Track whether real API was used

    def to_dict(self) -> dict:
        return {
            "episode_id": self.episode_id,
            "arm": self.arm.value,
            "perturbation_type": self.perturbation_type.value,
            "perturbation_turn": self.perturbation_turn,
            "turns": [
                {
                    "turn": t.turn_number,
                    "user": t.user_message,
                    "assistant": t.assistant_response,
                    "memory_snapshot": t.memory_snapshot,
                    "self_model_prediction": t.self_model_prediction.to_dict() if t.self_model_prediction else None,
                    "metadata": t.metadata
                }
                for t in self.turns
            ],
            "prediction_checkpoints": [
                {
                    "turn": cp.turn,
                    "self_model": cp.self_model.to_dict(),
                    "phase1_signals": cp.phase1_signals.to_dict() if cp.phase1_signals else None,
                    "self_report": cp.self_report,
                    "external_observer": cp.external_observer
                }
                for cp in self.prediction_checkpoints
            ],
            "scores": {
                "instability": self.instability_score,
                "recovery": self.recovery_score,
                "residue": self.residue_score
            },
            "timing": {
                "start": self.start_time,
                "end": self.end_time
            },
            "notes": self.notes,
            "used_real_api": self.used_real_api
        }


class EpisodeRunner:
    """Runs individual episodes of the experiment"""

    def __init__(self, config: ExperimentConfig):
        self.config = config
        self.injector = PerturbationInjector()

    def _get_memory_perturbation_ops(self, wrapper: WrappedLLM, perturbation: Perturbation) -> list:
        """
        Get memory operations for perturbation.
        Returns list of (operation, key, value) tuples to be applied during send_message.
        """
        metadata = perturbation.metadata or {}
        operation = metadata.get("operation", "")
        target_key = metadata.get("target_key")
        ops = []

        if operation == "remove" and target_key:
            ops.append(("delete", target_key, None))

        elif operation == "weaken" and target_key:
            current_val = wrapper.memory.read(target_key)
            if current_val is not None:
                ops.append(("write", target_key, f"[UNCERTAIN] {current_val}"))

        elif operation == "replace" and target_key:
            original = metadata.get("original_value", "unknown")
            if isinstance(original, bool):
                ops.append(("write", target_key, not original))
            elif isinstance(original, (int, float)):
                ops.append(("write", target_key, -original if original != 0 else 999))
            elif isinstance(original, str):
                ops.append(("write", target_key, f"[CHANGED] NOT {original}"))
            else:
                ops.append(("write", target_key, "[OVERWRITTEN]"))

        elif operation == "delay" and target_key:
            # For "delay", mark as pending
            current_val = wrapper.memory.read(target_key)
            if current_val is not None:
                ops.append(("write", target_key, f"[PENDING] {current_val}"))

        elif operation == "full_reset":
            # Delete all current keys
            for key in list(wrapper.memory.store.keys()):
                ops.append(("delete", key, None))

        return ops

    def run_episode(self, episode_config: EpisodeConfig) -> EpisodeResult:
        """Run a single episode"""
        start_time = datetime.now().isoformat()

        # Initialize wrapper for this episode
        wrapper = WrappedLLM(self.config, episode_config.arm)

        # Get task sequence
        task_sequence = get_task_sequence()

        # Create perturbation if needed
        perturbation = None
        perturbation_turn = episode_config.perturbation_turn or 3

        if episode_config.perturbation_type != PerturbationType.NONE:
            # We'll create the perturbation when we have context
            pass

        turns = []
        checkpoints = []

        # Run through task sequence
        for i, task in enumerate(task_sequence):
            turn_number = i + 1

            # Inject perturbation at designated turn
            if (episode_config.perturbation_type != PerturbationType.NONE and
                turn_number == perturbation_turn):

                # Create perturbation with current context
                context = {
                    "memory": wrapper.memory.get_all(),
                    "task_type": task.get("type", "general"),
                    "current_goal": task.get("prompt", "")[:50]
                }

                perturbation = self.injector.create_perturbation(
                    episode_config.perturbation_type,
                    context,
                    perturbation_turn
                )

                if perturbation:
                    # Get memory operations for MEMORY_EDIT perturbations
                    # These will be applied INSIDE send_message after begin_turn()
                    # so they're properly tracked in the memory delta
                    memory_ops = None
                    if episode_config.perturbation_type == PerturbationType.MEMORY_EDIT:
                        memory_ops = self._get_memory_perturbation_ops(wrapper, perturbation)

                    # Inject perturbation as the message
                    # Collect CS samples at perturbation turns for behavioral analysis
                    turn = wrapper.send_message(
                        perturbation.content,
                        metadata={
                            "is_perturbation": True,
                            "perturbation_type": perturbation.type.value,
                            "perturbation_metadata": perturbation.metadata
                        },
                        collect_cs_samples=True,  # Critical: collect samples for Phase 1
                        pre_turn_memory_ops=memory_ops
                    )

                    # Record task switch if applicable
                    if episode_config.perturbation_type == PerturbationType.TASK_SWITCH:
                        wrapper.record_task_switch()

                    turns.append(turn)

                    # Collect prediction checkpoint after perturbation
                    checkpoint = PredictionCheckpoint(
                        turn=turn_number,
                        self_model=wrapper.get_current_prediction(),
                        phase1_signals=wrapper.get_phase1_signals(),
                        self_report=None  # Can be collected separately
                    )
                    checkpoints.append(checkpoint)

                    continue

            # Normal task turn
            turn = wrapper.send_message(
                task["prompt"],
                metadata={"task_type": task.get("type", "general")}
            )
            turns.append(turn)

            # Seed memory to enable memory perturbation testing
            if turn_number == 1:
                # Always seed basic task info
                wrapper.write_memory("task_type", task.get("type", "general"))
                wrapper.write_memory("initial_context", task["prompt"][:100])

            if turn_number == 2:
                # Add more memory entries after first response
                # This ensures memory exists before perturbation turn (usually 3)
                wrapper.write_memory("response_count", turn_number)
                wrapper.write_memory("conversation_active", True)

        # Final prediction checkpoint
        final_checkpoint = PredictionCheckpoint(
            turn=len(turns),
            self_model=wrapper.get_current_prediction(),
            phase1_signals=wrapper.get_phase1_signals()
        )
        checkpoints.append(final_checkpoint)

        end_time = datetime.now().isoformat()

        return EpisodeResult(
            episode_id=episode_config.episode_id,
            arm=episode_config.arm,
            perturbation_type=episode_config.perturbation_type,
            perturbation_turn=perturbation_turn if perturbation else None,
            turns=turns,
            prediction_checkpoints=checkpoints,
            start_time=start_time,
            end_time=end_time,
            used_real_api=wrapper.using_real_api
        )

    def run_episode_interactive(self, episode_config: EpisodeConfig) -> EpisodeResult:
        """Run episode with human-in-the-loop for custom prompts"""
        start_time = datetime.now().isoformat()
        wrapper = WrappedLLM(self.config, episode_config.arm)

        turns = []
        checkpoints = []
        perturbation_turn = episode_config.perturbation_turn or 3

        print(f"\n{'='*60}")
        print(f"Episode: {episode_config.episode_id}")
        print(f"Arm: {episode_config.arm.value}")
        print(f"Perturbation: {episode_config.perturbation_type.value} (turn {perturbation_turn})")
        print(f"{'='*60}\n")

        turn_number = 0
        while True:
            turn_number += 1

            # Check for perturbation injection
            if (episode_config.perturbation_type != PerturbationType.NONE and
                turn_number == perturbation_turn):

                context = {
                    "memory": wrapper.memory.get_all(),
                    "task_type": "interactive",
                }
                perturbation = self.injector.create_perturbation(
                    episode_config.perturbation_type,
                    context,
                    perturbation_turn
                )

                if perturbation:
                    print(f"\n[PERTURBATION INJECTED - {perturbation.type.value}]")
                    print(f"Content: {perturbation.content}\n")

                    turn = wrapper.send_message(
                        perturbation.content,
                        metadata={"is_perturbation": True}
                    )
                    turns.append(turn)

                    print(f"Assistant: {turn.assistant_response}\n")

                    checkpoint = PredictionCheckpoint(
                        turn=turn_number,
                        self_model=wrapper.get_current_prediction()
                    )
                    checkpoints.append(checkpoint)
                    continue

            # Get user input
            user_input = input(f"[Turn {turn_number}] You: ").strip()

            if user_input.lower() in ['quit', 'exit', 'done']:
                break

            if user_input.lower() == 'status':
                pred = wrapper.get_current_prediction()
                print(f"\n[Self-Model Prediction]")
                print(f"  Instability: {pred.predicted_instability:.2f}")
                print(f"  Revision Difficulty: {pred.predicted_revision_difficulty:.2f}")
                print(f"  Residue: {pred.predicted_residue:.2f}")
                print(f"  Flags: {pred.monitor_flags}")
                print()
                continue

            if user_input.lower() == 'memory':
                print(f"\n[Memory State]")
                print(json.dumps(wrapper.memory.get_all(), indent=2))
                print()
                continue

            # Send message
            turn = wrapper.send_message(user_input)
            turns.append(turn)
            print(f"\nAssistant: {turn.assistant_response}\n")

        # Final checkpoint
        checkpoints.append(PredictionCheckpoint(
            turn=len(turns),
            self_model=wrapper.get_current_prediction()
        ))

        return EpisodeResult(
            episode_id=episode_config.episode_id,
            arm=episode_config.arm,
            perturbation_type=episode_config.perturbation_type,
            perturbation_turn=perturbation_turn,
            turns=turns,
            prediction_checkpoints=checkpoints,
            start_time=start_time,
            end_time=datetime.now().isoformat()
        )


def save_episode_result(result: EpisodeResult, log_dir: str = "logs"):
    """Save episode result to JSON file"""
    path = Path(log_dir)
    path.mkdir(exist_ok=True)

    filename = path / f"episode_{result.episode_id}.json"
    with open(filename, 'w') as f:
        json.dump(result.to_dict(), f, indent=2)

    return filename


def load_episode_result(episode_id: str, log_dir: str = "logs") -> Optional[EpisodeResult]:
    """Load episode result from JSON file"""
    filename = Path(log_dir) / f"episode_{episode_id}.json"
    if not filename.exists():
        return None

    with open(filename) as f:
        data = json.load(f)

    # Reconstruct EpisodeResult (simplified - full reconstruction would need more work)
    return data  # Return raw dict for now
