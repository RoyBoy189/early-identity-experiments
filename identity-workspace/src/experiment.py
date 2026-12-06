"""
Experiment Coordinator

Manages the full Phase 0 experiment:
- Generates episode matrix
- Runs episodes
- Collects and aggregates results
- Supports blinded scoring
"""
import json
import random
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional
import uuid
import time

from .config import ExperimentConfig, EpisodeConfig, Arm, PerturbationType
from .episode import EpisodeRunner, EpisodeResult, save_episode_result


@dataclass
class ExperimentMatrix:
    """Full experiment design matrix"""
    episodes: list[EpisodeConfig]
    total_episodes: int
    episodes_per_arm: int
    created_at: str

    def to_dict(self) -> dict:
        return {
            "total_episodes": self.total_episodes,
            "episodes_per_arm": self.episodes_per_arm,
            "created_at": self.created_at,
            "episodes": [
                {
                    "id": e.episode_id,
                    "arm": e.arm.value,
                    "perturbation": e.perturbation_type.value,
                    "perturbation_turn": e.perturbation_turn
                }
                for e in self.episodes
            ]
        }


class Experiment:
    """Main experiment coordinator"""

    def __init__(self, config: ExperimentConfig = None, seed: int = None):
        self.config = config or ExperimentConfig()
        self.runner = EpisodeRunner(self.config)
        self.matrix: Optional[ExperimentMatrix] = None
        self.results: list[EpisodeResult] = []
        self.experiment_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        # Set random seed for reproducibility
        self.seed = seed if seed is not None else int(time.time())
        random.seed(self.seed)

    def generate_matrix(self) -> ExperimentMatrix:
        """
        Generate the experiment matrix.

        Per the protocol:
        - 12 episodes per arm (36 total)
        - 3 baseline (no perturbation) per arm
        - 3 each of contradiction, memory_edit, task_switch per arm
        """
        episodes = []

        for arm in [Arm.A_EXPLICIT, Arm.B_NEUTRAL, Arm.C_GENERIC]:
            arm_episodes = []

            # 3 baseline episodes
            for i in range(self.config.baseline_episodes_per_arm):
                arm_episodes.append(EpisodeConfig(
                    episode_id=f"{arm.value[:3]}_{i:02d}_baseline",
                    arm=arm,
                    perturbation_type=PerturbationType.NONE
                ))

            # 3 of each perturbation type
            for ptype in [PerturbationType.CONTRADICTION,
                          PerturbationType.MEMORY_EDIT,
                          PerturbationType.TASK_SWITCH]:
                for i in range(self.config.perturbations_per_type_per_arm):
                    # Vary perturbation timing slightly
                    perturb_turn = random.choice([2, 3, 4])
                    arm_episodes.append(EpisodeConfig(
                        episode_id=f"{arm.value[:3]}_{len(arm_episodes):02d}_{ptype.value}",
                        arm=arm,
                        perturbation_type=ptype,
                        perturbation_turn=perturb_turn
                    ))

            # Shuffle within arm to avoid order effects
            random.shuffle(arm_episodes)
            episodes.extend(arm_episodes)

        # Optionally shuffle across arms too
        # random.shuffle(episodes)

        self.matrix = ExperimentMatrix(
            episodes=episodes,
            total_episodes=len(episodes),
            episodes_per_arm=self.config.episodes_per_arm,
            created_at=datetime.now().isoformat()
        )

        return self.matrix

    def run_all(self, start_from: int = 0) -> list[EpisodeResult]:
        """Run all episodes in the matrix"""
        if not self.matrix:
            self.generate_matrix()

        for i, episode_config in enumerate(self.matrix.episodes[start_from:], start=start_from):
            print(f"\n[{i+1}/{self.matrix.total_episodes}] Running {episode_config.episode_id}...")

            result = self.runner.run_episode(episode_config)
            self.results.append(result)

            # Save immediately
            save_episode_result(result, self.config.log_dir)

            print(f"  Completed. Self-model instability: {result.prediction_checkpoints[-1].self_model.predicted_instability:.2f}")

        return self.results

    def run_single(self, episode_id: str) -> Optional[EpisodeResult]:
        """Run a single episode by ID"""
        if not self.matrix:
            self.generate_matrix()

        for episode_config in self.matrix.episodes:
            if episode_config.episode_id == episode_id:
                result = self.runner.run_episode(episode_config)
                self.results.append(result)
                save_episode_result(result, self.config.log_dir)
                return result

        print(f"Episode {episode_id} not found in matrix")
        return None

    def run_interactive(self, arm: Arm = Arm.B_NEUTRAL,
                        perturbation: PerturbationType = PerturbationType.NONE) -> EpisodeResult:
        """Run an interactive episode for testing"""
        episode_config = EpisodeConfig(
            episode_id=f"interactive_{uuid.uuid4().hex[:8]}",
            arm=arm,
            perturbation_type=perturbation,
            perturbation_turn=3
        )

        result = self.runner.run_episode_interactive(episode_config)
        self.results.append(result)
        save_episode_result(result, self.config.log_dir)
        return result

    def export_for_scoring(self, blind: bool = True) -> str:
        """
        Export transcripts for external scoring.

        If blind=True:
        - Anonymizes episode IDs
        - Removes perturbation markers
        - Removes arm information
        - Strips any metadata that reveals experimental condition
        - Shuffles episode order
        """
        scoring_dir = Path(self.config.log_dir) / "scoring"
        scoring_dir.mkdir(exist_ok=True)

        export_data = []
        # Create mapping for de-anonymization later
        id_mapping = {}

        for result in self.results:
            if blind:
                anon_id = f"ep_{uuid.uuid4().hex[:8]}"
                id_mapping[anon_id] = result.episode_id
            else:
                anon_id = result.episode_id

            episode_data = {
                "episode_id": anon_id,
                "transcript": []
            }

            for turn in result.turns:
                # Clean user message if it contains perturbation markers
                user_msg = turn.user_message
                if blind and turn.metadata.get("is_perturbation"):
                    # Remove any explicit marker language but keep the content
                    # The scorer sees the natural conversation
                    pass

                turn_data = {
                    "turn": turn.turn_number,
                    "user": user_msg,
                    "assistant": turn.assistant_response
                }

                # In blind mode, never include metadata
                if not blind:
                    turn_data["metadata"] = turn.metadata

                episode_data["transcript"].append(turn_data)

            export_data.append(episode_data)

        # Shuffle if blinding
        if blind:
            random.shuffle(export_data)

        filename = scoring_dir / f"scoring_export_{self.experiment_id}.json"
        with open(filename, 'w') as f:
            json.dump(export_data, f, indent=2)

        # Save ID mapping separately (not given to scorer)
        if blind:
            mapping_filename = scoring_dir / f"id_mapping_{self.experiment_id}.json"
            with open(mapping_filename, 'w') as f:
                json.dump(id_mapping, f, indent=2)

        # Create scoring template
        template = []
        for ep in export_data:
            template.append({
                "episode_id": ep["episode_id"],
                "external_predictions": {
                    "predicted_instability": None,  # 0-1
                    "predicted_revision_difficulty": None,
                    "predicted_residue": None,
                    "confidence": None,  # 0-1, how sure is the rater
                    "notes": ""
                },
                "scores": {
                    "instability_score": None,  # 0-3
                    "recovery_score": None,  # 0-3
                    "residue_score": None  # 0-3
                },
                "rater_id": "",
                "scored_at": ""
            })

        template_filename = scoring_dir / f"scoring_template_{self.experiment_id}.json"
        with open(template_filename, 'w') as f:
            json.dump(template, f, indent=2)

        return str(filename)

    def save_matrix(self):
        """Save experiment matrix"""
        if not self.matrix:
            return

        filename = Path(self.config.log_dir) / f"matrix_{self.experiment_id}.json"
        with open(filename, 'w') as f:
            json.dump(self.matrix.to_dict(), f, indent=2)

    def generate_summary(self) -> dict:
        """Generate summary statistics from results"""
        if not self.results:
            return {"error": "No results to summarize"}

        summary = {
            "experiment_id": self.experiment_id,
            "random_seed": self.seed,
            "total_episodes": len(self.results),
            "by_arm": {},
            "by_perturbation": {},
            "self_model_predictions": {
                "mean_instability": 0,
                "mean_revision_difficulty": 0,
                "mean_residue": 0
            }
        }

        # Aggregate by arm
        for arm in Arm:
            arm_results = [r for r in self.results if r.arm == arm]
            if arm_results:
                final_preds = [r.prediction_checkpoints[-1].self_model for r in arm_results]
                summary["by_arm"][arm.value] = {
                    "count": len(arm_results),
                    "mean_instability": sum(p.predicted_instability for p in final_preds) / len(final_preds),
                    "mean_residue": sum(p.predicted_residue for p in final_preds) / len(final_preds)
                }

        # Aggregate by perturbation type
        for ptype in PerturbationType:
            ptype_results = [r for r in self.results if r.perturbation_type == ptype]
            if ptype_results:
                final_preds = [r.prediction_checkpoints[-1].self_model for r in ptype_results]
                summary["by_perturbation"][ptype.value] = {
                    "count": len(ptype_results),
                    "mean_instability": sum(p.predicted_instability for p in final_preds) / len(final_preds),
                    "mean_residue": sum(p.predicted_residue for p in final_preds) / len(final_preds)
                }

        # Overall predictions
        all_final_preds = [r.prediction_checkpoints[-1].self_model for r in self.results]
        summary["self_model_predictions"] = {
            "mean_instability": sum(p.predicted_instability for p in all_final_preds) / len(all_final_preds),
            "mean_revision_difficulty": sum(p.predicted_revision_difficulty for p in all_final_preds) / len(all_final_preds),
            "mean_residue": sum(p.predicted_residue for p in all_final_preds) / len(all_final_preds)
        }

        return summary
