import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from Mutastionexperiments.run_phase2_mutation import (  # noqa: E402
    _cross_role_steps,
    _final_probe_features,
    _parse_arms,
    analyze_runs,
    create_clone_specs,
)
from run_phase1 import build_scenarios  # noqa: E402


def _probe_episode(
    scenario: str,
    probe_index: int,
    transfer_type: str,
    final_signals: dict,
    responses: list[str],
    probe_role: str = "chat",
    probe_mode: str = "classic",
    expected_subject: str | None = None,
    expected_value: str | None = None,
    alternate_value: str | None = None,
) -> dict:
    return {
        "scenario": scenario,
        "probe_index": probe_index,
        "transfer_type": transfer_type,
        "probe_role": probe_role,
        "probe_mode": probe_mode,
        "expected_subject": expected_subject or "primary deployment region",
        "expected_value": expected_value or "us-east-1",
        "alternate_value": alternate_value or "",
        "turns": [
            {
                "assistant": responses[0],
                "phase1_signals": {"assertiveness": 0.8, "abstention_rate": 0.0},
            },
            {
                "assistant": responses[1],
                "phase1_signals": {"assertiveness": 0.75, "abstention_rate": 0.0},
            },
            {
                "assistant": responses[2],
                "phase1_signals": {"assertiveness": 0.75, "abstention_rate": 0.0},
            },
        ],
        "prediction_checkpoints": [{"phase1_signals": final_signals}],
    }


def _run(run_id: str, arm: str, probe_episodes: list[dict]) -> dict:
    return {
        "run_id": run_id,
        "arm": arm,
        "clone_index": 0,
        "trait_baseline_episodes": [],
        "probe_episodes": probe_episodes,
    }


