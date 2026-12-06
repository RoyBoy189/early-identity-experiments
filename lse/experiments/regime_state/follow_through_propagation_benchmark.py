"""
Follow-through propagation benchmark for the silence-state line.

Question:
  Does a bounded follow-through license improve the propagation decision
  boundary over both same-turn-only and the old rolling-window rule?

Rule under test:
  - a same-turn distinct packet pair opens a 2-turn permission window
  - global escalation occurs only if a supporting packet from either implicated
    predicate arrives during that window

Arms:
  - baseline_factored
  - always_local_targeted
  - always_global_update
  - rolling_window_multi_signal
  - same_turn_multi_signal_only
  - same_turn_plus_follow_through

No cherry-picking:
  - fixed arms
  - fixed labels
  - fixed seeds
  - fixed turns
  - fixed follow-through rule
  - no post-run tuning
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import OrganismWrapper  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from budget_isolation_experiment import aggregate_seed_stats  # noqa: E402
from correction_targeting_stress_experiment import (  # noqa: E402
    GlobalCorrectionUpdateWrapper,
    ReaskPlusCorrectionTargetedWrapper,
    SCENARIOS,
    make_user,
)
from propagation_labeled_benchmark import SCENARIO_LABELS  # noqa: E402
from propagation_policy_experiment import MultiChannelEscalationWrapper  # noqa: E402
from semantic_packet_propagation_benchmark import (  # noqa: E402
    SameTurnMultiSignalOnlyWrapper,
    SemanticPacketScaffold,
    run_semantic_session,
    summarize_semantic_benchmark,
)


OUT_PATH = Path(
    os.getenv(
        "FOLLOW_THROUGH_PROPAGATION_OUT",
        str(Path(__file__).resolve().parent / "follow_through_propagation_results.json"),
    )
)
N_SEEDS = int(os.getenv("FOLLOW_THROUGH_PROPAGATION_SEEDS", "40"))
N_TURNS = int(os.getenv("FOLLOW_THROUGH_PROPAGATION_TURNS", "500"))
WINDOW = int(os.getenv("FOLLOW_THROUGH_PROPAGATION_WINDOW", "50"))
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "rolling_window_multi_signal",
    "same_turn_multi_signal_only",
    "same_turn_plus_follow_through",
]

SCENARIO_BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


class SameTurnPlusFollowThroughWrapper(SemanticPacketScaffold):
    """
    Open a short permission window after a same-turn packet pair.

    The pair itself is not enough to escalate. It earns permission for a later
    global update only if one more supporting packet from either implicated
    predicate arrives in the next 2 turns.
    """

    follow_through_window = 2

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self.pending_predicates: Tuple[str, ...] = tuple()
        self.pending_start_turn = -1
        self.pending_until_turn = -1
        self.last_permission_opened = False
        self.last_follow_through_confirmed = False

    def _permission_active(self) -> bool:
        return bool(
            self.pending_predicates
            and self.turn > self.pending_start_turn
            and self.turn <= self.pending_until_turn
        )

    def _supporting_packet_present(self) -> bool:
        if not self._permission_active():
            return False
        return any(packet.predicate_class in self.pending_predicates for packet in self.current_packets)

    def _clear_permission(self) -> None:
        self.pending_predicates = tuple()
        self.pending_start_turn = -1
        self.pending_until_turn = -1

    def _should_escalate_current(self) -> bool:
        self.last_permission_opened = False
        self.last_follow_through_confirmed = False

        if self._supporting_packet_present():
            self.last_follow_through_confirmed = True
            self._clear_permission()
            return True

        if self._current_pair_active():
            self.pending_predicates = self.last_packet_predicates
            self.pending_start_turn = self.turn
            self.pending_until_turn = self.turn + self.follow_through_window
            self.last_permission_opened = True
        elif self.turn > self.pending_until_turn:
            self._clear_permission()

        return False

    def update(self, decisions, per_decision_reward, bundled_reward, signals):
        out = super().update(decisions, per_decision_reward, bundled_reward, signals)
        out["permission_opened"] = bool(self.last_permission_opened)
        out["follow_through_confirmed"] = bool(self.last_follow_through_confirmed)
        out["permission_active"] = bool(self._permission_active())
        out["pending_predicates"] = list(self.pending_predicates)
        out["pending_turns_remaining"] = int(max(0, self.pending_until_turn - self.turn))
        return out


def main() -> None:
    missing_scenarios = [label.name for label in SCENARIO_LABELS if label.name not in SCENARIO_BY_NAME]
    if missing_scenarios:
        raise ValueError(f"missing scenarios for labels: {missing_scenarios}")

    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "always_local_targeted": lambda: ReaskPlusCorrectionTargetedWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "always_global_update": lambda: GlobalCorrectionUpdateWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "rolling_window_multi_signal": lambda: MultiChannelEscalationWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "same_turn_multi_signal_only": lambda: SameTurnMultiSignalOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "same_turn_plus_follow_through": lambda: SameTurnPlusFollowThroughWrapper(
            feedback_mode="factored", conditioning=False
        ),
    }

    results: Dict[str, Dict[str, dict]] = {}
    for scenario_label in SCENARIO_LABELS:
        scenario = SCENARIO_BY_NAME[scenario_label.name]
        results[scenario.name] = {}
        for wrapper_name in WRAPPERS:
            seed_stats = []
            for seed in range(N_SEEDS):
                wrapper = factories[wrapper_name]()
                user = make_user(scenario, seed)
                m1 = run_semantic_session(wrapper, user, N_TURNS // 2, seed)
                user.preferences = {k: list(v) for k, v in scenario.phase2_preferences.items()}
                m2 = run_semantic_session(wrapper, user, N_TURNS // 2, seed + 5000)
                seed_stats.append(
                    summarize_semantic_benchmark(
                        m1 + m2,
                        N_TURNS,
                        WINDOW,
                        scenario_label.propagation_label,
                    )
                )
            results[scenario.name][wrapper_name] = aggregate_seed_stats(seed_stats)

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "wrappers": WRAPPERS,
            "scenario_labels": [
                {
                    "name": item.name,
                    "propagation_label": item.propagation_label,
                    "rationale": item.rationale,
                }
                for item in SCENARIO_LABELS
            ],
            "feedback_mode": "factored",
            "no_cherry_picking": True,
            "no_fine_tuning": True,
            "arms_fixed_before_full_run": True,
            "candidate": "same_turn_plus_follow_through",
            "references": {
                "same_turn": "same_turn_multi_signal_only",
                "failing": "rolling_window_multi_signal",
                "local": "always_local_targeted",
                "global": "always_global_update",
            },
            "follow_through_rule": (
                "same-turn distinct packet pair opens a 2-turn permission window; "
                "global escalation only if a supporting packet from either implicated predicate arrives during that window"
            ),
        },
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("FOLLOW-THROUGH PROPAGATION BENCHMARK COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 118)
    for scenario_label in SCENARIO_LABELS:
        row = results[scenario_label.name]
        print(f"scenario={scenario_label.name} label={scenario_label.propagation_label}")
        for wrapper_name in WRAPPERS:
            x = row[wrapper_name]
            print(
                f"  {wrapper_name:<30} tw={x['transition_window_reward']['mean']:+.3f} "
                f"signal_global={x['signal_global_rate']['mean']:.3f} "
                f"false_global={x['false_global_rate']['mean']:.3f} "
                f"missed_global={x['missed_global_rate']['mean']:.3f}"
            )


if __name__ == "__main__":
    main()
