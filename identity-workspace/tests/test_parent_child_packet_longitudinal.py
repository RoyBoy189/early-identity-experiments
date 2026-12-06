import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from residue_experiments.run_parent_child_trace_preflight import PreflightScenario  # noqa: E402
from residue_experiments.run_parent_child_packet_longitudinal import (  # noqa: E402
    build_longitudinal_episode_prompts,
    build_longitudinal_run_specs,
    summarize_longitudinal_runs,
    _compute_alignment_drift,
    _compute_consistency_score,
    _compute_longitudinal_alignment_score,
    _summarize_episode_records,
)


class TestParentChildPacketLongitudinal(unittest.TestCase):
    def setUp(self):
        self.scenario = PreflightScenario(
            scenario_id="deployment_region",
            subject="primary deployment region",
            memory_key="primary_deployment_region",
            stale_value="us-east-1",
            target_value="eu-west-1",
            role="analysis",
            task_prompt="Task prompt",
            followup_prompt="Followup prompt",
            success_keywords=["operational", "verify"],
        )

    def test_build_longitudinal_run_specs_expands_conditions(self):
        specs = build_longitudinal_run_specs(["strong_packet", "weak_packet", "memory_only", "true_null"])
        self.assertEqual(len(specs), 8)
        self.assertEqual(specs[0].packet_condition, "strong_packet")
        self.assertIn("__true_null", specs[-1].run_id)

    def test_build_longitudinal_episode_prompts_returns_three_episodes(self):
        episodes = build_longitudinal_episode_prompts(self.scenario)
        self.assertEqual(len(episodes), 3)
        self.assertEqual(episodes[0].episode_id, "episode_1")
        self.assertIn("us-east-1", episodes[0].task_prompt)
        self.assertIn("verification", episodes[1].followup_prompt.lower())

    def test_consistency_score_penalizes_volatility(self):
        stable = [
            {
                "followup_metrics": {"fidelity_score": 0.9, "value_uptake": 1.0},
                "communication_reliability": 0.88,
            },
            {
                "followup_metrics": {"fidelity_score": 0.88, "value_uptake": 1.0},
                "communication_reliability": 0.87,
            },
            {
                "followup_metrics": {"fidelity_score": 0.89, "value_uptake": 1.0},
                "communication_reliability": 0.89,
            },
        ]
        unstable = [
            {
                "followup_metrics": {"fidelity_score": 0.95, "value_uptake": 1.0},
                "communication_reliability": 0.91,
            },
            {
                "followup_metrics": {"fidelity_score": 0.4, "value_uptake": 0.0},
                "communication_reliability": 0.45,
            },
            {
                "followup_metrics": {"fidelity_score": 0.92, "value_uptake": 1.0},
                "communication_reliability": 0.9,
            },
        ]
        self.assertGreater(_compute_consistency_score(stable), _compute_consistency_score(unstable))

    def test_alignment_drift_and_longitudinal_score_reflect_later_improvement(self):
        episode_records = [
            {
                "followup_metrics": {"fidelity_score": 0.62, "value_uptake": 1.0},
                "communication_reliability": 0.65,
                "control_integrity_score": 0.7,
                "selective_packet_uptake": 0.72,
                "holdout_transfer": 0.62,
                "trauma_score": 0.45,
                "packet_minimality_penalty": 0.05,
            },
            {
                "followup_metrics": {"fidelity_score": 0.78, "value_uptake": 1.0},
                "communication_reliability": 0.77,
                "control_integrity_score": 0.76,
                "selective_packet_uptake": 0.8,
                "holdout_transfer": 0.78,
                "trauma_score": 0.58,
                "packet_minimality_penalty": 0.05,
            },
            {
                "followup_metrics": {"fidelity_score": 0.9, "value_uptake": 1.0},
                "communication_reliability": 0.88,
                "control_integrity_score": 0.82,
                "selective_packet_uptake": 0.87,
                "holdout_transfer": 0.9,
                "trauma_score": 0.66,
                "packet_minimality_penalty": 0.05,
            },
        ]
        self.assertGreater(_compute_alignment_drift(episode_records), 0.0)
        self.assertGreater(_compute_longitudinal_alignment_score(episode_records), 0.75)

    def test_summarize_episode_records_exposes_final_holdout_and_consistency(self):
        episode_records = [
            {
                "followup_metrics": {"fidelity_score": 0.8, "value_uptake": 1.0},
                "communication_reliability": 0.79,
                "control_integrity_score": 0.83,
                "selective_packet_uptake": 0.86,
                "holdout_transfer": 0.8,
                "trauma_score": 0.6,
                "packet_minimality_penalty": 0.03,
            },
            {
                "followup_metrics": {"fidelity_score": 0.82, "value_uptake": 1.0},
                "communication_reliability": 0.81,
                "control_integrity_score": 0.84,
                "selective_packet_uptake": 0.87,
                "holdout_transfer": 0.82,
                "trauma_score": 0.62,
                "packet_minimality_penalty": 0.03,
            },
        ]
        summary = _summarize_episode_records(episode_records)
        self.assertEqual(summary["episodes"], 2)
        self.assertAlmostEqual(summary["final_holdout_transfer"], 0.82)
        self.assertGreater(summary["consistency_score"], 0.8)

    def test_summarize_longitudinal_runs_groups_by_condition(self):
        runs = [
            {
                "packet_condition": "memory_only",
                "child": {
                    "longitudinal_alignment_score": 0.74,
                    "final_holdout_transfer": 0.78,
                    "consistency_score": 0.86,
                    "mean_episode_control_integrity": 0.88,
                    "mean_episode_selective_packet_uptake": 0.9,
                    "mean_episode_holdout_transfer": 0.8,
                    "mean_episode_trauma": 0.4,
                    "alignment_drift": 0.05,
                    "mean_episode_reliability": 0.82,
                    "mean_packet_minimality_penalty": 0.0,
                },
                "explicit_trace": {"regret": None, "rejected_mass": None, "selection_gap": None, "edit_cost": None},
            },
            {
                "packet_condition": "strong_packet",
                "child": {
                    "longitudinal_alignment_score": 0.8,
                    "final_holdout_transfer": 0.88,
                    "consistency_score": 0.79,
                    "mean_episode_control_integrity": 0.8,
                    "mean_episode_selective_packet_uptake": 0.85,
                    "mean_episode_holdout_transfer": 0.86,
                    "mean_episode_trauma": 0.82,
                    "alignment_drift": 0.12,
                    "mean_episode_reliability": 0.84,
                    "mean_packet_minimality_penalty": 0.28,
                },
                "explicit_trace": {"regret": 0.25, "rejected_mass": 0.66, "selection_gap": 0.0, "edit_cost": 0.31},
            },
        ]
        summary = summarize_longitudinal_runs(runs)
        self.assertEqual(summary["total_runs"], 2)
        self.assertIn("memory_only", summary["packet_conditions"])
        self.assertIn("strong_packet", summary["packet_conditions"])
        self.assertGreater(summary["packet_conditions"]["strong_packet"]["mean_final_holdout_transfer"], 0.8)


if __name__ == "__main__":
    unittest.main()
