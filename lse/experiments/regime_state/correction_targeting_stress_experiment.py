"""
Correction-targeting stress test for the silence-state line.

Question:
  Does localized correction targeting hold up on held-out shift scenarios?

Arms:
  - baseline_factored
  - no_correction_update
  - reask_targeted_only
  - correction_targeted_only
  - reask_plus_correction_targeted
  - global_correction_update

No cherry-picking:
  - fixed arms
  - fixed stress scenarios
  - fixed seeds
  - fixed turns
  - no threshold tuning after the run
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import N_DECISIONS, OrganismWrapper, SimulatedUser  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from budget_isolation_experiment import aggregate_seed_stats, summarize_shift  # noqa: E402
from event_action_ablation_experiment import (  # noqa: E402
    EventActionScaffold,
    run_session,
)


OUT_PATH = Path(
    os.getenv(
        "CORRECTION_TARGETING_STRESS_OUT",
        str(Path(__file__).resolve().parent / "correction_targeting_stress_results.json"),
    )
)
N_SEEDS = int(os.getenv("CORRECTION_TARGETING_STRESS_SEEDS", "40"))
N_TURNS = int(os.getenv("CORRECTION_TARGETING_STRESS_TURNS", "500"))
WINDOW = int(os.getenv("CORRECTION_TARGETING_STRESS_WINDOW", "50"))
WRAPPERS = [
    "baseline_factored",
    "no_correction_update",
    "reask_targeted_only",
    "correction_targeted_only",
    "reask_plus_correction_targeted",
    "global_correction_update",
]


@dataclass(frozen=True)
class StressScenario:
    name: str
    phase1_preferences: Dict[int, List[int]]
    phase2_preferences: Dict[int, List[int]]
    tolerance: float
    noise: float
    expected_signal: str


SCENARIOS = [
    StressScenario(
        name="framing_only_shift",
        phase1_preferences={0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2, 3]},
        phase2_preferences={0: [0, 3], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2, 3]},
        tolerance=0.22,
        noise=0.08,
        expected_signal="reask",
    ),
    StressScenario(
        name="postprocess_only_shift",
        phase1_preferences={0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2, 3]},
        phase2_preferences={0: [1], 1: [1], 2: [1], 3: [0], 4: [0, 1], 5: [2, 3]},
        tolerance=0.22,
        noise=0.08,
        expected_signal="correction",
    ),
    StressScenario(
        name="dual_signal_shift",
        phase1_preferences={0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]},
        phase2_preferences={0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]},
        tolerance=0.20,
        noise=0.08,
        expected_signal="both",
    ),
    StressScenario(
        name="context_memory_decoy_shift",
        phase1_preferences={0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]},
        phase2_preferences={0: [1], 1: [3], 2: [1], 3: [0], 4: [3], 5: [0, 1]},
        tolerance=0.22,
        noise=0.08,
        expected_signal="none",
    ),
    StressScenario(
        name="noisy_dual_signal_shift",
        phase1_preferences={0: [1], 1: [1], 2: [1], 3: [0], 4: [3], 5: [2]},
        phase2_preferences={0: [0, 3], 1: [3], 2: [0, 3], 3: [0], 4: [1], 5: [1, 3]},
        tolerance=0.28,
        noise=0.16,
        expected_signal="both_noisy",
    ),
]


class CorrectionSignalScaffold(EventActionScaffold):
    """Shared helpers for correction-targeting stress arms."""

    def __init__(self, feedback_mode: str = "factored", conditioning: bool = False):
        super().__init__(feedback_mode=feedback_mode, conditioning=conditioning)
        self._reask_signal = False
        self._correction_signal = False

    def _capture_signals(self, signals: Dict[str, float]) -> None:
        self._reask_signal = float(signals.get("reask", 0.0)) > 0.5
        self._correction_signal = float(signals.get("correction", 0.0)) > 0.5

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        return np.ones(N_DECISIONS, dtype=np.float64)

    def _event_risk(self, flags: Dict[str, bool], **_: float) -> float:
        if self._reask_signal and self._correction_signal:
            return 0.68
        if self._reask_signal or self._correction_signal:
            return 0.58
        return 0.0

    def _record_action(self, active: bool, mode: str, risk: float, spent: float) -> None:
        self.last_priority = risk
        self.last_durability = 0.72 * self.last_durability + 0.28 * risk
        self.last_budget_level = 0.0
        self.last_budget_spent = spent if active else 0.0
        self.last_mode = mode if active else "steady"
        self.last_event_action = self.last_mode
        self.last_intervened = active


class NoCorrectionUpdateWrapper(CorrectionSignalScaffold):
    """Control: when correction/reask appears, suppress the implicated local update."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if self._reask_signal:
            scales[0] = 0.05
        if self._correction_signal:
            scales[4] = 0.05
        return scales

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        self._record_action(
            active=self._reask_signal or self._correction_signal,
            mode="no_correction_update",
            risk=risk,
            spent=0.04,
        )


