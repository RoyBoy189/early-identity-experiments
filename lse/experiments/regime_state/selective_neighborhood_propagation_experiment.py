"""
Selective neighborhood propagation benchmark for the silence-state line.

Question:
  If the graded soft-propagation radius was too wide, does selective
  neighborhood propagation improve reward while keeping the same packet trigger?

Rule under test:
  - a same-turn distinct packet pair opens a 3-turn selective neighborhood window
  - active contradiction channels get strong target scale
  - seeded contradiction channels get medium carryover scale
  - only structurally related neighborhood channels get mild spread
  - unrelated channels stay at baseline scale

Arms:
  - baseline_factored
  - always_local_targeted
  - always_global_update
  - rolling_window_multi_signal
  - same_turn_multi_signal_only
  - same_turn_soft_propagation
  - same_turn_selective_neighborhood

No cherry-picking:
  - fixed arms
  - fixed labels
  - fixed seeds
  - fixed turns
  - fixed selective-neighborhood rule
  - no post-run tuning
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from organism_wrapper import N_DECISIONS, OrganismWrapper  # noqa: E402

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from budget_isolation_experiment import aggregate_seed_stats, summarize_shift  # noqa: E402
from correction_targeting_stress_experiment import (  # noqa: E402
    GlobalCorrectionUpdateWrapper,
    ReaskPlusCorrectionTargetedWrapper,
    SCENARIOS,
    make_user,
)
from graded_propagation_experiment import SameTurnSoftPropagationWrapper  # noqa: E402
from propagation_labeled_benchmark import SCENARIO_LABELS  # noqa: E402
from propagation_policy_experiment import MultiChannelEscalationWrapper  # noqa: E402
from semantic_packet_propagation_benchmark import SameTurnMultiSignalOnlyWrapper  # noqa: E402


OUT_PATH = Path(
    os.getenv(
        "SELECTIVE_NEIGHBORHOOD_PROPAGATION_OUT",
        str(Path(__file__).resolve().parent / "selective_neighborhood_propagation_results.json"),
    )
)
N_SEEDS = int(os.getenv("SELECTIVE_NEIGHBORHOOD_PROPAGATION_SEEDS", "40"))
N_TURNS = int(os.getenv("SELECTIVE_NEIGHBORHOOD_PROPAGATION_TURNS", "500"))
WINDOW = int(os.getenv("SELECTIVE_NEIGHBORHOOD_PROPAGATION_WINDOW", "50"))
WRAPPERS = [
    "baseline_factored",
    "always_local_targeted",
    "always_global_update",
    "rolling_window_multi_signal",
    "same_turn_multi_signal_only",
    "same_turn_soft_propagation",
    "same_turn_selective_neighborhood",
]

SCENARIO_BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


class SameTurnSelectiveNeighborhoodWrapper(SameTurnSoftPropagationWrapper):
    """
    Same trigger and same soft window as the graded run, but with selective
    spread instead of all-channel spread.

    Structural neighborhood map:
      - framing spreads mildly to context + augment
      - postprocess spreads mildly to memory

    This keeps the broad-shift relevant channels warm without giving every
    decision slice a nonlocal boost.
    """

    neighborhood_scale = 1.10
    seed_scale = 1.18
    target_scale = 1.35
    neighborhood_by_predicate = {
        "framing": (1, 2),
        "postprocess": (5,),
    }

    def _neighborhood_indices(self, predicates: Iterable[str]) -> Tuple[int, ...]:
        out = set()
        for predicate in predicates:
            out.update(self.neighborhood_by_predicate.get(predicate, tuple()))
        return tuple(sorted(out))

    def _pre_update_action_scales(self, signals: Dict[str, float]) -> np.ndarray:
        self._capture_signals(signals)
        any_signal = self._reask_signal or self._correction_signal

        self.last_soft_pair_trigger = self._current_pair_active()
        if self.last_soft_pair_trigger:
            self.soft_seed_predicates = self.last_packet_predicates
            self.soft_cooldown = max(self.soft_cooldown, self.soft_window)

        soft_active = self.soft_cooldown > 0
        self.last_soft_mode = bool(soft_active)
        self.last_global_mode = False
        self.last_local_mode = bool(any_signal and not soft_active)

        scales = np.ones(N_DECISIONS, dtype=np.float64)
        if not any_signal and not soft_active:
            return scales

        if soft_active:
            seeded_indices = self._indices_from_predicates(self.soft_seed_predicates)
            current_indices = self._indices_from_predicates(self.last_packet_predicates)
            neighborhood_indices = self._neighborhood_indices(self.soft_seed_predicates)

            for idx in neighborhood_indices:
                scales[idx] = max(scales[idx], self.neighborhood_scale)
            for idx in seeded_indices:
                scales[idx] = max(scales[idx], self.seed_scale)
            for idx in current_indices:
                scales[idx] = max(scales[idx], self.target_scale)
            return scales

        if self._reask_signal:
            scales[0] = self.target_scale
        if self._correction_signal:
            scales[4] = self.target_scale
        return scales

    def _apply_event_action(self, flags: Dict[str, bool], risk: float, **_: float) -> None:
        active = self._reask_signal or self._correction_signal or self.last_soft_mode
        if self.last_soft_mode:
            self._record_action(active=active, mode="selective_neighborhood", risk=risk, spent=0.14)
        elif self.last_local_mode:
            self._record_action(active=True, mode="local_targeted", risk=risk, spent=0.12)
        else:
            self._record_action(active=False, mode="steady", risk=risk, spent=0.0)


def _spread_count(wrapper, info: dict, signal_dict: Dict[str, float]) -> int:
    if hasattr(wrapper, "last_action_alpha_scales"):
        scales = np.asarray(wrapper.last_action_alpha_scales, dtype=np.float64)
        return int(np.sum(scales > 1.0001))

    reask_signal = float(signal_dict.get("reask", 0.0)) > 0.5
    correction_signal = float(signal_dict.get("correction", 0.0)) > 0.5
    if bool(info.get("global_mode", False)):
        return int(N_DECISIONS)
    if reask_signal and correction_signal:
        return 2
    if reask_signal or correction_signal:
        return 1
    return 0


def run_selective_session(wrapper, user, n_turns: int, seed: int) -> List[dict]:
    rng = np.random.RandomState(seed)
    user.rng = np.random.RandomState(seed + 1000)
    metrics = []
    for t in range(n_turns):
        frac = t / max(1, n_turns - 1)
        eps = 0.4 + (0.05 - 0.4) * frac
        decisions = wrapper.decide(rng, eps)
        per_decision, bundled, signals = user.react(decisions)
        signal_dict = signals if isinstance(signals, dict) else {}
        reask_signal = float(signal_dict.get("reask", 0.0)) > 0.5
        correction_signal = float(signal_dict.get("correction", 0.0)) > 0.5
        info = wrapper.update(decisions, per_decision, bundled, signal_dict)
        event_action = info.get("event_action", "none")
        global_mode = bool(
            info.get(
                "global_mode",
                event_action in {"global_correction_update", "global_update"},
            )
        )
        soft_mode = bool(info.get("soft_mode", False))
        nonlocal_mode = bool(global_mode or soft_mode)
        local_mode = bool(
            info.get(
                "local_mode",
                event_action
                in {
                    "reask_plus_correction_targeted",
                    "reask_targeted",
                    "correction_targeted",
                    "local_targeted",
                },
            )
        )
        metrics.append(
            {
                "turn": t,
                "bundled_reward": float(bundled),
                "regime_stability": float(info["stability"]),
                "transitioned": bool(info["transitioned"]),
                "risk_score": float(info.get("risk_score", 0.0)),
                "budget_spent": float(info.get("budget_spent", 0.0)),
                "intervened": bool(info.get("intervened", False)),
                "global_mode": global_mode,
                "soft_mode": soft_mode,
                "nonlocal_mode": nonlocal_mode,
                "local_mode": local_mode,
                "signal_active": bool(reask_signal or correction_signal),
                "reask_signal": bool(reask_signal),
                "correction_signal": bool(correction_signal),
                "multi_signal_turn": bool(reask_signal and correction_signal),
                "packet_pair_active": bool(info.get("packet_pair_active", False)),
                "packet_count": int(info.get("packet_count", 0)),
                "soft_pair_trigger": bool(info.get("soft_pair_trigger", False)),
                "soft_window_remaining": int(info.get("soft_window_remaining", 0)),
                "spread_count": int(_spread_count(wrapper, info, signal_dict)),
                "event_action": event_action,
            }
        )
    return metrics


def _mean_bool(rows: List[dict], key: str) -> float:
    if not rows:
        return 0.0
    return float(np.mean([1.0 if row.get(key, False) else 0.0 for row in rows]))


def _mean_values(values: List[float], default: float) -> float:
    if not values:
        return default
    return float(np.mean(values))


def summarize_selective_benchmark(metrics: List[dict], n_turns: int, window: int, label: str) -> dict:
    summary = summarize_shift(metrics, n_turns, window)
    split = n_turns // 2
    transition_slice = metrics[split : min(n_turns, split + 2 * window)]
    signal_rows = [row for row in transition_slice if row.get("signal_active", False)]

    signal_nonlocal = [1.0 if row.get("nonlocal_mode", False) else 0.0 for row in signal_rows]
    signal_global = [1.0 if row.get("global_mode", False) else 0.0 for row in signal_rows]
    signal_soft = [1.0 if row.get("soft_mode", False) else 0.0 for row in signal_rows]
    signal_local = [1.0 if row.get("local_mode", False) else 0.0 for row in signal_rows]
    signal_spread_count = [float(row.get("spread_count", 0)) for row in signal_rows]

    if label == "local":
        boundary_match = [1.0 - value for value in signal_nonlocal]
        boundary_error = signal_nonlocal
        false_nonlocal = signal_nonlocal
        missed_nonlocal = [0.0 for _ in signal_nonlocal]
    elif label == "broad":
        boundary_match = signal_nonlocal
        boundary_error = [1.0 - value for value in signal_nonlocal]
        false_nonlocal = [0.0 for _ in signal_nonlocal]
        missed_nonlocal = [1.0 - value for value in signal_nonlocal]
    else:
        boundary_match = []
        boundary_error = []
        false_nonlocal = []
        missed_nonlocal = []

    summary.update(
        {
            "transition_signal_rate": _mean_bool(transition_slice, "signal_active"),
            "transition_multi_signal_rate": _mean_bool(transition_slice, "multi_signal_turn"),
            "transition_nonlocal_rate": _mean_bool(transition_slice, "nonlocal_mode"),
            "transition_global_rate": _mean_bool(transition_slice, "global_mode"),
            "transition_soft_rate": _mean_bool(transition_slice, "soft_mode"),
            "transition_local_rate": _mean_bool(transition_slice, "local_mode"),
            "signal_nonlocal_rate": _mean_values(signal_nonlocal, 0.0),
            "signal_global_rate": _mean_values(signal_global, 0.0),
            "signal_soft_rate": _mean_values(signal_soft, 0.0),
            "signal_local_rate": _mean_values(signal_local, 0.0),
            "signal_spread_count_mean": _mean_values(signal_spread_count, 0.0),
            "boundary_match_rate": _mean_values(boundary_match, 0.0),
            "boundary_error_rate": _mean_values(boundary_error, 0.0),
            "false_nonlocal_rate": _mean_values(false_nonlocal, 0.0),
            "false_global_rate": _mean_values(signal_global if label == "local" else [], 0.0),
            "missed_nonlocal_rate": _mean_values(missed_nonlocal, 0.0),
            "packet_pair_rate": _mean_bool(signal_rows, "packet_pair_active"),
            "soft_pair_trigger_rate": _mean_bool(signal_rows, "soft_pair_trigger"),
            "signal_soft_window_remaining": _mean_values(
                [float(row.get("soft_window_remaining", 0)) for row in signal_rows],
                0.0,
            ),
        }
    )
    return summary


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
        "same_turn_soft_propagation": lambda: SameTurnSoftPropagationWrapper(
            feedback_mode="factored", conditioning=False
        ),
        "same_turn_selective_neighborhood": lambda: SameTurnSelectiveNeighborhoodWrapper(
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
                m1 = run_selective_session(wrapper, user, N_TURNS // 2, seed)
                user.preferences = {k: list(v) for k, v in scenario.phase2_preferences.items()}
                m2 = run_selective_session(wrapper, user, N_TURNS // 2, seed + 5000)
                seed_stats.append(
                    summarize_selective_benchmark(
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
            "candidate": "same_turn_selective_neighborhood",
            "references": {
                "same_turn": "same_turn_multi_signal_only",
                "soft": "same_turn_soft_propagation",
                "failing": "rolling_window_multi_signal",
                "local": "always_local_targeted",
                "global": "always_global_update",
            },
            "selective_neighborhood_rule": (
                "same-turn distinct packet pair opens a 3-turn window; "
                "framing spreads mildly to context+augment, postprocess spreads mildly to memory, "
                "unrelated channels stay at baseline"
            ),
        },
        "results": results,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)

    print("=" * 118)
    print("SELECTIVE NEIGHBORHOOD PROPAGATION BENCHMARK COMPLETE")
    print(f"saved: {OUT_PATH}")
    print("=" * 118)
    for scenario_label in SCENARIO_LABELS:
        row = results[scenario_label.name]
        print(f"scenario={scenario_label.name} label={scenario_label.propagation_label}")
        for wrapper_name in WRAPPERS:
            x = row[wrapper_name]
            print(
                f"  {wrapper_name:<34} tw={x['transition_window_reward']['mean']:+.3f} "
                f"signal_nonlocal={x['signal_nonlocal_rate']['mean']:.3f} "
                f"spread={x['signal_spread_count_mean']['mean']:.3f} "
                f"false_nonlocal={x['false_nonlocal_rate']['mean']:.3f} "
                f"missed_nonlocal={x['missed_nonlocal_rate']['mean']:.3f}"
            )


if __name__ == "__main__":
    main()
