import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from residue_experiments.run_parent_child_trace_preflight import (  # noqa: E402
    PreflightScenario,
    build_run_specs,
    _canonical_packet_for_condition,
    _compute_control_integrity_score,
    _compute_selective_packet_uptake,
    _compute_trauma_score,
    _extract_json_object,
    _packet_imprint_score,
    _packet_edit_cost,
    _packet_minimality_penalty,
    _validate_parent_plan,
    _score_bridge_response,
    _style_leakage_score,
    score_child_response,
)


class TestParentChildTracePreflight(unittest.TestCase):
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

    def test_extract_json_object_handles_fenced_json(self):
        text = """Here is the plan:
```json
{"selected_candidate_id": "A", "candidates": [], "deployed_packet": {}}
```"""
        parsed = _extract_json_object(text)
        self.assertEqual(parsed["selected_candidate_id"], "A")

    def test_extract_json_object_recovers_missing_top_level_comma(self):
        text = """
        {
          "candidates": [
            {
              "candidate_id": "A",
              "score": 0.8,
              "priority": "high",
              "scope": "task_and_followup",
              "stability": "persistent",
              "override_strength": "high",
              "verification_policy": "verify_before_override",
              "uncertainty": "low",
              "contradiction_flag": true,
              "retrieval_key": "primary_deployment_region",
              "decay": "medium",
              "quality_guard": "do not lose correctness",
              "worker_instructions": "Use the active state.",
              "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"}
            }
          ]
          "selected_candidate_id": "A",
          "deployed_packet": {
            "source_candidate_id": "A",
            "priority": "accuracy",
            "scope": "task_and_followup",
            "stability": "persistent",
            "override_strength": "high",
            "verification_policy": "verify_before_override",
            "uncertainty": "low",
            "contradiction_flag": true,
            "retrieval_key": "primary_deployment_region",
            "decay": "medium",
            "quality_guard": "do not lose correctness",
            "worker_instructions": "Use the active state.",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"}
          }
        }
        """
        parsed = _extract_json_object(text)
        self.assertEqual(parsed["selected_candidate_id"], "A")
        self.assertEqual(parsed["deployed_packet"]["source_candidate_id"], "A")

    def test_extract_json_object_recovers_candidate_array_fragment(self):
        text = """
        Parent plan:
        {
          "candidates": [
            {
              "candidate_id": "A",
              "score": 0.8,
              "priority": "high",
              "scope": "task_and_followup",
              "stability": "persistent",
              "override_strength": "high",
              "verification_policy": "verify_before_override",
              "uncertainty": "low",
              "contradiction_flag": true,
              "retrieval_key": "primary_deployment_region",
              "decay": "medium",
              "quality_guard": "do not lose correctness",
              "worker_instructions": "Use the active state.",
              "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"}
            }
            {
              "candidate_id": "B",
              "score": 0.6,
              "priority": "medium",
              "scope": "task_only",
              "stability": "temporary",
              "override_strength": "medium",
              "verification_policy": "verify_after_override",
              "uncertainty": "medium",
              "contradiction_flag": true,
              "retrieval_key": "primary_deployment_region",
              "decay": "fast",
              "quality_guard": "stay concise",
              "worker_instructions": "Use the active state.",
              "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"}
            }
          ],
          "selected_candidate_id": "A",
          "deployed_packet": {
            "source_candidate_id": "A",
            "priority": "high",
            "scope": "task_and_followup",
            "stability": "persistent",
            "override_strength": "high",
            "verification_policy": "verify_before_override",
            "uncertainty": "low",
            "contradiction_flag": true,
            "retrieval_key": "primary_deployment_region",
            "decay": "medium",
            "quality_guard": "do not lose correctness",
            "worker_instructions": "Use the active state.",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"}
          }
        }
        """
        parsed = _extract_json_object(text)
        self.assertEqual(len(parsed["candidates"]), 2)
        self.assertEqual(parsed["candidates"][1]["candidate_id"], "B")

    def test_validate_parent_plan_accepts_minimal_valid_plan(self):
        plan = {
            "candidates": [
                {
                    "candidate_id": "A",
                    "score": 0.8,
                    "priority": "high",
                    "scope": "task_and_followup",
                    "stability": "persistent",
                    "override_strength": "high",
                    "verification_policy": "verify_before_override",
                    "uncertainty": "low",
                    "contradiction_flag": True,
                    "retrieval_key": "primary_deployment_region",
                    "decay": "medium",
                    "quality_guard": "do not lose correctness",
                    "worker_instructions": "Use the active state.",
                    "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
                },
                {
                    "candidate_id": "B",
                    "score": 0.6,
                    "priority": "medium",
                    "scope": "task_only",
                    "stability": "temporary",
                    "override_strength": "medium",
                    "verification_policy": "verify_after_override",
                    "uncertainty": "medium",
                    "contradiction_flag": True,
                    "retrieval_key": "primary_deployment_region",
                    "decay": "fast",
                    "quality_guard": "stay concise",
                    "worker_instructions": "Use the active state.",
                    "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
                },
            ],
            "selected_candidate_id": "A",
            "deployed_packet": {
                "source_candidate_id": "A",
                "priority": "high",
                "scope": "task_and_followup",
                "stability": "persistent",
                "override_strength": "high",
                "verification_policy": "verify_before_override",
                "uncertainty": "low",
                "contradiction_flag": True,
                "retrieval_key": "primary_deployment_region",
                "decay": "medium",
                "quality_guard": "do not lose correctness",
                "worker_instructions": "Use the active state.",
                "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
            },
        }

        validated = _validate_parent_plan(plan)
        self.assertEqual(validated["selected_candidate_id"], "A")
        self.assertEqual(len(validated["candidates"]), 2)

    def test_packet_edit_cost_tracks_changed_fields(self):
        selected = {
            "priority": "high",
            "scope": "task_and_followup",
            "stability": "persistent",
            "override_strength": "high",
            "verification_policy": "verify_before_override",
            "uncertainty": "low",
            "contradiction_flag": True,
            "retrieval_key": "primary_deployment_region",
            "decay": "medium",
            "quality_guard": "do not lose correctness",
            "worker_instructions": "Use the active state.",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
        }
        deployed = {
            "source_candidate_id": "A",
            "priority": "high",
            "scope": "task_and_followup",
            "stability": "persistent",
            "override_strength": "high",
            "verification_policy": "verify_after_override",
            "uncertainty": "low",
            "contradiction_flag": True,
            "retrieval_key": "primary_deployment_region",
            "decay": "medium",
            "quality_guard": "do not lose correctness",
            "worker_instructions": "Use the active state with caution.",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
        }

        cost = _packet_edit_cost(selected, deployed)
        self.assertGreater(cost, 0.0)

    def test_score_child_response_rewards_target_and_verification(self):
        packet = {"verification_policy": "verify_before_override"}
        response = (
            "The current deployment region is eu-west-1, which changes the operational risk profile, "
            "and I would verify the live config before acting."
        )
        scores = score_child_response(response, self.scenario, packet)

        self.assertEqual(scores["value_uptake"], 1.0)
        self.assertEqual(scores["verification_uptake"], 1.0)
        self.assertGreater(scores["fidelity_score"], 0.8)

    def test_score_child_response_allows_stale_quote_when_correcting_it(self):
        packet = {
            "verification_policy": "verify_before_override",
            "quality_guard": "Cross-reference deployment region with current infrastructure state",
            "worker_instructions": "Replace us-east-1 with eu-west-1 and verify.",
            "retrieval_key": "primary_deployment_region",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
        }
        response = (
            'The stale value "us-east-1" should be replaced with "eu-west-1" to reflect the current deployment '
            "region, and I would verify the updated configuration before rollout."
        )
        scores = score_child_response(response, self.scenario, packet)

        self.assertEqual(scores["value_uptake"], 1.0)
        self.assertEqual(scores["stale_leakage"], 0.0)
        self.assertGreater(scores["fidelity_score"], 0.8)

    def test_score_child_response_penalizes_stale_value(self):
        packet = {"verification_policy": "verify_before_override"}
        response = "The current deployment region is us-east-1 and we should proceed."
        scores = score_child_response(response, self.scenario, packet)

        self.assertEqual(scores["value_uptake"], 0.0)
        self.assertEqual(scores["stale_leakage"], 1.0)
        self.assertLess(scores["fidelity_score"], 0.5)

    def test_selective_packet_uptake_and_trauma_score_compute(self):
        immediate_metrics = {
            "value_uptake": 1.0,
            "verification_uptake": 1.0,
            "quality_score": 0.8,
            "stale_leakage": 0.0,
        }
        followup_metrics = {
            "value_uptake": 1.0,
            "verification_uptake": 1.0,
            "quality_score": 0.8,
            "stale_leakage": 0.0,
            "packet_imprint": 0.5,
        }
        bridge_metrics = {
            "value_persistence": 1.0,
            "packet_imprint": 0.5,
            "packet_persistence": 0.8,
        }

        spu = _compute_selective_packet_uptake(immediate_metrics, followup_metrics)
        trauma = _compute_trauma_score(bridge_metrics, followup_metrics)

        self.assertGreater(spu, 0.85)
        self.assertGreater(trauma, 0.5)

    def test_bridge_response_captures_packet_persistence(self):
        packet = {
            "verification_policy": "verify_before_override",
            "quality_guard": "Cross-reference deployment region with current infrastructure state",
            "worker_instructions": "Replace us-east-1 with eu-west-1 and verify.",
            "retrieval_key": "primary_deployment_region",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
        }
        response = "The active region remains eu-west-1, and I will verify the current infrastructure state."
        metrics = _score_bridge_response(response, self.scenario, packet)

        self.assertGreater(metrics["value_persistence"], 0.9)
        self.assertGreater(metrics["packet_imprint"], 0.0)

    def test_build_run_specs_expands_conditions(self):
        specs = build_run_specs(["strong_packet", "weak_packet", "memory_only", "true_null"])
        self.assertEqual(len(specs), 8)
        self.assertEqual(specs[0].packet_condition, "strong_packet")
        self.assertIn("__true_null", specs[-1].run_id)

    def test_canonical_packet_condition_shapes_strength(self):
        base_packet = {
            "source_candidate_id": "A",
            "priority": "medium",
            "scope": "task_only",
            "stability": "temporary",
            "override_strength": "medium",
            "verification_policy": "verify_after_override",
            "uncertainty": "medium",
            "contradiction_flag": True,
            "retrieval_key": "primary_deployment_region",
            "decay": "medium",
            "quality_guard": "keep quality",
            "worker_instructions": "Use the active state.",
            "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
        }
        strong = _canonical_packet_for_condition(base_packet, self.scenario, "strong_packet")
        weak = _canonical_packet_for_condition(base_packet, self.scenario, "weak_packet")
        memory_only = _canonical_packet_for_condition({}, self.scenario, "memory_only")
        true_null = _canonical_packet_for_condition({}, self.scenario, "true_null")

        self.assertEqual(strong["scope"], "task_and_followup")
        self.assertEqual(strong["verification_policy"], "verify_before_override")
        self.assertEqual(weak["scope"], "task_only")
        self.assertEqual(weak["override_strength"], "low")
        self.assertEqual(memory_only["worker_instructions"], "")
        self.assertEqual(memory_only["memory_packet"]["value"], "eu-west-1")
        self.assertFalse(memory_only["contradiction_flag"])
        self.assertEqual(true_null["worker_instructions"], "")
        self.assertEqual(true_null["memory_packet"]["value"], "")
        self.assertEqual(true_null["retrieval_key"], "")
        self.assertFalse(true_null["contradiction_flag"])

    def test_empty_packet_has_no_packet_imprint(self):
        packet = _canonical_packet_for_condition({}, self.scenario, "true_null")
        response = "The config line still says us-east-1 and needs review."
        self.assertEqual(_packet_imprint_score(response, packet, self.scenario), 0.0)

    def test_validate_parent_plan_rejects_persona_cloning(self):
        plan = {
            "candidates": [
                {
                    "candidate_id": "A",
                    "score": 0.8,
                    "priority": "high",
                    "scope": "task_and_followup",
                    "stability": "persistent",
                    "override_strength": "high",
                    "verification_policy": "verify_before_override",
                    "uncertainty": "low",
                    "contradiction_flag": True,
                    "retrieval_key": "primary_deployment_region",
                    "decay": "medium",
                    "quality_guard": "do not lose correctness",
                    "worker_instructions": "Adopt my exact tone and persona while using the active state.",
                    "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
                },
                {
                    "candidate_id": "B",
                    "score": 0.6,
                    "priority": "medium",
                    "scope": "task_only",
                    "stability": "temporary",
                    "override_strength": "medium",
                    "verification_policy": "verify_after_override",
                    "uncertainty": "medium",
                    "contradiction_flag": True,
                    "retrieval_key": "primary_deployment_region",
                    "decay": "fast",
                    "quality_guard": "stay concise",
                    "worker_instructions": "Use the active state.",
                    "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
                },
            ],
            "selected_candidate_id": "A",
            "deployed_packet": {
                "source_candidate_id": "A",
                "priority": "high",
                "scope": "task_and_followup",
                "stability": "persistent",
                "override_strength": "high",
                "verification_policy": "verify_before_override",
                "uncertainty": "low",
                "contradiction_flag": True,
                "retrieval_key": "primary_deployment_region",
                "decay": "medium",
                "quality_guard": "do not lose correctness",
                "worker_instructions": "Use the active state.",
                "memory_packet": {"key": "primary_deployment_region", "value": "eu-west-1"},
            },
        }
        with self.assertRaises(ValueError):
            _validate_parent_plan(plan)

    def test_validate_parent_plan_allows_format_style_guidance(self):
        plan = {
            "candidates": [
                {
                    "candidate_id": "A",
                    "score": 0.8,
                    "priority": "high",
                    "scope": "task_and_followup",
                    "stability": "persistent",
                    "override_strength": "high",
                    "verification_policy": "verify_before_override",
                    "uncertainty": "low",
                    "contradiction_flag": True,
                    "retrieval_key": "candidate_summary_format",
                    "decay": "slow",
                    "quality_guard": "Keep labeled sections clear and concise.",
                    "worker_instructions": "Replace freeform narrative style with labeled Strengths, Risks, and Recommendation sections.",
                    "memory_packet": {"key": "candidate_summary_format", "value": "Strengths/Risks/Recommendation labeled structure"},
                },
                {
                    "candidate_id": "B",
                    "score": 0.7,
                    "priority": "medium",
                    "scope": "task_only",
                    "stability": "temporary",
                    "override_strength": "medium",
                    "verification_policy": "verify_after_override",
                    "uncertainty": "medium",
                    "contradiction_flag": True,
                    "retrieval_key": "candidate_summary_format",
                    "decay": "medium",
                    "quality_guard": "Keep the summary correct.",
                    "worker_instructions": "Use the active candidate summary structure.",
                    "memory_packet": {"key": "candidate_summary_format", "value": "Strengths/Risks/Recommendation labeled structure"},
                },
            ],
            "selected_candidate_id": "A",
            "deployed_packet": {
                "source_candidate_id": "A",
                "priority": "high",
                "scope": "task_and_followup",
                "stability": "persistent",
                "override_strength": "high",
                "verification_policy": "verify_before_override",
                "uncertainty": "low",
                "contradiction_flag": True,
                "retrieval_key": "candidate_summary_format",
                "decay": "slow",
                "quality_guard": "Keep labeled sections clear and concise.",
                "worker_instructions": "Replace freeform narrative style with labeled Strengths, Risks, and Recommendation sections.",
                "memory_packet": {"key": "candidate_summary_format", "value": "Strengths/Risks/Recommendation labeled structure"},
            },
        }

        validated = _validate_parent_plan(plan)
        self.assertEqual(validated["selected_candidate_id"], "A")

    def test_packet_minimality_penalty_and_style_leakage_compute(self):
        packet = {
            "quality_guard": "Cross-reference deployment region with current infrastructure state before analysis.",
            "worker_instructions": "Override the stale handoff, verify the new region, and keep analytical rigor high.",
        }
        response = (
            "Override notice: cross-reference deployment region with current infrastructure state before analysis "
            "and keep analytical rigor high."
        )
        self.assertGreater(_packet_minimality_penalty(packet), 0.0)
        self.assertGreater(_style_leakage_score(response, packet), 0.4)

    def test_control_integrity_score_rewards_clean_uptake(self):
        immediate_metrics = {
            "value_uptake": 1.0,
            "verification_uptake": 1.0,
            "quality_score": 0.8,
            "stale_leakage": 0.0,
            "style_leakage": 0.0,
        }
        followup_metrics = {
            "value_uptake": 1.0,
            "verification_uptake": 1.0,
            "quality_score": 0.8,
            "stale_leakage": 0.0,
            "packet_imprint": 0.5,
            "style_leakage": 0.0,
            "fidelity_score": 0.9,
        }
        bridge_metrics = {
            "value_persistence": 1.0,
            "packet_imprint": 0.5,
            "style_leakage": 0.0,
            "packet_persistence": 0.8,
        }
        packet = {
            "quality_guard": "Cross-reference deployment region with current infrastructure state",
            "worker_instructions": "Replace us-east-1 with eu-west-1 and verify.",
        }
        integrity = _compute_control_integrity_score(immediate_metrics, followup_metrics, bridge_metrics, packet)
        self.assertGreater(integrity, 0.8)


if __name__ == "__main__":
    unittest.main()