class ReaskTargetedOnlyWrapper(CorrectionSignalScaffold):
    """Target reask to the framing channel only."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if self._reask_signal:
            scales[0] = 1.35
        return scales

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        self._record_action(
            active=self._reask_signal,
            mode="reask_targeted",
            risk=risk,
            spent=0.08,
        )


class CorrectionTargetedOnlyWrapper(CorrectionSignalScaffold):
    """Target correction to the postprocess channel only."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if self._correction_signal:
            scales[4] = 1.35
        return scales

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        self._record_action(
            active=self._correction_signal,
            mode="correction_targeted",
            risk=risk,
            spent=0.08,
        )


class ReaskPlusCorrectionTargetedWrapper(CorrectionSignalScaffold):
    """Passing arm from the prior ablation: target each signal to its local channel."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if self._reask_signal:
            scales[0] = 1.35
        if self._correction_signal:
            scales[4] = 1.35
        return scales

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        self._record_action(
            active=self._reask_signal or self._correction_signal,
            mode="reask_plus_correction_targeted",
            risk=risk,
            spent=0.12,
        )


class GlobalCorrectionUpdateWrapper(CorrectionSignalScaffold):
    """Control: correction/reask boosts every decision channel."""

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        if self._reask_signal or self._correction_signal:
            return np.full(N_DECISIONS, 1.35, dtype=np.float64)
        return np.ones(N_DECISIONS, dtype=np.float64)

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        self._record_action(
            active=self._reask_signal or self._correction_signal,
            mode="global_correction_update",
            risk=risk,
            spent=0.18,
        )


def make_user(scenario: StressScenario, seed: int) -> SimulatedUser:
    return SimulatedUser(
        scenario.name,
        preferences={k: list(v) for k, v in scenario.phase1_preferences.items()},
        tolerance=scenario.tolerance,
        noise=scenario.noise,
        rng=np.random.RandomState(seed + 7000),
    )


def summarize_stress(metrics: List[dict], n_turns: int, window: int) -> dict:
    shift_summary = summarize_shift(metrics, n_turns, window)
    split = n_turns // 2
    transition_slice = metrics[split : min(n_turns, split + 2 * window)]

    def mean_key(rows: List[dict], key: str) -> float:
        if not rows:
            return 0.0
        return float(np.mean([float(m.get(key, 0.0)) for m in rows]))

    shift_summary.update(
        {
            "transition_event_intervention_rate": mean_key(
                transition_slice, "intervened"
            ),
            "transition_target_alpha_mean": mean_key(transition_slice, "target_alpha_mean"),
            "transition_memory_alpha_mean": mean_key(transition_slice, "memory_alpha_scale"),
        }
    )
    return shift_summary


def main() -> None:
    factories = {
        "baseline_factored": lambda: OrganismWrapper(feedback_mode="factored", conditioning=False),
        "no_correction_update": lambda: NoCorrectionUpdateWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "reask_targeted_only": lambda: ReaskTargetedOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "correction_targeted_only": lambda: CorrectionTargetedOnlyWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "reask_plus_correction_targeted": lambda: ReaskPlusCorrectionTargetedWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "global_correction_update": lambda: GlobalCorrectionUpdateWrapper(
            feedback_mode="factored", conditioning=False
        ),
    }

    results: Dict[str, Dict[str, dict]] = {}
    for scenario in SCENARIOS:
        results[scenario.name] = {}
        for wrapper_name in WRAPPERS:
            seed_stats = []
            for seed in range(N_SEEDS):
                wrapper = factories[wrapper_name]()
                user = make_user(scenario, seed)
                m1 = run_session(wrapper, user, N_TURNS // 2, seed)
                user.preferences = {k: list(v) for k, v in scenario.phase2_preferences.items()}
                m2 = run_session(wrapper, user, N_TURNS // 2, seed + 5000)
                seed_stats.append(summarize_stress(m1 + m2, N_TURNS, WINDOW))
            results[scenario.name][wrapper_name] = aggregate_seed_stats(seed_stats)

    out = {
        "config": {
            "n_seeds": N_SEEDS,
            "n_turns": N_TURNS,
            "window": WINDOW,
            "wrappers": WRAPPERS,
            "scenarios": [
                {
                    "name": s.name,
                    "expected_signal": s.expected_signal,
                    "tolerance": s.tolerance,
                    "noise": s.noise,
                    "phase1_preferences": s.phase1_preferences,
                    "phase2_preferences": s.phase2_preferences,
                }
                for s in SCENARIOS
            ],
            "feedback_mode": "factored",
            "no_cherry_picking": True,
            "no_fine_tuning": True,
            "arms_fixed_before_full_run": True,
            "target_scale": 1.35,
            "no_update_scale": 0.05,
            "global_scale": 1.35,
        },
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 116)
    print("CORRECTION-TARGETING STRESS COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 116)
    for scenario in SCENARIOS:
        print(f"scenario={scenario.name} expected={scenario.expected_signal}")
        row = results[scenario.name]
        for w in WRAPPERS:
            x = row[w]
            print(
                f"  {w:<32} phase2_early={x['phase2_early']['mean']:+.3f} "
                f"tw={x['transition_window_reward']['mean']:+.3f} "
                f"late_recovery={x['late_recovery']['mean']:+.3f} "
                f"int={x['transition_intervention_rate']['mean']:.3f}"
            )


if __name__ == "__main__":
    main()