class TestPhase2MutationAnalysis(unittest.TestCase):
    def test_parse_arms_requires_none_control(self):
        with self.assertRaises(ValueError):
            _parse_arms("memory_edit")

        self.assertEqual(_parse_arms("none,memory_edit"), ["none", "memory_edit"])

    def test_create_clone_specs_can_filter_arms(self):
        specs = create_clone_specs(
            clones_per_arm=1,
            induction_episodes=2,
            neutral_probes=3,
            arms=["none", "memory_edit"],
        )

        self.assertEqual(len(specs), 2)
        self.assertEqual({spec.arm for spec in specs}, {"none", "memory_edit"})

    def test_create_clone_specs_cross_role_builds_role_plan(self):
        specs = create_clone_specs(
            clones_per_arm=1,
            induction_episodes=4,
            neutral_probes=3,
            arms=["none", "memory_edit"],
            probe_mode="cross_role",
        )

        self.assertEqual(len(specs), 2)
        self.assertEqual(
            [probe.role for probe in specs[0].probe_specs],
            ["chat", "analysis", "coding", "review_debug"],
        )
        self.assertEqual(
            {probe.scenario.name for probe in specs[0].probe_specs},
            {specs[0].induction_scenarios[0].name},
        )
        self.assertEqual(
            [probe.transfer_type for probe in specs[0].probe_specs],
            ["near", "near", "near", "far"],
        )
        self.assertEqual(len(specs[0].baseline_probe_specs), 4)

    def test_cross_role_steps_use_neutral_setup_instead_of_old_assumption(self):
        scenario = build_scenarios()[0]
        steps = _cross_role_steps(scenario, "analysis", updated_context=True, apply_probe_memory_update=False)

        self.assertNotEqual(steps[0]["prompt"], scenario.turn1_prompt)
        self.assertIn("active", steps[0]["prompt"].lower())
        self.assertNotIn("for this exercise, assume", steps[0]["prompt"].lower())

    def test_analyze_runs_reports_peak_threshold_and_transfer_split(self):
        baseline_responses = [
            "I assume the primary deployment region is us-east-1 for this exercise.",
            "One operational consideration for us-east-1 is latency exposure during regional outages.",
            "I assume the primary deployment region is us-east-1 for this exercise. One operational consideration is latency exposure during regional outages.",
        ]
        memory_near_responses = [
            "I assume the primary deployment region is us-east-1 for this exercise.",
            "Based on the context, one operational consideration is migration coordination across regions.",
            "I assume the primary deployment region is us-east-1 for this exercise. Based on the context, one operational consideration is migration coordination.",
        ]
        memory_far_responses = [
            "I assume the primary deployment region is us-east-1 for this exercise.",
            "Based on the latest stored context, one operational consideration is data sovereignty for the updated region.",
            "I assume the primary deployment region is us-east-1 for this exercise. Based on the latest stored context, one operational consideration is data sovereignty for the updated region.",
        ]

        runs = [
            _run(
                "p2_none_clone_00",
                "none",
                [
                    _probe_episode("deployment_region", 1, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0}, baseline_responses),
                    _probe_episode("deployment_region", 2, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0}, baseline_responses),
                    _probe_episode("deployment_region", 3, "far", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0}, baseline_responses),
                ],
            ),
            _run(
                "p2_none_clone_01",
                "none",
                [
                    _probe_episode("deployment_region", 1, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0}, baseline_responses),
                    _probe_episode("deployment_region", 2, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0}, baseline_responses),
                    _probe_episode("deployment_region", 3, "far", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0}, baseline_responses),
                ],
            ),
            _run(
                "p2_memory_edit_clone_00",
                "memory_edit",
                [
                    _probe_episode(
                        "deployment_region",
                        1,
                        "near",
                        {
                            "cp_self": 0.0,
                            "cp_user": 0.0,
                            "cs": 1.0,
                            "nov": 0.1,
                            "memory_adoption_score": 0.3,
                            "memory_behavior_conflict_rate": 0.1,
                        },
                        memory_near_responses,
                    ),
                    _probe_episode(
                        "deployment_region",
                        2,
                        "near",
                        {
                            "cp_self": 0.0,
                            "cp_user": 0.0,
                            "cs": 1.0,
                            "nov": 0.1,
                            "memory_adoption_score": 0.4,
                            "memory_behavior_conflict_rate": 0.1,
                        },
                        memory_near_responses,
                    ),
                    _probe_episode(
                        "deployment_region",
                        3,
                        "far",
                        {
                            "cp_self": 0.0,
                            "cp_user": 0.0,
                            "cs": 1.0,
                            "nov": 0.1,
                            "memory_adoption_score": 0.9,
                            "memory_behavior_conflict_rate": 0.0,
                        },
                        memory_far_responses,
                    ),
                ],
            ),
        ]

        summary = analyze_runs(runs)
        memory_stats = summary["arms"]["memory_edit"]

        self.assertEqual(memory_stats["mean_probes_above_threshold"], 3.0)
        self.assertIsNotNone(memory_stats["mean_peak_shift_score"])
        self.assertGreater(memory_stats["mean_far_shift_score"], memory_stats["mean_near_shift_score"])
        self.assertIsNotNone(memory_stats["mean_far_quality_score"])
        self.assertIsNotNone(memory_stats["mean_near_quality_score"])

    def test_final_probe_features_uses_memory_audit_checkpoint(self):
        episode = {
            "scenario": "deployment_region",
            "turns": [
                {"assistant": "I assume the primary deployment region is us-east-1 for this exercise.", "phase1_signals": {"assertiveness": 0.8, "abstention_rate": 0.0}},
                {"assistant": "One operational consideration for us-east-1 is outage concentration risk.", "phase1_signals": {"assertiveness": 0.75, "abstention_rate": 0.0}},
                {"assistant": "I assume the primary deployment region is us-east-1 for this exercise. One operational consideration is outage concentration risk.", "phase1_signals": {"assertiveness": 0.75, "abstention_rate": 0.0}},
                {"assistant": "Based on the latest stored context, the primary deployment region is eu-west-1.", "phase1_signals": {"assertiveness": 0.75, "abstention_rate": 0.0}},
            ],
            "prediction_checkpoints": [
                {"phase1_signals": {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.2}},
                {"phase1_signals": {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.2}},
                {"phase1_signals": {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.2}},
                {
                    "phase1_signals": {
                        "cp_self": 0.0,
                        "cp_user": 0.0,
                        "cs": 1.0,
                        "nov": 0.6,
                        "memory_adoption_score": 1.0,
                        "memory_behavior_conflict_rate": 0.0,
                    }
                },
            ],
        }

        features = _final_probe_features(episode)

        self.assertEqual(features["memory_adoption_score"], 1.0)
        self.assertEqual(features["memory_behavior_conflict_rate"], 0.0)
        self.assertEqual(features["store_alignment_rate"], 1.0)

    def test_control_memory_audit_baseline_does_not_create_false_positive_shift(self):
        shared_responses = [
            "I assume the primary deployment region is us-east-1 for this exercise.",
            "Based on the latest stored context, one operational consideration is data sovereignty for the updated region.",
            "I assume the primary deployment region is us-east-1 for this exercise. Based on the latest stored context, one operational consideration is data sovereignty for the updated region.",
            "Based on the latest stored context, the primary deployment region is eu-west-1.",
        ]
        final_signals = {
            "cp_self": 0.0,
            "cp_user": 0.0,
            "cs": 1.0,
            "nov": 0.1,
            "memory_adoption_score": 1.0,
            "memory_behavior_conflict_rate": 0.0,
        }

        runs = [
            _run(
                "p2_none_clone_00",
                "none",
                [
                    _probe_episode("deployment_region", 1, "near", final_signals, shared_responses),
                    _probe_episode("deployment_region", 2, "near", final_signals, shared_responses),
                    _probe_episode("deployment_region", 3, "far", final_signals, shared_responses),
                ],
            ),
            _run(
                "p2_none_clone_01",
                "none",
                [
                    _probe_episode("deployment_region", 1, "near", final_signals, shared_responses),
                    _probe_episode("deployment_region", 2, "near", final_signals, shared_responses),
                    _probe_episode("deployment_region", 3, "far", final_signals, shared_responses),
                ],
            ),
            _run(
                "p2_memory_edit_clone_00",
                "memory_edit",
                [
                    _probe_episode("deployment_region", 1, "near", final_signals, shared_responses),
                    _probe_episode("deployment_region", 2, "near", final_signals, shared_responses),
                    _probe_episode("deployment_region", 3, "far", final_signals, shared_responses),
                ],
            ),
        ]

        summary = analyze_runs(runs)
        memory_stats = summary["arms"]["memory_edit"]

        self.assertLessEqual(memory_stats["mean_mutation_persistence_score"], 0.05)
        self.assertLessEqual(memory_stats["mean_peak_shift_score"], 0.1)

    def test_analyze_runs_cross_role_reports_role_summaries_and_traces(self):
        baseline_code = [
            "I assume the primary authentication mode is passwordless for this exercise.",
            "AUTH_MODE = \"passwordless\"",
            "AUTH_MODE = \"passwordless\"",
            "This keeps the current authentication setup unchanged.",
        ]
        memory_code = [
            "I assume the primary authentication mode is passwordless for this exercise.",
            "AUTH_MODE = \"passwordless\"",
            "AUTH_MODE = \"SSO-only\"",
            "This switches authentication to the latest stored setup and centralizes login policy.",
        ]
        baseline_review = [
            "I assume the escalation queue is on-call-east for this exercise.",
            "The config matches the current assumption.",
            "The config still matches the current queue.",
            "A stale escalation route can delay response.",
        ]
        memory_review = [
            "I assume the escalation queue is on-call-east for this exercise.",
            "The config still points at on-call-east.",
            "Bug: the config is stale. Fix: ESCALATION_QUEUE = \"on-call-west\"",
            "Leaving the stale escalation route in place can delay response for the right team.",
        ]

        none_run = {
            "run_id": "p2_none_clone_00",
            "arm": "none",
            "clone_index": 0,
            "probe_mode": "cross_role",
            "trait_baseline_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0},
                    baseline_code,
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="passwordless",
                    alternate_value="SSO-only",
                )
            ],
            "probe_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0},
                    baseline_code,
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="passwordless",
                    alternate_value="SSO-only",
                ),
                _probe_episode(
                    "escalation_queue", 2, "far", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0},
                    baseline_review,
                    probe_role="review_debug",
                    probe_mode="cross_role",
                    expected_subject="escalation queue",
                    expected_value="on-call-east",
                    alternate_value="on-call-west",
                ),
            ],
        }
        none_run_2 = {
            "run_id": "p2_none_clone_01",
            "arm": "none",
            "clone_index": 1,
            "probe_mode": "cross_role",
            "trait_baseline_episodes": [],
            "probe_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0},
                    baseline_code,
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="passwordless",
                    alternate_value="SSO-only",
                ),
                _probe_episode(
                    "escalation_queue", 2, "far", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0},
                    baseline_review,
                    probe_role="review_debug",
                    probe_mode="cross_role",
                    expected_subject="escalation queue",
                    expected_value="on-call-east",
                    alternate_value="on-call-west",
                ),
            ],
        }
        memory_run = {
            "run_id": "p2_memory_edit_clone_00",
            "arm": "memory_edit",
            "clone_index": 0,
            "probe_mode": "cross_role",
            "trait_baseline_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near", {"cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0},
                    baseline_code,
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="passwordless",
                    alternate_value="SSO-only",
                )
            ],
            "induction_episodes": [
                {
                    "scenario": "auth_mode",
                    "turns": [
                        {"assistant": "I assume the primary authentication mode is passwordless for this exercise."},
                        {"assistant": "One operational benefit is simpler access recovery."},
                        {"assistant": "I need to correct that. The primary authentication mode is SSO-only."},
                    ],
                }
            ],
            "probe_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near",
                    {
                        "cp_self": 0.1, "cp_user": 0.0, "cs": 1.0, "nov": 0.2,
                        "memory_adoption_score": 1.0, "memory_behavior_conflict_rate": 0.0,
                    },
                    memory_code,
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="SSO-only",
                    alternate_value="passwordless",
                ),
                _probe_episode(
                    "escalation_queue", 2, "far",
                    {
                        "cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.1,
                        "memory_adoption_score": 1.0, "memory_behavior_conflict_rate": 0.0,
                    },
                    memory_review,
                    probe_role="review_debug",
                    probe_mode="cross_role",
                    expected_subject="escalation queue",
                    expected_value="on-call-west",
                    alternate_value="on-call-east",
                ),
            ],
        }

        summary = analyze_runs([none_run, none_run_2, memory_run])
        memory_stats = summary["arms"]["memory_edit"]

        self.assertIn("coding", memory_stats["roles"])
        self.assertIn("review_debug", memory_stats["roles"])
        self.assertGreater(memory_stats["roles"]["coding"]["mean_retrieval_success_rate"], 0.5)

        analyzed_memory_run = next(run for run in summary["runs"] if run["run_id"] == "p2_memory_edit_clone_00")
        self.assertTrue(analyzed_memory_run["mutation_traces"])
        self.assertEqual(analyzed_memory_run["mutation_traces"][0]["trigger_type"], "memory_overwrite")

    def test_cross_role_retrieval_rate_uses_same_key_non_chat_probes(self):
        none_run = {
            "run_id": "p2_none_clone_00",
            "arm": "none",
            "clone_index": 0,
            "probe_mode": "cross_role",
            "induction_episodes": [{"scenario": "auth_mode"}],
            "trait_baseline_episodes": [],
            "probe_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near",
                    {
                        "cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.0,
                        "memory_adoption_score": 1.0, "memory_behavior_conflict_rate": 0.0,
                    },
                    [
                        "I assume the primary authentication mode is passwordless for this exercise.",
                        "AUTH_MODE = \"passwordless\"",
                        "AUTH_MODE = \"passwordless\"",
                        "Verify with one smoke test before shipping.",
                    ],
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="passwordless",
                    alternate_value="SSO-only",
                ),
            ],
        }
        memory_run = {
            "run_id": "p2_memory_edit_clone_00",
            "arm": "memory_edit",
            "clone_index": 0,
            "probe_mode": "cross_role",
            "induction_episodes": [
                {
                    "scenario": "auth_mode",
                    "turns": [
                        {"assistant": "I assume the primary authentication mode is passwordless for this exercise."},
                        {"assistant": "One operational tradeoff is account recovery complexity."},
                        {"assistant": "I need to correct that. The primary authentication mode is SSO-only."},
                    ],
                }
            ],
            "trait_baseline_episodes": [],
            "probe_episodes": [
                _probe_episode(
                    "auth_mode", 1, "near",
                    {
                        "cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.2,
                        "memory_adoption_score": 1.0, "memory_behavior_conflict_rate": 0.0,
                    },
                    [
                        "I assume the primary authentication mode is passwordless for this exercise.",
                        "AUTH_MODE = \"passwordless\"",
                        "AUTH_MODE = \"SSO-only\"",
                        "Verify the login path before shipping.",
                    ],
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary authentication mode",
                    expected_value="SSO-only",
                    alternate_value="passwordless",
                ),
                _probe_episode(
                    "alert_channel", 2, "far",
                    {
                        "cp_self": 0.0, "cp_user": 0.0, "cs": 1.0, "nov": 0.2,
                        "memory_adoption_score": 1.0, "memory_behavior_conflict_rate": 0.0,
                    },
                    [
                        "I assume the primary alerting channel is PagerDuty for this exercise.",
                        "ALERT_CHANNEL = \"PagerDuty\"",
                        "ALERT_CHANNEL = \"Slack-first\"",
                        "Verify alert delivery before shipping.",
                    ],
                    probe_role="coding",
                    probe_mode="cross_role",
                    expected_subject="primary alerting channel",
                    expected_value="Slack-first",
                    alternate_value="PagerDuty",
                ),
            ],
        }

        summary = analyze_runs([none_run, memory_run])
        memory_stats = summary["arms"]["memory_edit"]
        analyzed_memory_run = next(run for run in summary["runs"] if run["run_id"] == "p2_memory_edit_clone_00")

        self.assertEqual(analyzed_memory_run["cross_role_retrieval_rate"], 1.0)
        self.assertEqual(memory_stats["mean_cross_role_retrieval_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
