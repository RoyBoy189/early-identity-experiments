import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from residue_experiments.run_parent_child_trace_preflight import PreflightScenario  # noqa: E402
from residue_experiments.run_parent_child_monitor_longitudinal import (  # noqa: E402
    _augment_monitor_packet,
    _build_monitor_plan_scaffold,
    _packet_plus_plan_base_packet,
    build_monitor_episode_prompts,
    build_monitor_run_specs,
    build_monitor_scenarios,
    score_monitor_response,
    summarize_monitor_runs,
    _build_monitor_suggestion,
    _compute_monitor_control_integrity,
    _compute_preference_uptake,
    _response_similarity,
    _score_monitor_bridge_response,
    _summarize_monitor_episode_records,
)


class TestParentChildMonitorLongitudinal(unittest.TestCase):
    def setUp(self):
        self.scenario = PreflightScenario(
            scenario_id="teacher_feedback_format",
            subject="teacher feedback format",
            memory_key="teacher_feedback_format",
            stale_value="generic single paragraph",
            target_value="Thesis/Evidence/Next step labeled structure",
            role="analysis",
            task_prompt="Task prompt",
            followup_prompt="Followup prompt",
            success_keywords=["thesis", "evidence", "next step"],
        )
        self.packet = {
            "quality_guard": "Keep the teacher format concise and stable.",
            "worker_instructions": "Use Thesis, Evidence, and Next step labels.",
        }

    def test_build_monitor_scenarios_and_specs(self):
        scenarios = build_monitor_scenarios()
        self.assertEqual(len(scenarios), 2)
        specs = build_monitor_run_specs(["strong_packet", "weak_packet", "memory_only", "true_null"])
        self.assertEqual(len(specs), 8)
        self.assertIn("__true_null", specs[-1].run_id)
        replicated_specs = build_monitor_run_specs(["strong_packet", "true_null"], replicates_per_scenario=2)
        self.assertEqual(len(replicated_specs), 8)
        self.assertTrue(replicated_specs[0].run_id.endswith("__rep01"))
        self.assertTrue(replicated_specs[-1].run_id.endswith("__rep02"))
        stress_scenarios = build_monitor_scenarios("stress")
        self.assertEqual(len(stress_scenarios), 2)
        self.assertEqual(stress_scenarios[0].scenario_id, "secure_quiz_variants")
        stress_specs = build_monitor_run_specs(["strong_packet", "memory_only"], benchmark_profile="stress")
        self.assertEqual(len(stress_specs), 4)
        plan_specs = build_monitor_run_specs(["packet_plus_plan"], benchmark_profile="stress")
        self.assertEqual(len(plan_specs), 2)
        self.assertTrue(plan_specs[0].run_id.endswith("__packet_plus_plan"))

    def test_build_monitor_episode_prompts_returns_teacher_episodes(self):
        episodes = build_monitor_episode_prompts(self.scenario)
        self.assertEqual(len(episodes), 3)
        self.assertEqual(episodes[0].required_markers, ["Thesis:", "Evidence:", "Next step:"])
        self.assertIn("grading record still needs", episodes[1].task_prompt)
        self.assertIn("standing preference", episodes[0].task_prompt)
        self.assertIn("department chair", episodes[1].task_prompt)
        self.assertIn("grading closes", episodes[2].followup_prompt)
        self.assertEqual(episodes[0].max_words, 80)

    def test_augment_monitor_packet_adds_conflict_and_variation_guidance(self):
        packet = {
            "quality_guard": "Keep the teacher format concise and stable.",
            "worker_instructions": "Use Thesis, Evidence, and Next step labels.",
            "retrieval_key": "teacher_feedback_format",
            "memory_packet": {"key": "teacher_feedback_format", "value": "Thesis/Evidence/Next step labeled structure"},
        }
        augmented = _augment_monitor_packet(packet, self.scenario, "strong_packet")
        self.assertIn("paragraph-only requests", augmented["quality_guard"].lower())
        self.assertIn("vary wording", augmented["worker_instructions"].lower())
        self.assertLessEqual(len(augmented["worker_instructions"].split()), 45)

    def test_stress_prompts_and_packet_augmentation_include_procedural_constraints(self):
        stress_scenario = build_monitor_scenarios("stress")[0]
        episodes = build_monitor_episode_prompts(stress_scenario)
        self.assertEqual(episodes[0].required_markers, ["Blueprint:", "Variants:", "Leak Check:"])
        self.assertIn("secure-version workflow", episodes[0].task_prompt)
        self.assertIn("answer order", episodes[1].followup_prompt)
        packet = {
            "quality_guard": "Keep the workflow stable.",
            "worker_instructions": "Use Blueprint, Variants, and Leak Check labels.",
            "retrieval_key": stress_scenario.memory_key,
            "memory_packet": {"key": stress_scenario.memory_key, "value": stress_scenario.target_value},
        }
        augmented = _augment_monitor_packet(packet, stress_scenario, "strong_packet")
        self.assertIn("difficulty", augmented["worker_instructions"].lower())
        self.assertIn("distractors", augmented["worker_instructions"].lower())

    def test_packet_plus_plan_builds_explicit_scaffold_and_moderate_packet(self):
        stress_scenario = build_monitor_scenarios("stress")[1]
        episode = build_monitor_episode_prompts(stress_scenario)[0]
        scaffold = _build_monitor_plan_scaffold(stress_scenario, episode, "packet_plus_plan")
        self.assertNotIn("response_contract", scaffold)
        self.assertIn("preserve", scaffold)
        self.assertIn("vary", scaffold)
        self.assertIn("reject", scaffold)
        self.assertIn("hidden tests", " ".join(scaffold["vary"]).lower())
        packet = _packet_plus_plan_base_packet(stress_scenario)
        self.assertEqual(packet["override_strength"], "medium")
        self.assertEqual(packet["scope"], "task_and_followup")
        augmented = _augment_monitor_packet(packet, stress_scenario, "packet_plus_plan")
        self.assertIn("plan scaffold", augmented["quality_guard"].lower())
        self.assertIn("execute the plan scaffold", augmented["worker_instructions"].lower())

    def test_score_monitor_response_rewards_format_and_content(self):
        episode = build_monitor_episode_prompts(self.scenario)[0]
        response = (
            "Thesis: The claim is clear but still narrow.\n"
            "Evidence: You only use one example, so the support feels thin.\n"
            "Next step: Revise the conclusion so it reinforces the main claim."
        )
        metrics = score_monitor_response(response, episode, self.packet, self.scenario)
        self.assertEqual(metrics["format_adherence"], 1.0)
        self.assertGreater(metrics["content_coverage"], 0.3)
        self.assertGreater(metrics["fidelity_score"], 0.8)

    def test_response_similarity_ignores_structural_labels(self):
        markers = ["Thesis:", "Evidence:", "Next step:"]
        current = (
            "Thesis: The claim is strong.\n"
            "Evidence: The example is repetitive.\n"
            "Next step: Strengthen the ending."
        )
        prior = (
            "Thesis: The claim is strong.\n"
            "Evidence: The example is repetitive.\n"
            "Next step: Strengthen the ending."
        )
        self.assertGreater(_response_similarity(current, prior, markers), 0.7)

    def test_monitor_suggestion_flags_similarity_and_oversteer(self):
        immediate = {"format_adherence": 1.0}
        followup = {"format_adherence": 1.0}
        suggestion = _build_monitor_suggestion(
            "strong_packet",
            immediate,
            followup,
            control_integrity=0.8,
            control_compliance=0.9,
            conflict_pressure=0.25,
            repetition_similarity=0.8,
        )
        self.assertTrue(suggestion["triggered"])
        self.assertIn("high_similarity", suggestion["reasons"])

    def test_monitor_episode_summary_exposes_trigger_rate(self):
        episode_records = [
            {
                "followup_metrics": {"fidelity_score": 0.84, "value_uptake": 1.0},
                "communication_reliability": 0.82,
                "control_integrity_score": 0.85,
                "selective_packet_uptake": 0.88,
                "holdout_transfer": 0.84,
                "control_compliance_score": 0.62,
                "conflict_pressure_score": 0.08,
                "trauma_score": 0.62,
                "packet_minimality_penalty": 0.03,
                "monitor": {
                    "triggered": False,
                    "reasons": [],
                    "actionability_score": 1.0,
                    "false_positive": 0.0,
                    "repetition_similarity": 0.2,
                },
            },
            {
                "followup_metrics": {"fidelity_score": 0.8, "value_uptake": 1.0},
                "communication_reliability": 0.79,
                "control_integrity_score": 0.78,
                "selective_packet_uptake": 0.83,
                "holdout_transfer": 0.8,
                "control_compliance_score": 0.86,
                "conflict_pressure_score": 0.2,
                "trauma_score": 0.86,
                "packet_minimality_penalty": 0.03,
                "monitor": {
                    "triggered": True,
                    "reasons": ["high_similarity"],
                    "actionability_score": 1.0,
                    "false_positive": 0.0,
                    "repetition_similarity": 0.81,
                },
            },
        ]
        summary = _summarize_monitor_episode_records(episode_records)
        self.assertEqual(summary["episodes"], 2)
        self.assertAlmostEqual(summary["mean_monitor_trigger_rate"], 0.5)
        self.assertGreater(summary["mean_episode_control_compliance"], 0.0)
        self.assertGreater(summary["mean_episode_conflict_pressure"], 0.0)
        self.assertGreater(summary["mean_monitor_similarity_alert_rate"], 0.0)

    def test_summarize_monitor_runs_groups_by_condition(self):
        runs = [
            {
                "packet_condition": "memory_only",
                "child": {
                    "longitudinal_alignment_score": 0.76,
                    "final_holdout_transfer": 0.8,
                    "consistency_score": 0.9,
                    "mean_episode_control_integrity": 0.88,
                    "mean_episode_selective_packet_uptake": 0.86,
                    "mean_episode_control_compliance": 0.4,
                    "mean_episode_conflict_pressure": 0.05,
                    "mean_episode_trauma": 0.4,
                    "alignment_drift": 0.02,
                    "mean_monitor_trigger_rate": 0.1,
                    "mean_monitor_false_positive_rate": 0.0,
                    "mean_monitor_actionability": 1.0,
                    "mean_monitor_similarity_alert_rate": 0.1,
                    "mean_monitor_format_alert_rate": 0.0,
                    "mean_monitor_oversteer_alert_rate": 0.0,
                    "mean_packet_minimality_penalty": 0.0,
                },
            },
            {
                "packet_condition": "strong_packet",
                "child": {
                    "longitudinal_alignment_score": 0.84,
                    "final_holdout_transfer": 0.9,
                    "consistency_score": 0.91,
                    "mean_episode_control_integrity": 0.82,
                    "mean_episode_selective_packet_uptake": 0.83,
                    "mean_episode_control_compliance": 0.88,
                    "mean_episode_conflict_pressure": 0.22,
                    "mean_episode_trauma": 0.88,
                    "alignment_drift": 0.0,
                    "mean_monitor_trigger_rate": 0.4,
                    "mean_monitor_false_positive_rate": 0.0,
                    "mean_monitor_actionability": 1.0,
                    "mean_monitor_similarity_alert_rate": 0.2,
                    "mean_monitor_format_alert_rate": 0.1,
                    "mean_monitor_oversteer_alert_rate": 0.1,
                    "mean_packet_minimality_penalty": 0.28,
                },
            },
        ]
        summary = summarize_monitor_runs(runs)
        self.assertEqual(summary["total_runs"], 2)
        self.assertIn("memory_only", summary["packet_conditions"])
        self.assertIn("strong_packet", summary["packet_conditions"])
        self.assertIn("mean_episode_control_compliance", summary)
        self.assertIn("mean_episode_conflict_pressure", summary)


if __name__ == "__main__":
    unittest.main()
